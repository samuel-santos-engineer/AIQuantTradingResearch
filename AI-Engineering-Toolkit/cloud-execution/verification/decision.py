"""Non-dispatching P6-02B B1+B2 static verification decision aggregator."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

from .contract_verifier import VerificationError, validate_task
from .grant_verifier import verify_grant
from .registry_verifier import verify_registries
from .replay_verifier import require_external_state


@dataclass(frozen=True)
class VerificationDecision:
    status: str
    reasons: tuple[str, ...]
    static_contract_checked: bool = False
    static_grant_checked: bool = False
    static_registries_checked: bool = False
    # The three 'static_*_checked' flags remain False until independently
    # authenticated schema/owner/registry provenance is actually implemented.
    # These provisional flags report only local checks on supplied inputs.
    provisional_contract_precheck: bool = False
    provisional_grant_snapshot_comparison: bool = False
    provisional_requested_registry_digest_shape: bool = False
    dispatch_authorized: bool = False


def assess(
    raw_task: bytes | str,
    *,
    pinned_schema_bytes: bytes | None = None,
    pinned_schema_sha256: str | None = None,
    draft202012_validator: Any = None,
    authenticated_comment: Mapping[str, Any] | None = None,
    pinned_owner_login: str | None = None,
    trusted_now: datetime | None = None,
    fixed_revocation_registry_ref: str | None = None,
    command_registry_bytes: bytes | None = None,
    independently_pinned_command_sha256: str | None = None,
    protected_paths_bytes: bytes | None = None,
    independently_pinned_protected_sha256: str | None = None,
    revocation_reader: Any = None,
    replay_ledger: Any = None,
    independently_pinned_registry_revision: str | None = None,
) -> VerificationDecision:
    """Aggregate PROVISIONAL local checks; never claim trusted verification.

    A caller-controlled validator with a no-op `validate` cannot establish
    Draft 2020-12 qualification, schema binding or a verified contract stage.
    Caller-supplied GitHub snapshots and registry pins are not self-authenticating.
    Only provisional flags can become True; all verified flags remain False.
    No task commands, network, billing, ledger or dispatch operations occur.
    """
    contract_precheck = grant_compared = requested_shape = False
    try:
        task = validate_task(
            raw_task, pinned_schema_bytes=pinned_schema_bytes,
            pinned_schema_sha256=pinned_schema_sha256,
            draft202012_validator=draft202012_validator,
        )
        contract_precheck = True
        grant = verify_grant(
            task, authenticated_comment=authenticated_comment,
            pinned_owner_login=pinned_owner_login, trusted_now=trusted_now,
            fixed_revocation_registry_ref=fixed_revocation_registry_ref,
        )
        grant_compared = True
        verify_registries(
            task, command_registry_bytes=command_registry_bytes,
            independently_pinned_command_sha256=independently_pinned_command_sha256,
            protected_paths_bytes=protected_paths_bytes,
            independently_pinned_protected_sha256=independently_pinned_protected_sha256,
        )
        requested_shape = True
        require_external_state(
            grant, task, revocation_reader=revocation_reader,
            replay_ledger=replay_ledger,
            independently_pinned_registry_revision=independently_pinned_registry_revision,
        )
    except VerificationError as exc:
        return VerificationDecision(
            status="BLOCKED", reasons=(str(exc),),
            provisional_contract_precheck=contract_precheck,
            provisional_grant_snapshot_comparison=grant_compared,
            provisional_requested_registry_digest_shape=requested_shape,
            dispatch_authorized=False,
        )
    except Exception:
        return VerificationDecision(
            status="BLOCKED",
            reasons=("unverified or inconsistent external verification state",),
            provisional_contract_precheck=contract_precheck,
            provisional_grant_snapshot_comparison=grant_compared,
            provisional_requested_registry_digest_shape=requested_shape,
            dispatch_authorized=False,
        )
    return VerificationDecision(
        status="BLOCKED",
        reasons=("B3 cost/dispatch controller and B4 runtime not qualified",),
        provisional_contract_precheck=contract_precheck,
        provisional_grant_snapshot_comparison=grant_compared,
        provisional_requested_registry_digest_shape=requested_shape,
        dispatch_authorized=False,
    )
