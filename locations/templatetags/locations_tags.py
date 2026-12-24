from django import template

from cycling_site.page_mixins import active_locale_page_url

register = template.Library()


@register.simple_tag
def places_version():
    """The public tree as it is now, in the address of the copy a form loads (``PlacesScriptView``)."""
    from locations.models import public_places_version

    return public_places_version()


@register.simple_tag
def get_locations_map_url():
    from locations.models import LocationsMapPage

    return active_locale_page_url(LocationsMapPage)
