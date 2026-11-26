from app.weather_codes import describe, is_snow


def test_known_codes():
    assert describe(0) == ("Jasno", "ph-sun")
    assert describe(3) == ("Zataženo", "ph-cloud")
    assert describe(61)[1] == "ph-cloud-rain"
    assert describe(73)[1] == "ph-cloud-snow"
    assert describe(95)[1] == "ph-cloud-lightning"


def test_unknown_code_has_fallback():
    assert describe(1234) == ("Neznámý stav", "ph-cloud")


def test_snow_codes():
    assert all(is_snow(c) for c in (71, 73, 75, 77, 85, 86))
    assert not any(is_snow(c) for c in (0, 3, 61, 80, 95))
