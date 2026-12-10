from enum import Enum


class WellTest(str, Enum):
    static_level = "static_level"
    pressure = "pressure"
    complex = "complex"


# Единый источник правды для отображаемых названий вида
# исследования. Латинские ``H`` (``U+0048``) и ``P`` (``U+0050``).
WELL_TEST_NAMES: dict[WellTest, str] = {
    WellTest.static_level: "Hст",
    WellTest.pressure: "Pпл",
    WellTest.complex: "ГДИС",
}

# Единый источник правды для цели исследования: латинская ``P``.
WELL_TEST_PURPOSES: dict[WellTest, str] = {
    WellTest.static_level: "Pпл",
    WellTest.pressure: "Pпл",
    WellTest.complex: "Pпл + ФЕС пласта",
}
