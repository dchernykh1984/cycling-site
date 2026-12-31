"""Who may use each operation of the API, written down for every one of them (the maintainer, 2026-12-24).

A new operation fails the first test until it stands here under who may use it, so that nobody adds one without having
asked. The second holds what can be asked of all of them alike: without a sign-in only those meant for anyone, or let
in by a key of their own, answer. What each role gets from an operation is held by its area's tests and, for the rules
that decide by role, by ``test_role_matrix.py``.
"""

import re
from http import HTTPStatus

from django.test import TestCase

from api.router import api

# fmt: off
WHO = {
    # anyone; what is closed to the caller is left out of the answer, or is not found
    "ANYONE": """
        GET /competitions/
        GET /competitions/organizers
        GET /competitions/{competition_id}
        GET /competitions/{competition_id}/ics
        GET /competitions/{competition_id}/track
        GET /competitions/{competition_id}/tracking/gates
        GET /competitions/{competition_id}/tracking/positions
        GET /competitions/{competition_id}/tracking/tracks/{registration}
        GET /competitions/{competition_id}/tracking/history
        GET /news/
        GET /news/{pk}
        GET /knowledge/
        GET /knowledge/{article_id}
        GET /locations/
        GET /locations/{location_id}
        GET /disciplines/
        GET /disciplines/{category_id}
        GET /event-types/
        GET /protocols/
        GET /protocols/{protocol_id}
        GET /protocols/{protocol_id}/html
        GET /live-stats/{int:competition_id}/{bib}
        GET /gallery/albums/
        GET /gallery/albums/{album_id}
        GET /gallery/photos/{photo_id}
        GET /home/cards/
        GET /home/partners/
        GET /event-photos/photos/{photo_id}/thumbnail
        GET /event-photos/photos/{photo_id}/open
        GET /event-photos/competitions/{competition_id}/albums
        GET /event-photos/competitions/{competition_id}/photos
        GET /event-photos/albums/{album_id}/photos
        GET /virtual-ride/me
        GET /virtual-ride/training/ready
        GET /virtual-ride/training/ready/{ready_id}
        POST /stats/hit
        GET /ratings/organizers
        GET /ratings/participants
        GET /ratings/participants/{key}
        GET /version/
    """,
    # whoever holds a one-time code the site gave a signed-in member
    "CODE": """
        POST /tracker/keys
        POST /tracker/accounts
        POST /virtual-ride/app/token
    """,
    # a timing program, by the event's upload token in the request
    "PROGRAM": """
        GET /participants/
        POST /protocols/upload/
        POST /protocols/delete/
        POST /start-list/
        GET /start-list/
        POST /group-times/
        GET /group-times/
        POST /finish-times/
        GET /finish-times/
        POST /remote-points/
        GET /remote-points/
        POST /live-stats/
    """,
    # the tracker app, by its phone's key or its sign-in to the account
    "PHONE": """
        DELETE /tracker/keys/current
        DELETE /tracker/accounts/current
        GET /tracker/entries
        POST /tracker/entries/{entry}/key
        POST /tracker/exchange
        GET /tracker/state
    """,
    # the site's own schedule, by its secret
    "SCHEDULE": """
        POST /virtual-ride/discord-rooms/close-due
    """,
    # anyone signed in, a guest whose address is not confirmed too
    "SIGNED_IN": """
        PUT /cabinet/sections/{section}
    """,
    # a member with a confirmed address, for themselves and the people they look after
    "MEMBER": """
        POST /competitions/{competition_id}/repeat
        POST /competitions/{competition_id}/tracking/keys/code
        GET /tracking/keys
        DELETE /tracking/keys/{key_id}
        GET /tracking/accounts
        DELETE /tracking/accounts/{account_id}
        GET /tracking/help/open
        GET /knowledge/drafts/
        POST /knowledge/drafts/
        POST /locations/
        GET /event-photos/me/registrations
        PUT /event-photos/competitions/{competition_id}/my-bib
        DELETE /event-photos/competitions/{competition_id}/my-bib
        GET /event-photos/me/declared-bibs
        GET /event-photos/declared-bibs/{declared_bib_id}/photos
        GET /event-photos/declared-bibs/{declared_bib_id}/photos/archive
        GET /event-photos/competitions/{competition_id}/photos/archive
        PUT /virtual-ride/me/language
        GET /virtual-ride/app/tokens
        DELETE /virtual-ride/app/tokens/{token_id}
        POST /virtual-ride/rides
        GET /virtual-ride/rides
        POST /virtual-ride/rides/{ride_id}/strava
        GET /virtual-ride/rides/{ride_id}/strava
        POST /virtual-ride/rides/{ride_id}/intervals
        GET /virtual-ride/rides/{ride_id}/intervals
        GET /virtual-ride/services
        POST /virtual-ride/services/{service}/resend
        POST /virtual-ride/services/intervals
        DELETE /virtual-ride/services/intervals
        GET /virtual-ride/intervals/workouts
        GET /virtual-ride/intervals/workouts/{event_id}
        DELETE /virtual-ride/strava
        GET /virtual-ride/strava/segments
        GET /virtual-ride/strava/segments/{segment_id}
        GET /virtual-ride/rides/{ride_id}/file
        DELETE /virtual-ride/rides/{ride_id}
        GET /virtual-ride/records
        GET /virtual-ride/settings
        PUT /virtual-ride/settings
        GET /virtual-ride/groups
        POST /virtual-ride/groups
        GET /virtual-ride/events
        GET /virtual-ride/groups/{group_id}
        POST /virtual-ride/groups/{group_id}/join
        POST /virtual-ride/groups/{group_id}/leave
        GET /virtual-ride/groups/{group_id}/results
        POST /virtual-ride/groups/{group_id}/enter
        POST /virtual-ride/presence
        GET /virtual-ride/training/workouts
        GET /virtual-ride/training/workouts/{workout_id}
        GET /virtual-ride/training/ftp
        POST /virtual-ride/training/ftp
        GET /managing/
        POST /managing/invite
        DELETE /managing/invite
        POST /managing/join
        POST /managing/waiting/accept-all
        POST /managing/waiting/reject-all
        POST /managing/waiting/{user_id}/accept
        POST /managing/waiting/{user_id}/reject
        DELETE /managing/members/{user_id}
        DELETE /managing/managers/{user_id}
        GET /virtual-members/
        POST /virtual-members/
        POST /virtual-members/consent
        PATCH /virtual-members/{virtual_member_id}
        DELETE /virtual-members/{virtual_member_id}
        POST /virtual-members/transfers/claim
        POST /virtual-members/{virtual_member_id}/transfer
        DELETE /virtual-members/{virtual_member_id}/transfer
        POST /virtual-members/{virtual_member_id}/transfer/confirm
        POST /virtual-members/{virtual_member_id}/transfer/reject
        GET /registrations/
        POST /registrations/
        PATCH /registrations/{registration_id}
        DELETE /registrations/{registration_id}
        GET /services/
        DELETE /services/accounts/{account_id}
        GET /ratings/pending
        POST /ratings/events/{competition_id}/review
        POST /ratings/events/{competition_id}/decline
        GET /ratings/mine
        GET /ratings/participants/mine
        GET /training/workouts
        POST /training/workouts
        POST /training/workouts/import
        POST /training/workouts/from-words
        GET /training/workouts/{workout_id}
        PUT /training/workouts/{workout_id}
        DELETE /training/workouts/{workout_id}
        POST /training/workouts/{workout_id}/copy-to/{member_id}
        GET /training/workouts/{workout_id}/file.zwo
        GET /training/workouts/{workout_id}/file.fit
        GET /training/ready
        GET /training/ready/{ready_id}
        POST /training/ready/{ready_id}/take
        GET /training/ftp
        POST /training/ftp/{value_id}/accept
        GET /training/threshold-hr
        GET /training/weight
        POST /training/weight
        DELETE /training/weight/{entry_id}
        POST /training/sync/week
        POST /training/sync/year/{year}
        GET /training/intervals/workouts
        GET /training/intervals/workouts/{event_id}
        POST /training/workouts/{workout_id}/intervals
        POST /training/intervals/fetch/{event_id}
        GET /training/progress
        GET /training/records
        PUT /training/rides/{source}/{ride_id}/power
        GET /training/display
        PATCH /training/display
        POST /training/notice/seen
        POST /uploads/
        DELETE /uploads/{upload_id}
        GET /cabinet/sections
        GET /cabinet/repeats
        PATCH /cabinet/repeats
        GET /cabinet/repeat-notices
        POST /cabinet/repeat-notices/{copy_id}
        DELETE /cabinet/account
    """,
    # whose it is -- the event's author (for its config, which holds the token, an organizer too), the ride's host, the
    # draft's writer, the entry's rider -- or an admin
    "AUTHOR": """
        PATCH /competitions/{competition_id}
        DELETE /competitions/{competition_id}
        GET /competitions/{competition_id}/fpg-config
        POST /competitions/{competition_id}/resubmit
        GET /competitions/{competition_id}/tracking/
        PUT /competitions/{competition_id}/tracking/
        POST /competitions/{competition_id}/tracking/recount
        POST /competitions/{competition_id}/tracking/link
        POST /competitions/{competition_id}/tracking/gates
        PATCH /competitions/{competition_id}/tracking/gates/{gate_id}
        DELETE /competitions/{competition_id}/tracking/gates/{gate_id}
        GET /competitions/{competition_id}/tracking/riders
        POST /competitions/{competition_id}/tracking/tracks/{registration}/hide
        DELETE /competitions/{competition_id}/tracking/tracks/{registration}/hide
        DELETE /competitions/{competition_id}/tracking/keys/{key_id}
        GET /competitions/{competition_id}/tracking/help
        POST /competitions/{competition_id}/tracking/help/{call_id}/answer
        POST /competitions/{competition_id}/tracking/tracks/{registration}/file
        POST /competitions/{competition_id}/tracking/tracks/{registration}/file/{file_id}/replace
        DELETE /competitions/{competition_id}/tracking/tracks/{registration}/file/{file_id}
        GET /knowledge/drafts/{draft_id}
        PATCH /knowledge/drafts/{draft_id}
        DELETE /knowledge/drafts/{draft_id}
        GET /protocols/competitions/{competition_id}/sections
        POST /protocols/competitions/{competition_id}/sections
        PATCH /protocols/competitions/{competition_id}/sections/{number}
        DELETE /protocols/competitions/{competition_id}/sections/{number}
        PUT /protocols/competitions/{competition_id}/sections/{number}/discipline
        POST /event-photos/competitions/{competition_id}/albums
        GET /event-photos/registrations/{registration_id}/photos
        GET /event-photos/registrations/{registration_id}/photos/archive
        POST /event-photos/registrations/{registration_id}/photos/{photo_id}/decision
        POST /event-photos/registrations/{registration_id}/undo
        POST /event-photos/albums/{album_id}/refresh
        PATCH /event-photos/albums/{album_id}
        DELETE /event-photos/albums/{album_id}
        GET /event-photos/competitions/{competition_id}/start-list-diagnostics
        POST /event-photos/photos/{photo_id}/hide
        POST /event-photos/photos/{photo_id}/show
        GET /event-photos/albums/{album_id}/stats
        PATCH /virtual-ride/groups/{group_id}
        POST /virtual-ride/groups/{group_id}/cancel
        GET /ratings/events/{competition_id}/summary
        POST /ratings/events/{competition_id}/summary
    """,
    # an organizer or above
    "ORGANIZER": """
        POST /competitions/
        POST /locations/{location_id}/fallback-venue/
        POST /assistant/conversations
        GET /assistant/conversations/{conversation_id}
        PATCH /assistant/conversations/{conversation_id}
        POST /assistant/conversations/{conversation_id}/messages
        POST /assistant/track-start
    """,
    # an admin or above
    "ADMIN": """
        POST /news/
        PATCH /news/{pk}
        DELETE /news/{pk}
        POST /news/{pk}/hero-image
        DELETE /news/{pk}/hero-image
        POST /knowledge/
        PATCH /knowledge/{article_id}
        PATCH /locations/{location_id}
        DELETE /locations/{location_id}
        POST /gallery/albums/
        PATCH /gallery/albums/{album_id}
        DELETE /gallery/albums/{album_id}
        PATCH /gallery/photos/{photo_id}
        DELETE /gallery/photos/{photo_id}
        POST /gallery/albums/{album_id}/photos/
        GET /ratings/config
        PUT /ratings/config
    """,
    # the owner
    "OWNER": """
        POST /home/cards/
        PATCH /home/cards/{pk}
        DELETE /home/cards/{pk}
        POST /home/partners/
        PATCH /home/partners/{pk}
        DELETE /home/partners/{pk}
        POST /home/partners/{pk}/logo
        GET /stats/
        GET /service-accounts/
        PUT /service-accounts/{user_id}
        DELETE /service-accounts/{user_id}
        POST /training/ready
        PUT /training/ready/{ready_id}
        DELETE /training/ready/{ready_id}
        POST /training/ready/{ready_id}/show
    """,
}
# fmt: on

#: Whose operations answer a caller who sends no sign-in: the rest ask for one first.
UNSIGNED = ("ANYONE", "CODE", "PROGRAM", "SCHEDULE")


def _listed() -> dict[str, str]:
    """Each operation of the table, "GET /version/", and who may use it."""
    found: dict[str, str] = {}
    for who, lines in WHO.items():
        for operation in filter(None, map(str.strip, lines.splitlines())):
            assert operation not in found, f"{operation} is written twice: under {found[operation]} and {who}"
            found[operation] = who
    return found


def _operations() -> set[str]:
    return {
        f"{method} {prefix.rstrip('/')}/{path.lstrip('/')}"
        for prefix, router in api._routers
        for path, view in router.path_operations.items()
        for operation in view.operations
        for method in operation.methods
    }


class WhoMayUseEachOperationTests(TestCase):
    def test_every_operation_is_written_down_with_who_may_use_it(self):
        listed, operations = set(_listed()), _operations()
        self.assertGreater(len(operations), 250)
        self.assertEqual(sorted(operations - listed), [], "Write in WHO who may use these operations.")
        self.assertEqual(sorted(listed - operations), [], "The API has no such operations any more.")

    def test_only_what_is_meant_for_it_answers_a_caller_who_sends_no_sign_in(self):
        for operation, who in _listed().items():
            method, path = operation.split(" ", 1)
            address = "/api/v1" + re.sub(r"\{[^}]+\}", "1", path)
            with self.subTest(operation):
                status = self.client.generic(method, address, "{}", content_type="application/json").status_code
                (self.assertNotEqual if who in UNSIGNED else self.assertEqual)(status, HTTPStatus.UNAUTHORIZED)
