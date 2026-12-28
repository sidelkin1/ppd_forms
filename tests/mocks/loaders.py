from typing import Any


class SpyLoaderMock:
    """Шпион-загрузчик для проверки вызовов ``refresh`` и ``reload``."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def refresh(self, **params: Any) -> None:
        self.calls.append(("refresh", params))

    async def reload(self, **params: Any) -> None:
        self.calls.append(("reload", params))


class SourceDaoMock:
    """Минимальный источник данных для тестов загрузчиков и инициализаторов."""

    def __init__(self, items: list[str]) -> None:
        self._items = items
        self.params: dict[str, Any] | None = None

    async def get_all(self) -> list[str]:
        return list(self._items)

    async def get_by_params(self, **params: Any) -> list[str]:
        self.params = params
        return list(self._items)


class DestDaoMock:
    """Минимальный приёмник данных с журналом вызовов операций записи."""

    def __init__(self, *, empty: bool = True) -> None:
        self._empty = empty
        self.events: list[tuple[str, Any]] = []

    async def is_empty(self) -> bool:
        return self._empty

    async def insert(self, objs: list[Any]) -> None:
        self.events.append(("insert", objs))

    async def refresh(self, objs: list[Any]) -> None:
        self.events.append(("refresh", objs))

    async def reload(self, objs: list[Any]) -> None:
        self.events.append(("reload", objs))

    async def commit(self) -> None:
        self.events.append(("commit", None))
