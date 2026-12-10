"""Разворачивание ошибок задания в читаемое сообщение."""

from app.infrastructure.redis.dao.arq import _error_message


def test_error_message_plain_exception() -> None:
    assert _error_message(ValueError("нет данных")) == "нет данных"


def test_error_message_flattens_nested_exception_groups() -> None:
    """Вложенные TaskGroup не прячут настоящую причину ошибки.

    Задача воркера ``create_owc_resp_report`` вызывает сервис
    ``owc_resp_report``, который запускает генерацию в ``TaskGroup``
    поверх внутренних ``TaskGroup`` в ``generate_owc_resp_files`` и
    ``WellTestHistoryReporter.read_all``, поэтому arq получает
    ``ExceptionGroup`` внутри ``ExceptionGroup``.
    """
    inner = ExceptionGroup("inner", [ValueError("нет данных")])
    outer = ExceptionGroup("outer", [inner])

    assert _error_message(outer) == "нет данных"


def test_error_message_joins_multiple_errors() -> None:
    group = ExceptionGroup("group", [ValueError("a"), TypeError("b")])

    assert _error_message(group) == "a; b"
