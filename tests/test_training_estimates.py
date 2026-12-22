"""The rules FTP and the threshold heart rate are worked out by (FR-712-031, FR-712-040..043)."""

from training import estimates as rules
from training.models import FtpTestRule


def _curve(cp, w_prime):
    return [(t, cp + w_prime / t) for t in rules.CP_SECONDS]


def test_the_critical_power_fit_finds_cp_and_w_prime_of_a_true_curve():
    cp, w_prime, r2 = rules.fit_critical_power(_curve(250, 20000))
    assert round(cp) == 250 and round(w_prime) == 20000 and r2 > 0.999
    assert rules.fit_critical_power([(180, 300), (300, 280)]) is None  # fewer than three lengths


def test_a_fit_stands_only_with_a_w_prime_of_a_body_s_size_and_a_close_curve():
    assert rules.plausible(20000, 0.99, 75) and not rules.plausible(20000, 0.94, 75)
    assert rules.plausible(3000, 0.99, 25)  # a 25 kg child's W' of 3 kJ
    assert not rules.plausible(3000, 0.99, 75) and not rules.plausible(70000, 0.99, None)


def test_a_hard_ride_reaches_85_percent_for_20_minutes_or_the_ftp_for_5():
    assert rules.is_hard({1200: 213, 300: 200}, 250) and rules.is_hard({1200: None, 300: 250}, 250)
    assert not rules.is_hard({1200: 210, 300: 240}, 250)


def test_the_tests_rules():
    peaks = {60: 400, 480: 280, 1200: 260}
    assert rules.test_result(FtpTestRule.RAMP, peaks) == 300
    assert rules.test_result(FtpTestRule.TWO_BY_EIGHT, peaks) == 252
    assert rules.test_result(FtpTestRule.TWENTY, peaks) == 247
    assert rules.test_result(FtpTestRule.NONE, peaks) is None and rules.test_result(FtpTestRule.RAMP, {}) is None


def test_the_threshold_heart_rate_and_its_zones_meet_without_gaps():
    assert rules.threshold_hr(230, 170, 250) == 162 and rules.threshold_hr(200, 170, 250) is None
    zones = rules.hr_zones(162)
    assert zones[0] == (None, 110) and zones[-1] == (172, None)
    assert all(zones[i][1] == zones[i + 1][0] for i in range(4))


def test_a_value_is_proposed_when_it_moves_more_than_one_percent():
    assert rules.worth_proposing(253, 250) and not rules.worth_proposing(252, 250) and rules.worth_proposing(200, None)
