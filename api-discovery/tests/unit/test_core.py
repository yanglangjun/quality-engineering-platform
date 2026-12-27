from pathlib import Path

import pytest

from api_discovery.core.dispatcher import DiscoveryDispatcher
from api_discovery.core.exceptions import DuplicateAdapterError, UnsupportedProjectError
from api_discovery.core.registry import AdapterRegistry
from api_discovery.models import ApiAsset, ApiEndpoint, ApiOperation, ApiSource, ProjectDescriptor


class FakeAdapter:
    adapter_name = "fake-source"

    def supports(self, project):
        return project.language == "fake"

    def discover(self, project):
        return [ApiAsset(
            api_id="fake:GET:/health",
            project_id=project.project_id,
            endpoint=ApiEndpoint("/health", ("GET",)),
            operation=ApiOperation("health"),
            source=ApiSource("fake", "fake-framework", self.adapter_name),
        )]


def test_registry_rejects_duplicate_adapter_names():
    registry = AdapterRegistry()
    registry.register(FakeAdapter())
    with pytest.raises(DuplicateAdapterError):
        registry.register(FakeAdapter())


def test_dispatcher_routes_to_supporting_adapter():
    registry = AdapterRegistry()
    registry.register(FakeAdapter())
    project = ProjectDescriptor("demo", "Demo", Path("."), language="fake")
    result = DiscoveryDispatcher(registry).discover(project)
    assert result.status.value == "completed"
    assert len(result.assets) == 1
    assert result.assets[0].endpoint.path == "/health"


def test_dispatcher_reports_unsupported_project():
    dispatcher = DiscoveryDispatcher(AdapterRegistry())
    project = ProjectDescriptor("demo", "Demo", Path("."), language="unknown")
    with pytest.raises(UnsupportedProjectError):
        dispatcher.discover(project)


def test_endpoint_normalizes_methods_and_requires_absolute_path():
    endpoint = ApiEndpoint("/items", ("get", "GET"))
    assert endpoint.http_methods == ("GET",)
    with pytest.raises(ValueError):
        ApiEndpoint("items", ("GET",))
