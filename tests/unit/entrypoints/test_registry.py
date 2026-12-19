import pytest

from app.core.models.enums import (
    ExcelTableName,
    LoadMode,
    LossMode,
    OfmTableName,
    ReportName,
    UneftAssets,
    UtilsTableName,
)
from app.core.services.entrypoints.handlers import registry
from app.core.services.entrypoints.registry import WorkRegistry

_EXPECTED_ROUTES = frozenset(
    {
        "database:profile:refresh",
        "database:report:refresh",
        "database:report:reload",
        "excel:gdis:refresh",
        "excel:gdis:reload",
        "excel:inj_db:refresh",
        "excel:inj_db:reload",
        "excel:neighbs:refresh",
        "excel:neighbs:reload",
        "excel:ns_oil:refresh",
        "excel:ns_oil:reload",
        "excel:ns_ppd:refresh",
        "excel:ns_ppd:reload",
        "report:compensation",
        "report:fnv",
        "report:inj_loss:first_rate",
        "report:inj_loss:max_rate",
        "report:isobar",
        "report:matbal",
        "report:matrix",
        "report:mmb",
        "report:oil_loss:first_rate",
        "report:oil_loss:max_rate",
        "report:opp_per_year",
        "report:owc_resp",
        "report:profile",
        "report:prolong",
        "report:well_test",
        "uneft:fields",
        "uneft:reservoirs",
        "uneft:wells",
        "utils:field:refresh",
        "utils:field:reload",
        "utils:gtm:refresh",
        "utils:gtm:reload",
        "utils:layer:refresh",
        "utils:layer:reload",
        "utils:reservoir:refresh",
        "utils:reservoir:reload",
    }
)

_EXCLUDED_ROUTES = frozenset({"database:profile:reload"})


def test_registry_matches_snapshot() -> None:
    assert len(registry) == 39
    assert frozenset(registry.keys()) == _EXPECTED_ROUTES


def test_registry_covers_all_valid_enum_routes() -> None:
    excel = {
        f"excel:{table.value}:{mode.value}"
        for table in ExcelTableName
        for mode in LoadMode
    }
    database = {
        f"database:{table.value}:{mode.value}"
        for table in OfmTableName
        for mode in LoadMode
    } - _EXCLUDED_ROUTES
    utils = {
        f"utils:{table.value}:{mode.value}"
        for table in UtilsTableName
        for mode in LoadMode
    }
    uneft = {f"uneft:{asset.value}" for asset in UneftAssets}
    reports: set[str] = set()
    for name in ReportName:
        if name in (ReportName.inj_loss, ReportName.oil_loss):
            reports.update(
                f"report:{name.value}:{mode.value}" for mode in LossMode
            )
        else:
            reports.add(f"report:{name.value}")

    expected = excel | database | utils | uneft | reports
    assert frozenset(registry.keys()) == expected


def test_registry_rejects_duplicate_routes() -> None:
    reg = WorkRegistry()

    async def handler(response, ctx) -> None:
        return None

    reg.add("report:profile")(handler)

    with pytest.raises(ValueError, match="report:profile"):
        reg.add("report:profile")(handler)

    with pytest.raises(ValueError, match="report:profile"):
        reg.add_many(("report:fnv", "report:profile"))(handler)
