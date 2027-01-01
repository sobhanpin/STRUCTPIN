"""Neutral domain exceptions shared across services and infrastructure."""


class RegistryError(ValueError):
    """Invalid or unavailable registry data."""


class NotVerified(RuntimeError):
    """Unverified data or editions cannot be used for calculation."""
