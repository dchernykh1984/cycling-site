"""The advisories pip-audit passes over end with their fix: the audit job fails once one has a fixed release."""

from pathlib import Path

from scripts import audit_ignores

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"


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
    assert all("ci.yml" in line and "audit.yml" in line for line in found)  # dropped here, it is dropped in both


def test_every_audit_of_the_site_passes_over_this_list_and_checks_it():
    """The weekly audit had no list, and went red on an advisory CI passed over (2026-12-26)."""
    audits = [
        text
        for text in (path.read_text(encoding="utf-8") for path in WORKFLOWS.glob("*.yml"))
        if "pip-audit -r requirements.txt" in text
    ]
    assert len(audits) == 2
    for text in audits:
        assert "pip-audit -r requirements.txt $(python3 scripts/audit_ignores.py flags)" in text
        assert "run: python3 scripts/audit_ignores.py check" in text


def test_the_flags_pass_over_each_advisory_and_nothing_else(capsys):
    assert audit_ignores.main(["audit_ignores.py", "flags"]) == 0
    assert capsys.readouterr().out.split() == [
        word for advisory_id in audit_ignores.IGNORED for word in ("--ignore-vuln", advisory_id)
    ]


def test_a_wrong_word_is_refused():
    assert audit_ignores.main(["audit_ignores.py", "now"]) == 2
