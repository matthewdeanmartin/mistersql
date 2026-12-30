"""Privacy rules for the webmention fetch. Every mention here is synthetic."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pull_webmentions as pull  # noqa: E402

BASE = "https://blog.example/site/"


def mention(wm_id: int, target: str = BASE + "posts/a/", **extra: object) -> dict:
    return {
        "wm-id": wm_id,
        "wm-property": "in-reply-to",
        "wm-target": target,
        "url": f"https://author.example/{wm_id}",
        "published": f"2026-01-01T00:00:{wm_id % 60:02d}Z",
        "author": {
            "name": "Synthetic",
            "url": "https://author.example",
            "photo": "https://author.example/me.jpg",
        },
        "content": {"text": "SYNTHETIC REPLY"},
        **extra,
    }


class FakeApi:
    """Answers as webmention.io documents: private mentions only with a token."""

    def __init__(self, mentions: list[dict]) -> None:
        self.mentions = mentions
        self.calls: list[tuple[list[str], str | None]] = []

    def __call__(self, params: pull.Params, token: str | None) -> dict:
        targets = [value for key, value in params if key == "target[]"]
        self.calls.append((targets, token))
        found = self.mentions
        if not token:
            assert targets, "a public query must name its targets"
            found = [m for m in found if m["wm-target"] in targets and not m.get("wm-private")]
        options = dict(params)
        start = int(options["page"]) * int(options["per-page"])
        return {"children": found[start : start + int(options["per-page"])]}


def run(api: FakeApi) -> dict[str, list[dict]]:
    targets = pull.discover_targets(api, "token", BASE)
    return pull.group_by_page(pull.fetch_public(api, targets), BASE)


class PullWebmentionsTests(unittest.TestCase):
    def test_previous_domain_is_queried_then_rebased_for_display(self) -> None:
        current = "https://new.example/"
        original = BASE + "posts/a/"
        new = current + "posts/a/"
        api = FakeApi([
            mention(1, original), mention(2, new), mention(3, BASE),
            mention(4, BASE + "private/", **{"wm-private": True}),
            mention(5, "https://blog.example/site-other/posts/a/"),
        ])
        targets = pull.discover_targets(api, "token", current, BASE)
        self.assertEqual(set(targets), {BASE, original, new})
        pages = pull.group_by_page(pull.fetch_public(api, targets), current, BASE)
        self.assertEqual(set(pages), {"index", "posts-a"})
        self.assertEqual([m["wm-id"] for m in pages["posts-a"]], [1, 2])
        self.assertEqual(pages["posts-a"][0]["wm-target"], new)
        self.assertIsNone(api.calls[-1][1])

    def test_private_mentions_never_reach_the_output(self) -> None:
        private = {"wm-private": True, "url": "https://secret.example/1"}
        pages = run(
            FakeApi([mention(1), mention(2, **private), mention(3, BASE + "posts/b/", **private)])
        )
        self.assertEqual([m["wm-id"] for m in pages["site-posts-a"]], [1])
        self.assertNotIn("secret.example", json.dumps(pages))
        self.assertEqual(list(pages), ["site-posts-a"])

    def test_private_flag_is_dropped_even_from_a_public_response(self) -> None:
        self.assertIsNone(pull.trim_mention(mention(1, **{"wm-private": True}), BASE))

    def test_output_comes_only_from_queries_without_the_token(self) -> None:
        api = FakeApi([mention(1)])
        run(api)
        self.assertEqual(api.calls, [([], "token"), ([BASE + "posts/a/"], None)])

    def test_other_sites_on_the_account_are_ignored(self) -> None:
        others = (
            "https://blog.example/",
            "https://blog.example/site-two/a/",
            "https://other.example/site/a/",
            "javascript:alert(1)",
        )
        api = FakeApi([mention(i, target) for i, target in enumerate(others)])
        self.assertEqual(run(api), {})
        self.assertEqual(len(api.calls), 1)

    def test_reply_text_and_photos_are_not_kept(self) -> None:
        text = json.dumps(run(FakeApi([mention(1)])))
        self.assertNotIn("SYNTHETIC REPLY", text)
        self.assertNotIn("me.jpg", text)

    def test_unsafe_links_are_dropped(self) -> None:
        self.assertIsNone(pull.trim_mention(mention(1, url="javascript:alert(1)"), BASE))
        kept = pull.trim_mention(mention(1, author={"url": "javascript:alert(1)"}), BASE)
        self.assertEqual(kept["author"], {"name": "", "url": ""})

    def test_paging_and_target_batches_miss_nothing(self) -> None:
        many = [mention(i, f"{BASE}posts/{i}/") for i in range(pull.PER_PAGE + 5)]
        api = FakeApi(many)
        self.assertEqual(sum(map(len, run(api).values())), len(many))
        self.assertLessEqual(max(len(t) for t, _ in api.calls), pull.TARGETS_PER_QUERY)

    def test_deleted_mentions_disappear_on_the_next_run(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            (data / ".gitkeep").touch()
            pull.replace_data(run(FakeApi([mention(1), mention(2, BASE + "posts/b/")])), data)
            self.assertEqual(len(list(data.glob("*.json"))), 2)
            pull.replace_data(run(FakeApi([mention(1)])), data)
            self.assertEqual([p.name for p in data.glob("*.json")], ["site-posts-a.json"])
            self.assertTrue((data / ".gitkeep").exists())

    def test_malformed_response_is_an_error_not_an_empty_site(self) -> None:
        with self.assertRaises(pull.PullError):
            pull.fetch_all(lambda params, token: {"error": "x"}, [], "token")


@unittest.skipUnless(shutil.which("hugo"), "hugo is not installed")
class TemplateTests(unittest.TestCase):
    """Render the real templates over synthetic data in a throwaway site."""

    def build(self, record: dict) -> tuple[subprocess.CompletedProcess, Path]:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        site = Path(folder.name)
        for relative in (
            "content/interactions/_content.gotmpl",
            "layouts/_partials/webmentions.html",
            "layouts/_partials/webmention-face.html",
        ):
            (site / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / relative, site / relative)
        (site / "hugo.toml").write_text(
            f"baseURL = '{BASE}'\ntitle = 't'\n[security]\n"
            "allowContent = ['text/markdown', 'text/html']\n"
            "[params]\nprevious_base_url = 'https://old.example/archive/'\n"
        )
        (site / "layouts/single.html").write_text(
            '{{ .Content }}{{ partial "webmentions.html" . }}'
        )
        (site / "layouts/list.html").write_text("{{ .Title }}")
        (site / "content/a.md").write_text("+++\ntitle = 'a'\n+++\n")
        (site / "data/interactions").mkdir(parents=True)
        (site / "data/interactions/2026-01-01.json").write_text(json.dumps([record]))
        pull.replace_data(
            pull.group_by_page([mention(1, BASE + "a/")], BASE), site / "data/webmentions"
        )
        result = subprocess.run(
            ["hugo", "build", "-s", str(site)], capture_output=True, text=True, timeout=60
        )
        return result, site / "public"

    def test_internal_interaction_links_follow_the_move(self) -> None:
        result, public = self.build({
            "kind": "like",
            "target": "https://old.example/archive/a/",
            "published": "2026-01-01T00:00:00Z",
        })
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        page = (public / "interactions/2026-01-01-1/index.html").read_text(encoding="utf-8")
        self.assertIn(f'href="{BASE}a/"', page)
        self.assertNotIn("old.example", page)

    def test_interaction_text_is_escaped(self) -> None:
        result, public = self.build(
            {
                "kind": "reply",
                "target": 'https://a.example/"><script>alert(1)</script>',
                "targetAuthor": "synthetic",
                "text": "<script>alert(2)</script>",
                "published": "2026-01-01T00:00:00Z",
            }
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        page = (public / "interactions/2026-01-01-1/index.html").read_text(encoding="utf-8")
        self.assertNotIn("<script", page)
        self.assertIn("&lt;script&gt;", page)

        replied = (public / "a/index.html").read_text(encoding="utf-8")
        self.assertIn('href="https://author.example/1"', replied)
        self.assertNotIn("<img", replied)

    def test_non_web_target_fails_the_build(self) -> None:
        result, _ = self.build(
            {
                "kind": "like",
                "target": "javascript:alert(1)",
                "published": "2026-01-01T00:00:00Z",
            }
        )
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
