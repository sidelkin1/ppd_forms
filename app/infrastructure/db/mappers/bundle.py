import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.models.dto import RegexReplaceDB, SimpleReplaceDB
from app.infrastructure.db.mappers.base import BaseMapper, SplitMode
from app.infrastructure.db.mappers.layer import LayerMapper
from app.infrastructure.db.mappers.regex import RegexMapper
from app.infrastructure.db.mappers.simple import ReplaceDict, SimpleMapper
from app.infrastructure.db.mappers.well import WellMapper
from app.infrastructure.db.mappers.well_test_layer import WellTestLayerMapper


def _compile_regex(
    rows: Sequence[RegexReplaceDB],
) -> tuple[ReplaceDict, re.Pattern[str] | None]:
    if not rows:
        return {}, None
    patterns_by_group: dict[str, list[str]] = {}
    replace: ReplaceDict = {}
    for dto in rows:
        entry = (dto.replace, dto.order or BaseMapper.NULL_ORDER)
        if dto.group in replace:
            if replace[dto.group] != entry:
                raise ValueError(
                    f"Конфликт правил для группы {dto.group!r}: "
                    f"{replace[dto.group]} != {entry}"
                )
        else:
            replace[dto.group] = entry
        patterns_by_group.setdefault(dto.group, []).append(dto.pattern)
    pattern = re.compile(
        "|".join(
            f"(?P<{group}>{'|'.join(patterns)})"
            for group, patterns in patterns_by_group.items()
        ),
        flags=re.IGNORECASE,
    )
    return replace, pattern


def _build_simple_replace(rows: Sequence[SimpleReplaceDB]) -> ReplaceDict:
    return {
        dto.group: (dto.replace, dto.order or BaseMapper.NULL_ORDER)
        for dto in rows
    }


@dataclass(frozen=True, slots=True)
class ReplaceMappers:
    """Неизменяемый снимок всех мапперов на время одной задачи/загрузки."""

    field: RegexMapper
    reservoir: RegexMapper
    multi_reservoir: RegexMapper
    multi_split_reservoir: RegexMapper
    layer: LayerMapper
    multi_layer: LayerMapper
    gtm: SimpleMapper
    well: WellMapper
    well_no_branch: WellMapper
    multi_well: WellMapper
    multi_well_no_branch: WellMapper
    well_test_multi_layer: WellTestLayerMapper

    @classmethod
    def build(
        cls,
        *,
        field_rows: Sequence[RegexReplaceDB],
        reservoir_rows: Sequence[RegexReplaceDB],
        layer_rows: Sequence[SimpleReplaceDB],
        gtm_rows: Sequence[SimpleReplaceDB],
        delimiter: str = ",",
    ) -> "ReplaceMappers":
        field_replace, field_pattern = _compile_regex(field_rows)
        res_replace, res_pattern = _compile_regex(reservoir_rows)
        layer_replace = _build_simple_replace(layer_rows)
        gtm_replace = _build_simple_replace(gtm_rows)

        return cls(
            field=RegexMapper(
                split=False,
                delimiter=delimiter,
                replace=dict(field_replace),
                pattern=field_pattern,
            ),
            reservoir=RegexMapper(
                split=False,
                delimiter=delimiter,
                replace=dict(res_replace),
                pattern=res_pattern,
            ),
            multi_reservoir=RegexMapper(
                sort=True,
                unique=True,
                delimiter=delimiter,
                replace=dict(res_replace),
                pattern=res_pattern,
            ),
            multi_split_reservoir=RegexMapper(
                sort=True,
                unique=True,
                delimiter=delimiter,
                split_mode=SplitMode.split_in,
                replace=dict(res_replace),
                pattern=res_pattern,
            ),
            # Отдельные копии словаря: LayerMapper.prepare_replace мутирует
            # переданный replace на месте.
            layer=LayerMapper(
                split=False,
                delimiter=delimiter,
                replace=dict(layer_replace),
            ),
            multi_layer=LayerMapper(
                sort=True,
                delimiter=delimiter,
                replace=dict(layer_replace),
            ),
            gtm=SimpleMapper(
                split=False,
                delimiter=delimiter,
                replace=gtm_replace,
            ),
            well=WellMapper(split=False, delimiter=delimiter),
            well_no_branch=WellMapper(
                del_branch=True, split=False, delimiter=delimiter
            ),
            multi_well=WellMapper(unique=True, delimiter=delimiter),
            multi_well_no_branch=WellMapper(
                unique=True, del_branch=True, delimiter=delimiter
            ),
            well_test_multi_layer=WellTestLayerMapper(
                unique=True,
                delimiter=delimiter,
                split_mode=SplitMode.split_in,
            ),
        )

    @classmethod
    def empty(cls, delimiter: str = ",") -> "ReplaceMappers":
        return cls.build(
            field_rows=(),
            reservoir_rows=(),
            layer_rows=(),
            gtm_rows=(),
            delimiter=delimiter,
        )
