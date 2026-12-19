from collections import UserDict
from collections.abc import Callable, Iterable
from typing import Any, Protocol, TypeVar


class Handler(Protocol):
    async def __call__(self, response: Any, ctx: dict[str, Any]) -> Any: ...


H = TypeVar("H", bound=Handler)


class WorkRegistry(UserDict[str, Handler]):
    def _register(self, route_url: str, func: Handler) -> None:
        if route_url in self.data:
            raise ValueError(f"Route already registered: {route_url}")
        self.data[route_url] = func

    def add(self, route_url: str) -> Callable[[H], H]:
        def decorator(func: H) -> H:
            self._register(route_url, func)
            return func

        return decorator

    def add_many(self, route_urls: Iterable[str]) -> Callable[[H], H]:
        routes = tuple(route_urls)

        def decorator(func: H) -> H:
            for route_url in routes:
                self._register(route_url, func)
            return func

        return decorator
