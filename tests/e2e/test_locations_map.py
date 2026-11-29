"""E2E tests for the locations map page and location management UI."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import inject_session, switch_locale

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _map_url(live_server):
    from locations.models import LocationsMapPage

    page = LocationsMapPage.objects.live().first()
    if page:
        return f"{live_server.url}{page.url}"
    return f"{live_server.url}/ru/map/"


def _box(locator):
    box = locator.bounding_box()
    assert box is not None
    return box


@pytest.fixture
def map_page(db, wagtail_home_page):
    from wagtail.models import Locale, Page

    from home.models import HomePage
    from locations.models import LocationsMapPage

    if LocationsMapPage.objects.exists():
        return LocationsMapPage.objects.first()

    locale = Locale.objects.get(language_code="ru")
    home = HomePage.objects.filter(locale=locale, depth=2).first()
    if home is None:
        home = Page.objects.filter(depth=2).first()
    instance = LocationsMapPage(title="Map", slug="map", live=True, locale=locale)
    home.add_child(instance=instance)
    return instance


@pytest.fixture
def location_tree_basic(db):
    """Minimal country -> region -> city tree for form tests."""
    from locations.models import Location

    country = Location.add_root(name="KZ", name_ru="KZ", name_kk="KZ", name_en="KZ")
    region = country.add_child(
        name="Almaty Region", name_ru="Almaty Region", name_kk="Almaty Region", name_en="Almaty Region"
    )
    city = region.add_child(name="Almaty", name_ru="Almaty", name_kk="Almaty", name_en="Almaty")
    return {"country": country, "region": region, "city": city}


@pytest.fixture
def location_with_coords(db, location_tree_basic):

    city = location_tree_basic["city"]
    return city.add_child(
        name="Velodrome",
        name_ru="Velodrome",
        name_kk="Velodrome",
        name_en="Velodrome",
        lat="43.238949",
        lng="76.889709",
    )


# ---------------------------------------------------------------------------
# map page visibility
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_map_page_renders_for_anonymous(page: Page, live_server, map_page):
    page.goto(_map_url(live_server))
    expect(page.locator("#locations-map")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_map_page_no_add_button_for_anonymous(page: Page, live_server, map_page):
    page.goto(_map_url(live_server))
    expect(page.locator("a[href='/ru/locations/add/']")).not_to_be_attached()


@pytest.mark.django_db(transaction=True)
def test_map_page_add_button_visible_for_admin(page: Page, live_server, map_page, admin_user):
    inject_session(page, live_server, admin_user)
    page.goto(_map_url(live_server))
    expect(page.locator("a[href='/ru/locations/add/']")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_map_page_manage_table_visible_for_admin(page: Page, live_server, map_page, admin_user, location_with_coords):
    inject_session(page, live_server, admin_user)
    page.goto(_map_url(live_server))
    expect(page.locator("table")).to_be_visible()


# ---------------------------------------------------------------------------
# add location form
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_add_form_accessible_for_admin(page: Page, live_server, map_page, admin_user):
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/locations/add/")
    expect(page.locator("#id_name_ru")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_add_form_accessible_for_non_admin(page: Page, live_server, map_page, organizer):
    # Issue #111: any registered user may open the location form (to propose); not 403.
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/locations/add/")
    expect(page.locator("#id_name_ru")).to_be_visible()
    expect(page.locator("body")).not_to_contain_text("403")


@pytest.mark.django_db(transaction=True)
def test_admin_can_create_location(page: Page, live_server, map_page, admin_user, location_tree_basic):
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/locations/add/")

    country = location_tree_basic["country"]
    region = location_tree_basic["region"]
    city = location_tree_basic["city"]

    # Each cascade level is rebuilt by the previous level's change handler, so wait for the
    # dependent select to become enabled before selecting in it (avoids a CI race).
    page.select_option("#loc-country", str(country.pk))
    expect(page.locator("#loc-region")).to_be_enabled()
    page.select_option("#loc-region", str(region.pk))
    expect(page.locator("#loc-city")).to_be_enabled()
    page.select_option("#loc-city", str(city.pk))
    # The deepest selection is mirrored into the hidden parent field; wait for it before submit.
    expect(page.locator("#id_parent")).to_have_value(str(city.pk))
    page.fill("#id_name_ru", "Test Venue")
    page.locator("#location-form button[type=submit]").click()
    page.wait_for_url(lambda url: "/ru/locations/add/" not in url)

    from locations.models import Location

    venue = Location.objects.get(name_ru="Test Venue")
    assert venue.depth == 4
    assert venue.get_parent().pk == city.pk


# ---------------------------------------------------------------------------
# edit location form
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_edit_form_accessible_for_admin(page: Page, live_server, map_page, admin_user, location_with_coords):
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/locations/{location_with_coords.pk}/edit/")
    expect(page.locator("#id_name_ru")).to_have_value("Velodrome")


@pytest.mark.django_db(transaction=True)
def test_admin_can_edit_location(page: Page, live_server, map_page, admin_user, location_with_coords):
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/locations/{location_with_coords.pk}/edit/")
    page.fill("#id_name_ru", "Renamed Venue")
    page.locator("#location-form button[type=submit]").click()
    # Wait for the post-save redirect (networkidle can settle before the POST round-trips on CI).
    page.wait_for_url(lambda url: "/edit/" not in url)

    location_with_coords.refresh_from_db()
    assert location_with_coords.name_ru == "Renamed Venue"


# ---------------------------------------------------------------------------
# edit button present in management table
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_manage_table_has_edit_button(page: Page, live_server, map_page, admin_user, location_with_coords):
    inject_session(page, live_server, admin_user)
    page.goto(_map_url(live_server))
    # The edit link carries a ?next= return target, so match by prefix.
    edit_link = page.locator(f"a[href^='/ru/locations/{location_with_coords.pk}/edit/']")
    expect(edit_link).to_be_visible()


# ---------------------------------------------------------------------------
# admin creates structural nodes (cascade JS drives the hidden parent)
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_admin_can_create_country(page: Page, live_server, map_page, admin_user):
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/locations/add/")
    # No cascade selection -> empty parent -> a depth-1 country.
    expect(page.locator("#id_parent")).to_have_value("")
    page.fill("#id_name_ru", "Newland")
    page.locator("#location-form button[type=submit]").click()
    page.wait_for_url(lambda url: "/ru/locations/add/" not in url)

    from locations.models import Location

    country = Location.objects.get(name_ru="Newland")
    assert country.depth == 1
    assert country.get_parent() is None


@pytest.mark.django_db(transaction=True)
def test_admin_can_create_region_under_country(page: Page, live_server, map_page, admin_user, location_tree_basic):
    country = location_tree_basic["country"]
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/locations/add/")
    page.select_option("#loc-country", str(country.pk))
    # Selecting only the country makes it the parent -> the new node is a depth-2 region.
    expect(page.locator("#id_parent")).to_have_value(str(country.pk))
    page.fill("#id_name_ru", "Brand New Region")
    page.locator("#location-form button[type=submit]").click()
    page.wait_for_url(lambda url: "/ru/locations/add/" not in url)

    from locations.models import Location

    region = Location.objects.get(name_ru="Brand New Region")
    assert region.depth == 2
    assert region.get_parent().pk == country.pk


@pytest.mark.django_db(transaction=True)
def test_create_hint_for_organizer_is_venue_only(page: Page, live_server, map_page, organizer):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/locations/add/")
    switch_locale(page, "en")  # the hint is localized; check the English source text
    expect(page.locator("#location-form")).to_contain_text("venue inside the chosen city")


@pytest.mark.django_db(transaction=True)
def test_create_hint_for_admin_is_not_venue_only(page: Page, live_server, map_page, admin_user):
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/locations/add/")
    switch_locale(page, "en")
    expect(page.locator("#location-form")).not_to_contain_text("venue inside the chosen city")


# ---------------------------------------------------------------------------
# edit form prefill (cascade parent chain + coordinates)
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_edit_prefills_parent_cascade_and_coords(
    page: Page, live_server, map_page, admin_user, location_tree_basic, location_with_coords
):
    country = location_tree_basic["country"]
    region = location_tree_basic["region"]
    city = location_tree_basic["city"]
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/locations/{location_with_coords.pk}/edit/")
    expect(page.locator("#loc-country")).to_have_value(str(country.pk))
    expect(page.locator("#loc-region")).to_have_value(str(region.pk))
    expect(page.locator("#loc-city")).to_have_value(str(city.pk))
    expect(page.locator("#id_parent")).to_have_value(str(city.pk))
    expect(page.locator("#id_lat")).to_have_value("43.238949")
    expect(page.locator("#id_lng")).to_have_value("76.889709")


@pytest.mark.django_db(transaction=True)
def test_edit_preserves_hidden_parent_on_plain_save(page: Page, live_server, map_page, admin_user, location_tree_basic):
    from locations.models import Location

    country = location_tree_basic["country"]
    region = location_tree_basic["region"]
    hidden_city = region.add_child(name="Hidden City", name_ru="Hidden City", is_hidden=True)
    venue = hidden_city.add_child(name="Hidden Child Venue", name_ru="Hidden Child Venue")

    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/locations/{venue.pk}/edit/")

    expect(page.locator("#loc-country")).to_have_value(str(country.pk))
    expect(page.locator("#loc-region")).to_have_value(str(region.pk))
    expect(page.locator("#loc-city")).to_have_value(str(hidden_city.pk))
    expect(page.locator("#id_parent")).to_have_value(str(hidden_city.pk))

    page.fill("#id_name_ru", "Hidden Child Venue Renamed")
    page.locator("#location-form button[type=submit]").click()
    page.wait_for_url(lambda url: f"/ru/locations/{venue.pk}/edit/" not in url)

    venue = Location.objects.get(pk=venue.pk)
    assert venue.name_ru == "Hidden Child Venue Renamed"
    assert venue.depth == 4
    assert venue.get_parent().pk == hidden_city.pk


# ---------------------------------------------------------------------------
# map-page filter, pager and action return targets
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_map_filter_renders_country_options(page: Page, live_server, map_page, admin_user, location_tree):
    # The map-page filter is the shared multi-select partial (its selection JS is covered by
    # test_location_filter.py); here we just confirm the cascade is wired with the page's data.
    inject_session(page, live_server, admin_user)
    page.goto(_map_url(live_server))
    page.click("#mf-btn-1", force=True)
    expect(page.locator(f"#mf-menu-1 input[value='{location_tree['kz'].pk}']")).to_have_count(1)
    expect(page.locator(f"#mf-menu-1 input[value='{location_tree['ru'].pk}']")).to_have_count(1)


@pytest.mark.django_db(transaction=True)
def test_map_filter_checkbox_narrows_table(page: Page, live_server, map_page, admin_user, location_tree):
    # Real JS workflow: ticking a country checkbox runs onCalendarFilterChange -> sync -> submit,
    # which narrows the URL, the management table and the map markers to that subtree.
    inject_session(page, live_server, admin_user)
    page.goto(_map_url(live_server))
    page.click("#mf-btn-1", force=True)  # open the country dropdown (past the sticky navbar)
    with page.expect_navigation():
        # Click the menu item label, which ticks the checkbox and auto-submits the form.
        page.locator(f"#mf-menu-1 label:has(input[value='{location_tree['kz'].pk}'])").click()
    assert f"location={location_tree['kz'].pk}" in page.url
    table = page.locator("table")
    expect(table).to_contain_text("KZ Region")
    expect(table).not_to_contain_text("RU Region")


@pytest.mark.django_db(transaction=True)
def test_map_filter_finds_a_venue_typed_without_its_country_region_and_city(
    page: Page, live_server, map_page, admin_user, location_tree
):
    """The reported case: the venue's own field is searched straight away, not after three others."""
    inject_session(page, live_server, admin_user)
    page.goto(_map_url(live_server))
    page.click("#mf-btn-4", force=True)
    page.locator("#mf-menu-4 .mf-search").fill("velo")
    with page.expect_navigation():
        page.locator(f"#mf-menu-4 label:has(input[value='{location_tree['real'].pk}'])").click()
    assert f"location={location_tree['real'].pk}" in page.url
    table = page.locator("table")
    expect(table).to_contain_text("Velodrome")
    expect(table).not_to_contain_text("KZ Region")


@pytest.mark.django_db(transaction=True)
def test_marker_popup_edit_link_navigates(page: Page, live_server, map_page, admin_user, location_with_coords):
    # Clicking a filtered map marker opens its popup; Edit navigates to the form and saving returns
    # to the same map filter/page rather than resetting the management view.
    inject_session(page, live_server, admin_user)
    page.goto(f"{_map_url(live_server)}?location={location_with_coords.pk}&page=1")
    marker = page.locator(".leaflet-marker-icon").first
    expect(marker).to_be_visible()
    # From the keyboard: the map zooms to its markers as they appear, and its clusters draw them
    # anew at the end, so a click aimed at one mid-zoom can land where it no longer is (Firefox, CI).
    # A Leaflet marker opens its popup on Enter as on a click.
    marker.press("Enter")
    edit_link = page.locator(f".leaflet-popup a[href^='/ru/locations/{location_with_coords.pk}/edit/']")
    expect(edit_link).to_be_visible()
    # The popup pans the map to fit the screen, and on a phone it moves for a while: a click aimed between two of
    # its steps presses on the link and lets go beside it, and nothing navigates (WebKit, iPhone 15, CI). Enter
    # follows the link as a tap does.
    with page.expect_navigation():
        edit_link.press("Enter")
    assert f"/ru/locations/{location_with_coords.pk}/edit/" in page.url
    expect(page.locator("#id_name_ru")).to_have_value("Velodrome")
    with page.expect_navigation():
        page.locator("#location-form button[type='submit']").click()
    assert f"location={location_with_coords.pk}" in page.url
    assert "page=1" in page.url


@pytest.mark.django_db(transaction=True)
def test_pager_jump_to_arbitrary_page(page: Page, live_server, map_page, admin_user):
    from locations.models import Location

    for i in range(25):
        Location.add_root(name=f"P{i:02d}", name_ru=f"P{i:02d}", name_en=f"P{i:02d}")
    inject_session(page, live_server, admin_user)
    page.goto(_map_url(live_server))
    page.fill("input[name='page']", "2")
    with page.expect_navigation():
        page.locator("input[name='page']").press("Enter")
    assert "page=2" in page.url


@pytest.mark.django_db(transaction=True)
def test_hide_action_preserves_active_filter(page: Page, live_server, map_page, admin_user, location_tree):
    inject_session(page, live_server, admin_user)
    page.goto(f"{_map_url(live_server)}?location={location_tree['kz'].pk}")
    with page.expect_navigation():
        page.locator("form[action*='/hide/'] button[type=submit]").first.click()
    # The hide action returns to the same filtered page rather than the first unfiltered one.
    assert f"location={location_tree['kz'].pk}" in page.url


@pytest.mark.django_db(transaction=True)
def test_the_manage_table_fits_a_phone(page: Page, live_server, map_page, admin_user):
    # Russian names the three actions at their widest ("Redaktirovat'", "Skryt'", "Udalit'"): in one
    # row beside a country's name, a hidden one's badge under "Status", they pushed a 360px page
    # 34px sideways.
    from locations.models import Location

    for name, hidden in (("Kazakhstan", False), ("Kyrgyzstan", True)):
        Location.add_root(name=name, name_ru=name, name_kk=name, name_en=name, is_hidden=hidden)
    inject_session(page, live_server, admin_user)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(_map_url(live_server))
    expect(page.locator("table")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 360


@pytest.fixture
def city_with_places(db):
    """A city with a point: a crossing without one, the city's catch-all and six parks without one."""
    from locations.models import Location

    def named(name):
        return {"name": name, "name_ru": name, "name_kk": name, "name_en": name}

    country = Location.add_root(**named("KZ"))
    region = country.add_child(**named("Region"))
    city = region.add_child(**named("Almaty"), lat="43.238949", lng="76.889709")
    crossing = city.add_child(**named("Crossing"))
    catch_all = Location.get_or_create_other_location(city)
    parks = [city.add_child(**named(f"Park {n}")) for n in range(1, 7)]
    return {"city": city, "crossing": crossing, "catch_all": catch_all, "parks": parks}


@pytest.mark.django_db(transaction=True)
def test_a_place_without_a_point_opens_in_its_city_pin_and_edits_itself(
    page: Page, live_server, map_page, admin_user, city_with_places
):
    from django.utils.translation import gettext, override

    # Found by its name, the place is drawn at its city's point: the popup opens by itself, names it,
    # and its Edit opens the place, not the city.
    crossing = city_with_places["crossing"]
    inject_session(page, live_server, admin_user)
    page.goto(f"{_map_url(live_server)}?location={crossing.pk}")
    popup = page.locator(".leaflet-popup-content")
    expect(popup.locator("strong")).to_have_text("Almaty")
    expect(popup.locator(".map-pin-places li")).to_have_count(1)
    expect(popup.locator(".map-pin-places li")).to_contain_text("Crossing")
    edit = popup.locator(f".map-pin-places a[href^='/ru/locations/{crossing.pk}/edit/']")
    expect(edit).to_be_visible()
    # One of several Edit buttons in the popup: a screen reader hears which place it opens.
    with override("ru"):
        expect(edit).to_have_accessible_name(f"{gettext('Edit')}: Crossing")
    assert _box(edit)["height"] >= 43.5  # a finger's 44 px
    with page.expect_navigation():
        edit.press("Enter")
    expect(page.locator("#id_name_ru")).to_have_value("Crossing")


@pytest.mark.django_db(transaction=True)
def test_a_guest_sees_the_places_of_a_pin_without_edit_buttons(page: Page, live_server, map_page, city_with_places):
    page.goto(f"{_map_url(live_server)}?location={city_with_places['crossing'].pk}")
    popup = page.locator(".leaflet-popup-content")
    expect(popup.locator(".map-pin-places li")).to_have_text(["Crossing"])
    expect(popup.locator("a")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_a_pin_shows_five_places_the_catch_all_first_and_a_button_for_the_rest(
    page: Page, live_server, map_page, city_with_places
):
    from django.utils.translation import gettext, override

    with override("ru"):
        three_more = gettext("%(count)s more") % {"count": 3}
    # The city's own subtree: the geography the migrations bring stays off this map.
    page.goto(f"{_map_url(live_server)}?location={city_with_places['city'].pk}")
    marker = page.locator(".leaflet-marker-icon")
    expect(marker).to_have_count(1)
    expect(page.locator(".leaflet-popup")).to_have_count(0)  # the city was asked for: no popup by itself
    marker.press("Enter")
    shown = page.locator(".leaflet-popup-content .map-pin-places li:visible")
    expect(shown).to_have_count(5)
    expect(shown.first).to_have_text(city_with_places["catch_all"].name_ru)
    more = page.locator(".leaflet-popup-content .map-pin-more")
    expect(more).to_have_text(three_more)
    assert _box(more)["height"] >= 43.5
    more.press("Enter")
    expect(shown).to_have_count(8)
    expect(more).to_have_count(0)
    expect(shown.last).to_have_text("Park 6")
    # The map once took the press for a click on itself and closed the popup a moment later.
    page.wait_for_timeout(1000)
    expect(shown).to_have_count(8)


@pytest.mark.django_db(transaction=True)
def test_a_tall_popup_opens_below_the_zoom_buttons(page: Page, live_server, map_page, admin_user, city_with_places):
    # Panned to fit, a popup with five places and their Edit buttons went up to the map's top edge on a
    # phone, its title under the zoom buttons.
    inject_session(page, live_server, admin_user)
    page.set_viewport_size({"width": 360, "height": 760})
    page.goto(f"{_map_url(live_server)}?location={city_with_places['city'].pk}")
    page.locator(".leaflet-marker-icon").press("Enter")
    expect(page.locator(".leaflet-popup")).to_be_visible()
    page.wait_for_timeout(1000)  # the pan that fits the popup in
    zoom = _box(page.locator(".leaflet-control-zoom"))
    popup = _box(page.locator(".leaflet-popup-content-wrapper"))
    assert popup["y"] >= zoom["y"] + zoom["height"], (popup, zoom)


@pytest.mark.django_db(transaction=True)
def test_a_popup_with_edit_buttons_fits_the_map_on_the_narrowest_phone(
    page: Page, live_server, map_page, admin_user, city_with_places
):
    # Leaflet lets a popup's content grow to 300 px, wider than the map on a 320 px screen: it was cut off.
    inject_session(page, live_server, admin_user)
    page.set_viewport_size({"width": 320, "height": 760})
    page.goto(f"{_map_url(live_server)}?location={city_with_places['city'].pk}")
    page.locator(".leaflet-marker-icon").press("Enter")
    expect(page.locator(".leaflet-popup")).to_be_visible()
    page.wait_for_timeout(1000)  # the pan that fits the popup in
    area = _box(page.locator("#locations-map"))
    popup = _box(page.locator(".leaflet-popup-content-wrapper"))
    assert area["x"] <= popup["x"] and popup["x"] + popup["width"] <= area["x"] + area["width"], (popup, area)
