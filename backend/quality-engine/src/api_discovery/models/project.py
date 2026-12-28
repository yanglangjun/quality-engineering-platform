"""Technology-neutral description of a project to inspect."""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ProjectDescriptor:
    project_id: str
    name: str
    source_path: Path
    language: str | None = None
    framework: str | None = None
    framework_version: str | None = None
    source_revision: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.project_id.strip():
            raise ValueError("project_id must not be empty")
        if not self.name.strip():
            raise ValueError("name must not be empty")
        object.__setattr__(self, "source_path", Path(self.source_path))
