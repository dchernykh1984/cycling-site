from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils.translation import gettext
from django.views.decorators.clickjacking import xframe_options_sameorigin

from calendar_app import reports
from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own, refusal

from . import access, rendering, sections
from .forms import SectionNamesForm
from .models import VERSIONS_KEPT, Protocol, ProtocolSection

# Strip what could redirect or load external code -- best effort, on top of the policy: the CSP
# (script-src 'unsafe-inline' alone, base-uri 'none') is what refuses a script from elsewhere and <base>, and a tag
# with a ">" in a quoted value, or one put together by a removal, can survive these patterns.
# A tag runs to its first ">" -- or to the end, and is then kept -- and each is taken whole, so every
# byte is read once: patterns that read far ahead, failed and started again a byte later took seconds
# a view on a file of unclosed tags, holding the server meanwhile.
_SCRIPT_TAG_RE = re.compile(rb"<script\b[^>]*>?", re.IGNORECASE)
_SCRIPT_END_RE = re.compile(rb"</script\s*>", re.IGNORECASE)
_SRC_RE = re.compile(rb"\bsrc\s*=", re.IGNORECASE)
_BASE_TAG_RE = re.compile(rb"<base\b[^>]*>?", re.IGNORECASE)
_META_TAG_RE = re.compile(rb"<meta\b[^>]*>?", re.IGNORECASE)
_REFRESH_RE = re.compile(rb'\bhttp-equiv\s*=\s*["\']?refresh', re.IGNORECASE)


def _strip_external_scripts(content: bytes) -> bytes:
    """Every ``<script src=...>`` left out with its body, up to the first ``</script>`` after it."""
    kept, pos = [], 0
    for tag in _SCRIPT_TAG_RE.finditer(content):
        if tag.start() < pos or not _SRC_RE.search(tag.group()):
            continue
        end = _SCRIPT_END_RE.search(content, tag.end())
        if end is None:  # nothing closes it, nor any script after it
            break
        kept.append(content[pos : tag.start()])
        pos = end.end()
    kept.append(content[pos:])
    return b"".join(kept)


def _sanitize_protocol_html(content: bytes) -> bytes:
    content = _strip_external_scripts(content)
    content = _BASE_TAG_RE.sub(lambda tag: b"" if tag.group().endswith(b">") else tag.group(), content)
    return _META_TAG_RE.sub(
        lambda tag: b"" if tag.group().endswith(b">") and _REFRESH_RE.search(tag.group()) else tag.group(), content
    )


_RESIZE_SCRIPT = (
    b"<script>(function(){"
    b"function s(){"
    b'window.parent.postMessage({type:"protocol-resize",'
    b"h:document.documentElement.scrollHeight,"
    b'w:document.documentElement.scrollWidth},"*");}'
    b"function l(){s();"
    b'window.parent.postMessage(Object.assign({type:"protocol-loaded"},__META__),"*");}'
    b'if(document.readyState==="loading"){'
    b'document.addEventListener("DOMContentLoaded",l);}else{l();}'
    # The page's script may start after this frame has already reported: it asks again.
    b'window.addEventListener("message",function(e){'
    b'if(e.source===window.parent&&e.data&&e.data.type==="protocol-measure")l();});'
    b"new MutationObserver(s).observe(document.documentElement,"
    b'{attributes:true,childList:true,subtree:true,attributeFilter:["style"]});'
    b"})();</script>"
)


def protocol_state(protocol: Protocol) -> dict:
    """What the reader is shown for a protocol, read off one row so the parts always agree.

    The live page trusts only the state that arrives *with* the content it applies: a newer upload
    can land between asking whether anything changed and fetching the content, and the content then
    belongs to that newer upload, not to the one the question was answered about.
    """
    shown = "document" if protocol.document is not None else "html"
    return {"hash": protocol.file_hash, "is_live": protocol.is_live, "shown": shown}


def _inject_resize_script(content: bytes, state: dict) -> bytes:
    # The frame tells its parent which upload it is, so the parent confirms what it actually shows.
    # A server error page carries no such script, which is how a failed reload is told apart.
    meta = json.dumps(state).replace("<", "\\u003c").encode()
    script = _RESIZE_SCRIPT.replace(b"__META__", meta)
    lower = content.lower()
    idx = lower.rfind(b"</body>")
    if idx != -1:
        return content[:idx] + script + content[idx:]
    return content + script


def image_sources(request) -> list[str]:
    """Where a protocol may load images from: this site, and wherever this site keeps its media.

    A protocol is a file somebody else wrote, shown on our domain, so it is framed with `sandbox`
    and given a policy that forbids it to reach outside. Forbidding *everything* outside also
    forbade the organizer's own logo, uploaded to this very site -- which is what this allows.

    The addresses are read off the request rather than written down: the same code runs on
    universalbicycle.team, on a staging host and on a developer's laptop, and each has to allow its
    own address and no other. Django has already checked that host against ALLOWED_HOSTS by the
    time a view runs, so it is the site's real address and not one a caller chose.

    `'self'` cannot do this job. The frame carries `sandbox` without `allow-same-origin`, so the
    protocol's own origin is opaque and `'self'` matches nothing at all -- the origin has to be
    named in full.
    """
    sources = [f"{request.scheme}://{request.get_host()}"]
    media = settings.MEDIA_URL or ""
    if "://" in media:
        # Media on a bucket or a CDN is a different origin from the site's own.
        parts = urlsplit(media)
        elsewhere = f"{parts.scheme}://{parts.netloc}"
        if elsewhere not in sources:
            sources.append(elsewhere)
    return sources


def content_security_policy(request) -> str:
    """The policy a protocol is served under: nothing but its own markup, and our own images."""
    return "; ".join(
        [
            "default-src 'none'",
            "script-src 'unsafe-inline'",
            "style-src 'unsafe-inline'",
            " ".join(["img-src data:", *image_sources(request)]),
            "connect-src 'none'",
            "object-src 'none'",
            "frame-src 'none'",
            "base-uri 'none'",
            "form-action 'none'",
            "sandbox allow-scripts",
        ]
    )


def _published_protocol(request, pk) -> Protocol:
    """A protocol the reader may read (``access.shows_protocols``, which the API asks too), or 404."""
    protocol = access.readable_protocol(request.user, pk)
    if protocol is None:
        raise Http404
    return protocol


def protocol_last_updated(request, pk):
    protocol = _published_protocol(request, pk)
    return JsonResponse(
        {
            "last_updated": protocol.last_updated.isoformat(),
            "file_hash": protocol.file_hash,
            "is_live": protocol.is_live,
            "shown": protocol_state(protocol)["shown"],
            "stage_label": protocol.stage_label,
        }
    )


def _state_headers(response: HttpResponse, state: dict) -> HttpResponse:
    response["X-Protocol-Hash"] = state["hash"]
    response["X-Protocol-Live"] = "true" if state["is_live"] else "false"
    response["X-Protocol-Shown"] = state["shown"]
    response["Cache-Control"] = "no-store"
    return response


def protocol_fragment(request, pk):
    """The drawn document alone, for a live page to swap in, with the state of the row it came from.

    A protocol whose last upload carried no document answers with no body and says so in its
    headers: the page then reloads into the form the protocol now takes.
    """
    protocol = _published_protocol(request, pk)
    state = protocol_state(protocol)
    body = ""
    if state["shown"] == "document":
        body = render_to_string(
            "protocols/_document.html",
            {"protocol": protocol, "doc": rendering.build(protocol.document, image_sources(request))},
            request=request,
        )
    return _state_headers(HttpResponse(body, content_type="text/html; charset=utf-8"), state)


@xframe_options_sameorigin
def protocol_html(request, pk):
    protocol = _published_protocol(request, pk)
    if not protocol.html_file:
        raise Http404
    try:
        content = protocol.html_file.read()
    except OSError:
        raise Http404 from None
    content = _sanitize_protocol_html(content)
    content = _inject_resize_script(content, protocol_state(protocol))
    response = HttpResponse(content, content_type="text/html; charset=utf-8")
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = content_security_policy(request)
    response["Cache-Control"] = "no-store"
    return response


def protocol_detail(request, pk):
    protocol = _published_protocol(request, pk)
    versions = protocol.versions.only("saved_at")[:VERSIONS_KEPT]  # each holds the whole protocol of its day
    absolute = protocol.protocol_type == protocol.ProtocolType.ABSOLUTE
    kind = gettext("Absolute results") if absolute else gettext("Group results")
    section_name = sections.name_of(protocol)
    named = " \u2014 ".join(filter(None, [section_name, protocol.stage_label]))
    state = protocol_state(protocol)
    doc = rendering.build(protocol.document, image_sources(request)) if state["shown"] == "document" else None
    return render(
        request,
        "protocols/detail.html",
        {
            "protocol": protocol,
            "versions": versions,
            "state": state,
            "doc": doc,
            "section_name": section_name,
            "competition": protocol.competition,
            **reports.box(request.user, protocol.competition, " \u2014 ".join(filter(None, [kind, named])) + ": "),
            "mistake": True,
            # Without it a link to the protocol pasted into a chat previews with an empty title.
            "meta_title": " \u2014 ".join(filter(None, [protocol.competition.title, section_name, kind])),
            "poll_interval_ms": settings.PROTOCOL_POLL_INTERVAL_MS,
            "load_timeout_ms": settings.PROTOCOL_LOAD_TIMEOUT_MS,
        },
    )


def _section_number(value) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise Http404 from None
    if not sections.FIRST <= number <= sections.LAST:
        raise Http404
    return number


def _change_section(request, competition, forms: dict) -> bool:
    """Carry out what the organizer sent; False leaves the form with its errors in ``forms``."""
    action = request.POST.get("action")
    if action == "add":
        form = SectionNamesForm(request.POST, prefix="new")
        if not form.is_valid():
            forms["new"] = form
            return False
        number = sections.add(competition, form.names()).number
        messages.success(request, gettext("Section %(number)s added.") % {"number": number})
        return True
    number = _section_number(request.POST.get("number"))
    if action not in ("rename", "delete", "discipline"):
        raise Http404
    try:
        if action == "discipline":
            chosen = request.POST.get("discipline") or ""
            if chosen and not chosen.isdecimal():
                raise Http404
            sections.set_discipline(competition, number, int(chosen) if chosen else None)
            messages.success(request, gettext("Section %(number)s: the discipline is saved.") % {"number": number})
            return True
        if action == "delete":
            sections.delete(competition, number)
            messages.success(request, gettext("Section %(number)s deleted.") % {"number": number})
            return True
        form = SectionNamesForm(request.POST, prefix=f"section-{number}")
        if not form.is_valid():
            forms[number] = form
            return False
        sections.rename(competition, number, form.names())
    except ProtocolSection.DoesNotExist:
        raise Http404 from None
    except sections.SectionRefusedError as exc:
        messages.error(request, str(exc))
        return True
    messages.success(request, gettext("Section %(number)s renamed.") % {"number": number})
    return True


@login_required
def protocol_sections(request, pk):
    """The organizer's page of an event's protocol sections: add, rename and delete them (issue #452)."""
    competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
    if not can_manage_or_own(request.user, competition):
        raise refusal(request.user, competition)
    forms: dict = {}
    if request.method == "POST" and _change_section(request, competition, forms):
        return redirect("protocol_sections", competition.pk)
    rows = sections.listing(competition)
    for row in rows:
        row["form"] = forms.get(row["number"]) or SectionNamesForm(
            initial=row["names"], prefix=f"section-{row['number']}"
        )
    # The participants' rating needs a section's discipline only when the event has more than one (issue #436)
    disciplines = list(competition.disciplines.order_by("category__order", "order", "pk"))
    return render(
        request,
        "protocols/sections.html",
        {
            "competition": competition,
            "sections": rows,
            "disciplines": disciplines if len(disciplines) > 1 else [],
            "add_form": forms.get("new") or SectionNamesForm(prefix="new"),
            "meta_title": gettext("Protocol sections"),
        },
    )
