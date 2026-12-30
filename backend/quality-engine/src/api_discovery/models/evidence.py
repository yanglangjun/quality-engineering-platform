"""Traceable evidence supporting a discovered API asset."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Evidence:
    source_type: str
    location: str
    extraction_method: str
    line_start: int | None = None
    line_end: int | None = None
    symbol: str | None = None
    excerpt: str | None = None

    def __post_init__(self) -> None:
        if self.line_start is not None and self.line_start < 1:
            raise ValueError("line_start must be >= 1")
        if self.line_end is not None and self.line_end < 1:
            raise ValueError("line_end must be >= 1")
        if self.line_start is not None and self.line_end is not None and self.line_end < self.line_start:
            raise ValueError("line_end must be >= line_start")
