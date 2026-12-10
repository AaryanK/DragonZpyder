"""Trusted request-level browser identity, without credentials or profile data."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UserPrincipal:
    """Resolved first-party user; not a resource permission or durable grant."""

    subject: str

    @property
    def is_authenticated(self) -> bool:
        """True because only a successful session resolution creates this principal."""
        return True
