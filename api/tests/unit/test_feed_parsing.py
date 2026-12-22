"""Story R-5: reading a feed — RSS and Atom, recorded from the member clubs' own sites.

The recordings (`tests/fixtures/feeds/`) are what the sites answered on 2026-12-13:
rostocker-regatta-verein.de, mycr.de (WordPress, RSS and Atom), www.rsc92.de (Ghost, whose
summaries are HTML) and asvw.de. No test reads the network.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.services import feeds
from app.services.feeds import ITEMS_PER_FEED, SUMMARY_CHARS, NotAFeed, parse

FIXTURES = Path(__file__).parent.parent / "fixtures" / "feeds"
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


def _read(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _rss(*items: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
        "<title>Probe</title><link>https://example.com/</link>"
        + "".join(items)
        + "</channel></rss>"
    ).encode()


def _item(n: int, *, date: str | None = None, guid: str | None = None, **parts: str) -> str:
    body = f"<title>{parts.get('title', f'Item {n}')}</title>"
    body += f"<link>{parts.get('link', f'https://example.com/{n}/')}</link>"
    if guid is not None:
        body += f'<guid isPermaLink="false">{guid}</guid>'
    if date is not None:
        body += f"<pubDate>{date}</pubDate>"
    if "description" in parts:
        body += f"<description>{parts['description']}</description>"
    return f"<item>{body}</item>"


class TestRss:
    def test_a_wordpress_feed_gives_title_link_date_and_summary(self):
        """R-5: the RRV's own feed — every item once, newest first, its date in UTC, its
        summary plain text and short."""
        entries = parse(_read("rostocker-regatta-verein.de.rss.xml"), NOW)

        # Six items, the Midsummer Cup twice under one GUID (`https://asvw.de/?p=4150`).
        assert len(entries) == 5
        dates = [e.published_at for e in entries]
        assert dates == sorted(dates, reverse=True), "newest first"
        assert all(d.tzinfo is not None and d.utcoffset() == timedelta(0) for d in dates)
        for entry in entries:
            assert entry.link.startswith("https://rostocker-regatta-verein.de/")
            assert entry.title
            assert entry.summary is None or (
                "<" not in entry.summary and len(entry.summary) <= SUMMARY_CHARS
            )

    def test_the_date_is_read_as_utc(self):
        """R-5: `Sat, 05 Dec 2026 22:57:08 +0000` is that instant, whatever the server's zone."""
        first = parse(_read("mycr.de.rss.xml"), NOW)[0]
        assert first.title == "Der Seglerball ist zurück!"
        assert first.link == "https://mycr.de/2026/12/05/der-seglerball-ist-zurueck/"
        assert first.published_at == datetime(2026, 12, 5, 22, 57, 8, tzinfo=UTC)

    def test_an_item_is_known_by_its_guid_else_its_link(self):
        """R-5: the GUID names an item (`https://mycr.de/?p=20074`), so a changed link or
        title is the same item; without a GUID, its link."""
        first = parse(_read("mycr.de.rss.xml"), NOW)[0]
        again = parse(
            _rss(_item(1, guid="https://mycr.de/?p=20074", link="https://mycr.de/moved/")), NOW
        )[0]
        assert first.key == again.key
        without = parse(_rss(_item(2)), NOW)[0]
        assert without.key == feeds.key_of(None, "https://example.com/2/")

    def test_html_in_a_summary_becomes_plain_text(self):
        """R-5: a Ghost feed's summary is HTML with entities — kept as words, never
        markup; a script is gone with its text, a long summary ends at a word."""
        entries = parse(_read("www.rsc92.de.rss.xml"), NOW)
        legend = next(e for e in entries if e.title.startswith("Eine Legende"))
        assert legend.summary.startswith("die Legenden über den allseits bekannten Blubi Motor")
        assert "&#" not in legend.summary and "<p>" not in legend.summary

        long_text = "Wort " * 200
        crafted = parse(
            _rss(
                _item(
                    1,
                    description=(
                        "&lt;p&gt;Erst &lt;b&gt;fett&lt;/b&gt; &amp;amp; "
                        "&lt;script&gt;alert(1)&lt;/script&gt;dann&lt;/p&gt;"
                    ),
                ),
                _item(2, description=long_text),
            ),
            NOW,
        )
        assert crafted[0].summary == "Erst fett & dann"
        assert len(crafted[1].summary) <= SUMMARY_CHARS
        assert crafted[1].summary.endswith("Wort …")

    def test_wordpress_s_continuation_mark_is_one_ellipsis(self):
        """R-5: WordPress ends a cut summary with ` [&#8230;]` — read as one `…`."""
        entries = parse(_read("mycr.de.rss.xml"), NOW)
        assert not any("[…]" in (e.summary or "") for e in entries)

    def test_an_item_without_a_date_is_dated_when_it_was_first_seen(self):
        """R-5: no `pubDate` — the time of the fetch; a date in the future is clamped to
        it, so a mistyped year cannot pin an item to the top."""
        entries = parse(
            _rss(
                _item(1),
                _item(2, date="Mon, 01 Jan 2035 10:00:00 +0000"),
                _item(3, date="Tue, 01 Dec 2026 10:00:00 +0100"),
            ),
            NOW,
        )
        by_title = {e.title: e.published_at for e in entries}
        assert by_title["Item 1"] == NOW
        assert by_title["Item 2"] == NOW
        assert by_title["Item 3"] == datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

    def test_an_item_the_feed_names_twice_is_kept_once(self):
        """R-5: dedup inside one answer too — a feed that repeats an item."""
        entries = parse(_rss(_item(1, guid="a"), _item(2, guid="a"), _item(3, guid="b")), NOW)
        assert len(entries) == 2

    def test_at_most_the_newest_items_are_kept(self):
        """R-5: a feed with more items than the limit gives the newest only."""
        items = [
            _item(n, date=(NOW - timedelta(days=n)).strftime("%a, %d %b %Y %H:%M:%S +0000"))
            for n in range(ITEMS_PER_FEED + 5)
        ]
        entries = parse(_rss(*items), NOW)
        assert len(entries) == ITEMS_PER_FEED
        assert entries[-1].title == f"Item {ITEMS_PER_FEED - 1}"

    def test_an_item_without_a_title_is_named_by_its_summary_else_its_link(self):
        """R-5: the RRV's aggregator showed `https://mycr.de/?p=20069` for a post without
        a title — the summary's first words read better; without either, the link."""
        entries = parse(
            _rss(
                _item(1, title="", description="Liebe Freunde des Segelsports, " + "x " * 60),
                _item(2, title=""),
            ),
            NOW,
        )
        assert entries[0].title.startswith("Liebe Freunde des Segelsports,")
        assert len(entries[0].title) <= 80
        assert entries[1].title == "https://example.com/2/"

    def test_an_item_without_a_link_is_left_out(self):
        """R-5: a headline that leads nowhere is no use to a reader."""
        entries = parse(
            _rss("<item><title>Nowhere</title></item>", _item(1)),
            NOW,
        )
        assert [e.title for e in entries] == ["Item 1"]

    def test_only_web_links_are_kept(self):
        """R-5: a `javascript:` link would run on the reader's page."""
        entries = parse(_rss(_item(1, link="javascript:alert(1)"), _item(2)), NOW)
        assert [e.title for e in entries] == ["Item 2"]


class TestAtom:
    def test_a_wordpress_atom_feed_reads_as_its_rss(self):
        """R-5: the same site's Atom feed gives the same items, keys and dates."""
        atom = parse(_read("mycr.de.atom.xml"), NOW)
        rss = parse(_read("mycr.de.rss.xml"), NOW)
        assert [e.link for e in atom] == [e.link for e in rss]
        assert [e.published_at for e in atom] == [e.published_at for e in rss]
        assert atom[0].title == "Der Seglerball ist zurück!"
        assert atom[0].summary and "<" not in atom[0].summary


class TestNotAFeed:
    @pytest.mark.parametrize(
        "raw",
        [
            b"<!DOCTYPE html><html><head><title>Vereinsleben</title></head>"
            b"<body><p>Hallo</p></body></html>",
            b"\x89PNG\r\n\x1a\n\x00\x00",
            b"",
            b"<rss><channel><title>broken",
        ],
        ids=["a web page", "a picture", "nothing", "cut off"],
    )
    def test_what_is_no_feed_is_refused(self, raw):
        """R-5: a page, a picture, nothing, a cut-off document — no feed, never an
        exception other than `NotAFeed`."""
        with pytest.raises(NotAFeed):
            parse(raw, NOW)
