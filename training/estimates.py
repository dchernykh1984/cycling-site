"""FTP and threshold heart rate worked out from rides (FR-712-040..043, specs/712-training/plan.md, Algorithms).

The rules here are pure: the critical power fit of the best efforts, the FTP tests' rules, a hard ride, the threshold
heart rate and its zones. ``training.ftp`` applies them to a member's rides and keeps the values.
"""

from __future__ import annotations

from .models import FtpTestRule

#: The lengths the critical power fit reads, seconds: 3 to 20 minutes of the peaks every ride keeps
CP_SECONDS = (180, 240, 300, 480, 600, 900, 1200)
#: The days of efforts a fit reads
WINDOW_DAYS = 90
#: A hard ride: its best 20 minutes reach 85% of the reference FTP, or its best 5 minutes reach it
HARD_20_MIN = 0.85
HARD_5_MIN = 1.0
#: A plausible W', in joules per kilogram of the logged weight -- a light child's few kJ, an adult's tens -- and with no
#: weight logged, in joules
W_PRIME_PER_KG = (80, 800)
W_PRIME_NO_WEIGHT = (2000, 60000)
#: The least coefficient of determination a fit may have
MIN_R2 = 0.95
#: How far from the reference a new value must be to be proposed
PROPOSE_OVER = 0.01
#: The threshold heart rate: this share of the mean heart rate over the best 20 minutes of power, when those 20
#: minutes reach LTHR_HARD of the reference FTP (research R2)
LTHR_FACTOR = 0.95
LTHR_HARD = 0.9
#: Coggan's five heart rate zones by share of the threshold heart rate, each bound the next zone's start
ZONE_BOUNDS = (0.68, 0.84, 0.95, 1.06)
#: Each test's peak, in seconds, and the share of it that is the FTP (FR-712-031)
TEST_RULES: dict[str, tuple[int, float]] = {
    FtpTestRule.RAMP: (60, 0.75),
    FtpTestRule.TWENTY: (1200, 0.95),
    FtpTestRule.TWO_BY_EIGHT: (480, 0.90),
}


def fit_critical_power(points: list[tuple[int, float]]) -> tuple[float, float, float] | None:
    """Least squares of P = W'/t + CP over x = 1/t: (CP in watts, W' in joules, the coefficient of determination), or
    None with fewer than three lengths."""
    if len({t for t, _ in points}) < 3:
        return None
    xs, ys = [1 / t for t, _ in points], [p for _, p in points]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / sxx
    intercept = my - slope * mx
    total = sum((y - my) ** 2 for y in ys)
    residual = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys, strict=True))
    r2 = 1.0 if total == 0 else 1 - residual / total
    return intercept, slope, r2


def plausible(w_prime_j: float, r2: float, weight_kg: float | None) -> bool:
    """Whether a fit may stand: its W' within the bounds by body weight and its curve fitting its points."""
    low, high = (b * weight_kg for b in W_PRIME_PER_KG) if weight_kg else W_PRIME_NO_WEIGHT
    return low <= w_prime_j <= high and r2 >= MIN_R2


def is_hard(peaks: dict[int, int | None], reference: int) -> bool:
    """A hard ride against the reference FTP: its best 20 minutes reach 85% of it, or its best 5 minutes reach it."""
    p20, p5 = peaks.get(1200), peaks.get(300)
    return bool((p20 and p20 >= HARD_20_MIN * reference) or (p5 and p5 >= HARD_5_MIN * reference))


def test_result(rule: str, peaks: dict[int, int | None]) -> int | None:
    """The FTP a test's ride gives by its rule, from its own peaks; None without the peak the rule reads."""
    if rule not in TEST_RULES:
        return None
    seconds, share = TEST_RULES[rule]
    peak = peaks.get(seconds)
    return round(peak * share) if peak else None


def threshold_hr(peak_20m_w: int | None, peak_20m_hr: int | None, reference: int | None) -> int | None:
    """The threshold heart rate a hard ride gives, or None when its 20 minutes were not hard enough or had no pulse."""
    if not (peak_20m_w and peak_20m_hr and reference) or peak_20m_w < LTHR_HARD * reference:
        return None
    return round(peak_20m_hr * LTHR_FACTOR)


def hr_zones(lthr: int) -> list[tuple[int | None, int | None]]:
    """The five zones' beats per minute, each from its start up to the next one's (the last open)."""
    starts = [None, *(round(lthr * b) for b in ZONE_BOUNDS)]
    return [(start, starts[i + 1] if i + 1 < len(starts) else None) for i, start in enumerate(starts)]


def worth_proposing(new: int, reference: int | None) -> bool:
    """Whether a new value is far enough from the reference to be proposed (1%); with no reference, always."""
    return reference is None or abs(new - reference) / reference > PROPOSE_OVER
