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
    """Attempt static verification; always BLOCK dispatch pending external B3/B4.

    No task commands, network requests, workflow calls, billing, credential
    access, registry discovery or durable ledger writes are performed here.
    """
    contract_ok = grant_ok = registries_ok = False
    try:
        task = validate_task(
            raw_task, pinned_schema_bytes=pinned_schema_bytes,
            pinned_schema_sha256=pinned_schema_sha256,
            draft202012_validator=draft202012_validator,
        )
        contract_ok = True
        grant = verify_grant(
            task, authenticated_comment=authenticated_comment,
            pinned_owner_login=pinned_owner_login, trusted_now=trusted_now,
            fixed_revocation_registry_ref=fixed_revocation_registry_ref,
        )
        grant_ok = True
        verify_registries(
            task, command_registry_bytes=command_registry_bytes,
            independently_pinned_command_sha256=independently_pinned_command_sha256,
            protected_paths_bytes=protected_paths_bytes,
            independently_pinned_protected_sha256=independently_pinned_protected_sha256,
        )
        registries_ok = True
        require_external_state(
            grant, task, revocation_reader=revocation_reader,
            replay_ledger=replay_ledger,
            independently_pinned_registry_revision=independently_pinned_registry_revision,
        )
    except VerificationError as exc:
        return VerificationDecision(
            "BLOCKED", (str(exc),), contract_ok, grant_ok, registries_ok, False
        )
    except Exception:
        return VerificationDecision(
            "BLOCKED", ("unverified or inconsistent external verification state",),
            contract_ok, grant_ok, registries_ok, False,
        )
    return VerificationDecision(
        "BLOCKED", ("B3 cost/dispatch controller and B4 runtime not qualified",),
        contract_ok, grant_ok, registries_ok, False,
    )
