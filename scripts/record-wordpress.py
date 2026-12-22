#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx"]
# ///
"""Records a small sample of two clubs' WordPress sites for the import's tests (Story A-17).

    scripts/record-wordpress.py      # writes api/tests/fixtures/wordpress/<host>/

The owner holds the rights to both sites' content (docs/PLAN_CLUB_SITE.md § 5). What is
recorded is what `app/imports/wordpress.py` asks — the site's root, posts, pages and the
media list — narrowed to the items in `SAMPLE` and paged by `PER_PAGE`, so the tests see
WordPress's paging (`X-WP-TotalPages`) without a whole site in the repository. The media
list holds only the pictures the sample names. Pictures themselves are not recorded: the
tests answer every picture address with a picture of their own.

**No person beyond the published text is recorded:** an embedded author keeps its id and a
made-up name (`Author <id>`), never its avatar (a hash of an address) or description.

The sample, and why each item is in it:

- RRV posts: two with one permalink (a duplicate on the old site), a FooGallery, a Jetpack
  tiled gallery, a block gallery in a list, a `[youtube …]` shortcode with an outside picture.
- RRV pages: the front page, a page with a child (and a form), the legal pages, one with
  a featured picture.
- ASVW posts: the permalink of the story, a FooGallery, a block gallery in columns, a text
  in brackets that is no shortcode, a password-protected post, a post written after
  midnight (its local date is a day after its UTC date).
- ASVW pages: the front page, *Verein* (`segelverein-warnemuende`) with two children,
  *Jugend* with one, both member-list pages, the legal pages, *Partner*.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parent.parent / "api/tests/fixtures/wordpress"
PER_PAGE = 3
ROOT_FIELDS = "name,description,url,home,gmt_offset,timezone_string,site_logo,site_icon_url"
MEDIA_FIELDS = "id,source_url,alt_text,caption,mime_type,media_details"
EMBED = "author,wp:featuredmedia"

SAMPLE = {
    "rostocker-regatta-verein.de": {
        "posts": [6951, 6952, 6818, 6727, 3399, 819],
        "pages": [3569, 202, 1061, 1069, 212, 5357, 4078],
    },
    "asvw.de": {
        "posts": [4150, 3915, 4100, 174, 3549, 3268],
        "pages": [203, 28, 36, 32, 104, 2082, 3623, 3607, 11, 13, 1523],
    },
}

_IDS = re.compile(r'(?:wp-image-|data-id="|data-attachment-id=")(\d+)')


def _anonymous(item: dict) -> dict:
    for author in item.get("_embedded", {}).get("author", []):
        keep = {"id": author.get("id"), "name": f"Author {author.get('id')}"}
        author.clear()
        author.update(keep)
    return item


def record(http: httpx.Client, host: str, sample: dict[str, list[int]]) -> dict[str, bytes]:
    api = f"https://{host}/wp-json"
    files: dict[str, bytes] = {}
    headers: dict[str, dict[str, str]] = {}

    root = http.get(f"{api}/", params={"_fields": ROOT_FIELDS})
    root.raise_for_status()
    files["root.json"] = root.content

    media_ids: set[int] = set()
    for kind, ids in sample.items():
        page = 1
        while True:
            answer = http.get(
                f"{api}/wp/v2/{kind}",
                params={
                    "include": ",".join(map(str, ids)),
                    "orderby": "include",
                    "per_page": PER_PAGE,
                    "page": page,
                    "_embed": EMBED,
                },
            )
            answer.raise_for_status()
            items = [_anonymous(item) for item in answer.json()]
            for item in items:
                if item.get("featured_media"):
                    media_ids.add(item["featured_media"])
                media_ids.update(int(n) for n in _IDS.findall(item["content"]["rendered"]))
            name = f"{kind}-{page}.json"
            files[name] = json.dumps(items, ensure_ascii=False, indent=1).encode()
            headers[name] = {
                "X-WP-Total": answer.headers["x-wp-total"],
                "X-WP-TotalPages": answer.headers["x-wp-totalpages"],
            }
            if page >= int(answer.headers["x-wp-totalpages"]):
                break
            page += 1

    logo = json.loads(files["root.json"]).get("site_logo")
    if logo:
        media_ids.add(int(logo))
    answer = http.get(
        f"{api}/wp/v2/media",
        params={
            "include": ",".join(map(str, sorted(media_ids))),
            "per_page": 100,
            "_fields": MEDIA_FIELDS,
        },
    )
    answer.raise_for_status()
    files["media-1.json"] = json.dumps(answer.json(), ensure_ascii=False, indent=1).encode()
    headers["media-1.json"] = {
        "X-WP-Total": answer.headers["x-wp-total"],
        "X-WP-TotalPages": "1",
    }
    files["headers.json"] = json.dumps(headers, indent=1).encode()
    return files


def main() -> int:
    with httpx.Client(timeout=60, headers={"User-Agent": "dsl-website-recorder/1.0"}) as http:
        for host, sample in SAMPLE.items():
            files = record(http, host, sample)
            folder = OUT / host
            folder.mkdir(parents=True, exist_ok=True)
            for name, data in files.items():
                (folder / name).write_bytes(data)
            print(f"{host}: {', '.join(sorted(files))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
