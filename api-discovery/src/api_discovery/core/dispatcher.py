"""Select and invoke a discovery adapter for a project."""

from uuid import uuid4

from api_discovery.core.exceptions import UnsupportedProjectError
from api_discovery.core.registry import AdapterRegistry
from api_discovery.models import DiscoveryResult, ProjectDescriptor


class DiscoveryDispatcher:
    def __init__(self, registry: AdapterRegistry) -> None:
        self._registry = registry

    def discover(self, project: ProjectDescriptor) -> DiscoveryResult:
        matches = self._registry.find_supporting(project)
        if not matches:
            raise UnsupportedProjectError(
                f"No adapter supports language={project.language!r}, framework={project.framework!r}"
            )
        if len(matches) > 1:
            names = ", ".join(adapter.adapter_name for adapter in matches)
            raise UnsupportedProjectError(f"Multiple adapters support this project: {names}")

        adapter = matches[0]
        result = DiscoveryResult(str(uuid4()), project.project_id, adapter.adapter_name)
        try:
            result.assets.extend(adapter.discover(project))
        except Exception as exc:
            result.errors.append(f"{type(exc).__name__}: {exc}")
        result.finish()
        return result
