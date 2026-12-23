from app.domain.services.intelligence import session as SE


def test_close_at_the_high_is_near_high():
    assert SE.close_location(110.0, 100.0, 110.0)["label"] == "CLOSE_NEAR_HIGH"


def test_close_at_the_low_is_near_low():
    assert SE.close_location(110.0, 100.0, 100.0)["label"] == "CLOSE_NEAR_LOW"


def test_close_in_the_middle_is_mid_range():
    assert SE.close_location(110.0, 100.0, 105.0)["label"] == "CLOSE_MID_RANGE"


def test_zero_range_has_no_position():
    assert SE.close_location(100.0, 100.0, 100.0)["status"] == "no_range"


def test_breadth_labels():
    assert SE.breadth_share(700, 300)["label"] == "BROAD_ADVANCE"
    assert SE.breadth_share(300, 700)["label"] == "BROAD_DECLINE"
    assert SE.breadth_share(500, 500)["label"] == "MIXED"


def test_opening_gap_reuses_the_gap_rules():
    assert SE.opening_gap(100.0, 101.0)["type"] == "GAP_UP"
    assert SE.opening_gap(100.0, 100.2)["type"] == "FLAT"
