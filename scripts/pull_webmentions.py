#!/usr/bin/env python3
"""Fetch this site's public webmentions into ``data/webmentions/`` for one build.

Runs inside ``.github/workflows/hugo.yaml`` just before Hugo. The output is
ignored by Git: mentions are other people's words and names, and someone who
deletes a post should not find it preserved in this repository's history.

The privacy boundary is the two-step fetch:

1. **Discover.** The token-authenticated listing covers the whole webmention.io
   account and *includes private mentions*. It is used only to learn which pages
   of this site have mentions. Nothing else from it is kept.
2. **Fetch.** Those pages are then queried without the token. webmention.io never
   returns private mentions to such a query, so everything written came from data
   that was already public. (Querying all 15,000+ pages this way would take
   hundreds of requests, which is why step 1 exists.)

Each run rebuilds the directory from scratch, so a mention deleted at
webmention.io disappears at the next build. Any failure exits non-zero before
touching the directory, which fails the build and leaves the live site as it was.

Output carries counts only, because Actions logs are public. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data" / "webmentions"

API_URL = "https://webmention.io/api/mentions.jf2"
PER_PAGE = 200
TARGETS_PER_QUERY = 50  # webmention.io's limit for target[]
MAX_PAGES = 100
TIMEOUT_SECONDS = 30

KNOWN_PROPERTIES = ("like-of", "repost-of", "in-reply-to", "mention-of")

Params = list[tuple[str, str]]
Fetch = Callable[[Params, "str | None"], dict[str, Any]]


class PullError(RuntimeError):
    """Anything that should stop the build with a readable message."""


def site_base_urls() -> tuple[str, str]:
    with (REPO_ROOT / "hugo.toml").open("rb") as handle:
        config = tomllib.load(handle)
    return config["baseURL"], config["params"].get("previous_base_url", "")


def is_web_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = urllib.parse.urlsplit(value)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def belongs_to_site(target: Any, base_url: str) -> bool:
    """Whether a target is a page of this site, not another on the same account."""
    if not is_web_url(target):
        return False
    page, base = urllib.parse.urlsplit(target), urllib.parse.urlsplit(base_url)
    prefix = base.path.rstrip("/")
    return page.netloc.lower() == base.netloc.lower() and (
        page.path == prefix or page.path.startswith(prefix + "/")
    )


def slug_for_target(target_url: str) -> str:
    """The filename for one target page, derived from its URL path.

    **Must stay in lockstep with** ``layouts/_partials/webmentions.html``, which
    applies the same rule to ``.RelPermalink``. If they differ, mentions stop
    rendering and nothing errors.
    """
    path = urllib.parse.urlsplit(target_url).path
    return re.sub(r"[^a-zA-Z0-9]+", "-", path).strip("-").lower() or "index"


def trim_mention(raw: dict[str, Any], base_url: str) -> dict[str, Any] | None:
    """Allowlist the fields the templates render, or drop the mention.

    Reply text and author photos are deliberately not among them: the page links
    to a reply instead of copying it, and a hotlinked photo would report every
    reader to a stranger's server.
    """
    wm_id = raw.get("wm-id")
    prop = raw.get("wm-property")
    target = raw.get("wm-target")
    url = raw.get("url") or raw.get("wm-source")
    # A public query should never carry this field; if one does, fail closed.
    if raw.get("wm-private"):
        return None
    if wm_id is None or prop not in KNOWN_PROPERTIES:
        return None
    if not belongs_to_site(target, base_url) or not is_web_url(url):
        return None

    author = raw.get("author") or {}
    author_url = author.get("url")
    return {
        "wm-id": wm_id,
        "wm-property": prop,
        "wm-target": target,
        "url": url,
        "published": raw.get("published") or raw.get("wm-received") or "",
        "author": {
            "name": (author.get("name") or "").strip(),
            "url": author_url if is_web_url(author_url) else "",
        },
    }


def http_fetch(params: Params, token: str | None) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    if token:
        # A header, not a query parameter, so the token stays out of URLs.
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        f"{API_URL}?{urllib.parse.urlencode(params)}", headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise PullError(
                "webmention.io rejected the token. Check the WEBMENTION_IO_TOKEN secret."
            ) from error
        raise PullError(f"webmention.io returned HTTP {error.code}.") from error
    except (OSError, ValueError) as error:
        raise PullError(f"Could not read webmention.io: {type(error).__name__}") from error


def fetch_all(fetch: Fetch, params: Params, token: str | None) -> list[dict[str, Any]]:
    """Every page of one query, oldest first so new arrivals cannot shift pages."""
    found: list[dict[str, Any]] = []
    for page in range(MAX_PAGES):
        body = fetch(
            [*params, ("per-page", str(PER_PAGE)), ("page", str(page)), ("sort-dir", "up")],
            token,
        )
        children = body.get("children") if isinstance(body, dict) else None
        if not isinstance(children, list):
            raise PullError("webmention.io returned no 'children' array.")
        found.extend(children)
        if len(children) < PER_PAGE:
            return found
    raise PullError("webmention.io returned more pages than expected.")


def discover_targets(fetch: Fetch, token: str, base_url: str, previous: str = "") -> list[str]:
    """Query public mentions at the exact URLs that originally received them."""
    bases = (base_url, previous) if previous else (base_url,)
    return sorted(
        {
            urllib.parse.urldefrag(raw["wm-target"]).url
            for raw in fetch_all(fetch, [], token)
            if not raw.get("wm-private")
            and any(belongs_to_site(raw.get("wm-target"), base) for base in bases)
        }
    )


def fetch_public(fetch: Fetch, targets: list[str]) -> list[dict[str, Any]]:
    mentions: list[dict[str, Any]] = []
    for start in range(0, len(targets), TARGETS_PER_QUERY):
        batch = targets[start : start + TARGETS_PER_QUERY]
        mentions += fetch_all(fetch, [("target[]", target) for target in batch], None)
    return mentions


def group_by_page(
    mentions: Iterable[dict[str, Any]], base_url: str, previous: str = ""
) -> dict[str, list[dict[str, Any]]]:
    by_id = {}
    for raw in mentions:
        # Rebase only the former project subtree, never sibling GitHub sites.
        if previous and belongs_to_site(raw.get("wm-target"), previous):
            old = urllib.parse.urlsplit(raw["wm-target"])
            suffix = old.path.removeprefix(urllib.parse.urlsplit(previous).path.rstrip("/"))
            raw = {**raw, "wm-target": base_url.rstrip("/") + (suffix or "/")}
        if (trimmed := trim_mention(raw, base_url)) is not None:
            by_id[trimmed["wm-id"]] = trimmed
    pages: dict[str, list[dict[str, Any]]] = {}
    for mention in sorted(by_id.values(), key=lambda m: (m["published"], m["wm-id"])):
        pages.setdefault(slug_for_target(mention["wm-target"]), []).append(mention)
    return pages


def replace_data(pages: dict[str, list[dict[str, Any]]], data_dir: Path) -> None:
    """Make ``data_dir`` hold exactly these pages; everything in it is generated."""
    data_dir.mkdir(parents=True, exist_ok=True)
    for stale in data_dir.glob("*.json"):
        stale.unlink()
    for slug, mentions in pages.items():
        text = json.dumps(mentions, indent=2, sort_keys=True, ensure_ascii=False)
        (data_dir / f"{slug}.json").write_text(text + "\n", encoding="utf-8", newline="\n")


def read_token() -> str:
    """The API key, from the environment or a local ignored ``.env``."""
    names = ("WEBMENTION_IO_TOKEN", "WEBMENTIONS_API_KEY")
    for name in names:
        if value := os.environ.get(name, "").strip():
            return value
    env_file = REPO_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() in names:
                return value.strip().strip("\"'")
    return ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch public webmentions for one build.")
    parser.add_argument(
        "--fixture",
        type=Path,
        help="Read a saved public API response instead of calling webmention.io.",
    )
    args = parser.parse_args(argv)

    base_url, previous = site_base_urls()
    try:
        if args.fixture:
            mentions = json.loads(args.fixture.read_text(encoding="utf-8"))["children"]
        else:
            token = read_token()
            if not token:
                raise PullError("No webmention.io token. Set WEBMENTION_IO_TOKEN.")
            targets = discover_targets(http_fetch, token, base_url, previous)
            mentions = fetch_public(http_fetch, targets)
    except PullError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    pages = group_by_page(mentions, base_url, previous)
    replace_data(pages, DATA_DIR)
    print(f"Wrote {sum(map(len, pages.values()))} public mention(s) for {len(pages)} page(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
