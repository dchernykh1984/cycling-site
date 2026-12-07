from django import template

from accounts import cabinet

register = template.Library()


@register.simple_tag(takes_context=True)
def section_open(context, key) -> bool:
    """Whether one of the cabinet's sections is open for the member reading it. ``key`` is a ``SECTIONS`` member: a
    name the enum does not have is an error, never a section silently folded."""
    return cabinet.is_open(context["user"], cabinet.Section(key))
