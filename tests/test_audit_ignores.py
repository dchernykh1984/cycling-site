"""The advisories pip-audit passes over end with their fix: the audit job fails once one has a fixed release."""

from scripts import audit_ignores


def _advisory(*events: dict) -> dict:
    return {"affected": [{"package": {"name": "pillow"}, "ranges": [{"type": "ECOSYSTEM", "events": list(events)}]}]}


def test_an_advisory_without_a_fixed_release_passes():
    waiting = _advisory({"introduced": "0"}, {"last_affected": "13.0.0"})
    assert audit_ignores.fixed_versions(waiting) == []
    assert audit_ignores.check(lambda _advisory_id: waiting) == []


def test_an_advisory_with_a_fixed_release_fails_the_job_and_says_what_to_do():
    fixed = _advisory({"introduced": "0"}, {"fixed": "13.0.1"})
    found = audit_ignores.check(lambda _advisory_id: fixed)
    assert len(found) == len(audit_ignores.IGNORED)
    assert all("fixed in 13.0.1" in line and "audit_ignores.py" in line for line in found)


def test_the_flags_pass_over_each_advisory_and_nothing_else(capsys):
    assert audit_ignores.main(["audit_ignores.py", "flags"]) == 0
    assert capsys.readouterr().out.split() == [
        word for advisory_id in audit_ignores.IGNORED for word in ("--ignore-vuln", advisory_id)
    ]


def test_a_wrong_word_is_refused():
    assert audit_ignores.main(["audit_ignores.py", "now"]) == 2
