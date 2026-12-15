from . import help as calls


def help_banner(request) -> dict:
    """Whether the page carries the calls-for-help banner's script: only for one who may edit an event whose keys can
    still bring a call (R12); other members' pages carry nothing."""
    user = getattr(request, "user", None)
    return {"tracking_help_banner": bool(user is not None and calls.listens(user))}
