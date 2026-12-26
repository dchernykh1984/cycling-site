"""The advisories the site's pip-audit passes over while their package has no fixed release, and the check that ends it.

pip-audit can pass over an advisory, but not only until its fix appears, so both audits -- CI's
(.github/workflows/ci.yml) and the weekly one (.github/workflows/audit.yml) -- do it in two steps: ``flags`` prints the
``--ignore-vuln`` options for pip-audit, and ``check`` fails the audit job as soon as OSV names a fixed release for one
of them -- then the package is bumped and its line dropped here, in one pull request, which ends it in both audits.
Nobody has to remember to come back to an advisory passed over.
"""

import json
import sys
import urllib.request
from collections.abc import Callable

# advisory -> why it is passed over: each only while its package has no fixed release (``check``)
IGNORED: dict[str, str] = {
    "GHSA-rr9w-vmjp-9cg9": (
        "Pillow's ImageMath divides INT32_MIN by -1 into a hardware exception (CVE-2026-137940, published "
        "2026-12-22, no fixed release); the site calls ImageMath nowhere"
    ),
}

OSV = "https://api.osv.dev/v1/vulns/{}"


def fixed_versions(advisory: dict) -> list[str]:
    """The releases OSV names as fixing an advisory, for any of its packages."""
    return [
        event["fixed"]
        for affected in advisory.get("affected", [])
        for ranged in affected.get("ranges", [])
        for event in ranged.get("events", [])
        if "fixed" in event
    ]


def fetch(advisory_id: str) -> dict:
    with urllib.request.urlopen(OSV.format(advisory_id), timeout=30) as response:  # noqa: S310 (a fixed https URL)
        return json.load(response)


def check(read: Callable[[str], dict] = fetch) -> list[str]:
    """A line for each advisory passed over that has a fixed release now; none while all still wait for theirs."""
    found = []
    for advisory_id in IGNORED:
        fixed = fixed_versions(read(advisory_id))
        if fixed:
            releases = ", ".join(fixed)
            found.append(
                f"{advisory_id} is fixed in {releases}: bump the package and drop the advisory here ({__file__}): "
                "this ends its passing over in both audits, ci.yml's and the weekly audit.yml's"
            )
    return found


def main(argv: list[str]) -> int:
    if argv[1:] == ["flags"]:
        print(" ".join(f"--ignore-vuln {advisory_id}" for advisory_id in IGNORED))
        return 0
    if argv[1:] == ["check"]:
        found = check()
        for line in found:
            print(line)
        return 1 if found else 0
    print("usage: audit_ignores.py flags|check", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
