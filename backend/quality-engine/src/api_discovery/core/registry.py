"""In-memory adapter registry."""

from api_discovery.core.adapter import ApiDiscoveryAdapter
from api_discovery.core.exceptions import DuplicateAdapterError


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, ApiDiscoveryAdapter] = {}

    def register(self, adapter: ApiDiscoveryAdapter) -> None:
        name = adapter.adapter_name.strip()
        if not name:
            raise ValueError("adapter_name must not be empty")
        if name in self._adapters:
            raise DuplicateAdapterError(f"Adapter already registered: {name}")
        self._adapters[name] = adapter

    def get(self, name: str) -> ApiDiscoveryAdapter:
        return self._adapters[name]

    def all(self) -> tuple[ApiDiscoveryAdapter, ...]:
        return tuple(self._adapters.values())

    def find_supporting(self, project) -> tuple[ApiDiscoveryAdapter, ...]:
        return tuple(adapter for adapter in self._adapters.values() if adapter.supports(project))
