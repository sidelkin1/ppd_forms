from app.core.services.entrypoints.registry import WorkRegistry

from . import loads, reports, uneft

registry = WorkRegistry()
loads.register(registry)
reports.register(registry)
uneft.register(registry)

__all__ = ["registry"]
