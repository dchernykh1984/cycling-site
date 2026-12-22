"""A ride's calories, the first that applies (FR-712-071)."""

from training.calories import calories, keytel_kcal


def test_measured_work_is_the_calories_and_estimated_work_an_estimate():
    assert calories(work_kj=700.4, measured=True) == (700, False)
    assert calories(work_kj=650, measured=False, source_kcal=900) == (650, True)  # the site's own estimate first


def test_a_service_s_own_count_then_the_heart_rate_then_none():
    assert calories(work_kj=None, measured=False, source_kcal=812.6) == (813, False)
    kcal, estimate = calories(work_kj=None, measured=False, avg_hr=140, minutes=60, age=40, male=True, weight_kg=75)
    assert estimate and kcal == round(keytel_kcal(140, 60, 40, True, 75))
    assert calories(work_kj=None, measured=False, avg_hr=140, minutes=60) == (None, False)  # no age, sex or weight


def test_keytel_for_a_man_and_a_woman_never_below_zero():
    assert round(keytel_kcal(140, 60, 40, True, 75)) == 806  # (-55.0969 + 88.326 + 14.91 + 8.068) / 4.184 x 60
    assert round(keytel_kcal(140, 60, 40, False, 60)) == 539
    assert keytel_kcal(40, 60, 10, False, 30) == 0.0
