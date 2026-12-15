"""P6-02 B5-A unconditional publication BLOCKED placeholder.

No publisher, GitHub writer, network client, credentials, artifact I/O,
task execution or imports from unmerged P6-02A/B/B3/B4 implementations.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PublicationDecision:
    status: str = "BLOCKED"
    publication_authorized: bool = False
    publication_started: bool = False
    publication_succeeded: bool = False
    readback_verified: bool = False
    reason: str = "independent authenticated publication controls unavailable"


def evaluate_publication(
    manifest: object = None,
    receipt: object = None,
    preflight: object = None,
    *,
    owner_publication_authority: object = None,
    external_publisher: object = None,
) -> PublicationDecision:
    """Unconditionally BLOCKED regardless of forged or positive caller inputs."""
    return PublicationDecision()
