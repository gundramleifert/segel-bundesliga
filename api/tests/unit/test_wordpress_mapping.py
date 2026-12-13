"""Story A-17: what the WordPress import makes of a post's or page's parts — titles, dates,
leads, member lists, paths, and above all the text: shortcodes, galleries, pictures."""

from datetime import date

import pytest

from app.imports.wordpress import (
    MediaIndex,
    contact_of,
    finish,
    is_member_list,
    lead_of,
    local_date,
    prepare,
    slug_candidates,
    strip_shortcodes,
    text_of,
)
from app.services.site import normalize_path

HOST = "club.example.org"
PAGE = f"https://{HOST}/2024/05/12/a-post/"

MEDIA = [
    {
        "id": 167,
        "source_url": f"http://{HOST}/wp-content/uploads/2014/09/mutafo1976.jpg",
        "alt_text": "Vereinsschiff Mutafo",
        "caption": {"rendered": "<p>(Foto: Mike Knobloch)</p>\n"},
        "media_details": {
            "file": "2014/09/mutafo1976.jpg",
            "sizes": {
                "medium": {
                    "source_url": f"http://{HOST}/wp-content/uploads/2014/09/mutafo1976-193x300.jpg"
                }
            },
        },
    },
    {
        "id": 4120,
        "source_url": f"https://{HOST}/wp-content/uploads/2026/02/photo-scaled.jpg",
        "alt_text": "",
        "caption": {"rendered": ""},
        "media_details": {
            "file": "2026/02/photo-scaled.jpg",
            "original_image": "photo.jpg",
            "sizes": {
                "large": {
                    "source_url": f"https://{HOST}/wp-content/uploads/2026/02/photo-1024x768.jpg"
                }
            },
        },
    },
]


@pytest.fixture
def index() -> MediaIndex:
    return MediaIndex(HOST, MEDIA)


def _pictures(markup: str, index: MediaIndex):
    prepared = prepare(markup, host=HOST, page_url=PAGE, index=index)
    return prepared, [p.url for p in prepared.pictures]


# ---------------------------------------------------------------- the small parts


def test_a_title_s_entities_are_read():
    """A-17: WordPress sends `&#8211;` and `&amp;`; the title is the characters."""
    assert text_of("Midsummer &#8211; Cup 2026") == "Midsummer – Cup 2026"
    assert text_of("Kampf &#038; Krampf in &#8222;Tutzing&#8220;") == "Kampf & Krampf in „Tutzing“"
    assert text_of("⁠⁠⁠Der ASVW <em>ist</em> erstklassig") == "Der ASVW ist erstklassig"


def test_the_lead_is_the_excerpt_s_text_without_its_ellipsis():
    """A-17: the excerpt's paragraph and WordPress's `[&hellip;]` are no part of the lead."""
    assert lead_of("<p>Alljährlich findet &#8211; der Cup statt [&hellip;]</p>\n") == (
        "Alljährlich findet – der Cup statt …"
    )
    assert lead_of("") is None
    assert len(lead_of("<p>" + "Wort " * 300 + "</p>")) <= 500


def test_the_date_is_the_site_s_local_date_not_utc_s():
    """A-17: written at 00:48 in Warnemünde is the 4th, though UTC still says the 3rd."""
    item = {"date": "2020-08-04T00:48:31", "date_gmt": "2020-08-03T22:48:31"}
    assert local_date(item) == date(2020, 8, 4)


@pytest.mark.parametrize(
    ("title", "slug", "protected", "skipped"),
    [
        ("Mitgliederliste", "mitgliederliste", False, True),
        ("Eintrag in Mitgliederliste", "eintrag-mitgliederliste", True, True),
        ("Intern: Mitgliederliste", "intern", False, True),
        ("Liegeplatzverzeichnis", "liegeplatzverzeichnis", True, True),  # a password
        ("Liste", "mitglieder-liste-2024", False, False),
        ("Vorstand", "vorstand", False, False),
        ("Kontakt", "kontakt-intern", False, True),  # named on the command line
    ],
)
def test_a_member_list_is_recognised(title, slug, protected, skipped):
    """A-17: by its title or address, by a password, or because it is named with --skip."""
    item = {"title": {"rendered": title}, "slug": slug, "content": {"protected": protected}}
    assert is_member_list(item, skip={"kontakt-intern"}) is skipped


def test_a_clashing_slug_has_deterministic_alternatives():
    """A-17: the WordPress slug, then the parent's slug before it, then the WordPress id."""
    assert slug_candidates("satzung", "segelverein-warnemuende", 36) == [
        "satzung",
        "segelverein-warnemuende-satzung",
        "satzung-36",
    ]
    assert slug_candidates("news", None, 7) == ["news", "news-7"]
    assert slug_candidates("%c3%bcber-uns", None, 202)[0] == "ueber-uns"


def test_a_percent_encoded_path_is_the_same_address():
    """A-17: WordPress writes `%e2%81%a0`, a browser `%E2%81%A0` — one address."""
    assert normalize_path("https://x.de/%e2%81%a0der-asvw/") == normalize_path("/%E2%81%A0der-asvw")
    assert normalize_path("/2026/06/01/midsummer-cup-2026/") == "/2026/06/01/midsummer-cup-2026"


# ---------------------------------------------------------------- shortcodes


def test_shortcodes_go_but_a_bracket_in_prose_stays():
    """A-17: `[foogallery id=…]` with WordPress's curly quotes goes, `[caption]` keeps its
    words, `[youtube URL]` becomes a link — `[aus Ehm Welk: …]` is a quotation's source and
    `tx_ttnews[pointer]` is part of an address."""
    markup = (
        "<p>[foogallery id=&#8221;3925&#8243;]</p>"
        '<p>[caption id="attachment_1" align="alignleft"]Ein Bild[/caption]</p>'
        "<p>[aus Ehm Welk: „Mutafo – das Ding“ ].</p>"
        '<p><a href="http://x.de/?tx_ttnews[pointer]=20">audi</a></p>'
        "<p>[youtube https://www.youtube.com/watch?v=HlE8oQBmWuM?rel=0&amp;w=560]</p>"
        "<p>[gallery]</p>"
    )
    out = strip_shortcodes(markup)
    assert "foogallery" not in out
    assert "caption" not in out and "Ein Bild" in out
    assert "[aus Ehm Welk" in out
    assert "tx_ttnews[pointer]=20" in out
    assert '<a href="https://www.youtube.com/watch?v=HlE8oQBmWuM?rel=0&amp;w=560">' in out
    assert "[gallery]" not in out


def test_block_comments_styles_scripts_and_forms_go(index):
    """A-17: Gutenberg's `<!-- wp:… -->`, a gallery's `<style>`, a form with its fields."""
    markup = (
        "<!-- wp:paragraph --><p>Text</p><!-- /wp:paragraph -->"
        "<style>#foogallery-gallery-1 .fg-image { width: 100px; }</style>"
        '<form><label>Name</label><input name="n"></form>'
        "<template><p>Vorlage</p></template>"
        '<p class="wp-block-paragraph"></p>'
    )
    prepared, _ = _pictures(markup, index)
    assert finish(prepared.markup, []) == "<p>Text</p>"


def test_an_embedded_video_becomes_a_link(index):
    """A-17: an iframe is no part of a cleaned text; its address is kept as a link."""
    prepared, _ = _pictures(
        '<figure><iframe src="https://www.youtube.com/embed/abc"></iframe></figure>', index
    )
    assert 'href="https://www.youtube.com/embed/abc"' in finish(prepared.markup, [])


# ---------------------------------------------------------------- pictures


def test_a_picture_is_its_library_entry_by_its_wordpress_id(index):
    """A-17: `wp-image-167` is media 167 — its original, its alt, its caption as credit,
    though the text shows the 193 × 300 thumbnail behind a lightbox link."""
    prepared, urls = _pictures(
        '<figure><a class="fancybox" href="http://club.example.org/wp-content/uploads/2014/09/'
        'mutafo1976.jpg"><img class="wp-image-167 size-medium" src="http://club.example.org/'
        'wp-content/uploads/2014/09/mutafo1976-193x300.jpg" alt=""></a>'
        "<figcaption>Ein frühes Foto</figcaption></figure>",
        index,
    )
    assert urls == [f"http://{HOST}/wp-content/uploads/2014/09/mutafo1976.jpg"]
    picture = prepared.pictures[0]
    assert picture.key == f"{HOST}:media:167"
    assert picture.alt == "Vereinsschiff Mutafo"
    assert picture.credit == "(Foto: Mike Knobloch)"
    out = finish(prepared.markup, ["/api/media/" + "a" * 32 + ".webp"])
    assert out.startswith('<img src="/api/media/' + "a" * 32 + '.webp" alt="Vereinsschiff Mutafo">')
    assert "<p><em>Ein frühes Foto</em></p>" in out
    assert HOST not in out


def test_a_thumbnail_s_address_leads_to_its_original(index):
    """A-17: a `-1024x768` variant without any id is found among the media's sizes; one
    the media list does not know is taken without its `-WxH`."""
    _, urls = _pictures(
        f'<img src="https://{HOST}/wp-content/uploads/2026/02/photo-1024x768.jpg">'
        f'<img src="/wp-content/uploads/2019/05/unknown-300x200.png">',
        index,
    )
    assert urls == [
        f"https://{HOST}/wp-content/uploads/2026/02/photo-scaled.jpg",
        f"https://{HOST}/wp-content/uploads/2019/05/unknown.png",
    ]


def test_relative_protocol_relative_and_jetpack_addresses_are_the_site_s(index):
    """A-17: `/wp-content/…`, `//host/…` and `https://i2.wp.com/host/…?ssl=1` are files of
    the site; an outside picture keeps its own address."""
    _, urls = _pictures(
        f'<img src="../wp-content/uploads/a.jpg">'
        f'<img src="//{HOST}/wp-content/uploads/b.jpg">'
        f'<img src="https://i2.wp.com/{HOST}/wp-content/uploads/c-768x1024.jpg?ssl=1">'
        '<img src="https://pbs.twimg.com/media/x.jpg">',
        index,
    )
    assert urls == [
        f"https://{HOST}/2024/05/12/wp-content/uploads/a.jpg",
        f"https://{HOST}/wp-content/uploads/b.jpg",
        f"https://{HOST}/wp-content/uploads/c.jpg",
        "https://pbs.twimg.com/media/x.jpg",
    ]


def test_a_foogallery_is_its_pictures_in_order(index):
    """A-17: FooGallery links each original and shows a cached thumbnail, lazily; its
    captions repeat on every picture and are dropped. Placeholders are no pictures."""
    item = (
        '<div class="fg-item"><figure class="fg-item-inner"><a href="https://{h}/wp-content/'
        'uploads/2024/07/{n}-scaled.jpg" data-attachment-id="{i}" class="fg-thumb">'
        '<span class="fg-image-wrap"><img src="data:image/svg+xml,%3Csvg%3E" '
        'data-src-fg="https://{h}/wp-content/uploads/cache/2024/07/{n}-scaled/1.jpg" '
        'alt="{n}"></span></a><figcaption class="fg-caption"><div class="fg-caption-inner">'
        '<div class="fg-caption-title">SCL</div></div></figcaption></figure></div>'
    )
    markup = (
        '<div class="foogallery">'
        + "".join(item.format(h=HOST, n=name, i=i) for i, name in ((3916, "one"), (3917, "two")))
        + "</div>"
    )
    prepared, urls = _pictures(markup, index)
    assert urls == [
        f"https://{HOST}/wp-content/uploads/2024/07/one-scaled.jpg",
        f"https://{HOST}/wp-content/uploads/2024/07/two-scaled.jpg",
    ]
    assert [p.key for p in prepared.pictures] == [f"{HOST}:media:3916", f"{HOST}:media:3917"]
    out = finish(prepared.markup, ["/api/media/1.webp", "/api/media/2.webp"])
    assert "SCL" not in out
    assert out.count("<img") == 2


def test_a_block_gallery_in_a_list_is_no_list(index):
    """A-17: an older block gallery is a `<ul>` of pictures — shown as pictures, not as
    bullet points."""
    markup = (
        '<ul class="wp-block-gallery columns-3"><li class="blocks-gallery-item"><figure>'
        f'<img src="http://{HOST}/wp-content/uploads/2020/11/a.jpg" data-id="3403"></figure>'
        '</li><li class="blocks-gallery-item"><figure>'
        f'<img src="http://{HOST}/wp-content/uploads/2020/11/b.jpg" data-id="3404"></figure>'
        "</li></ul>"
    )
    prepared, urls = _pictures(markup, index)
    assert len(urls) == 2
    out = finish(prepared.markup, ["/api/media/1.webp", "/api/media/2.webp"])
    assert "<ul" not in out and "<li" not in out


def test_a_picture_that_could_not_be_copied_is_left_out(index):
    """A-17: never a picture on the old site's server — one that failed is dropped."""
    prepared, _ = _pictures(f'<p>Vorher<img src="https://{HOST}/x.jpg">nachher</p>', index)
    assert finish(prepared.markup, [None]) == "<p>Vorhernachher</p>"


def test_links_into_the_old_site_become_paths_and_its_files_are_reported(index):
    """A-17: a link to another page of the old site becomes its path — the old address
    leads it on; a PDF there is kept as it is, and named."""
    prepared, _ = _pictures(
        f'<p><a href="https://www.{HOST}/segelverein-warnemuende/satzung/">Satzung</a> '
        f'<a href="https://{HOST}/wp-content/uploads/2020/satzung.pdf">PDF</a> '
        '<a href="https://example.com/x">aussen</a></p>',
        index,
    )
    out = finish(prepared.markup, [])
    assert '<a href="/segelverein-warnemuende/satzung/"' in out
    assert f'href="https://{HOST}/wp-content/uploads/2020/satzung.pdf"' in out
    assert prepared.old_files == [f"https://{HOST}/wp-content/uploads/2020/satzung.pdf"]
    assert 'href="https://example.com/x"' in out


def test_contact_and_address_are_read_from_a_legal_notice():
    """A-17: the lines up to the postal code, without a heading; the first address."""
    found = contact_of(
        "<h2>Angaben gemäß § 5 TMG:</h2><p>Segelclub e.V.<br>Hafen 3<br>12345 Seestadt</p>"
        "<p>Vertreten durch: A. Vorstand</p>"
        '<p>Mail: <a href="mailto:Vorstand@Example.org">schreiben</a></p>'
    )
    assert found.email == "vorstand@example.org"
    assert found.address == "Segelclub e.V.\nHafen 3\n12345 Seestadt"
    nothing = contact_of("<p>Haftung für Inhalte</p>")
    assert (nothing.email, nothing.address) == (None, None)
    plain = contact_of("<p>E-Mail: info@club.example.org</p>")
    assert plain.email == "info@club.example.org"
