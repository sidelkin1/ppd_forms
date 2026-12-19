from collections import UserDict
from collections.abc import Callable, Iterable
from typing import Any, Protocol


class Handler(Protocol):
    async def __call__(self, response: Any, ctx: dict[str, Any]) -> Any: ...


class WorkRegistry(UserDict[str, Handler]):
    def add(self, route_url: str) -> Callable[[Handler], Handler]:
        def decorator(func: Handler) -> Handler:
            self.data[route_url] = func
            return func

        return decorator

    def add_many(
        self, route_urls: Iterable[str]
    ) -> Callable[[Handler], Handler]:
        routes = tuple(route_urls)

        def decorator(func: Handler) -> Handler:
            for route_url in routes:
                self.data[route_url] = func
            return func

        return decorator
