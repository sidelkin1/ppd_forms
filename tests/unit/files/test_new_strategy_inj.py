from collections.abc import Callable

import pytest

from app.infrastructure.files.dao.excel.configs.new_strategy_inj import (
    convert_neighbs_factory,
)


@pytest.fixture
def convert_neighbs() -> Callable[[object], str]:
    return convert_neighbs_factory(",")


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("R1:W1", "R1:W1"),
        ("R1:W1\nR2:W2", "R1,R2:W1,W2"),
        ("R1:W1\r\nR2:W2", "R1,R2:W1,W2"),
        ("R1:W1_x000D_\r\nR2:W2", "R1,R2:W1,W2"),
        ("R1:W1_x000d_\r\nR2:W2", "R1,R2:W1,W2"),
        ("R1:W1_x000A_R2:W2", "R1,R2:W1,W2"),
        ("W1,W2", ":W1,W2"),
    ],
)
def test_convert_neighbs(
    convert_neighbs: Callable[[object], str], raw: str, expected: str
) -> None:
    assert convert_neighbs(raw) == expected
