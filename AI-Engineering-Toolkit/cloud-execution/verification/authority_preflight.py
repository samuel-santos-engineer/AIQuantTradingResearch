"""P6-02 B3: external authority evidence requirements, not authentication.

Static inspection of a bounded evidence summary is never proof of GitHub API
transport, current owner identity, unedited grants, revocation or replay.
Independent operational qualification is separately authorized and absent.
This file performs no imports from unmerged B1+B2 and no I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

_SHA40 = "0123456789abcdef"
_SHA64 = _SHA40


@dataclass(frozen=True)
class AuthorityRequirements:
    """Required evidence labels; no token, grant, URL or registry is trusted."""

    checks: tuple[str, ...] = (
        "pinned_contract_schema_and_dialect_attested",
        "owner_identity_independently_authenticated",
        "current_owner_grant_comment_authenticated",
        "grant_exact_task_and_source_sha_bound",
        "grant_exact_workflow_revision_bound",
        "grant_canonical_digest_independently_verified",
        "grant_scope_expiry_and_revision_current",
        "grant_revocation_registry_independently_pinned",
        "revocation_current_state_independently_authenticated",
        "atomic_durable_replay_claim_verified",
        "protected_paths_and_commands_independently_pinned",
        "runner_isolation_and_credentials_controls_qualified",
    )


@dataclass(frozen=True)
class AuthorityPreflight:
    status: str
    reasons: tuple[str, ...]
    independently_qualified: bool = False
    dispatch_authorized: bool = False


def inspect_authority_requirements(
    evidence: Mapping[str, object] | None = None,
    *,
    expected_source_sha: str | None = None,
    expected_workflow_sha: str | None = None,
) -> AuthorityPreflight:
    """Report requirements without consuming evidence as a trust anchor.

    A claimed owner login, grant URL, positive boolean, digest, or supplied
    snapshot is self-asserted here: none can complete authentication.
    Source/workflow strings are shape hints, not independently pinned refs.
    Never return an approval even when all declarations appear present.
    """
    reasons = ["independent owner grant, revision and freshness unverified"]
    if type(expected_source_sha) is not str or (
        len(expected_source_sha) != 40
        or any(character not in _SHA40 for character in expected_source_sha)
    ):
        reasons.append("exact source SHA not established")
    if type(expected_workflow_sha) is not str or (
        len(expected_workflow_sha) != 40
        or any(character not in _SHA40 for character in expected_workflow_sha)
    ):
        reasons.append("exact workflow revision not established")

    # Deliberately never read arbitrary evidence keys or contents, avoiding
    # accidental promotion of caller-controlled inputs to verified authority.
    # The authoritative registry, revocation and replay layer is absent.
    return AuthorityPreflight(
        status="BLOCKED",
        reasons=tuple(reasons),
        independently_qualified=False,
        dispatch_authorized=False,
    )
