"""What /api/v1/openapi.json says of the answers: whoever writes a program over the API reads there what comes back (the
maintainer, 2026-12-25)."""

from http import HTTPStatus

from api.router import api

#: Reads that answer with a file.
FILES = {
    "/api/v1/competitions/{competition_id}/ics",
    "/api/v1/competitions/{competition_id}/fpg-config",
    "/api/v1/protocols/{protocol_id}/html",
    "/api/v1/event-photos/photos/{photo_id}/thumbnail",
    "/api/v1/event-photos/photos/{photo_id}/open",
    "/api/v1/event-photos/declared-bibs/{declared_bib_id}/photos/archive",
    "/api/v1/event-photos/registrations/{registration_id}/photos/archive",
    "/api/v1/event-photos/competitions/{competition_id}/photos/archive",
    "/api/v1/virtual-ride/rides/{ride_id}/file",
    "/api/v1/training/workouts/{workout_id}/file.zwo",
    "/api/v1/training/workouts/{workout_id}/file.fit",
}


def test_every_operation_that_reads_says_what_it_answers():
    paths = api.get_openapi_schema()["paths"]
    untold = {
        path
        for path, operations in paths.items()
        if "get" in operations and "content" not in operations["get"]["responses"][HTTPStatus.OK]
    }
    assert untold == FILES
