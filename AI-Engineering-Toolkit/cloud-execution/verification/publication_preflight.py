"""P6-02 B5-A independent-publisher requirements; no live preflight.

The untrusted runner cannot authenticate or publish its own evidence.
Destination, retention, privileges and readback are future owner decisions.
"""

from __future__ import annotations

from dataclasses import dataclass

PUBLICATION_REQUIREMENTS = (
    "owner_approved_destination_and_retention_pinned",
    "independent_publisher_separate_from_untrusted_runner",
    "least_privilege_publisher_credentials_outside_runner",
    "authenticated_task_grant_and_source_revision_provenance",
    "authenticated_runner_identity_and_execution_attribution",
    "raw_artifact_bytes_and_declared_sha256_verified",
    "artifact_manifest_excludes_self_hash",
    "mandatory_mode_specific_artifacts_present",
    "partial_missing_failed_or_timed_out_evidence_explicitly_blocked",
    "secret_and_personal_data_redaction_independently_verified",
    "artifact_destination_privacy_and_access_policy_verified",
    "immutable_or_integrity_checked_retention_evidence",
    "authenticated_durable_github_publication_and_readback",
    "independent_review_and_owner_publication_authorization_current",
)


@dataclass(frozen=True)
class PublicationPreflightRequirements:
    checks: tuple[str, ...] = PUBLICATION_REQUIREMENTS


@dataclass(frozen=True)
class PublicationPreflightDecision:
    status: str = "BLOCKED"
    publication_authorized: bool = False
    provenance_verified: bool = False
    digests_verified: bool = False
    privacy_verified: bool = False
    publisher_isolated: bool = False
    destination_authorized: bool = False
    retention_authorized: bool = False
    readback_verified: bool = False
    reason: str = "independent publisher and owner-authorized destination unavailable"


def assess_publication_preflight(
    manifest: object = None,
    receipt: object = None,
    provenance: object = None,
    privacy: object = None,
    destination: object = None,
    readback: object = None,
) -> PublicationPreflightDecision:
    """No network, filesystem, secrets or caller-evidence promotion."""
    return PublicationPreflightDecision()
