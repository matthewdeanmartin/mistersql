"""Search metadata, browsing and theme rules, over a small synthetic archive."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://blog.example/site/"
THEMES_CSS = (ROOT / "assets/css/themes.css").read_text(encoding="utf-8")
THEME_IDS = ("plain", "book", "timeline", "manual", "night", "large")


def record(source_id: str, date: str, text: str, **extra: object) -> dict:
    return {
        "source": "twitter",
        "socialKind": "post",
        "persona": "synthetic",
        "sourceId": source_id,
        "date": date,
        "contentText": text,
        "contentHtml": f"<p>{text}</p>",
        "metrics": {"likes": 0, "reposts": 0},
        **extra,
    }


def part(source_id: str, parent: str | None, date: str, text: str) -> dict:
    return {
        "sourceId": source_id,
        "date": date,
        "contentText": text,
        "contentHtml": f"<p>{text}</p>",
        "depth": 0,
        "metrics": {"likes": 0, "reposts": 0},
        **({"replyToSourceId": parent} if parent else {}),
    }


RECORDS = [
    *(record(f"n{i}", f"2024-05-{i % 28 + 1:02d}T10:00:00+00:00", f"Numbered {i}", tags=["common"]) for i in range(45)),
    record("once", "2023-01-01T10:00:00+00:00", "Solo tag", tags=["rare"]),
    record("cw", "2023-01-02T10:00:00+00:00", "HIDDENTEXT", contentWarning="Spoilers"),
    record("dup1", "2023-02-01T10:00:00+00:00", "Said twice"),
    record("dup2", "2023-03-01T10:00:00+00:00", "Said twice"),
    *(
        record(
            f"storm{size}", "2023-06-01T10:00:00+00:00", f"Storm of {size}",
            socialKind="storm", source="mastodon",
            parts=[
                part(f"s{i}", f"s{i-1}" if i else None, f"2023-06-01T10:0{i}:00+00:00", f"Part {i}")
                for i in range(size)
            ],
        )
        for size in (2, 3)
    ),
    record(
        "t1", "2023-04-01T10:00:00+00:00", "Thread opening",
        socialKind="storm",
        parts=[
            part("t1", None, "2023-04-01T10:00:00+00:00", "Thread opening"),
            part("t2", "t1", "2023-04-01T10:01:00+00:00", "Second thought"),
            part("t3", "t2", "2023-04-02T10:00:00+00:00", "Next morning"),
            part("t4", "t1", "2023-04-02T10:01:00+00:00", "Side branch"),
        ],
    ),
]


@unittest.skipUnless(shutil.which("hugo"), "hugo is not installed")
class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        site = Path(folder.name)
        for name in ("layouts", "assets/css", "assets/js"):
            shutil.copytree(ROOT / name, site / name)
        for name in ("years", "threads", "search", "ai", "colophon"):
            shutil.copytree(ROOT / "content" / name, site / "content" / name)
        (site / "content/posts").mkdir()
        (site / "content/posts/essay.md").write_text(
            "---\ntitle: An essay\ndate: 2022-08-01\n---\nOriginal essay.\n", encoding="utf-8",
        )
        shutil.copy(ROOT / "content/posts/_content.gotmpl", site / "content/posts")
        config = (ROOT / "hugo.toml").read_text(encoding="utf-8")
        config = re.sub(r"(?m)^baseURL = .*$", f"baseURL = '{BASE}'", config)
        (site / "hugo.toml").write_text(config, encoding="utf-8")
        shard = site / "assets/public_archive/records/twitter/all.json"
        shard.parent.mkdir(parents=True)
        shard.write_text(json.dumps({"records": RECORDS}), encoding="utf-8")
        result = subprocess.run(
            ["hugo", "build", "-s", str(site), "--themesDir", str(ROOT / "themes")],
            capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        cls.public = site / "public"
        cls.sitemap = (cls.public / "sitemap.xml").read_text(encoding="utf-8")

    def page(self, path: str) -> str:
        return (self.public / path / "index.html").read_text(encoding="utf-8")

    def meta(self, path: str, name: str) -> str:
        page = self.page(path)
        if name == "canonical":
            return re.search(r'<link rel="canonical" href="([^"]*)"', page)[1]
        return re.search(rf'<meta (?:name|property)="{name}" content="([^"]*)"', page)[1]

    def test_later_list_pages_are_their_own_canonical(self) -> None:
        for path in ("page/2/", "tags/common/page/2/", "years/2024/page/2/"):
            self.assertEqual(self.meta(path, "canonical"), BASE + path)
            self.assertIn("page 2", re.search(r"<title>(.*?)</title>", self.page(path))[1])

    def test_each_post_describes_itself(self) -> None:
        self.assertEqual(self.meta("posts/twitter/once", "description"), "Solo tag")
        self.assertIn("Second thought", self.meta("posts/twitter/t1", "description"))
        self.assertIn("Post from January 1, 2023</h1>", self.page("posts/twitter/once"))

    def test_text_behind_a_warning_stays_out_of_metadata_and_results(self) -> None:
        head = self.page("posts/twitter/cw").split("</head>")[0]
        self.assertNotIn("HIDDENTEXT", head)
        self.assertIn("Content warning: Spoilers", head)
        index = json.loads((self.public / "years/2023/search.json").read_text(encoding="utf-8"))
        self.assertEqual([i["w"] for i in index if "HIDDENTEXT" in i["t"]], ["Spoilers"])

    def test_what_is_kept_out_of_search_engines(self) -> None:
        for path in ("tags/rare/", "years/2024/05/", "search/", "posts/twitter/n1/", "posts/mastodon/storm2/"):
            self.assertEqual(self.meta(path, "robots"), "noindex, follow")
            self.assertNotIn(f"<loc>{BASE}{path}</loc>", self.sitemap)
        for path in ("tags/common/", "years/2024/", "posts/essay/", "posts/twitter/t1/", "posts/mastodon/storm3/"):
            self.assertEqual(self.meta(path, "robots"), "index, follow")
            self.assertIn(f"<loc>{BASE}{path}</loc>", self.sitemap)
        self.assertIn("Numbered 1", self.page("posts/twitter/n1"))
        self.assertIn("Part 1", self.page("posts/mastodon/storm2"))
        self.assertIn("posts/mastodon/storm3/", self.page("threads"))
        self.assertNotIn("posts/mastodon/storm2/", self.page("threads"))

    def test_repeated_text_points_at_one_page(self) -> None:
        first = BASE + "posts/twitter/dup1/"
        self.assertEqual(self.meta("posts/twitter/dup1", "canonical"), first)
        self.assertEqual(self.meta("posts/twitter/dup2", "canonical"), first)
        self.assertNotIn("dup2", self.sitemap)

    def test_structured_data_is_valid_json(self) -> None:
        raw = re.search(r'<script type="application/ld\+json">(.*?)</script>', self.page("posts/twitter/once"), re.S)[1]
        data = json.loads(raw)
        self.assertEqual((data["@type"], data["headline"]), ("SocialMediaPosting", "Solo tag"))
        self.assertEqual(self.meta("posts/twitter/once", "og:title"), "Solo tag")

    def test_thread_reads_as_one_piece(self) -> None:
        page = self.page("posts/twitter/t1")
        self.assertIn("4 posts, 8 words", page)
        self.assertEqual(page.count('class="thread-pause"'), 1)
        self.assertRegex(page, r'id="pt4" class="thread-branch"')
        self.assertNotRegex(page, r'id="pt3" class="thread-branch"')
        listing = self.page("threads")
        self.assertIn("3 more posts", listing)
        self.assertNotIn("Second thought", listing.split("</head>")[1])

    def test_years_and_months_list_their_posts(self) -> None:
        self.assertIn("45 posts and threads", self.page("years/2024"))
        self.assertIn("Solo tag", self.page("years/2023/01"))
        self.assertNotIn("Said twice", self.page("years/2023/01"))

    def test_archive_notes_are_pages_outside_the_feed(self) -> None:
        home = self.page("")
        footer = home.split('<footer class="site-footer">')[1]
        feed = (self.public / "index.xml").read_text(encoding="utf-8")
        for path in ("ai", "colophon"):
            self.assertIn(f'href="/site/{path}/"', footer)
            self.assertIn(f"<loc>{BASE}{path}/</loc>", self.sitemap)
            self.assertNotIn(f"{BASE}{path}/", feed)
            note = self.page(path)
            self.assertIn('class="prose about"', note)
            self.assertNotIn('class="site-rail"', note)
            self.assertNotIn('class="social-card', note)

    def test_reading_layout_groups_days_and_only_folds_warnings(self) -> None:
        month = self.page("years/2024/05")
        self.assertEqual(month.count('class="day">May 15, 2024</h2>'), 1)
        self.assertIn('class="post-links"', self.page("posts/twitter/t1"))
        self.assertNotIn('class="site-rail"', self.page("posts/twitter/t1"))
        self.assertNotIn("<details", self.page("tags"))
        self.assertIn('href="/site/tags/rare/"', self.page("tags"))
        self.assertIn('<details class="content-warning">', self.page("posts/twitter/cw"))

    def test_picker_offers_every_theme(self) -> None:
        page = self.page("")
        self.assertEqual(tuple(re.findall(r'<option value="(\w+)"', page)), THEME_IDS)
        self.assertRegex(page, rf'<html[^>]* data-theme="({"|".join(THEME_IDS)})"')


def luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class ThemeTests(unittest.TestCase):
    def setUp(self) -> None:
        blocks = re.findall(r'\[data-theme="(\w+)"\] \{(.*?)\}', THEMES_CSS, re.S)
        self.themes = {
            name: dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6})", body)) for name, body in blocks
        }

    def test_every_theme_is_easy_to_read(self) -> None:
        self.assertEqual(tuple(self.themes), THEME_IDS)
        for name, c in self.themes.items():
            for back in {c["bg"], c["surface"], c.get("column", c["bg"])}:
                with self.subTest(theme=name, background=back):
                    self.assertGreaterEqual(contrast(c["text"], back), 7)
                    for colour in ("muted", "link", "link-hover"):
                        self.assertGreaterEqual(contrast(c[colour], back), 4.5, colour)
            self.assertGreaterEqual(contrast(c["text"], c["mark"]), 4.5, name)

    def test_no_stock_ai_styling(self) -> None:
        css = re.sub(r"/\*.*?\*/", "", THEMES_CSS + (ROOT / "assets/css/social.css").read_text(encoding="utf-8"), flags=re.S)
        for banned in ("gradient", "backdrop-filter", "blur(", "box-shadow", "text-shadow", "text-transform", "letter-spacing", "Inter,"):
            self.assertNotIn(banned, css)
        for colour in set(re.findall(r"#[0-9a-f]{6}", css)):
            r, g, b = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
            self.assertFalse(b > g + 40 and r > g + 20, f"{colour} is purple")


if __name__ == "__main__":
    unittest.main()
