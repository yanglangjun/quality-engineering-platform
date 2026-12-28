"""Adapter protocol. Implementations inspect inputs but must not execute target code."""

from typing import Protocol, runtime_checkable

from api_discovery.models import ApiAsset, ProjectDescriptor


@runtime_checkable
class ApiDiscoveryAdapter(Protocol):
    @property
    def adapter_name(self) -> str:
        ...

    def supports(self, project: ProjectDescriptor) -> bool:
        ...

    def discover(self, project: ProjectDescriptor) -> list[ApiAsset]:
        ...
