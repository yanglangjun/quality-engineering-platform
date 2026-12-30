"""Domain exceptions for API discovery."""


class DiscoveryError(Exception):
    """Base exception for discovery failures."""


class UnsupportedProjectError(DiscoveryError):
    """Raised when no registered adapter supports the project."""


class DuplicateAdapterError(DiscoveryError):
    """Raised when an adapter name is registered more than once."""
