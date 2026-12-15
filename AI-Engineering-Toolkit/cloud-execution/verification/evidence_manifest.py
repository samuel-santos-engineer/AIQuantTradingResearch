"""P6-02 B5-A static artifact-manifest contract; no hashing or I/O.

Manifest declarations are untrusted until an independent publisher checks
actual bytes, provenance and every binding. Never hash the manifest itself.
"""

from __future__ import annotations

from dataclasses import dataclass

RECEIPT_NAME = "execution-receipt.json"
VALIDATION_NAME = "validation-results.json"
MANIFEST_NAME = "artifact-manifest.json"
PATCH_NAME = "changes.patch"
READ_ONLY_ARTIFACTS = (RECEIPT_NAME, VALIDATION_NAME, MANIFEST_NAME)
SYNTHETIC_PATCH_ARTIFACTS = READ_ONLY_ARTIFACTS + (PATCH_NAME,)
_HEX = frozenset("0123456789abcdef")
# Fixed reason codes only: never accept caller-authored diagnostics or secrets.
_INCOMPLETE_REASONS = frozenset((
    "missing-artifacts", "execution-failed", "execution-timed-out",
    "execution-cancelled", "execution-blocked", "validation-incomplete",
    "artifact-unavailable",
))


@dataclass(frozen=True)
class ArtifactDeclaration:
    name: str
    byte_count: int
    sha256: str


@dataclass(frozen=True)
class EvidenceManifest:
    manifest_version: str
    task_id: str
    grant_id: str
    grant_revision: int
    grant_sha256: str
    source_sha: str
    execution_mode: str
    artifacts: tuple[ArtifactDeclaration, ...]
    incomplete: bool
    missing_artifacts: tuple[str, ...]
    incomplete_reason: str


@dataclass(frozen=True)
class ManifestInspection:
    status: str = "BLOCKED"
    publication_authorized: bool = False
    declarations_bounded: bool = False
    reason: str = "independent artifact-byte and provenance checks unavailable"


def _sha256_shape(value: object) -> bool:
    return type(value) is str and len(value) == 64 and all(c in _HEX for c in value)


def _source_shape(value: object) -> bool:
    return type(value) is str and len(value) == 40 and all(c in _HEX for c in value)


def inspect_manifest(value: object) -> ManifestInspection:
    """Bound declarations without validating bytes or granting publication."""
    if type(value) is not EvidenceManifest:
        return ManifestInspection()
    if value.execution_mode not in ("read-only", "synthetic-patch"):
        return ManifestInspection()
    required = (
        READ_ONLY_ARTIFACTS if value.execution_mode == "read-only"
        else SYNTHETIC_PATCH_ARTIFACTS
    )
    allowed = tuple(name for name in required if name != MANIFEST_NAME)
    artifacts = value.artifacts
    missing = value.missing_artifacts
    # A manifest must not hash itself. Its absence can only be *reported*;
    # actual presence and artifact bytes require independent verification.
    declared_names = {item.name for item in artifacts} if type(artifacts) is tuple and all(type(item) is ArtifactDeclaration and type(item.name) is str for item in artifacts) else set()
    missing_names = set(missing) if type(missing) is tuple and all(type(name) is str for name in missing) else set()
    expected_missing = set(allowed) - declared_names
    bounded = (
        value.manifest_version == "1"
        and type(value.task_id) is str
        and 3 <= len(value.task_id) <= 80
        and value.task_id[0].isascii()
        and value.task_id[0].isalnum()
        and all(c.isascii() and (c.isalnum() or c in "._-") for c in value.task_id)
        and type(value.grant_id) is str
        and 8 <= len(value.grant_id) <= 80
        and value.grant_id[0].isascii()
        and value.grant_id[0].isalnum()
        and all(c.isascii() and (c.isalnum() or c in "._-") for c in value.grant_id)
        and type(value.grant_revision) is int
        and value.grant_revision >= 1
        and _sha256_shape(value.grant_sha256)
        and _source_shape(value.source_sha)
        and type(artifacts) is tuple
        and len(artifacts) <= len(allowed)
        and all(
            type(item) is ArtifactDeclaration
            and type(item.name) is str
            and item.name in allowed
            and type(item.byte_count) is int
            and 0 <= item.byte_count <= 100_000_000
            and _sha256_shape(item.sha256)
            for item in artifacts
        )
        and len(declared_names) == len(artifacts)
        and type(value.incomplete) is bool
        and type(missing) is tuple
        and len(missing) <= len(required)
        and all(type(name) is str and name in required for name in missing)
        and len(set(missing)) == len(missing)
        and not (missing_names & declared_names)
        and missing_names - {MANIFEST_NAME} == expected_missing
        and type(value.incomplete_reason) is str
        and (
            (not value.incomplete and not missing_names
             and declared_names == set(allowed)
             and value.incomplete_reason == "")
            or (value.incomplete and bool(missing_names)
                and value.incomplete_reason in _INCOMPLETE_REASONS)
        )
    )
    return ManifestInspection(declarations_bounded=bounded)
