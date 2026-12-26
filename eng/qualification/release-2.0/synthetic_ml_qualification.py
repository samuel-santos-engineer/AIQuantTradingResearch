"""Release 2.0 WP02-C isolated evaluation, private transfer and comparison."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN
import hashlib
from importlib import machinery, util
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import time
from urllib.parse import urlencode
import warnings


_SOURCE_PATH = Path("/input/immutable-chart")
_OUTPUT = Path("/output")
_REPORT = _OUTPUT / "ml-evaluation.json"
_FRAME = _OUTPUT / "private.json"
_ACK = _OUTPUT / "transfer.done"
_RUNNER = Path("/qualification/synthetic_ml_qualification.py")
_PACKAGE = Path("/evaluation/python/evaluation")
_PACKAGE_BLOB = "7c9f6883e63d6c44caf8e9cc5d5bc5a12ebfec46"
_EVALUATOR_BLOB = "f3bf1b8b8c0496f3d55403f65496a83390f02b7c"
_TEST_BLOB = "49161f9f2c210b717f93b5be81ff8123eac34bd9"
_MODULE = "python.evaluation.synthetic_ml_evaluation"
_UID = 1000
_TMPFS_BYTES = 1_048_576
_FRAME_BYTES = 131_072
_REPORT_BYTES = 262_144
_TAR_OVERHEAD = 16_384
_WALL_SECONDS = 60
_CPU_SECONDS = 30
_MEMORY_BYTES = 512 * 1024 * 1024
_POLL_SECONDS = 0.05
_TOLERANCE = 1e-10
_FRAME_SCHEMA = "aiq-wp02c-private-v1"
_STAMP = "%Y-%m-%dT%H:%M:%SZ"
_THREAD_VARIABLES = (
    "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS", "NUMEXPR_NUM_THREADS",
)

# Independent wire schema. Compare mode must not import the evaluator to
# decide what its output means.
_WINDOWS = {
    "train": ("2026-07-03T00:00:00Z", "2026-08-26T00:00:00Z", 1295),
    "validation": ("2026-08-26T00:00:00Z", "2026-09-13T00:00:00Z", 431),
    "test": ("2026-09-13T00:00:00Z", "2026-10-01T00:00:00Z", 431),
}
_SLICES = ("validation", "test")
_METHODS = ("logistic", "trainPrior", "pastDirection")
_COUNTS = ("tn", "fp", "fn", "tp")
_METRICS = {"accuracy": 1, "balancedAccuracy": 1, "logLoss": 35, "brier": 1}
_REASON = "balancedAccuracyReason"
_REPORT_IDENTITY = {
    "schema": "aiq-synthetic-ml-report-v1",
    "experimentId": "aiq-synthetic-direction-v1",
    "featureVersion": "aiq-direction-features-v1",
    "labelVersion": "aiq-next-close-up-v1",
    "splitVersion": "aiq-utc-60-20-20-purge-v1",
    "features": ["close", "volume", "sma20", "ema20", "rsi14", "macd", "macdHistogram", "atr14"],
}
_REPORT_SOURCE = {
    "instrument": "btc-like-simulation", "interval": "1h", "range": "90D",
    "generatorVersion": "aiq-synthetic-ohlcv-v1", "seed": 114,
    "manifestSha256": "0c7b3a415d551dde753382c741f581d8aab4683880228bcfd904e53a0823cf84",
    "memberSha256": "7da286b98089c5a3524f32dbda2b4c8a8b96320680ae7a766a5f6a13900472b2",
    "datasetFingerprint": "5b187d5bea1fd202077c33713855f9c0518446ce6a8864a5249daa0e7e45dc29",
    "windowFingerprint": "0346dcb017ad45a4867d34d458db777d02215843f1a555ef7038bf9b80140d9e",
    "calculationVersion": "aiq-ta-v1", "atrCalculationVersion": "aiq-atr-wilder-v1",
    "visibleCount": 2160, "warmup": 250,
}
_REPORT_MODEL = {
    "scaler": "standard-scaler-v1", "candidate": "logistic", "solver": "lbfgs",
    "regularization": "l2", "c": "1.0", "maxIter": 200, "tol": "1e-8", "seed": 114, "threads": 1,
}
_REPORT_RUNTIME = {
    "platform": "linux/amd64", "python": "3.13.16", "numpy": "2.5.1",
    "scipy": "1.18.1", "scikitLearn": "1.9.0", "threadpoolctl": "3.7.0",
    "pythonBaseDigest": "sha256:8fb4cfa1a2616d7b8e0c2175cc6ad68f5729c34ea8488c0b360d2934b7be9024",
}


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _hex(value, length):
    return type(value) is str and re.fullmatch(rf"[0-9a-f]{{{length}}}", value) is not None


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _git_blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw, usedforsecurity=False).hexdigest()


def _keys(obj, names):
    _require(type(obj) is dict and obj.keys() == set(names), "unexpected object fields")


def _matches(obj, expected):
    _keys(obj, expected)
    _require(all(type(obj[key]) is type(value) and obj[key] == value
                 for key, value in expected.items()), "unexpected object value")


def _canonical(obj):
    return (json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("ascii")


def _unique_object(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def _reject_number(_):
    raise ValueError("unexpected JSON number")


def _no_checkpoint():
    pass


def _decode(raw, limit, string_limit, integer_digits=6, *, checkpoint=_no_checkpoint):
    """Bound token sizes and nesting before constructing any JSON objects."""
    _require(0 < len(raw) <= limit and raw[-1] == 10 and raw.isascii(), "invalid JSON bytes")
    depth = length = digits = 0
    in_string = escaped = False
    for offset, byte in enumerate(raw):
        if offset % 512 == 0:
            checkpoint()
        if in_string:
            if byte == 34 and not escaped:
                in_string = False
                continue
            length += 1
            _require(length <= string_limit and 32 <= byte < 127, "invalid JSON string")
            escaped = byte == 92 and not escaped
        elif byte == 34:
            in_string, length, digits = True, 0, 0
        elif byte in (91, 123):
            depth, digits = depth + 1, 0
            _require(depth <= 8, "JSON nesting exceeds limit")
        elif byte in (93, 125):
            depth, digits = depth - 1, 0
            _require(depth >= 0, "invalid JSON nesting")
        elif 48 <= byte <= 57:
            digits += 1
            _require(digits <= integer_digits, "JSON integer exceeds limit")
        else:
            digits = 0
    _require(depth == 0 and not in_string, "incomplete JSON")
    checkpoint()
    obj = json.loads(raw.decode("ascii"), object_pairs_hook=_unique_object,
                     parse_constant=_reject_number, parse_float=_reject_number)
    checkpoint()
    _require(_canonical(obj) == raw, "noncanonical JSON")
    checkpoint()
    return obj


@dataclass(frozen=True)
class Identity:
    """Owner-locked commit and pins from the trusted supervisor ledger."""

    commit: str
    runner_blob: str
    image_digest: str
    configuration_digest: str
    package_blob: str = _PACKAGE_BLOB
    evaluator_blob: str = _EVALUATOR_BLOB
    test_blob: str = _TEST_BLOB
    manifest_sha256: str = _REPORT_SOURCE["manifestSha256"]
    member_sha256: str = _REPORT_SOURCE["memberSha256"]

    def __post_init__(self):
        _require(_hex(self.commit, 40) and _hex(self.runner_blob, 40), "invalid Git identity")
        for digest in (self.image_digest, self.configuration_digest):
            _require(type(digest) is str and digest.startswith("sha256:") and _hex(digest[7:], 64),
                     "invalid image or configuration identity")
        _require(
            (self.package_blob, self.evaluator_blob, self.test_blob,
             self.manifest_sha256, self.member_sha256) ==
            (_PACKAGE_BLOB, _EVALUATOR_BLOB, _TEST_BLOB,
             _REPORT_SOURCE["manifestSha256"], _REPORT_SOURCE["memberSha256"]),
            "qualification pins changed",
        )


@dataclass(frozen=True)
class Slot:
    number: int
    nonce: str
    container_id: str

    def __post_init__(self):
        _require(type(self.number) is int and self.number in (1, 2) and _hex(self.nonce, 32)
                 and _hex(self.container_id, 64), "invalid preassigned slot")


@dataclass(frozen=True)
class Ledger:
    identity: Identity
    slots: tuple[Slot, Slot]

    def __post_init__(self):
        first, second = self.slots
        _require((first.number, second.number) == (1, 2) and first.nonce != second.nonce
                 and first.container_id != second.container_id, "invalid two-slot ledger")


def _frame_identity(commit, runner_blob, number, nonce, report):
    return {
        "schema": _FRAME_SCHEMA, "slot": number, "nonce": nonce,
        "commit": commit, "evaluatorBlob": _EVALUATOR_BLOB, "runnerBlob": runner_blob,
        "reportSha256": _sha(report), "reportBytes": len(report),
    }


def _bit_string(values):
    return "".join(str(value) for value in values)


def _private_frame(examples, result, commit, runner_blob, number, nonce, report):
    splits = {}
    for name, rows in examples.items():
        splits[name] = {
            "times": [row.time_utc.strftime(_STAMP) for row in rows],
            "labels": _bit_string(row.label for row in rows),
        }
    results = {}
    for name in _SLICES:
        results[name] = {}
        for method, value in getattr(result, name).items():
            scores = dict(value.scores)
            for key in _METRICS:
                if scores[key] is not None:
                    scores[key] = float(scores[key]).hex()
            results[name][method] = {"predictions": _bit_string(value.predictions), **scores}
    raw = _canonical({
        **_frame_identity(commit, runner_blob, number, nonce, report),
        "splits": splits, "results": results,
    })
    _require(len(raw) <= _FRAME_BYTES, "private frame exceeds limit")
    return raw


def _bits(value, size):
    _require(type(value) is str and len(value) == size and set(value) <= {"0", "1"},
             "invalid bit vector")


def _metric(value, ceiling):
    _require(type(value) is str and 0 < len(value) <= 32, "invalid private metric")
    try:
        number = float.fromhex(value)
    except OverflowError as error:
        raise ValueError("invalid private metric") from error
    _require(math.isfinite(number) and 0 <= number <= ceiling and number.hex() == value,
             "invalid private metric")
    return number


def _rounded(number):
    value = Decimal(str(number)).quantize(Decimal("0.000001"), context=Context(rounding=ROUND_HALF_EVEN))
    return "0.000000" if value.is_zero() else format(value, "f")


def _split_binding(frame, report, name, checkpoint):
    start, end, size = _WINDOWS[name]
    _keys(frame, ("times", "labels"))
    times, labels = frame["times"], frame["labels"]
    _bits(labels, size)
    _require(type(times) is list and len(times) == size, "unexpected split size")
    first = datetime.strptime(start, _STAMP).replace(tzinfo=timezone.utc)
    for index, value in enumerate(times):
        if index % 64 == 0:
            checkpoint()
        _require(value == (first + timedelta(hours=index)).strftime(_STAMP), "split identity mismatch")
    negative, positive = labels.count("0"), labels.count("1")
    _require(name != "train" or bool(negative and positive), "one-class training split")
    _matches(report, {
        "startUtc": start, "endExclusiveUtc": end, "candleCount": size + 1,
        "eligibleCount": size, "negativeCount": negative, "positiveCount": positive,
    })
    return labels, negative, positive


def _result_binding(frame, report, labels, negative, positive, checkpoint):
    _keys(frame, ("predictions", *_COUNTS, *_METRICS, _REASON))
    predictions = frame["predictions"]
    _bits(predictions, len(labels))
    counts = [0, 0, 0, 0]
    for index, (actual, prediction) in enumerate(zip(labels, predictions, strict=True)):
        if index % 64 == 0:
            checkpoint()
        counts[2 * (actual == "1") + (prediction == "1")] += 1
    tn, _, _, tp = counts
    balanced = (tn / negative + tp / positive) / 2 if negative and positive else None
    accuracy = (tn + tp) / len(labels)
    reason = "ONE_CLASS" if balanced is None else None
    _require(frame[_REASON] == reason, "invalid balanced accuracy reason")
    if balanced is None:
        _require(frame["balancedAccuracy"] is None, "expected undefined balanced accuracy")
    expected = {**dict(zip(_COUNTS, counts, strict=True)), _REASON: reason}
    _matches({key: frame[key] for key in expected}, expected)
    metrics = {
        key: None if key == "balancedAccuracy" and balanced is None else _metric(frame[key], limit)
        for key, limit in _METRICS.items()
    }
    _require(metrics["accuracy"] == accuracy and metrics["balancedAccuracy"] == balanced,
             "metrics disagree with hard predictions")
    _matches(report, {
        **expected, **{key: None if value is None else _rounded(value) for key, value in metrics.items()},
    })
    return metrics


def _validate_pair(frame_bytes, report_bytes, identity, slot, *, checkpoint=_no_checkpoint):
    frame = _decode(frame_bytes, _FRAME_BYTES, _WINDOWS["train"][2], checkpoint=checkpoint)
    report = _decode(report_bytes, _REPORT_BYTES, len(_REPORT_RUNTIME["pythonBaseDigest"]), checkpoint=checkpoint)
    expected = _frame_identity(identity.commit, identity.runner_blob, slot.number, slot.nonce, report_bytes)
    _keys(frame, (*expected, "splits", "results"))
    _matches({key: frame[key] for key in expected}, expected)
    _keys(report, (*_REPORT_IDENTITY, "model", "source", "provenance", "splits", "results"))
    _matches({key: report[key] for key in _REPORT_IDENTITY}, _REPORT_IDENTITY)
    _matches(report["model"], _REPORT_MODEL)
    _matches(report["source"], {
        **_REPORT_SOURCE, "manifestSha256": identity.manifest_sha256, "memberSha256": identity.member_sha256,
    })
    _matches(report["provenance"], {**_REPORT_RUNTIME, "experimentSourceCommit": identity.commit})
    for obj in (frame, report):
        _keys(obj["splits"], _WINDOWS)
        _keys(obj["results"], _SLICES)
    metrics = {}
    for name in _WINDOWS:
        checkpoint()
        support = _split_binding(frame["splits"][name], report["splits"][name], name, checkpoint)
        if name in _SLICES:
            _keys(frame["results"][name], _METHODS)
            _keys(report["results"][name], _METHODS)
            for method in _METHODS:
                metrics[name, method] = _result_binding(
                    frame["results"][name][method], report["results"][name][method], *support, checkpoint,
                )
    checkpoint()
    return frame, metrics


def compare_admitted(ledger, first, second, *, checkpoint=_no_checkpoint):
    """Revalidate the original byte pairs supplied by the trusted supervisor."""
    first_frame, first_scores = _validate_pair(*first, ledger.identity, ledger.slots[0], checkpoint=checkpoint)
    second_frame, second_scores = _validate_pair(*second, ledger.identity, ledger.slots[1], checkpoint=checkpoint)
    ordered_match = first_frame["splits"] == second_frame["splits"]
    maximum = 0.0
    defined = 0
    for name, method in first_scores:
        checkpoint()
        left = first_frame["results"][name][method]
        right = second_frame["results"][name][method]
        ordered_match &= all(left[key] == right[key] for key in ("predictions", *_COUNTS, _REASON))
        for key, score in first_scores[name, method].items():
            other = second_scores[name, method][key]
            ordered_match &= (score is None) == (other is None)
            if score is not None and other is not None:
                maximum = max(maximum, abs(score - other))
                defined += 1
    same_report = first[1] == second[1]
    return {
        "passed": ordered_match and same_report and maximum <= _TOLERANCE,
        "orderedEvidenceEqual": ordered_match, "reportBytesEqual": same_report,
        "examples": sum(size for _, _, size in _WINDOWS.values()),
        "methodResults": len(first_scores), "definedMetricPairs": defined,
        "maxMetricDifference": maximum, "reportSha256": _sha(first[1]) if same_report else None,
    }


@contextmanager
def _open_directory(path, readonly_from=None):
    """Walk fixed paths by descriptor so a symlink cannot redirect a read."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    fd = os.open("/", flags)
    try:
        current = Path("/")
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            current /= part
            if readonly_from is not None and current.is_relative_to(readonly_from):
                _require(os.fstatvfs(fd).f_flag & os.ST_RDONLY, "writable code staging")
        yield fd
    finally:
        os.close(fd)


def _snapshot(info):
    return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_ctime_ns, info.st_mtime_ns


def _checked_code(fd, name, blob):
    code_fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
    with os.fdopen(code_fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        _require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= _REPORT_BYTES,
                 "invalid staged code file")
        raw = stream.read(_REPORT_BYTES + 1)
        _require(len(raw) == info.st_size and _snapshot(info) == _snapshot(os.fstat(stream.fileno()))
                 and _snapshot(info) == _snapshot(os.stat(name, dir_fd=fd, follow_symlinks=False)),
                 "staged code changed during read")
    _require(_git_blob(raw) == blob, "staged code pin mismatch")
    return raw


class _VerifiedLoader:
    def __init__(self, code, path):
        self.code = code
        self.path = str(path)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        exec(compile(self.code, self.path, "exec", dont_inherit=True), module.__dict__)


def _verified_module(name, path, raw, package=False):
    loader = _VerifiedLoader(raw, path)
    spec = util.spec_from_file_location(name, path, loader=loader,
                                       submodule_search_locations=[str(path.parent)] if package else None)
    return util.module_from_spec(spec)


def _staged_evaluator(runner_blob):
    def namespace_names():
        return {key for key in sys.modules if key == "python" or key.startswith("python.")}

    _require(not namespace_names(), "unexpected preloaded evaluator namespace")
    _require(Path(__file__) == _RUNNER, "unexpected runner origin")
    with _open_directory(_RUNNER.parent, _RUNNER.parent) as fd:
        _checked_code(fd, _RUNNER.name, runner_blob)
    with _open_directory(_PACKAGE, Path("/evaluation")) as fd:
        package_path = _PACKAGE / "__init__.py"
        evaluator_path = _PACKAGE / "synthetic_ml_evaluation.py"
        package_raw = _checked_code(fd, package_path.name, _PACKAGE_BLOB)
        evaluator_raw = _checked_code(fd, evaluator_path.name, _EVALUATOR_BLOB)

    namespace_spec = machinery.ModuleSpec("python", loader=None, is_package=True)
    namespace_spec.submodule_search_locations = [str(_PACKAGE.parent)]
    namespace = util.module_from_spec(namespace_spec)
    package = _verified_module("python.evaluation", package_path, package_raw, package=True)
    evaluator = _verified_module(_MODULE, evaluator_path, evaluator_raw)
    modules = {"python": namespace, "python.evaluation": package, _MODULE: evaluator}
    sys.modules.update(modules)
    namespace.evaluation = package
    package.synthetic_ml_evaluation = evaluator
    code_modules = tuple((module, path, module.__spec__, module.__loader__)
                         for module, path in ((package, package_path), (evaluator, evaluator_path)))
    try:
        for module, _, _, loader in code_modules:
            loader.exec_module(module)
        for module, path, spec, loader in code_modules:
            _require(module.__spec__ is spec and module.__loader__ is spec.loader is loader
                     and module.__file__ == spec.origin == str(path), "unexpected evaluator origin")
        _require(namespace_names() == set(modules)
                 and all(sys.modules[name] is module for name, module in modules.items())
                 and namespace.evaluation is package and package.synthetic_ml_evaluation is evaluator
                 and list(namespace.__path__) == [str(_PACKAGE.parent)]
                 and list(package.__path__) == [str(_PACKAGE)], "unexpected evaluator identity")
        with _open_directory(_PACKAGE, Path("/evaluation")) as fd:
            _checked_code(fd, package_path.name, _PACKAGE_BLOB)
            _checked_code(fd, evaluator_path.name, _EVALUATOR_BLOB)
    except BaseException:
        for name in namespace_names():
            sys.modules.pop(name, None)
        raise
    return evaluator


def _assemble(evaluator, candles, provenance, dispatch):
    examples = {name: evaluator.prepare_split(candles, *bounds)
                for name, bounds in evaluator._WINDOWS.items()}
    result = dispatch(examples["train"], examples["validation"], examples["test"])
    splits = {}
    for name, bounds in evaluator._WINDOWS.items():
        positive = sum(item.label for item in examples[name])
        splits[name] = {
            **evaluator._split_identity(bounds), "negativeCount": len(examples[name]) - positive,
            "positiveCount": positive,
        }
    report = evaluator.canonical_report({
        **evaluator._REPORT_IDENTITY, "features": list(evaluator._FEATURES),
        "source": evaluator._SOURCE, "model": evaluator._MODEL, "provenance": provenance,
        "splits": splits,
        "results": {
            name: {method: dict(value.scores) for method, value in getattr(result, name).items()}
            for name in _SLICES
        },
    })
    return examples, result, report


def _output_mount(fd):
    info, space = os.fstat(fd), os.fstatvfs(fd)
    _require((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (_UID, _UID, 0o700)
             and (os.geteuid(), os.getegid()) == (_UID, _UID)
             and space.f_blocks * space.f_frsize == _TMPFS_BYTES, "unsafe private output mount")
    with open(f"/proc/self/fdinfo/{fd}", "rb") as stream:
        descriptor = stream.read(4097)
    mount_id = re.search(rb"(?m)^mnt_id:\s*([0-9]+)$", descriptor)
    _require(mount_id is not None and len(descriptor) <= 4096, "missing output mount identity")
    with open("/proc/self/mountinfo", "rb") as stream:
        mounts = stream.read(262_145)
    _require(len(mounts) <= 262_144, "mount inventory exceeds bound")
    entries = [line for line in mounts.splitlines() if line.split(b" ", 1)[0] == mount_id[1]]
    _require(len(entries) == 1, "missing output mount")
    before, after = entries[0].split(b" - ", 1)
    _require(before.split()[3:5] == [b"/", b"/output"] and after.split()[0] == b"tmpfs",
             "expected dedicated output tmpfs")
    _require(not os.listdir(fd), "output tmpfs is not fresh")


def _ack_bytes(nonce, frame_digest, report_digest):
    return f"{nonce}\n{frame_digest}\n{report_digest}\n".encode("ascii")


def _read_ack(fd, expected):
    try:
        listed = os.stat(_ACK.name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    _require(stat.S_ISREG(listed.st_mode) and listed.st_nlink == 1
             and listed.st_size <= len(expected), "unexpected transfer marker metadata")
    if listed.st_size < len(expected):
        return False
    marker = os.open(_ACK.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(marker, "rb") as stream:
        info = os.fstat(stream.fileno())
        _require(os.path.samestat(listed, info)
                 and (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (0, 0, 0o644),
                 "unsafe transfer marker")
        raw = stream.read(len(expected) + 1)
        current = os.stat(_ACK.name, dir_fd=fd, follow_symlinks=False)
        _require(_snapshot(info) == _snapshot(current) and raw == expected, "transfer marker mismatch")
    return True


def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("qualification deadline expired")
    return remaining


def _wait_for_transfer(fd, nonce, frame, report, deadline):
    required = {_FRAME.name, _REPORT.name}
    for path, raw in ((_REPORT, report), (_FRAME, frame)):
        info = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                 and (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (_UID, _UID, 0o600)
                 and info.st_size == len(raw), "unexpected published output metadata")
    expected = _ack_bytes(nonce, _sha(frame), _sha(report))
    while True:
        _remaining(deadline)
        inventory = set(os.listdir(fd))
        _require(required <= inventory <= required | {_ACK.name}, "unexpected output inventory")
        if _read_ack(fd, expected):
            _require(set(os.listdir(fd)) == required | {_ACK.name}, "incomplete transfer inventory")
            _remaining(deadline)
            return
        time.sleep(min(_POLL_SECONDS, _remaining(deadline)))


def _process_evidence(start):
    import resource

    usage = resource.getrusage(resource.RUSAGE_SELF)
    with open("/proc/self/status", "rb") as stream:
        status = stream.read(16_385)
    thread_count = re.search(rb"(?m)^Threads:\s*([0-9]+)$", status)
    cpu = usage.ru_utime + usage.ru_stime
    peak = usage.ru_maxrss * 1024
    elapsed = time.monotonic() - start
    _require(len(status) <= 16_384 and thread_count is not None
             and 0 < cpu <= _CPU_SECONDS and 0 < peak <= _MEMORY_BYTES
             and 0 < elapsed <= _WALL_SECONDS, "process resources outside bounds")
    return {
        "processCpuSeconds": cpu, "processPeakBytes": peak,
        "processThreadsAtAck": int(thread_count[1]), "processWallSeconds": elapsed,
    }


class _Parser(argparse.ArgumentParser):
    def error(self, _):
        self.exit(2, "qualification usage rejected\n")


def _reject(status, message):
    print(message, file=sys.stderr)
    return status


def _run_evaluate(args, environment, start):
    commit = args.experiment_source_commit
    runner_blob = environment.get("AIQ_QUALIFICATION_RUNNER_BLOB")
    nonce = environment.get("AIQ_QUALIFICATION_NONCE")
    slot = environment.get("AIQ_QUALIFICATION_SLOT")
    if (args.source != str(_SOURCE_PATH) or args.output != str(_REPORT)
            or not _hex(commit, 40) or commit != environment.get("AIQ_QUALIFICATION_LOCKED_COMMIT")
            or not _hex(runner_blob, 40) or not _hex(nonce, 32) or slot not in ("1", "2")):
        return _reject(2, "qualification usage rejected")
    try:
        with _open_directory(_OUTPUT) as fd:
            _output_mount(fd)
            return _evaluate_with_output(fd, commit, runner_blob, int(slot), nonce, start)
    except (OSError, ValueError):
        return _reject(5, "qualification output or transfer rejected")


def _evaluate_with_output(fd, commit, runner_blob, slot, nonce, start):
    for name in _THREAD_VARIABLES:
        os.environ[name] = "1"
    try:
        evaluator = _staged_evaluator(runner_blob)
    except (OSError, ValueError, RuntimeError, ImportError):
        return _reject(3, "qualification code or source rejected")
    for path in (_REPORT, _FRAME, _ACK):
        evaluator._check_output(path)
    try:
        provenance = evaluator._runtime_identity(commit)
        candles = evaluator.read_source(evaluator._SOURCE_ROOT)
    except (ValueError, RuntimeError, ImportError):
        return _reject(3, "qualification code or source rejected")
    try:
        examples, result, report = _assemble(evaluator, candles, provenance, evaluator.evaluate)
    except (ValueError, RuntimeError, ArithmeticError, ImportError):
        return _reject(4, "qualification fit or metrics rejected")
    frame = _private_frame(examples, result, commit, runner_blob, slot, nonce, report)
    evaluator._publish(_REPORT, report)
    evaluator._publish(_FRAME, frame)
    _wait_for_transfer(fd, nonce, frame, report, start + _WALL_SECONDS)
    print(_canonical(_process_evidence(start)).decode("ascii"), end="", flush=True)
    return 0


def _octal(field):
    _require(re.fullmatch(rb"[0-7]+[\0 ]+", field) is not None, "invalid tar number")
    return int(field.rstrip(b"\0 "), 8)


def _archive_payload(wire, basename, limit):
    """Read one regular USTAR/GNU member without general extraction."""
    _require(1536 <= len(wire) <= limit + _TAR_OVERHEAD and len(wire) % 512 == 0,
             "invalid tar wire size")
    header = wire[:512]
    name = basename.encode("ascii").ljust(100, b"\0")
    _require(header[:100] == name and header[156] in (0, 48) and not any(header[157:257])
             and header[257:265] in (b"ustar\0" b"00", b"ustar  \0") and not any(header[345:]),
             "unexpected tar member")
    checksum = sum(header[:148]) + 8 * 32 + sum(header[156:])
    _require(_octal(header[148:156]) == checksum, "invalid tar checksum")
    size = _octal(header[124:136])
    _require(0 < size <= limit and len(wire) <= size + _TAR_OVERHEAD, "invalid tar payload size")
    padded_end = 512 + ((size + 511) // 512) * 512
    _require(len(wire) >= padded_end + 1024 and not any(wire[512 + size:]),
             "invalid tar padding or trailing member")
    return bytearray(wire[512:512 + size])


def _marker_archive(raw):
    import tarfile

    marker = tarfile.TarInfo(_ACK.name)
    marker.size = len(raw)
    marker.uid = marker.gid = 0
    marker.mode = 0o644
    return (marker.tobuf(format=tarfile.USTAR_FORMAT) + raw
            + bytes((-len(raw)) % 512 + 1024))


def _wipe(raw):
    zeros = bytes(4096)
    for offset in range(0, len(raw), len(zeros)):
        size = min(len(zeros), len(raw) - offset)
        raw[offset:offset + size] = zeros[:size]


def _wait_io(handle, deadline, *, writing=False):
    import select

    remaining = _remaining(deadline)
    readable, writable, _ = select.select([] if writing else [handle], [handle] if writing else [], [], remaining)
    if not (writable if writing else readable):
        raise TimeoutError("qualification I/O deadline expired")
    _remaining(deadline)


def _write_all(handle, value, deadline, write):
    with memoryview(value) as pending:
        offset = 0
        while offset < len(pending):
            _wait_io(handle, deadline, writing=True)
            try:
                count = write(pending[offset:])
            except BlockingIOError:
                continue
            _require(count > 0, "qualification stream closed during write")
            offset += count
    _remaining(deadline)


def _socket_read(sock, size, deadline):
    while True:
        _wait_io(sock, deadline)
        try:
            return sock.recv(size)
        except BlockingIOError:
            continue


def _close_socket(sock):
    import socket

    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    finally:
        sock.close()


class _EngineStream:
    """A deadline-bound reader that counts the raw HTTP wire, including framing."""

    def __init__(self, sock, deadline, limit):
        self.sock = sock
        self.deadline = deadline
        self.remaining = limit

    def reader(self):
        import io

        stream = self

        class Reader(io.RawIOBase):
            def readable(self):
                return True

            def readinto(self, buffer):
                with memoryview(buffer) as view:
                    while True:
                        _wait_io(stream.sock, stream.deadline)
                        try:
                            count = stream.sock.recv_into(view[:stream.remaining + 1])
                            break
                        except BlockingIOError:
                            continue
                stream.remaining -= count
                _require(stream.remaining >= 0, "Engine response exceeds wire bound")
                return count

        return io.BufferedReader(Reader(), buffer_size=8192)


def _http_line(stream, limit):
    line = stream.readline(limit + 1)
    _require(len(line) <= limit and line.endswith(b"\r\n"), "incomplete or malformed Engine line")
    return line[:-2]


def _http_read_exact(stream, size):
    raw = stream.read(size)
    _require(len(raw) == size, "premature EOF in Engine response")
    return raw


def _http_response(stream, raw, limit):
    """Accept complete, explicitly framed Engine replies on a close connection."""
    header_budget = 16_384
    status_line = _http_line(stream, header_budget)
    status = re.fullmatch(rb"(HTTP/1\.[01]) ([2-5][0-9]{2}) [\x20-\x7e]*", status_line)
    _require(status is not None, "malformed Engine status line")
    version, status = status[1], int(status[2])
    header_budget -= len(status_line) + 2
    fields = {}
    while True:
        line = _http_line(stream, header_budget)
        header_budget -= len(line) + 2
        if not line:
            break
        name, sep, value = line.partition(b":")
        _require(sep and re.fullmatch(rb"[!#$%&'*+\-.^_" + b"\x60" + rb"|~0-9A-Za-z]+", name)
                 and re.fullmatch(rb"[\x09\x20-\x7e\x80-\xff]*", value), "invalid Engine header")
        fields.setdefault(name.lower(), []).append(value.strip(b" \t"))

    lengths = fields.get(b"content-length", [])
    encodings = fields.get(b"transfer-encoding", [])
    _require(fields.get(b"content-encoding", [b"identity"]) == [b"identity"]
             and len(lengths) <= 1 and (not encodings or encodings == [b"chunked"] and not lengths),
             "unexpected Engine response framing")
    _require(not encodings or version == b"HTTP/1.1", "HTTP/1.0 cannot use transfer coding")

    def body(size):
        _require(size <= limit - len(raw), "Engine body exceeds bound")
        while size:
            count = min(size, 8192)
            raw.extend(_http_read_exact(stream, count))
            size -= count

    if status == 204:
        _require(not lengths and not encodings, "unexpected framing on empty Engine response")
    elif lengths:
        _require(re.fullmatch(rb"[0-9]{1,9}", lengths[0]), "invalid Engine content length")
        body(int(lengths[0]))
    elif encodings:
        while True:
            # Engine archive transfer uses bare chunk sizes and no trailers.
            # Reject unsupported extensions/trailers instead of ignoring them.
            size_text = _http_line(stream, 18)
            _require(re.fullmatch(rb"[0-9a-fA-F]{1,16}", size_text), "invalid Engine chunk size")
            size = int(size_text, 16)
            if size == 0:
                _require(_http_line(stream, 2) == b"", "missing Engine terminal framing")
                break
            body(size)
            _require(_http_read_exact(stream, 2) == b"\r\n", "invalid Engine chunk terminator")
    else:
        raise ValueError("missing explicit Engine response framing")
    _require(stream.read(1) == b"", "trailing data after Engine response")
    return status


class Engine:
    """Use only the preauthorized Linux Engine socket supplied by the host."""

    def __init__(self, socket_path, api_version):
        _require(type(socket_path) is str and socket_path.startswith("/") and "\0" not in socket_path,
                 "missing authorized Engine socket")
        _require(type(api_version) is str and re.fullmatch(r"v[0-9]+\.[0-9]+", api_version),
                 "invalid Engine API version")
        self._socket_path = socket_path
        self._api = "/" + api_version

    def _connect(self, deadline):
        import errno
        import socket

        _remaining(deadline)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.setblocking(False)
        try:
            status = sock.connect_ex(self._socket_path)
            if status in (errno.EAGAIN, errno.EINPROGRESS, errno.EALREADY):
                _wait_io(sock, deadline, writing=True)
                status = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
            _require(status == 0, "Engine connection refused")
            _remaining(deadline)
            return sock
        except BaseException:
            _close_socket(sock)
            raise

    def _exchange(self, method, endpoint, deadline, limit, body=None):
        sock = self._connect(deadline)
        raw = bytearray()
        try:
            headers = [
                f"{method} {self._api}{endpoint} HTTP/1.1", "Host: localhost",
                "Accept-Encoding: identity", "Connection: close",
            ]
            if body is not None:
                headers.extend(("Content-Type: application/x-tar", f"Content-Length: {len(body)}"))
            elif method == "POST":
                headers.append("Content-Length: 0")
            _write_all(sock, ("\r\n".join(headers) + "\r\n\r\n").encode("ascii"), deadline, sock.send)
            if body is not None:
                _write_all(sock, body, deadline, sock.send)
            with _EngineStream(sock, deadline, limit).reader() as stream:
                status = _http_response(stream, raw, limit)
            _remaining(deadline)
            return status, raw
        except BaseException:
            _wipe(raw)
            raise
        finally:
            _close_socket(sock)

    def _control(self, method, endpoint, deadline, statuses, limit=4096):
        status, raw = self._exchange(method, endpoint, deadline, limit)
        try:
            _require(status in statuses, "unexpected Engine status")
            if raw and status == 200:
                return json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_number)
            return None
        finally:
            _wipe(raw)

    def start(self, container, deadline):
        self._control("POST", f"/containers/{container}/start", deadline, (204,))

    def inspect(self, container, deadline):
        return self._control("GET", f"/containers/{container}/json", deadline, (200,), limit=131_072)

    def wait(self, container, deadline):
        return self._control("POST", f"/containers/{container}/wait?condition=not-running", deadline, (200,))

    def stop(self, container, deadline):
        self._control("POST", f"/containers/{container}/kill?signal=SIGKILL", deadline, (204, 409))

    def remove(self, container, deadline):
        self._control("DELETE", f"/containers/{container}", deadline, (204, 404))
        self._control("GET", f"/containers/{container}/json", deadline, (404,), limit=131_072)

    def get_archive(self, container, path, deadline, limit, *, pending=False):
        endpoint = f"/containers/{container}/archive?" + urlencode({"path": str(path)})
        status, wire = self._exchange("GET", endpoint, deadline, limit + _TAR_OVERHEAD)
        try:
            if status == 404 and pending:
                return None
            _require(status == 200, "private archive transfer rejected")
            return _archive_payload(wire, path.name, limit)
        finally:
            _wipe(wire)

    def put_marker(self, container, marker, deadline):
        endpoint = f"/containers/{container}/archive?" + urlencode({
            "path": str(_OUTPUT), "noOverwriteDirNonDir": "1", "copyUIDGID": "true",
        })
        status, raw = self._exchange("PUT", endpoint, deadline, 4096, _marker_archive(marker))
        try:
            _require(status == 200, "Engine did not acknowledge marker PUT")
        finally:
            _wipe(raw)


def _container_state(engine, container, deadline):
    info = engine.inspect(container, deadline)
    _require(info["Id"] == container, "container identity mismatch")
    config = info["HostConfig"]
    _require(config["AutoRemove"] is False and config["RestartPolicy"]["Name"] in ("", "no"),
             "incompatible container lifecycle")
    return info["State"]


def _running(state):
    return (state["Status"] == "running" and state["Running"] is True
            and state["Restarting"] is False and state["Paused"] is False
            and state["OOMKilled"] is False and state["Error"] == "")


def _stopped(state):
    return (state["Status"] == "exited" and state["Running"] is False
            and state["Restarting"] is False and state["Paused"] is False)


def _native_exit(engine, container, deadline):
    waited = engine.wait(container, deadline)
    state = _container_state(engine, container, deadline)
    _require(_stopped(state) and type(state["ExitCode"]) is int
             and type(waited["StatusCode"]) is int and waited["StatusCode"] == state["ExitCode"],
             "unconfirmed or contradictory native exit")
    _require(waited.get("Error") is None or waited["Error"] == {"Message": ""}, "native wait failed")
    _require(type(state["OOMKilled"]) is bool and type(state["Error"]) is str,
             "ambiguous native exit facts")
    _remaining(deadline)
    return state


def _transfer(engine, identity, slot, deadline, private):
    container = slot.container_id

    def checkpoint():
        private.limit(deadline)
        _remaining(deadline)

    try:
        while True:
            frame = engine.get_archive(container, _FRAME, deadline, _FRAME_BYTES, pending=True)
            if frame is not None:
                private.take(frame)
                break
            _require(_running(_container_state(engine, container, deadline)), "container stopped before readiness")
            time.sleep(min(_POLL_SECONDS, _remaining(deadline)))

        report = engine.get_archive(container, _REPORT, deadline, _REPORT_BYTES)
        private.take(report)
        _validate_pair(frame, report, identity, slot, checkpoint=checkpoint)
        marker = _ack_bytes(slot.nonce, _sha(frame), _sha(report))
        checkpoint()
        engine.put_marker(container, marker, deadline)
        checkpoint()
        return frame, report
    except BaseException:
        private.discard()
        raise


@dataclass(frozen=True)
class Limits:
    """Resource and lifetime bounds predeclared by the authorized supervisor."""

    shutdown_seconds: float
    cleanup_seconds: float
    retention_seconds: float
    transfer_seconds: float
    host_transfer_bytes: int
    daemon_transfer_bytes: int
    comparison_seconds: float
    comparison_bytes: int
    confirm_stop_seconds: float
    cancel_seconds: float

    def __post_init__(self):
        seconds = (self.shutdown_seconds, self.cleanup_seconds, self.retention_seconds,
                   self.transfer_seconds, self.comparison_seconds, self.confirm_stop_seconds, self.cancel_seconds)
        _require(all(type(value) in (int, float) and math.isfinite(value) and value > 0 for value in seconds)
                 and self.shutdown_seconds + self.transfer_seconds <= _WALL_SECONDS
                 and self.confirm_stop_seconds < self.shutdown_seconds
                 and 2 * self.cancel_seconds < self.cleanup_seconds
                 and 5 * self.cancel_seconds < self.comparison_seconds,
                 "invalid supervisor deadlines")
        _require(all(type(value) is int and value > 0 for value in (
            self.host_transfer_bytes, self.daemon_transfer_bytes, self.comparison_bytes,
        )), "invalid private memory budgets")


@dataclass(frozen=True)
class Preflight:
    """Attestation from the authorized host's independent launch checks."""

    identity: Identity
    container_id: str
    cpu_count: int
    memory_bytes: int
    swap_bytes: int
    cumulative_cpu_seconds: int
    fixed_isolation_verified: bool
    monitoring_ready: bool
    selected_daemon_transport_verified: bool
    watchdog: dict

    def validate(self, identity, slot, deadlines):
        _require(self.identity == identity and self.container_id == slot.container_id
                 and self.fixed_isolation_verified is True and self.monitoring_ready is True
                 and self.selected_daemon_transport_verified is True,
                 "missing isolation, monitoring or selected-daemon transport proof")
        _matches(self.watchdog, {
            **deadlines, "armed": True, "independent": True,
            "exclusiveSupervisor": True, "hardRetentionEnforced": True,
        })
        observed = (self.cpu_count, self.memory_bytes, self.swap_bytes, self.cumulative_cpu_seconds)
        _require(all(type(value) is int for value in observed)
                 and observed == (1, _MEMORY_BYTES, 0, _CPU_SECONDS), "effective resource limits differ")


@dataclass(frozen=True)
class Observation:
    """Trusted host counters sampled through ACK and native stop."""

    container_id: str
    covered_through_stop: bool
    single_threaded_pools: bool
    process_cpu_seconds: float
    process_peak_bytes: int
    peak_threads: int
    container_cpu_seconds: float
    container_peak_bytes: int
    host_transfer_peak_bytes: int
    daemon_transfer_peak_bytes: int
    watchdog_fired: bool
    watchdog_quiescent: bool
    transport_disposed: bool

    def sanitized(self):
        return {
            key: value for key, value in vars(self).items()
            if key != "container_id" and (type(value) is bool
                                         or type(value) in (int, float) and 0 <= value <= 2**64 - 1)
        }

    def validate_identity(self, slot):
        _require(type(self.container_id) is str and self.container_id == slot.container_id,
                 "observation container identity mismatch")

    def closure_facts(self):
        _require(type(self.watchdog_fired) is bool and type(self.watchdog_quiescent) is bool
                 and type(self.transport_disposed) is bool, "invalid shutdown attestation types")
        return self.watchdog_fired, self.watchdog_quiescent and self.transport_disposed

    def validate(self, slot, limits):
        self.validate_identity(slot)
        _require(self.covered_through_stop is True
                 and self.single_threaded_pools is True and self.watchdog_fired is False
                 and self.watchdog_quiescent is True and self.transport_disposed is True,
                 "incomplete shutdown, resource or disposal observations")
        _require(all(type(value) in (int, float) and 0 < value <= _CPU_SECONDS for value in (
            self.process_cpu_seconds, self.container_cpu_seconds,
        )), "CPU observation outside bounds")
        _require(type(self.peak_threads) is int and self.peak_threads >= 1, "missing thread observations")
        _require(all(type(value) is int and 0 < value <= bound for value, bound in (
            (self.process_peak_bytes, _MEMORY_BYTES), (self.container_peak_bytes, _MEMORY_BYTES),
            (self.host_transfer_peak_bytes, limits.host_transfer_bytes),
            (self.daemon_transfer_peak_bytes, limits.daemon_transfer_bytes),
        )), "memory observation outside bounds")


class QualificationFailure(Exception):
    """Preserve the first failure and attach only fixed, sanitized facts."""

    def __init__(self, stage, *, residue=False, evidence=None):
        self.stage = stage
        self.residue = residue
        self.evidence = {} if evidence is None else evidence
        self.recovery = {}
        super().__init__(stage)


class _UnconfirmedCancellation(RuntimeError):
    pass


def _host_message(sock, payload, deadline):
    request = _canonical(payload)
    _require(0 < len(request) <= 8192, "host request exceeds control bound")
    _write_all(sock, len(request).to_bytes(4, "big"), deadline, sock.send)
    _write_all(sock, request, deadline, sock.send)

    def read_exact(size):
        parts = bytearray()
        while len(parts) < size:
            chunk = _socket_read(sock, size - len(parts), deadline)
            _require(bool(chunk), "incomplete host receipt")
            parts.extend(chunk)
        return parts

    size = int.from_bytes(read_exact(4), "big")
    _require(0 < size <= 8192, "host receipt exceeds control bound")
    raw = read_exact(size)
    _remaining(deadline)
    receipt = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_number)
    _require(_canonical(receipt) == raw, "noncanonical host receipt")
    return receipt


class HostOperation:
    """One pre-opened request and independent cancellation channel.

    The selected-host adapter must bind both channels to a single operation.
    Work and cancellation use absolute deadlines on the shared host clock.
    The adapter must enforce them even when neither channel delivers a reply.
    Quiescence covers tasks created by the operation, including partial
    launches. Armed watchdogs are owned by the registered slot through
    collect/discard, and a successful comparator launch transfers its
    deadline-bound child to join/abort. Quiescence covers the remaining work
    of each command. Cancellation fences late requests as well as fully
    received ones.
    Only bounded control facts cross the channels.
    """

    def __init__(self, request_socket, cancel_socket):
        import socket

        _require(request_socket is not cancel_socket
                 and all(isinstance(sock, socket.socket) for sock in (request_socket, cancel_socket)),
                 "operation requires independent connected sockets")
        for sock in (request_socket, cancel_socket):
            sock.setblocking(False)
        self._request = request_socket
        self._cancel = cancel_socket

    def close(self):
        request, cancel = self._request, self._cancel
        self._request = self._cancel = None
        try:
            if request is not None:
                _close_socket(request)
        finally:
            if cancel is not None:
                _close_socket(cancel)

    def run(self, command, arguments, deadline, cancel_seconds, *, invalidate=None):
        work_end = deadline - cancel_seconds
        try:
            _remaining(work_end)
        except TimeoutError:
            self.close()
            raise
        try:
            try:
                response = _host_message(
                    self._request, {"operation": command, "arguments": arguments,
                                    "workBy": work_end, "completeBy": deadline}, work_end,
                )
                _keys(response, ("ok", "quiescent", "disposed", "result"))
                _require(response["quiescent"] is True and response["disposed"] is True
                         and type(response["ok"]) is bool, "host operation completion unverified")
                _remaining(work_end)
            except BaseException:
                if invalidate is not None:
                    invalidate()
                request, self._request = self._request, None
                try:
                    _close_socket(request)
                finally:
                    try:
                        proof = _host_message(self._cancel, {"cancel": True, "completeBy": deadline}, deadline)
                        _matches(proof, {"quiescent": True, "disposed": True})
                        _remaining(deadline)
                    except BaseException:
                        raise _UnconfirmedCancellation("host cancellation or disposal unverified") from None
                raise
            _require(response["ok"], "host operation rejected")
            return response["result"]
        finally:
            self.close()


class HostOperations:
    """Pre-opened capabilities keyed by (slot number, operation name).

    Slot zero identifies the shared comparator. The adapter supplies
    preflight, collect, cleanup, and ownership-aware discard for each slot.
    Preflight must arm an independent native-stop watchdog for the registered
    container and enforce the hard expiry of the task's private supervisor,
    daemon transfer and comparator holders. These protections must continue
    if the supervisor stalls or loses control traffic. Collect confirms
    watchdog quiescence and disposal at native stop.
    Comparator capabilities are launch, join and abort. Launch must attest
    isolation, bind the pipes and transfer the live child to join/abort under
    an independently enforced absolute expiry. No successful launch may
    leave an untracked child or extend that expiry.
    Join reports native exit, reaping, closed pipes and verified disposal.
    Abort fences launch, closes remaining endpoints, terminates and reaps
    the same process or proves that it never started. A failed preflight
    discard may remove only registrants the adapter verifies belong to this
    task, and confirms that prior operation work cannot mutate them later.
    """

    def __init__(self, operations):
        self._operations = dict(operations)
        expected = {(slot, name) for slot in (1, 2) for name in ("preflight", "collect", "cleanup", "discard")}
        expected.update((0, name) for name in ("launch", "join", "abort"))
        _require(self._operations.keys() == expected
                 and all(type(value) is HostOperation for value in self._operations.values())
                 and len({id(value) for value in self._operations.values()}) == len(expected),
                 "host lifecycle adapter unavailable")
        endpoints = [sock.fileno() for op in self._operations.values() for sock in (op._request, op._cancel)]
        _require(all(fd >= 0 for fd in endpoints) and len(set(endpoints)) == len(endpoints),
                 "host operation channels are not exclusive")

    def run(self, slot, command, arguments, deadline, reserve, *, invalidate=None):
        operation = self._operations.pop((slot, command))
        return operation.run(command, arguments, deadline, reserve, invalidate=invalidate)

    def close(self):
        failed = False
        interrupted = False
        while self._operations:
            _, operation = self._operations.popitem()
            try:
                operation.close()
            except OSError:
                failed = True
            except KeyboardInterrupt:
                interrupted = True
        if interrupted:
            raise KeyboardInterrupt
        if failed:
            raise OSError("host control closure not confirmed")


class _PrivatePairs:
    def __init__(self, deadline):
        self.deadline = deadline
        self.pairs = []
        self.buffers = []
        self.discarded = False

    def limit(self, deadline):
        if self.discarded:
            return deadline
        limit = min(deadline, self.deadline)
        if time.monotonic() >= self.deadline:
            self.discard()
            raise TimeoutError("private evidence retention expired")
        return limit

    def take(self, raw):
        _require(type(raw) is bytearray, "private payload needs mutable owned storage")
        if self.discarded or len(self.buffers) == 4 or any(raw is owned for owned in self.buffers):
            _wipe(raw)
            raise ValueError("private payload ownership rejected")
        self.buffers.append(raw)
        self.limit(self.deadline)

    def add(self, pair):
        _require(not self.discarded and len(self.pairs) < 2
                 and all(any(raw is held for held in self.buffers) for raw in pair),
                 "private pair ownership unverified")
        self.pairs.append(pair)
        self.limit(self.deadline)

    def discard(self):
        for raw in self.buffers:
            _wipe(raw)
        self.pairs.clear()
        self.buffers.clear()
        self.discarded = True


def _stop_container(engine, container, deadline, confirmation_seconds):
    # A stalled kill request cannot consume the time for native wait/inspect.
    try:
        engine.stop(container, deadline - confirmation_seconds)
    except (OSError, ValueError, KeyboardInterrupt):
        pass
    return _native_exit(engine, container, deadline)


def _from_receipt(kind, raw):
    _keys(raw, kind.__dataclass_fields__)
    return kind(**raw)


def _preflight(slot, identity, host, deadline, reserve, private, watchdog):
    from dataclasses import asdict

    result = host.run(
        slot.number, "preflight", {"slot": asdict(slot), "identity": asdict(identity), "watchdog": watchdog},
        deadline, reserve, invalidate=private.discard,
    )
    _keys(result, Preflight.__dataclass_fields__)
    observed = Preflight(**{**result, "identity": _from_receipt(Identity, result["identity"])})
    observed.validate(identity, slot, watchdog)


def _host_slot(host, slot, command, deadline, reserve, *, invalidate=None):
    return host.run(slot.number, command, {"container": slot.container_id}, deadline, reserve,
                    invalidate=invalidate)


def _recovery(failure, stage, error=None):
    if failure is None:
        failure = QualificationFailure(stage)
    if error is None:
        outcome = "confirmed"
    elif isinstance(error, _UnconfirmedCancellation):
        outcome = "unconfirmed"
    elif isinstance(error, TimeoutError):
        outcome = "expired"
    elif isinstance(error, KeyboardInterrupt):
        outcome = "interrupted"
    else:
        outcome = "failed"
    failure.recovery[stage] = outcome
    if outcome != "confirmed" and stage in ("nativeStop", "containerRemoval", "stagingCleanup",
                                             "rejectedPreflightDiscard", "unusedSlotDiscard",
                                             "comparatorDisposal", "hostControlClosure"):
        failure.residue = True
    if outcome == "unconfirmed":
        failure.residue = True
    return failure


def _admit_slot(ledger, slot, limits, engine, shutdown_engine, host, private):
    container = slot.container_id
    reserve = limits.cancel_seconds
    start = time.monotonic()
    wall_end = min(start + _WALL_SECONDS, private.deadline)
    deadline = wall_end - limits.shutdown_seconds
    watchdog = {
        "supervisorPid": os.getpid(), "stopAt": deadline,
        "killBy": wall_end - limits.confirm_stop_seconds, "confirmBy": wall_end,
        "retentionBy": private.deadline,
    }
    try:
        # The control service must arm its watchdog before Engine can start.
        preflight_end = private.limit(min(start + limits.cleanup_seconds, deadline))
        _preflight(slot, ledger.identity, host, preflight_end, reserve, private, watchdog)
        _remaining(deadline)
    except (Exception, KeyboardInterrupt) as error:
        private.discard()
        failure = _recovery(QualificationFailure("preflight"), "preflight", error)
        discard_end = time.monotonic() + limits.cleanup_seconds
        try:
            _require(_host_slot(host, slot, "discard", discard_end, reserve) is True,
                     "rejected preflight disposal not confirmed")
        except (Exception, KeyboardInterrupt) as recovery_error:
            _recovery(failure, "rejectedPreflightDiscard", recovery_error)
        else:
            _recovery(failure, "rejectedPreflightDiscard")
        raise failure from None

    state = stopped_at = None
    transfer_wall = None
    observation_summary = None
    closure_confirmed = False
    removed = staging_clean = False
    local_timeout_occurred = False
    host_watchdog_fired = None
    failure = None
    stage = "start"
    try:
        engine.start(container, deadline)
        stage = "transfer"
        transfer_start = time.monotonic()
        pair = _transfer(engine, ledger.identity, slot, min(deadline, transfer_start + limits.transfer_seconds), private)
        private.add(pair)
        transfer_wall = time.monotonic() - transfer_start

        stage = "native-exit"
        state = _native_exit(engine, container, deadline)
        stopped_at = time.monotonic()
        if state["OOMKilled"] is True:
            stage = "oom"
        _require(stopped_at < wall_end and state["ExitCode"] == 0 and state["OOMKilled"] is False
                 and state["Error"] == "", "unsuccessful native exit")
    except (Exception, KeyboardInterrupt) as error:
        private.discard()
        local_timeout_occurred = isinstance(error, TimeoutError) and stopped_at is None
        failure = QualificationFailure("watchdog" if local_timeout_occurred else stage)
        if stopped_at is None:
            try:
                state = _stop_container(shutdown_engine, container, wall_end, limits.confirm_stop_seconds)
                stopped_at = time.monotonic()
            except (Exception, KeyboardInterrupt) as stop_error:
                _recovery(failure, "nativeStop", stop_error)
            else:
                _recovery(failure, "nativeStop")

    def cleanup_limit(phase_end):
        nonlocal failure
        try:
            return private.limit(phase_end)
        except TimeoutError as error:
            failure = _recovery(failure, "privateRetention", error)
            return phase_end

    if stopped_at is not None:
        cleanup_end = stopped_at + limits.cleanup_seconds
        # Leave a share of the one post-stop window for removal and staging.
        collect_end = stopped_at + limits.cleanup_seconds / 2
        try:
            measured = _host_slot(host, slot, "collect", cleanup_limit(collect_end), reserve,
                                  invalidate=private.discard)
            observation = _from_receipt(Observation, measured)
            observation.validate_identity(slot)
            host_watchdog_fired, closure_confirmed = observation.closure_facts()
            observation_summary = observation.sanitized()
            observation.validate(slot, limits)
        except (Exception, KeyboardInterrupt) as error:
            private.discard()
            failure = _recovery(failure, "throughStopCollection", error)
            failure.residue |= not closure_confirmed

        try:
            shutdown_engine.remove(container, cleanup_limit(cleanup_end))
            removed = True
        except (Exception, KeyboardInterrupt) as error:
            private.discard()
            failure = _recovery(failure, "containerRemoval", error)

        try:
            _require(_host_slot(host, slot, "cleanup", cleanup_limit(cleanup_end), reserve,
                                invalidate=private.discard) is True, "staging cleanup not confirmed")
            staging_clean = True
        except (Exception, KeyboardInterrupt) as error:
            private.discard()
            failure = _recovery(failure, "stagingCleanup", error)

    evidence = {
        "slot": slot.number, "localTimeoutOccurred": local_timeout_occurred,
        "hostWatchdogFired": host_watchdog_fired, "nativeStopConfirmed": stopped_at is not None,
        "hostSecondsThroughStop": None if stopped_at is None else stopped_at - start,
        "nativeExitCode": None if state is None or not 0 <= state["ExitCode"] <= 255 else state["ExitCode"],
        "oomKilled": None if state is None else state["OOMKilled"] is True,
        "nativeErrorPresent": None if state is None else state.get("Error") != "",
        "transferWallSeconds": transfer_wall, "throughStop": observation_summary,
        "containerRemovalConfirmed": removed, "stagingCleanupConfirmed": staging_clean,
        "watchdogAndTransportClosureConfirmed": closure_confirmed,
    }
    if failure is not None:
        failure.evidence.update(evidence)
        raise failure from None
    try:
        private.limit(cleanup_end)
        _remaining(min(cleanup_end, private.deadline))
    except TimeoutError:
        private.discard()
        raise QualificationFailure("post-stop-deadline", evidence=evidence) from None
    return evidence


def _comparison_result(raw, limits):
    # The isolated process returns only a small, public result. Unlike the
    # private frame, its timing and maximum difference fields are JSON floats.
    _require(type(raw) is bytes and 0 < len(raw) <= 2048 and raw.isascii(),
             "invalid comparator response size")
    result = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_number)
    _require(_canonical(result) == raw, "noncanonical comparator outcome")
    _keys(result, (
        "passed", "orderedEvidenceEqual", "reportBytesEqual", "examples", "methodResults",
        "definedMetricPairs", "maxMetricDifference", "reportSha256", "peakBytes", "wallSeconds",
    ))
    _require(all(type(result[key]) is bool for key in ("passed", "orderedEvidenceEqual", "reportBytesEqual"))
             and type(result["examples"]) is int and result["examples"] == 2157
             and type(result["methodResults"]) is int and result["methodResults"] == 6
             and type(result["definedMetricPairs"]) is int and 18 <= result["definedMetricPairs"] <= 24
             and type(result["maxMetricDifference"]) in (int, float) and 0 <= result["maxMetricDifference"] <= 35
             and type(result["peakBytes"]) is int and 0 < result["peakBytes"] <= limits.comparison_bytes
             and type(result["wallSeconds"]) in (int, float) and 0 < result["wallSeconds"] <= limits.comparison_seconds,
             "invalid comparator outcome")
    _require(result["passed"] == (
        result["orderedEvidenceEqual"] and result["reportBytesEqual"]
        and result["maxMetricDifference"] <= _TOLERANCE
    ) and (_hex(result["reportSha256"], 64) if result["reportBytesEqual"] else result["reportSha256"] is None),
             "inconsistent comparator outcome")
    return result


class ComparatorPipes:
    """One-shot anonymous input and output owned directly by the supervisor."""

    def __init__(self, input_fd, output_fd):
        import fcntl

        _require(type(input_fd) is int and type(output_fd) is int
                 and input_fd >= 0 and output_fd >= 0 and input_fd != output_fd,
                 "comparator pipes unavailable")
        for fd, mode in ((input_fd, os.O_WRONLY), (output_fd, os.O_RDONLY)):
            _require(stat.S_ISFIFO(os.fstat(fd).st_mode)
                     and re.fullmatch(r"pipe:\[[0-9]+\]", os.readlink(f"/proc/self/fd/{fd}"))
                     and fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == mode,
                     "comparator needs anonymous pipes")
            os.set_inheritable(fd, False)
            os.set_blocking(fd, False)
        self.input_fd = input_fd
        self.output_fd = output_fd

    def _close_input(self):
        if self.input_fd is not None:
            fd, self.input_fd = self.input_fd, None
            os.close(fd)

    def close(self):
        try:
            self._close_input()
        finally:
            if self.output_fd is not None:
                fd, self.output_fd = self.output_fd, None
                os.close(fd)

    def exchange(self, ledger_raw, pairs, deadline):
        for part in _comparison_chunks(ledger_raw, pairs):
            _write_all(self.input_fd, part, deadline, lambda view: os.write(self.input_fd, view))
        self._close_input()
        response = bytearray()
        while True:
            _wait_io(self.output_fd, deadline)
            try:
                part = os.read(self.output_fd, 2049 - len(response))
            except BlockingIOError:
                continue
            if not part:
                _remaining(deadline)
                return bytes(response)
            response.extend(part)
            _require(len(response) <= 2048, "comparator response exceeds control bound")


def _run_comparator(ledger, limits, host, pipes, private):
    from dataclasses import asdict

    reserve = limits.cancel_seconds
    launched = False
    token = None
    try:
        deadline = private.limit(time.monotonic() + limits.comparison_seconds)
        work_end = deadline - 4 * reserve
        join_end = deadline - 2 * reserve
        seconds = math.floor(_remaining(work_end - reserve) * 1_000_000) / 1_000_000
        _require(seconds > 0, "insufficient comparator retention")
        launched = True
        started = host.run(0, "launch", {
            "memoryBytes": limits.comparison_bytes, "wallSeconds": seconds,
            "expiresAt": join_end - reserve, "retentionBy": private.deadline,
        }, work_end, reserve, invalidate=private.discard)
        _keys(started, ("token", "isolated", "privatePipesBound", "ownershipTransferred", "expiresAt"))
        token = started["token"] if _hex(started["token"], 32) else None
        _require(token is not None, "invalid comparator ownership token")
        _matches(started, {
            "token": token, "isolated": True, "privatePipesBound": True,
            "ownershipTransferred": True, "expiresAt": join_end - reserve,
        })
        raw = pipes.exchange(_canonical(asdict(ledger)), private.pairs, work_end)
        pipes.close()

        joined = host.run(0, "join", {"token": token}, join_end, reserve, invalidate=private.discard)
        _matches(joined, {"token": token, "exitCode": 0, "reaped": True,
                           "pipesClosed": True, "privateDisposed": True})
        result = _comparison_result(raw, limits)
        _require(not result["reportBytesEqual"] or result["reportSha256"] == _sha(private.pairs[0][1]),
                 "comparator report identity differs")
        _remaining(deadline)
    except (Exception, KeyboardInterrupt) as error:
        failure = _recovery(QualificationFailure("comparison"), "comparatorRun", error)
        # No further writes are possible after closing our pipe ends.
        private.discard()
        try:
            pipes.close()
        except OSError as close_error:
            _recovery(failure, "comparatorDisposal", close_error)
        if launched:
            try:
                disposed = host.run(0, "abort", {"token": token}, deadline, reserve)
                _matches(disposed, {"fenced": True, "reapedOrAbsent": True,
                                    "pipesClosed": True, "privateDisposed": True})
            except (Exception, KeyboardInterrupt) as abort_error:
                _recovery(failure, "comparatorDisposal", abort_error)
            else:
                _recovery(failure, "comparatorDisposal")
        raise failure from None
    finally:
        private.discard()
    return result


class Supervisor:
    """One attempt across predeclared task-owned containers and capabilities."""

    def __init__(self, ledger, limits, engine, shutdown_engine, host, comparator_pipes):
        from threading import Lock

        _require(engine is not shutdown_engine, "shutdown requires an independent connection")
        _require(type(host) is HostOperations and type(comparator_pipes) is ComparatorPipes,
                 "selected-host lifecycle adapter unavailable")
        self.ledger = ledger
        self.limits = limits
        self.engine = engine
        self.shutdown_engine = shutdown_engine
        self.host = host
        self.comparator_pipes = comparator_pipes
        self._used = False
        self._lock = Lock()

    def run(self):
        with self._lock:
            _require(not self._used, "qualification slots already consumed")
            self._used = True
        private = _PrivatePairs(time.monotonic() + self.limits.retention_seconds)
        observations = []
        unattempted = list(self.ledger.slots)
        primary = None
        try:
            while unattempted:
                slot = unattempted.pop(0)
                evidence = _admit_slot(
                    self.ledger, slot, self.limits, self.engine, self.shutdown_engine, self.host, private,
                )
                observations.append(evidence)
            result = _run_comparator(self.ledger, self.limits, self.host, self.comparator_pipes, private)
        except QualificationFailure as error:
            primary = error
        except (Exception, KeyboardInterrupt) as error:
            primary = _recovery(QualificationFailure("supervisor"), "supervisor", error)
            primary.residue = True
        finally:
            private.discard()
            try:
                self.comparator_pipes.close()
            except (Exception, KeyboardInterrupt) as error:
                primary = _recovery(primary, "comparatorDisposal", error)
            for slot in unattempted:
                deadline = time.monotonic() + self.limits.cleanup_seconds
                try:
                    result = _host_slot(self.host, slot, "discard", deadline, self.limits.cancel_seconds)
                    _require(result is True, "unused slot cleanup not confirmed")
                except (Exception, KeyboardInterrupt) as error:
                    primary = _recovery(primary, "unusedSlotDiscard", error)
                else:
                    if primary is not None:
                        _recovery(primary, "unusedSlotDiscard")
            try:
                self.host.close()
            except (Exception, KeyboardInterrupt) as error:
                primary = _recovery(primary, "hostControlClosure", error)
        if primary is not None:
            if observations:
                primary.evidence["priorAdmittedSlots"] = observations
            raise primary from None
        return {"comparison": result, "slots": observations, "privateDisposed": True}


def _comparison_chunks(ledger_raw, pairs):
    yield len(ledger_raw).to_bytes(4, "big")
    yield ledger_raw
    for pair in pairs:
        for raw in pair:
            yield len(raw).to_bytes(4, "big")
            yield memoryview(raw).toreadonly()


def _read_comparison_field(stream, bound):
    header = stream.read(4)
    _require(len(header) == 4, "incomplete comparator field header")
    size = int.from_bytes(header, "big")
    _require(0 < size <= bound, "comparator field exceeds bound")
    raw = stream.read(size)
    _require(len(raw) == size, "incomplete comparator field")
    return raw


def _run_compare(args, start):
    import resource
    import signal

    _require(re.fullmatch(r"[0-9]{1,12}", args.memory_bytes)
             and re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6})?", args.wall_seconds), "invalid comparator limits")
    budget, wall = int(args.memory_bytes), float(args.wall_seconds)
    _require(budget > 0 and wall > 0, "invalid comparator limits")
    resource.setrlimit(resource.RLIMIT_AS, (budget, budget))
    deadline = start + wall

    def checkpoint():
        _remaining(deadline)

    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGALRM})
    signal.setitimer(signal.ITIMER_REAL, _remaining(deadline))
    stream = sys.stdin.buffer
    document = _decode(_read_comparison_field(stream, 4096), 4096, 80)
    _keys(document, ("identity", "slots"))
    _keys(document["identity"], Identity.__dataclass_fields__)
    _require(type(document["slots"]) is list and len(document["slots"]) == 2, "invalid comparator ledger")
    for slot in document["slots"]:
        _keys(slot, Slot.__dataclass_fields__)
    ledger = Ledger(Identity(**document["identity"]), tuple(Slot(**value) for value in document["slots"]))
    first = _read_comparison_field(stream, _FRAME_BYTES), _read_comparison_field(stream, _REPORT_BYTES)
    second = _read_comparison_field(stream, _FRAME_BYTES), _read_comparison_field(stream, _REPORT_BYTES)
    _require(not stream.read(1), "extra comparator input")
    result = compare_admitted(ledger, first, second, checkpoint=checkpoint)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    seconds = time.monotonic() - start
    _require(0 < peak <= budget and 0 < seconds <= wall, "comparator resources outside bounds")
    print(_canonical({**result, "peakBytes": peak, "wallSeconds": seconds}).decode("ascii"), end="", flush=True)
    return 0


def main(argv=None):
    start = time.monotonic()
    parser = _Parser(allow_abbrev=False)
    commands = parser.add_subparsers(dest="mode", required=True)
    evaluate = commands.add_parser("evaluate", allow_abbrev=False)
    evaluate.add_argument("--source", required=True)
    evaluate.add_argument("--output", required=True)
    evaluate.add_argument("--experiment-source-commit", required=True)
    compare = commands.add_parser("compare", allow_abbrev=False)
    compare.add_argument("--memory-bytes", required=True)
    compare.add_argument("--wall-seconds", required=True)
    args = parser.parse_args(argv)
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        return _reject(2, "qualification requires isolated bytecode-free launch")
    try:
        if args.mode == "evaluate":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return _run_evaluate(args, os.environ, start)
        return _run_compare(args, start)
    except (Exception, KeyboardInterrupt):
        return _reject(1, "qualification failed")


if __name__ == "__main__":
    sys.exit(main())
