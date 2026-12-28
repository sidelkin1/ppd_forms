from app.infrastructure.db.mappers import WellMapper

excel_options = {
    "converters": {
        "Скважина №": lambda s: _WELL_NO_BRANCH[str(s)],
        "Работающее окружение скважины (области Вороного)": str,
    },
    "sheet_name": 0,
    "usecols": [
        "Месторождение",
        "Объект",
        "Скважина №",
        "Работающее окружение скважины (области Вороного)",
    ],
}

column_names = ["field", "reservoir", "well", "neighbs"]

_WELL_NO_BRANCH: WellMapper = WellMapper(
    del_branch=True, split=False, cached=False
)
