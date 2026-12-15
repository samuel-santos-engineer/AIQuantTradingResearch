"""P6-02 B3: bounded, privacy-safe in-memory BLOCKED decision summary.

Evidence provenance here is an *unverified label*, not an authenticated
owner credential, canonical grant digest, readback receipt or publication.
No filesystem writes, imports from B1+B2, networking or upload actions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

_MAX_REASONS = 12
_MAX_REASON_LENGTH = 120
_MAX_LABEL_LENGTH = 64
_ALLOWED_REASON_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -_.,:/"
)
_ALLOWED_LABEL_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
)


@dataclass(frozen=True)
class DecisionRecord:
    record_version: str = "b3-static-1"
    status: str = "BLOCKED"
    dispatch_authorized: bool = False
    reasons: tuple[str, ...] = ("external qualification unavailable",)
    provenance_label: str = "unverified"
    published: bool = False


def _safe_string(value: object, *, length: int, chars: frozenset[str]) -> str | None:
    if (
        type(value) is not str
        or not value
        or len(value) > length
        or any(character not in chars for character in value)
    ):
        return None
    return value


def summarize_blocked_decision(
    reasons: Any = None,
    *,
    provenance_label: object = None,
) -> DecisionRecord:
    """Sanitize bounded labels; never echo unverified input or secrets.

    Unknown provenance, invalid reasons, excessive length or count produce
    fixed diagnostics instead of copying raw untrusted content to the record.
    The function cannot alter the immutable BLOCKED/non-dispatching state.
    """
    safe_reasons: tuple[str, ...] = ("external qualification unavailable",)
    if type(reasons) in (tuple, list) and 0 < len(reasons) <= _MAX_REASONS:
        sanitized = tuple(
            _safe_string(reason, length=_MAX_REASON_LENGTH, chars=_ALLOWED_REASON_CHARS)
            for reason in reasons
        )
        if all(reason is not None for reason in sanitized):
            # The reason vocabulary is deliberately fixed: caller-controlled
            # text must not become an evidence or privacy disclosure channel.
            allowed_reasons = {
                "authority unavailable",
                "cost verification unavailable",
                "registry verification unavailable",
                "replay verification unavailable",
                "independent qualification unavailable",
                "external qualification unavailable",
            }
            if all(reason in allowed_reasons for reason in sanitized):
                safe_reasons = tuple(sanitized)
    label = _safe_string(
        provenance_label, length=_MAX_LABEL_LENGTH, chars=_ALLOWED_LABEL_CHARS
    )
    if label not in ("unverified", "none"):
        label = "unverified"
    return DecisionRecord(
        record_version="b3-static-1",
        status="BLOCKED",
        dispatch_authorized=False,
        reasons=safe_reasons,
        provenance_label=label,
        published=False,
    )
