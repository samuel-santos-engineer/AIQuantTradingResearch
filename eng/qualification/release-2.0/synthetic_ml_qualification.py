"""Release 2.0 WP02-C isolated evaluation, private transfer and comparison."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN
import hashlib
import http.client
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


def _decode(raw, limit, string_limit, integer_digits=6):
    """Bound token sizes and nesting before constructing any JSON objects."""
    _require(0 < len(raw) <= limit and raw[-1] == 10 and raw.isascii(), "invalid JSON bytes")
    depth = length = digits = 0
    in_string = escaped = False
    for byte in raw:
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
    obj = json.loads(raw.decode("ascii"), object_pairs_hook=_unique_object,
                     parse_constant=_reject_number, parse_float=_reject_number)
    _require(_canonical(obj) == raw, "noncanonical JSON")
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


def _split_binding(frame, report, name):
    start, end, size = _WINDOWS[name]
    _keys(frame, ("times", "labels"))
    times, labels = frame["times"], frame["labels"]
    _bits(labels, size)
    _require(type(times) is list and len(times) == size, "unexpected split size")
    first = datetime.strptime(start, _STAMP).replace(tzinfo=timezone.utc)
    _require(all(value == (first + timedelta(hours=index)).strftime(_STAMP)
                 for index, value in enumerate(times)), "split identity mismatch")
    negative, positive = labels.count("0"), labels.count("1")
    _require(name != "train" or bool(negative and positive), "one-class training split")
    _matches(report, {
        "startUtc": start, "endExclusiveUtc": end, "candleCount": size + 1,
        "eligibleCount": size, "negativeCount": negative, "positiveCount": positive,
    })
    return labels, negative, positive


def _result_binding(frame, report, labels, negative, positive):
    _keys(frame, ("predictions", *_COUNTS, *_METRICS, _REASON))
    predictions = frame["predictions"]
    _bits(predictions, len(labels))
    counts = [0, 0, 0, 0]
    for actual, prediction in zip(labels, predictions, strict=True):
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


def _validate_pair(frame_bytes, report_bytes, identity, slot):
    frame = _decode(frame_bytes, _FRAME_BYTES, _WINDOWS["train"][2])
    report = _decode(report_bytes, _REPORT_BYTES, len(_REPORT_RUNTIME["pythonBaseDigest"]))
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
        support = _split_binding(frame["splits"][name], report["splits"][name], name)
        if name in _SLICES:
            _keys(frame["results"][name], _METHODS)
            _keys(report["results"][name], _METHODS)
            for method in _METHODS:
                metrics[name, method] = _result_binding(
                    frame["results"][name][method], report["results"][name][method], *support,
                )
    return frame, metrics


def compare_admitted(ledger, first, second):
    """Revalidate the original byte pairs supplied by the trusted supervisor."""
    first_frame, first_scores = _validate_pair(*first, ledger.identity, ledger.slots[0])
    second_frame, second_scores = _validate_pair(*second, ledger.identity, ledger.slots[1])
    ordered_match = first_frame["splits"] == second_frame["splits"]
    maximum = 0.0
    defined = 0
    for name, method in first_scores:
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
    raw[:] = bytes(len(raw))


class Engine:
    """Docker Engine operations on a connection provided by the trusted host.

    The factory takes a remaining-time timeout in seconds and returns an
    HTTPConnection for the already authorized daemon. No daemon discovery,
    address selection, credential loading or container creation happens here.
    """

    def __init__(self, connection_factory, api_version):
        _require(type(api_version) is str and re.fullmatch(r"v[0-9]+\.[0-9]+", api_version),
                 "invalid Engine API version")
        self._connection_factory = connection_factory
        self._api = "/" + api_version

    def _exchange(self, method, endpoint, deadline, limit, body=None):
        connection = self._connection_factory(_remaining(deadline))
        raw = bytearray()
        try:
            headers = {"Accept-Encoding": "identity", "Connection": "close"}
            if body is not None:
                headers["Content-Type"] = "application/x-tar"
            connection.request(method, self._api + endpoint, body=body, headers=headers)
            with connection.getresponse() as response:
                lengths = [value for key, value in response.getheaders() if key.lower() == "content-length"]
                encodings = [value for key, value in response.getheaders() if key.lower() == "transfer-encoding"]
                _require(response.getheader("Content-Encoding", "identity") == "identity"
                         and len(lengths) <= 1 and (not encodings or encodings == ["chunked"] and not lengths),
                         "unexpected Engine response framing")
                if lengths:
                    _require(re.fullmatch(r"[0-9]{1,9}", lengths[0]) and int(lengths[0]) <= limit,
                             "Engine body exceeds wire limit")
                while True:
                    remaining = _remaining(deadline)
                    if connection.sock is not None:
                        connection.sock.settimeout(remaining)
                    chunk = response.read(min(8192, limit + 1 - len(raw)))
                    if not chunk:
                        break
                    raw.extend(chunk)
                    _require(len(raw) <= limit, "Engine body exceeds wire limit")
                _require(not lengths or len(raw) == int(lengths[0]), "incomplete Engine body")
                _remaining(deadline)
                return response.status, raw
        except BaseException:
            _wipe(raw)
            raise
        finally:
            connection.close()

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
    return state


def _transfer(engine, identity, slot, deadline):
    container = slot.container_id
    while True:
        frame = engine.get_archive(container, _FRAME, deadline, _FRAME_BYTES, pending=True)
        if frame is not None:
            break
        _require(_running(_container_state(engine, container, deadline)), "container stopped before readiness")
        time.sleep(min(_POLL_SECONDS, _remaining(deadline)))

    report = None
    try:
        report = engine.get_archive(container, _REPORT, deadline, _REPORT_BYTES)
        _validate_pair(frame, report, identity, slot)
        engine.put_marker(container, _ack_bytes(slot.nonce, _sha(frame), _sha(report)), deadline)
        return frame, report
    except BaseException:
        _wipe(frame)
        if report is not None:
            _wipe(report)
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

    def __post_init__(self):
        seconds = (self.shutdown_seconds, self.cleanup_seconds, self.retention_seconds,
                   self.transfer_seconds, self.comparison_seconds)
        _require(all(type(value) in (int, float) and math.isfinite(value) and value > 0 for value in seconds)
                 and self.shutdown_seconds + self.transfer_seconds <= _WALL_SECONDS,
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

    def validate(self, identity, slot):
        _require(self.identity == identity and self.container_id == slot.container_id
                 and self.fixed_isolation_verified is True and self.monitoring_ready is True,
                 "missing verified isolation or resource monitoring")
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

    def validate(self, slot, limits):
        _require(self.container_id == slot.container_id and self.covered_through_stop is True
                 and self.single_threaded_pools is True, "incomplete resource observations")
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
    """A fixed, sanitized supervisor disposition."""

    def __init__(self, stage, residue=False, evidence=None):
        self.stage = stage
        self.residue = residue
        self.evidence = {} if evidence is None else evidence
        super().__init__(stage)


def _bounded(action, deadline, discard=None):
    """Leave the shutdown path available even when a client operation hangs."""
    from threading import Event, Lock, Thread

    complete = Event()
    lock = Lock()
    result = []
    expired = False

    def call():
        try:
            value = action()
            outcome = True, value
        except TimeoutError:
            outcome = False, TimeoutError("bounded supervisor operation expired")
        except BaseException:
            outcome = False, None
        with lock:
            if expired:
                if outcome[0] and discard is not None:
                    discard(outcome[1])
            else:
                result.append(outcome)
            complete.set()

    _remaining(deadline)
    Thread(target=call, daemon=True).start()
    complete.wait(max(0, deadline - time.monotonic()))
    with lock:
        if not result or time.monotonic() >= deadline:
            expired = True
            if result and result[0][0] and discard is not None:
                discard(result[0][1])
            raise TimeoutError("bounded supervisor operation expired")
        success, value = result[0]
    if not success and value is not None:
        raise value
    _require(success, "bounded supervisor operation rejected")
    return value


def _discard_pair(pair):
    for raw in pair:
        _wipe(raw)


def _stop_container(engine, container, deadline):
    # A failed stop request still requires a native state check. The client
    # used for shutdown is independent of the client that may have stalled.
    try:
        engine.stop(container, deadline)
    except (OSError, ValueError, http.client.HTTPException):
        pass
    return _native_exit(engine, container, deadline)


def _admit_slot(ledger, slot, limits, engine, shutdown_engine, host, retention_deadline):
    """Return private bytes only after transfer, native success and cleanup.

    The trusted host supplies preflight, sampling and staging cleanup for its
    own resources. Preflight returns Preflight after checking ownership,
    effective limits, fresh staging, immutable pins and the owner-approved
    slot launch configuration. Collection returns Observation.
    Cleanup must verify absence of task staging and all task-owned residue.
    """
    container = slot.container_id
    preflight_deadline = min(retention_deadline, time.monotonic() + limits.cleanup_seconds)
    stage = "preflight"
    pair = None
    owned = started = stopped = clean = False
    watchdog_fired = False
    native_state = None
    start = transfer_wall = host_wall = 0.0
    try:
        observed = _bounded(lambda: host.preflight(slot, ledger.identity, preflight_deadline),
                            preflight_deadline)
        _require(type(observed) is Preflight, "missing host preflight evidence")
        observed.validate(ledger.identity, slot)
        owned = True

        start = time.monotonic()
        wall_deadline = start + _WALL_SECONDS
        operation_deadline = min(wall_deadline - limits.shutdown_seconds, retention_deadline)
        stage = "start"
        started = True
        _bounded(lambda: engine.start(container, operation_deadline), operation_deadline)

        stage = "transfer"
        transfer_start = time.monotonic()
        transfer_deadline = min(operation_deadline, transfer_start + limits.transfer_seconds)
        pair = _bounded(lambda: _transfer(engine, ledger.identity, slot, transfer_deadline),
                        transfer_deadline, _discard_pair)
        transfer_wall = time.monotonic() - transfer_start

        stage = "native-exit"
        native_state = _bounded(lambda: _native_exit(engine, container, operation_deadline), operation_deadline)
        stopped = True
        host_wall = time.monotonic() - start
        if native_state["OOMKilled"] is True:
            stage = "oom"
        _require(native_state["ExitCode"] == 0 and native_state["OOMKilled"] is False
                 and native_state["Error"] == "", "unsuccessful native exit")

        stage = "resources"
        metrics_deadline = min(retention_deadline, time.monotonic() + limits.cleanup_seconds)
        observation = _bounded(lambda: host.collect(slot, metrics_deadline), metrics_deadline)
        _require(type(observation) is Observation, "missing resource evidence")
        observation.validate(slot, limits)
        stage = "admitted"
    except Exception as error:
        if isinstance(error, TimeoutError) and started and not stopped:
            watchdog_fired = True
            stage = "watchdog"
        if pair is not None:
            _discard_pair(pair)
            pair = None
    finally:
        if started and not stopped:
            try:
                native_state = _bounded(lambda: _stop_container(shutdown_engine, container, wall_deadline),
                                        wall_deadline)
                stopped = True
                host_wall = time.monotonic() - start
            except Exception:
                stopped = False
        if owned and (stopped or not started):
            cleanup_deadline = time.monotonic() + limits.cleanup_seconds

            def cleanup():
                shutdown_engine.remove(container, cleanup_deadline)
                return host.cleanup(slot, cleanup_deadline)

            try:
                clean = _bounded(cleanup, cleanup_deadline) is True
            except Exception:
                clean = False
        if not clean and pair is not None:
            _discard_pair(pair)
            pair = None
    disposition = {
        "slot": slot.number, "watchdogFired": watchdog_fired, "nativeStopConfirmed": stopped,
        "cleanupConfirmed": clean, "hostSecondsThroughStop": host_wall if stopped else None,
        "nativeExitCode": native_state["ExitCode"] if native_state else None,
        "oomKilled": native_state.get("OOMKilled") is True if native_state else None,
    }
    if not owned:
        raise QualificationFailure("preflight", residue=True, evidence=disposition)
    if not clean:
        reason = "cleanup" if stopped or not started else "unconfirmed-stop"
        raise QualificationFailure(reason, residue=True, evidence=disposition)
    if pair is None:
        raise QualificationFailure(stage, evidence=disposition)
    if time.monotonic() >= retention_deadline:
        _discard_pair(pair)
        raise QualificationFailure("retention")
    evidence = {
        key: value for key, value in vars(observation).items()
        if key not in ("container_id", "covered_through_stop", "single_threaded_pools")
    }
    return pair, {**evidence, "hostWallSeconds": host_wall, "transferWallSeconds": transfer_wall}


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


class Supervisor:
    """One attempt across the two predeclared, task-owned containers.

    The host provides its authorized Engine connections, effective resource
    observations and staging cleanup. It also launches compare with -I -B
    and the predeclared bounds in a separate, read-only staging root. Only
    the supervisor writes the comparator's private anonymous input stream.
    No host staging paths or daemon credentials are chosen by this module.
    """

    def __init__(self, ledger, limits, engine, shutdown_engine, host):
        from threading import Lock

        _require(engine is not shutdown_engine, "shutdown requires an independent connection")
        self.ledger = ledger
        self.limits = limits
        self.engine = engine
        self.shutdown_engine = shutdown_engine
        self.host = host
        self._used = False
        self._lock = Lock()

    def run(self):
        from dataclasses import asdict

        with self._lock:
            _require(not self._used, "qualification slots already consumed")
            self._used = True
        private = []
        unattempted = list(self.ledger.slots)
        observations = []
        comparator_started = False
        retention_deadline = time.monotonic() + self.limits.retention_seconds
        try:
            while unattempted:
                slot = unattempted.pop(0)
                pair, evidence = _admit_slot(
                    self.ledger, slot, self.limits, self.engine, self.shutdown_engine,
                    self.host, retention_deadline,
                )
                private.append(pair)
                observations.append(evidence)
            ledger_raw = _canonical(asdict(self.ledger))
            compare_deadline = min(retention_deadline, time.monotonic() + self.limits.comparison_seconds)
            comparator_started = True
            try:
                raw = _bounded(lambda: self.host.compare(
                    _comparison_chunks(ledger_raw, private), self.limits, compare_deadline,
                ), compare_deadline)
                result = _comparison_result(raw, self.limits)
                digest = _sha(private[0][1])
                _require(not result["reportBytesEqual"] or result["reportSha256"] == digest,
                         "comparator report identity differs")
            except Exception:
                raise QualificationFailure("comparison") from None
        finally:
            for pair in private:
                _discard_pair(pair)
            private.clear()
            if unattempted:
                try:
                    deadline = time.monotonic() + self.limits.cleanup_seconds
                    # The host verifies ownership before removing unused staging
                    # or a precreated container for a slot that never started.
                    unused = tuple(unattempted)
                    disposed = _bounded(lambda: self.host.discard_unused(unused, deadline), deadline)
                    _require(disposed is True, "unused staging cleanup not confirmed")
                except Exception:
                    raise QualificationFailure("unused-staging", residue=True) from None
            if comparator_started:
                try:
                    deadline = time.monotonic() + self.limits.cleanup_seconds
                    disposed = _bounded(lambda: self.host.dispose_comparator(deadline), deadline)
                    _require(disposed is True, "comparator disposal not confirmed")
                except Exception:
                    raise QualificationFailure("private-disposal", residue=True) from None
                if time.monotonic() >= retention_deadline:
                    raise QualificationFailure("retention")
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
    signal.setitimer(signal.ITIMER_REAL, _remaining(start + wall))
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
    result = compare_admitted(ledger, first, second)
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
