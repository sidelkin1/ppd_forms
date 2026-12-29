import re
from collections.abc import Callable
from typing import Any

import pandas as pd
from openpyxl.utils.escape import unescape

RESERVOIRS_WELLS_SEPARATOR = ":"
NARROW_EXCEL_WIDTH = 71

_pattern = re.compile(
    r"(?P<reservoir>[\w\-+()]*)\s*:(?P<neighbs>.*?)(?=[\w\-+()]*\s*:|$)",
    flags=re.MULTILINE,
)


def convert_neighbs_factory(delimiter: str) -> Callable[[Any], str]:
    def convert_neighbs(input_: Any) -> str:
        input_ = unescape(str(input_)).replace("\r", "")
        if groups := [m.groupdict() for m in _pattern.finditer(input_)]:
            return RESERVOIRS_WELLS_SEPARATOR.join(
                (
                    delimiter.join(group["reservoir"] for group in groups),
                    delimiter.join(group["neighbs"] for group in groups),
                )
            )
        else:
            return f"{RESERVOIRS_WELLS_SEPARATOR}{input_}"

    return convert_neighbs


def wide_excel_options(delimiter: str) -> dict[str, Any]:
    return {
        "converters": {
            1: str,
            6: lambda x: pd.to_datetime(
                x, format=r"%d.%m.%Y", errors="coerce"
            ).date(),
            10: convert_neighbs_factory(delimiter),
        },
        "parse_dates": [4],
        "sheet_name": "Лист1",
        "header": 4,
        "usecols": [2, 4, 9, 17, 52, 72, 77, 79, 83, 84, 110],
        "na_values": "#Н/Д",
    }


narrow_excel_options = {
    "converters": {1: str},
    "parse_dates": [4],
    "sheet_name": "Лист1",
    "header": 4,
    "usecols": [2, 4, 9, 17, 52],
    "na_values": "#Н/Д",
}

wide_column_names = [
    "field",
    "well",
    "reservoir",
    "gtm_description",
    "gtm_date",
    "oil_recovery",
    "effect_end",
    "gtm_group",
    "oil_rate",
    "gtm_problem",
    "neighbs",
]

narrow_column_names = [
    "field",
    "well",
    "reservoir",
    "gtm_description",
    "gtm_date",
]

extra_columns = {
    "oil_recovery": None,
    "effect_end": None,
    "gtm_group": "",
    "oil_rate": None,
    "gtm_problem": "",
    "neighbs": "",
    "reservoir_neighbs": "",
}
