"""The profile's card of connected services through the API (the maintainer, 2026-12-05: one place to connect every
service): what each service is to the member, whose account is linked, and taking a linked sign-in back.

Connecting a sign-in provider, Strava included, is a round trip through the provider's own page in a browser, and
stays off the API (``specs/site/accounts.md``, API gaps); intervals.icu is connected with a key, and Strava's or
intervals.icu's whole connection disconnected, under ``/virtual-ride/`` as before.
"""

from http import HTTPStatus

from allauth.socialaccount.adapter import get_adapter
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.signals import social_account_removed
from django.core.exceptions import ValidationError
from ninja import Router, Schema, Status
from ninja.errors import HttpError

from api.auth import member_auth

router = Router(tags=["services"])


class LinkedOut(Schema):
    id: int
    # whose account it is: Google's address, GitHub's login, a Strava athlete's name; and its page there
    label: str
    url: str = ""


class ProviderOut(Schema):
    id: str
    name: str
    accounts: list[LinkedOut]
    # Strava's: whether its one connection also sends the member's rides -- a sign-in from before it does not; none
    # for a provider that only signs in
    rides: bool | None = None


# not IntervalsOut: ninja publishes schemas by name, and the virtual ride's own upload answer is called so
class IntervalsCardOut(Schema):
    offered: bool
    connected: bool
    athlete: str = ""


class ServicesCardOut(Schema):
    providers: list[ProviderOut]
    intervals: IntervalsCardOut
    # whether a linked account may go: not while it is the member's only way in
    can_disconnect: bool
    # the services connected, as the card's header counts them: a service once, however many of its accounts
    connected: int


@router.get("/", response=ServicesCardOut, auth=member_auth, summary="My connected services, as my profile shows them")
def my_services(request):
    from accounts.views import connected_services

    card = connected_services(request.auth)
    connection = card["intervals"]["connection"]
    return ServicesCardOut(
        providers=[
            ProviderOut(
                id=provider["id"],
                name=provider["name"],
                accounts=[LinkedOut(id=a["pk"], label=a["label"], url=a["url"]) for a in provider["accounts"]],
                rides=provider["rides"],
            )
            for provider in card["providers"]
        ],
        intervals=IntervalsCardOut(
            offered=card["intervals"]["offered"],
            connected=connection is not None,
            athlete=connection.athlete_name if connection else "",
        ),
        can_disconnect=card["can_disconnect"],
        connected=card["connected"],
    )


@router.delete(
    "/accounts/{account_id}",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Take back a sign-in linked to my account",
)
def disconnect(request, account_id: int):
    """As the card's button: allauth's checks -- not the member's last way in (409) --, and Strava's takes its grant
    for the rides with it, revoked at Strava (``trainer.strava``)."""
    accounts = list(SocialAccount.objects.filter(user=request.auth))
    account = next((linked for linked in accounts if linked.pk == account_id), None)
    if account is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not Found")
    try:
        get_adapter(request).validate_disconnect(account, accounts)
    except ValidationError as exc:
        raise HttpError(HTTPStatus.CONFLICT, " ".join(exc.messages)) from None
    account.delete()
    social_account_removed.send(sender=SocialAccount, request=request, socialaccount=account)
    return Status(HTTPStatus.NO_CONTENT, None)
