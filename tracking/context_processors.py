from . import help as calls


def help_banner(request) -> dict:
    """The calls-for-help banner, drawn with the page's open calls: only for one who may edit an event whose keys can
    still bring a call (R12); other members' pages carry nothing."""
    user = getattr(request, "user", None)
    found = calls.banner(user) if user is not None else None
    return {"tracking_help_banner": found is not None, "tracking_help_calls": found or []}
