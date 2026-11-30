import socket
import urllib.request
from urllib.error import HTTPError, URLError

import pytest

import agent.fetch as fetch
from agent.fetch import _fetch_urls, extract_links


def test_fetch_urls_adds_telegram_alias_fallbacks():
    assert _fetch_urls("https://t.me/s/roadcyclingkz") == [
        "https://t.me/s/roadcyclingkz",
        "https://telegram.dog/s/roadcyclingkz",
        "https://telegram.me/s/roadcyclingkz",
    ]


def test_fetch_urls_leaves_non_telegram_urls_untouched():
    assert _fetch_urls("https://redbikecup.ru/rbc/2026") == ["https://redbikecup.ru/rbc/2026"]


def test_extract_links_resolves_relative_against_base():
    html = '<a href="/rbc/2026/6">Event page</a> <a href="https://strava.com/routes/1">Track</a>'
    links = extract_links(html, "https://redbikecup.ru/rbc/2026")
    assert "https://redbikecup.ru/rbc/2026/6" in links  # relative resolved to absolute
    assert "https://strava.com/routes/1" in links


def test_extract_links_skips_non_http_and_dedups():
    html = (
        '<a href="#top">a</a><a href="mailto:x@y.z">m</a><a href="tel:+7700">t</a>'
        '<a href="javascript:void(0)">j</a><a href="https://a.kz/x">A</a><a href="https://a.kz/x">A2</a>'
    )
    assert extract_links(html, "https://a.kz") == ["https://a.kz/x"]


def test_extract_links_empty_without_anchors():
    assert extract_links("<p>no links here</p>", "https://a.kz") == []


def test_extract_links_respects_limit():
    html = "".join(f'<a href="https://a.kz/{i}">e</a>' for i in range(300))
    assert len(extract_links(html, "https://a.kz")) == fetch._MAX_LINKS  # default cap (60)
    # Aggregators pass the wider cap so many races on a calendar page are surfaced, not just the top.
    assert len(extract_links(html, "https://a.kz", limit=fetch._AGGREGATOR_MAX_LINKS)) == 200


def test_fetch_source_surfaces_more_links_for_aggregators(monkeypatch):
    from agent.models import Source

    html = "<body>" + "".join(f'<a href="https://a.kz/{i}">e</a>' for i in range(300)) + "</body>"
    monkeypatch.setattr(fetch, "_get_with_fallback", lambda url, *a, **k: html)
    aggregator = fetch.fetch_source(Source("aggregator", "ref", "https://cal.kz/"))
    organizer = fetch.fetch_source(Source("organizer", "ref", "https://cal.kz/"))
    assert aggregator.count("https://a.kz/") == fetch._AGGREGATOR_MAX_LINKS  # 200 for a calendar
    assert organizer.count("https://a.kz/") == fetch._MAX_LINKS  # 60 for a normal site


def test_fetch_source_keeps_more_text_for_aggregators(monkeypatch):
    from agent.models import Source

    html = "<body><p>" + ("x " * 20000) + "</p></body>"  # ~40k chars of text, no links
    monkeypatch.setattr(fetch, "_get_with_fallback", lambda url, *a, **k: html)
    aggregator = fetch.fetch_source(Source("aggregator", "ref", "https://cal.kz/"))
    organizer = fetch.fetch_source(Source("organizer", "ref", "https://cal.kz/"))
    assert len(aggregator) > fetch._MAX_CHARS  # a calendar keeps the wider text budget
    assert len(organizer) <= fetch._MAX_CHARS + 20  # a normal site stays tightly capped


def test_fetch_source_line_structures_aggregators_only(monkeypatch):
    from agent.models import Source

    html = "<table><tr><td>August</td></tr><tr><td>8</td><td>XCO Race</td></tr></table>"
    monkeypatch.setattr(fetch, "_get_with_fallback", lambda url, *a, **k: html)
    aggregator = fetch.fetch_source(Source("aggregator", "r", "https://cal.kz/")).split("Links on the page:")[0]
    organizer = fetch.fetch_source(Source("organizer", "r", "https://cal.kz/")).split("Links on the page:")[0]
    assert "\n" in aggregator  # a calendar keeps each cell/row on its own line
    assert "\n" not in organizer  # a normal page stays space-joined


def test_sniff_charset_reads_meta_when_header_missing():
    assert fetch._sniff_charset(b'<meta charset="windows-1251">') == "windows-1251"
    assert fetch._sniff_charset(b"\xef\xbb\xbf<html>") == "utf-8"  # a UTF-8 BOM wins
    assert fetch._sniff_charset(b"<html>no declared charset here</html>") is None


def test_get_decodes_via_meta_charset_when_header_missing(monkeypatch):
    word = "\u0413\u043e\u043d\u043a\u0430"  # a Cyrillic word, escaped to keep the source ASCII
    body = ('<meta charset="windows-1251"><p>' + word + "</p>").encode("cp1251")

    class _Headers:
        def get_content_charset(self):
            return None  # server sent no charset -> _get must sniff the <meta>

    class _Resp:
        headers = _Headers()

        def read(self, amount=-1):
            return body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(fetch._OPENER, "open", lambda *a, **k: _Resp())
    assert word in fetch._get("https://bike-events.ru/")  # windows-1251 bytes decoded correctly


def test_a_page_on_a_non_public_address_is_never_connected_to(monkeypatch):
    """A page link is as untrusted as a track link: the same guard refuses an internal address."""
    _no_sleep(monkeypatch)
    monkeypatch.setattr(fetch.socket, "getaddrinfo", lambda *a, **k: _addrinfo("169.254.169.254", 80))

    def no_socket(*a, **k):
        raise AssertionError("must not open a socket to a blocked address")

    monkeypatch.setattr(fetch.socket, "socket", no_socket)
    with pytest.raises(URLError, match="non-public"):
        fetch.fetch_url("http://metadata.evil.test/latest/")


def test_a_url_that_is_not_http_is_refused_before_anything_is_opened(monkeypatch):
    """The opener keeps urllib's file:// and ftp:// handlers, so the scheme is checked first."""

    def no_open(*a, **k):
        raise AssertionError("must not open a non-http(s) URL")

    monkeypatch.setattr(fetch._OPENER, "open", no_open)
    for url in ("file:///etc/passwd", "ftp://example.test/x.gpx"):
        with pytest.raises(ValueError, match="non-http"):
            fetch.fetch_url(url)


def _no_sleep(monkeypatch):
    monkeypatch.setattr(fetch.time, "sleep", lambda _s: None)


def test_get_with_fallback_retries_telegram_until_an_alias_resolves(monkeypatch):
    _no_sleep(monkeypatch)
    calls = []

    def fake_get(url, timeout=20):
        calls.append(url)
        if len(calls) < 4:  # fail the whole first pass (t.me, telegram.dog, telegram.me)
            raise URLError("Name or service not known")
        return "posts"

    monkeypatch.setattr(fetch, "_get", fake_get)
    assert fetch._get_with_fallback("https://t.me/s/kztime") == "posts"
    assert len(calls) == 4  # retried past the first failed pass


def test_get_with_fallback_gives_up_after_the_retry_budget(monkeypatch):
    _no_sleep(monkeypatch)
    calls = []

    def fake_get(url, timeout=20):
        calls.append(url)
        raise URLError("dns")

    monkeypatch.setattr(fetch, "_get", fake_get)
    with pytest.raises(URLError):
        fetch._get_with_fallback("https://t.me/s/kztime")
    assert len(calls) == 3 * fetch._FETCH_RETRIES  # 3 alias hosts x N passes


def test_get_with_fallback_retries_a_website_on_timeout(monkeypatch):
    _no_sleep(monkeypatch)
    calls = []

    def fake_get(url, timeout=20):
        calls.append(url)
        raise TimeoutError("timed out")

    monkeypatch.setattr(fetch, "_get", fake_get)
    with pytest.raises(TimeoutError):
        fetch._get_with_fallback("https://bitza-sport.ru/")
    assert calls == ["https://bitza-sport.ru/"] * fetch._FETCH_RETRIES  # one host, retried N passes


def test_get_with_fallback_does_not_retry_http_errors(monkeypatch):
    _no_sleep(monkeypatch)
    calls = []

    def fake_get(url, timeout=20):
        calls.append(url)
        raise HTTPError(url, 404, "Not Found", None, None)

    monkeypatch.setattr(fetch, "_get", fake_get)
    with pytest.raises(HTTPError):
        fetch._get_with_fallback("https://t.me/s/kztime")
    assert len(calls) == 1  # 404 is a real answer -> no fallback, no retry


def test_get_with_fallback_retries_a_transient_5xx(monkeypatch):
    _no_sleep(monkeypatch)
    calls = []

    def fake_get(url, timeout=20):
        calls.append(url)
        raise HTTPError(url, 503, "Service Unavailable", None, None)

    monkeypatch.setattr(fetch, "_get", fake_get)
    with pytest.raises(HTTPError):
        fetch._get_with_fallback("https://bitza-sport.ru/")
    assert len(calls) == fetch._FETCH_RETRIES  # 503 is transient -> retried, not dropped


def _addrinfo(ip, port):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]


def test_fetch_track_over_https_reaches_the_guarded_connection(monkeypatch):
    """Regression: the HTTPS handler must not touch a missing _check_hostname attr on Python 3.12+.

    Before the fix, opening any https track raised AttributeError inside https_open -- swallowed by
    start_coordinate, so no coordinate was ever read. Here the fetch must get all the way to the
    guarded connection (our marker), proving handler setup no longer raises.
    """
    marker = RuntimeError("reached the guarded connection")

    def boom(*args, **kwargs):
        raise marker

    monkeypatch.setattr(fetch, "_guarded_create_connection", boom)
    with pytest.raises(RuntimeError, match="reached the guarded connection"):
        fetch.fetch_track("https://93.184.216.34/route.gpx")


def test_guarded_create_connection_refuses_a_rebound_private_ip(monkeypatch):
    """The track fetch must connect to the very IPs it validated -- a resolved private one is refused."""
    monkeypatch.setattr(fetch.socket, "getaddrinfo", lambda *a, **k: _addrinfo("169.254.169.254", 80))

    def no_socket(*a, **k):
        raise AssertionError("must not open a socket to a blocked address")

    monkeypatch.setattr(fetch.socket, "socket", no_socket)
    with pytest.raises(OSError, match="non-public"):
        fetch._guarded_create_connection(("rebind.evil.test", 80))


def test_the_opener_ignores_a_configured_proxy(monkeypatch):
    """A configured HTTP(S)_PROXY must not route a fetch through an unchecked proxy.

    Built with the same env set, a plain build_opener would register a ProxyHandler carrying the
    env's proxies; the opener must have no active proxy handler so the IP guard stays the only
    arbiter of where the socket connects.
    """
    monkeypatch.setenv("HTTP_PROXY", "http://192.168.0.1:3128")
    monkeypatch.setenv("HTTPS_PROXY", "http://192.168.0.1:3128")
    active = [h for h in fetch._build_opener().handlers if isinstance(h, urllib.request.ProxyHandler) and h.proxies]
    assert not active  # no proxy applied even though the environment sets one


def test_guarded_create_connection_dials_the_validated_ip_not_the_hostname(monkeypatch):
    """It connects to the address it resolved and checked, never re-resolving the name."""
    monkeypatch.setattr(fetch.socket, "getaddrinfo", lambda *a, **k: _addrinfo("93.184.216.34", 443))
    dialed = {}

    class _Sock:
        def settimeout(self, t):
            pass

        def connect(self, sockaddr):
            dialed["to"] = sockaddr

        def close(self):
            pass

    monkeypatch.setattr(fetch.socket, "socket", lambda *a, **k: _Sock())
    fetch._guarded_create_connection(("example.test", 443))
    assert dialed["to"] == ("93.184.216.34", 443)


def _labelled(html: str, base: str = "https://bike-events.ru/index.php", **kw):
    from bs4 import BeautifulSoup

    from agent.fetch import _labelled_links

    return _labelled_links(BeautifulSoup(html, "html.parser").find_all("a", href=True), base, **kw)


def test_labelled_links_carry_the_anchor_text():
    # Without the name, a bare list of race.php?race=N URLs tells the model nothing about which
    # race each link belongs to, so it cannot give an event its own announcement page.
    html = '<a href="race.php?race=2611">Krasnogorsk Bike Marathon</a>'
    assert _labelled(html) == ["Krasnogorsk Bike Marathon - https://bike-events.ru/race.php?race=2611"]


def test_labelled_links_prefer_the_named_anchor_over_the_logo_one():
    # A calendar links each race twice: once around its logo (no text) and once around its name.
    html = '<a href="race.php?race=2604"><img src="logo.png"></a><a href="race.php?race=2604">Dark Race</a>'
    assert _labelled(html) == ["Dark Race - https://bike-events.ru/race.php?race=2604"]


def test_labelled_links_fall_back_to_the_image_title_then_alt():
    html = '<a href="race.php?race=1"><img src="l.png" title="Bitsa Marathon"></a>'
    assert _labelled(html) == ["Bitsa Marathon - https://bike-events.ru/race.php?race=1"]
    html = '<a href="race.php?race=2"><img src="l.png" alt="Time Trial"></a>'
    assert _labelled(html) == ["Time Trial - https://bike-events.ru/race.php?race=2"]


def test_labelled_links_keep_a_bare_url_when_nothing_names_it():
    assert _labelled('<a href="race.php?race=3"><img src="l.png"></a>') == ["https://bike-events.ru/race.php?race=3"]


def test_labelled_links_squeeze_and_cap_the_label():
    from agent import fetch

    html = f'<a href="/x">{"  spaced\n name  " + "y" * 200}</a>'
    label = _labelled(html)[0].split(" - ")[0]
    assert "\n" not in label
    assert "  " not in label
    assert len(label) <= fetch._MAX_LINK_LABEL


def test_labelled_links_dedup_by_url_and_respect_the_limit():
    html = "".join(f'<a href="/r{i}">race {i}</a>' for i in range(5)) + '<a href="/r0">again</a>'
    assert len(_labelled(html)) == 5  # /r0 counted once
    assert len(_labelled(html, limit=3)) == 3


def test_with_links_shows_the_labelled_list_to_the_model():
    from bs4 import BeautifulSoup

    from agent.fetch import _with_links

    html = '<html><body><p>calendar</p><a href="race.php?race=2611">Krasnogorsk Bike Marathon</a></body></html>'
    soup = BeautifulSoup(html, "html.parser")
    body = _with_links(soup.get_text(" ", strip=True), soup.find_all("a", href=True), "https://bike-events.ru/i.php")
    assert "Krasnogorsk Bike Marathon - https://bike-events.ru/race.php?race=2611" in body


# -- A site drawn in the browser, read from its API (events_sources.yaml `read`) --------------------

_CALENDAR = """{"ok": true, "events": [
  {"slug": "new-year-2026", "startDate": "2026-12-27", "dates_ru": "27 dekabrya 2026",
   "title_ru": "New Year Costume Run", "location_ru": "Almaty, Gandi park", "groups": ["Novices", "Pro"],
   "detailsUrl": "/event/new-year-2026", "externalRegistrationUrl": "https://orgeo.ru/event/1", "note": null},
  {"slug": "open-2027", "startDate": "2027-08-14", "title_ru": "Almaty Open 2027",
   "detailsUrl": "/event/open-2027", "resultsUrl": ""}
], "nextEvent": {"slug": "new-year-2026", "title_ru": "New Year Costume Run", "detailsUrl": "/event/new-year-2026"}}"""


def _calendar_page():
    from bs4 import BeautifulSoup

    return BeautifulSoup(fetch.json_page(_CALENDAR), "html.parser")


def test_an_api_s_json_reads_as_a_page_of_key_value_lines_one_block_an_object():
    text = _calendar_page().get_text(" ", strip=True)
    assert "startDate: 2026-12-27;" in text and "location_ru: Almaty, Gandi park;" in text
    assert "groups: Novices, Pro;" in text  # a list of values on one line
    assert "note" not in text  # nothing said where a value is empty
    assert "startDate: 2027-08-14;" in text  # an object inside a list inside the answer


def test_an_object_s_first_address_is_named_by_its_title_the_others_by_title_and_key():
    """The event's own page wins when its name is looked for, not its registration elsewhere."""
    from agent.links import link_for_title

    links = fetch._named_links(_calendar_page().find_all("a", href=True), "https://orient.example/api/index.php", 100)
    assert ("New Year Costume Run", "https://orient.example/event/new-year-2026") in links
    assert any(
        label.endswith("(externalRegistrationUrl)") and url == "https://orgeo.ru/event/1" for label, url in links
    )
    assert link_for_title("New Year Costume Run", links) == "https://orient.example/event/new-year-2026"
    assert link_for_title("Almaty Open 2027", links) == "https://orient.example/event/open-2027"


def test_a_value_from_the_api_stays_text_never_markup():
    from bs4 import BeautifulSoup

    page = BeautifulSoup(fetch.json_page('[{"title": "<script>x()</script>", "url": "/e\\"><b>"}]'), "html.parser")
    assert page.find("script") is None and page.find("b") is None
    assert "<script>x()</script>" in page.get_text()


@pytest.mark.parametrize("body", ["<html><body>A page</body></html>", "Plain words", "{broken", '"a string"', ""])
def test_anything_but_a_json_object_or_list_is_a_page_as_it_came(body):
    assert fetch.json_page(body) is None


def test_a_deep_answer_is_read_to_a_depth_and_no_further():
    deep = "[" * 500 + "]" * 500
    assert fetch.json_page(deep) == "<html><body></body></html>"


def test_a_source_reads_an_api_answer_as_a_page_and_an_html_page_as_before(monkeypatch):
    from agent.models import Source, SourceKind

    answers = {
        "https://orient.example/api": _CALENDAR,
        "https://club.example/": '<a href="/e/1">Night Sprint</a> 12.06',
    }
    monkeypatch.setattr(fetch, "_get_with_fallback", lambda url, timeout=20: answers[url])
    text, links = fetch.source_text_and_links(
        Source(SourceKind.ORGANIZER, "https://orient.example/", "https://orient.example/api")
    )
    assert "title_ru: New Year Costume Run;" in text
    assert ("New Year Costume Run", "https://orient.example/event/new-year-2026") in links
    text, links = fetch.source_text_and_links(
        Source(SourceKind.ORGANIZER, "https://club.example/", "https://club.example/")
    )
    assert "Night Sprint 12.06" in text and links == [("Night Sprint", "https://club.example/e/1")]
