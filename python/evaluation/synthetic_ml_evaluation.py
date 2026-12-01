"""Deterministic offline evaluation of the existing synthetic chart handoff."""

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN
import hashlib
from importlib import metadata
import json
import math
from numbers import Real
import os
from pathlib import Path
import platform
import re
import stat
import sys
import tempfile
from types import MappingProxyType
import warnings


_SOURCE_ROOT = Path("/input/immutable-chart")
_OUTPUT_PATH = Path("/output/ml-evaluation.json")
_HOUR = timedelta(hours=1)
_UTC = timezone.utc
_STAMP = "%Y-%m-%dT%H:%M:%SZ"
_WINDOWS = {
    "train": (datetime(2026, 7, 3, tzinfo=_UTC), datetime(2026, 8, 26, tzinfo=_UTC)),
    "validation": (datetime(2026, 8, 26, tzinfo=_UTC), datetime(2026, 9, 13, tzinfo=_UTC)),
    "test": (datetime(2026, 9, 13, tzinfo=_UTC), datetime(2026, 10, 1, tzinfo=_UTC)),
}
_FEATURES = ("close", "volume", "sma20", "ema20", "rsi14", "macd", "macdHistogram", "atr14")
_FEATURE_ATTRIBUTES = ("close", "volume", "sma20", "ema20", "rsi14", "macd", "macd_histogram", "atr14")
_METHODS = ("logistic", "trainPrior", "pastDirection")
_METRIC_LIMITS = {"accuracy": 1, "balancedAccuracy": 1, "logLoss": 35, "brier": 1}
_COUNTS = ("tn", "fp", "fn", "tp")
_REPORT_LIMIT = 262_144
_MEMBER_LIMIT = 1_048_576
_MEMBER_NAME = "1h-90D.json"
_MEMBER_BYTES = 967_484
_MANIFEST_NAMES = tuple(
    f"{interval}-{window}.json"
    for interval in ("1h", "4h", "1d")
    for window in ("1D", "7D", "30D", "90D")
)
_REPORT_IDENTITY = {
    "schema": "aiq-synthetic-ml-report-v1",
    "experimentId": "aiq-synthetic-direction-v1",
    "featureVersion": "aiq-direction-features-v1",
    "labelVersion": "aiq-next-close-up-v1",
    "splitVersion": "aiq-utc-60-20-20-purge-v1",
}
_SOURCE = {
    "instrument": "btc-like-simulation",
    "interval": "1h",
    "range": "90D",
    "generatorVersion": "aiq-synthetic-ohlcv-v1",
    "seed": 114,
    "manifestSha256": "0c7b3a415d551dde753382c741f581d8aab4683880228bcfd904e53a0823cf84",
    "memberSha256": "7da286b98089c5a3524f32dbda2b4c8a8b96320680ae7a766a5f6a13900472b2",
    "datasetFingerprint": "5b187d5bea1fd202077c33713855f9c0518446ce6a8864a5249daa0e7e45dc29",
    "windowFingerprint": "0346dcb017ad45a4867d34d458db777d02215843f1a555ef7038bf9b80140d9e",
    "calculationVersion": "aiq-ta-v1",
    "atrCalculationVersion": "aiq-atr-wilder-v1",
    "visibleCount": 2160,
    "warmup": 250,
}
_MODEL = {
    "scaler": "standard-scaler-v1", "candidate": "logistic", "solver": "lbfgs",
    "regularization": "l2", "c": "1.0", "maxIter": 200, "tol": "1e-8", "seed": 114, "threads": 1,
}
_DEPENDENCIES = {
    "numpy": "2.5.1", "scipy": "1.18.1", "scikitLearn": "1.9.0", "threadpoolctl": "3.7.0",
}
_EXPECTED_CPYTHON = "3.13.16"
_REPORT_RUNTIME_FIELDS = {
    "platform": "linux/amd64",
    # This field records the frozen base pin, not the running image's identity.
    "pythonBaseDigest": "sha256:8fb4cfa1a2616d7b8e0c2175cc6ad68f5729c34ea8488c0b360d2934b7be9024",
    **_DEPENDENCIES,
}
_THREAD_VARIABLES = (
    "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS", "NUMEXPR_NUM_THREADS",
)
_PAYLOAD = {
    **{key: _SOURCE[key] for key in (
        "instrument", "interval", "range", "datasetFingerprint", "windowFingerprint",
        "calculationVersion", "atrCalculationVersion", "warmup",
    )},
    "label": "BTC-like Market Simulation — Synthetic Historical OHLCV",
    "coverageStartUtc": "2025-10-26T00:00:00Z",
    "endExclusiveUtc": "2026-10-01T00:00:00Z",
    "calculationStartUtc": "2026-06-22T14:00:00Z",
    "calculationCount": 2410,
    "publicRuntimeVerified": False,
}
_SIGNED_FIELDS = {"bollingerLower", "macd", "macdSignal", "macdHistogram"}
_FIELD_SCALES = {
    "open": 4, "high": 4, "low": 4, "close": 4, "volume": 3,
    **dict.fromkeys(("sma20", "ema20", "bollingerLower", "bollingerMiddle", "bollingerUpper",
                     "rsi14", "macd", "macdSignal", "macdHistogram", "atr14"), 12),
}


@dataclass(frozen=True)
class Candle:
    time_utc: datetime
    close: Decimal
    volume: Decimal
    sma20: Decimal
    ema20: Decimal
    rsi14: Decimal
    macd: Decimal
    macd_histogram: Decimal
    atr14: Decimal


@dataclass(frozen=True)
class Example:
    time_utc: datetime
    features: tuple[float, ...]
    label: int
    past_direction: int


@dataclass(frozen=True)
class MethodResult:
    probabilities: tuple[float, ...]
    predictions: tuple[int, ...]
    scores: Mapping[str, int | float | str | None]


@dataclass(frozen=True)
class Evaluation:
    validation: Mapping[str, MethodResult]
    test: Mapping[str, MethodResult]


def _keys(value, fields):
    if not isinstance(value, dict) or value.keys() != set(fields):
        raise ValueError("unexpected object fields")


def _matches(value, expected):
    if any(type(value[key]) is not type(item) or value[key] != item for key, item in expected.items()):
        raise ValueError("unexpected contract value")


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def _reject_constant(_):
    raise ValueError("nonfinite JSON constant")


def _decode(raw):
    if not raw.endswith(b"\n") or raw.endswith(b"\n\n") or b"\r" in raw:
        raise ValueError("invalid source line endings")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant)


def _check_source_inode(info, kind):
    if not kind(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError("unsafe source ownership or file type")


def _open_source_root(root):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        _check_source_inode(os.fstat(fd), stat.S_ISDIR)
        for part in root.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            _check_source_inode(os.fstat(fd), stat.S_ISDIR)
        return fd
    except BaseException:
        os.close(fd)
        raise


def _file_snapshot(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _read_member(root_fd, name, limit):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        _check_source_inode(before, stat.S_ISREG)
        if not 0 < before.st_size <= limit:
            raise ValueError("source size outside bounds")
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        current = os.stat(name, dir_fd=root_fd, follow_symlinks=False)
        if len(raw) != before.st_size or _file_snapshot(before) != _file_snapshot(after):
            raise ValueError("source changed during read")
        if _file_snapshot(after) != _file_snapshot(current):
            raise ValueError("source path replaced during read")
        return raw


def _validate_manifest(raw):
    if hashlib.sha256(raw).hexdigest() != _SOURCE["manifestSha256"]:
        raise ValueError("unexpected manifest digest")
    manifest = _decode(raw)
    identity = {"schema": "aiq-chart-handoff-candidate-v4",
                "generatorVersion": _SOURCE["generatorVersion"], "seed": _SOURCE["seed"]}
    _keys(manifest, (*identity, "files"))
    _matches(manifest, identity)
    entries = manifest["files"]
    if not isinstance(entries, list) or len(entries) != len(_MANIFEST_NAMES):
        raise ValueError("unexpected manifest size")
    for name, entry in zip(_MANIFEST_NAMES, entries):
        _keys(entry, ("name", "bytes", "sha256"))
        if entry["name"] != name or type(entry["bytes"]) is not int or not 0 < entry["bytes"] <= _MEMBER_LIMIT:
            raise ValueError("unexpected manifest inventory")
        if not _hex_digest(entry["sha256"], 64):
            raise ValueError("invalid member digest")
        if name == _MEMBER_NAME:
            _matches(entry, {"bytes": _MEMBER_BYTES, "sha256": _SOURCE["memberSha256"]})


def _wire_decimal(key, value):
    sign = "-?" if key in _SIGNED_FIELDS else ""
    scale = _FIELD_SCALES[key]
    pattern = rf"{sign}(?:0|[1-9][0-9]{{0,9}})\.[0-9]{{{scale}}}"
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("invalid fixed-decimal field")
    number = Decimal(value)
    if abs(number) > 3_000_000_000:
        raise ValueError("fixed-decimal field outside bounds")
    return number


def _parse_candle(row, opening):
    _keys(row, ("timeUtc", *_FIELD_SCALES))
    if row["timeUtc"] != opening.strftime(_STAMP):
        raise ValueError("invalid hourly source grid")
    values = {key: _wire_decimal(key, row[key]) for key in _FIELD_SCALES}
    low, high, opening_price, close = (values[key] for key in ("low", "high", "open", "close"))
    if not (0 < low <= min(opening_price, close) <= max(opening_price, close) <= high <= 1_000_000_000):
        raise ValueError("incoherent candle")
    if not (0 < values["sma20"] <= 1_000_000_000 and 0 < values["ema20"] <= 1_000_000_000
            and 0 <= values["rsi14"] <= 100 and 0 <= values["atr14"] <= 1_000_000_000):
        raise ValueError("indicator outside bounds")
    lower, middle, upper = (values[key] for key in ("bollingerLower", "bollingerMiddle", "bollingerUpper"))
    if not lower <= middle <= upper or middle != values["sma20"] or middle - lower != upper - middle:
        raise ValueError("incoherent Bollinger fields")
    if values["macdHistogram"] != values["macd"] - values["macdSignal"]:
        raise ValueError("incoherent MACD fields")
    return Candle(opening, *(values[key] for key in _FEATURES))


def read_source(root: Path) -> tuple[Candle, ...]:
    """Read and validate the two pinned handoff files from the fixed input root."""
    if root != _SOURCE_ROOT:
        raise ValueError("unexpected source root")
    try:
        fd = _open_source_root(root)
        try:
            if os.geteuid() == 0 or not os.fstatvfs(fd).f_flag & os.ST_RDONLY:
                raise ValueError("source requires a read-only mount and non-root evaluator")
            _validate_manifest(_read_member(fd, "manifest.json", 8192))
            raw = _read_member(fd, _MEMBER_NAME, _MEMBER_LIMIT)
            current_fd = _open_source_root(root)
            try:
                if not os.path.samestat(os.fstat(fd), os.fstat(current_fd)):
                    raise ValueError("source root replaced during read")
            finally:
                os.close(current_fd)
        finally:
            os.close(fd)
    except OSError as exc:
        raise ValueError("source unavailable or unsafe") from exc
    if len(raw) != _MEMBER_BYTES or hashlib.sha256(raw).hexdigest() != _SOURCE["memberSha256"]:
        raise ValueError("unexpected source member bytes")
    payload = _decode(raw)
    _keys(payload, (*_PAYLOAD, "candles"))
    _matches(payload, _PAYLOAD)
    rows = payload["candles"]
    if not isinstance(rows, list) or len(rows) != _SOURCE["visibleCount"]:
        raise ValueError("unexpected candle count")
    first = _WINDOWS["train"][0]
    return tuple(_parse_candle(row, first + index * _HOUR) for index, row in enumerate(rows))


def _aligned_utc(value):
    return (isinstance(value, datetime) and value.utcoffset() == timedelta(0)
            and not (value.minute or value.second or value.microsecond))


def prepare_split(
    candles: Sequence[Candle], start_utc: datetime, end_exclusive_utc: datetime,
) -> tuple[Example, ...]:
    """Create chronological examples, excluding the split's final feature row."""
    if not candles or not _aligned_utc(start_utc) or not _aligned_utc(end_exclusive_utc):
        raise ValueError("expected candles and aligned UTC bounds")
    first = candles[0].time_utc
    if not _aligned_utc(first) or any(
        not _aligned_utc(candle.time_utc) or candle.time_utc - first != index * _HOUR
        for index, candle in enumerate(candles)
    ):
        raise ValueError("candles are not an ordered hourly grid")
    start = (start_utc - first) // _HOUR
    end = (end_exclusive_utc - first) // _HOUR
    if start < 0 or end > len(candles) or end - start < 2:
        raise ValueError("incomplete or empty split")
    examples = []
    for index in range(start, end - 1):
        candle = candles[index]
        features = tuple(float(getattr(candle, name)) for name in _FEATURE_ATTRIBUTES)
        next_close = candles[index + 1].close
        prior_close = candles[index - 1].close if index else candle.close
        if not all(map(math.isfinite, features)) or not next_close.is_finite() or not prior_close.is_finite():
            raise ValueError("nonfinite candle value")
        examples.append(Example(candle.time_utc, features, int(next_close > candle.close),
                                int(candle.close > prior_close)))
    return tuple(examples)


def _binary(value):
    return type(value) is int and value in (0, 1)


def _bounded_real(value, ceiling):
    return isinstance(value, Real) and not isinstance(value, bool) and 0 <= value <= ceiling


def _direction(probability):
    return int(probability > 0.5)


def _direction_scores(tn, fp, fn, tp):
    negative, positive = tn + fp, fn + tp
    balanced = (tn / negative + tp / positive) / 2 if negative and positive else None
    return (tn + tp) / (negative + positive), balanced


def score(labels: Sequence[int], probabilities: Sequence[float]) -> dict:
    """Compute confusion counts and unrounded binary metrics in row order."""
    if not len(labels) or len(labels) != len(probabilities):
        raise ValueError("expected equally sized nonempty scores")
    if not all(map(_binary, labels)) or not all(_bounded_real(p, 1) for p in probabilities):
        raise ValueError("invalid label or probability")
    counts = [0, 0, 0, 0]
    log_terms, brier_terms = [], []
    for label, probability in zip(labels, probabilities):
        p = float(probability)
        counts[2 * label + _direction(p)] += 1
        q = min(1 - 1e-15, max(1e-15, p))
        log_terms.append(-math.log(q) if label else -math.log1p(-q))
        brier_terms.append((p - label) ** 2)
    accuracy, balanced = _direction_scores(*counts)
    return {
        **dict(zip(_COUNTS, counts)),
        "accuracy": accuracy,
        "balancedAccuracy": balanced,
        "balancedAccuracyReason": "ONE_CLASS" if balanced is None else None,
        "logLoss": math.fsum(log_terms) / len(labels),
        "brier": math.fsum(brier_terms) / len(labels),
    }


def _validate_examples(examples):
    if not examples:
        raise ValueError("empty example slice")
    first = examples[0].time_utc
    for index, example in enumerate(examples):
        if not _aligned_utc(example.time_utc) or example.time_utc != first + index * _HOUR:
            raise ValueError("examples are not an ordered hourly grid")
        if len(example.features) != len(_FEATURES) or not all(
            isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)
            for value in example.features
        ):
            raise ValueError("invalid example features")
        if not _binary(example.label) or not _binary(example.past_direction):
            raise ValueError("invalid example class")


def _check_thread_pools(threadpool_info):
    if any(pool["num_threads"] != 1 for pool in threadpool_info()
           if pool["user_api"] in ("blas", "openmp")):
        raise RuntimeError("unexpected native thread count")


def _logistic_probabilities(train, validation, test):
    # The CLI configures native thread variables before these imports.
    import numpy as np
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_info, threadpool_limits

    scaler = StandardScaler(copy=True, with_mean=True, with_std=True)
    model = LogisticRegression(
        solver="lbfgs", C=1.0, l1_ratio=0.0, dual=False, tol=1e-8, fit_intercept=True,
        intercept_scaling=1, class_weight=None, random_state=114, max_iter=200, verbose=0,
        warm_start=False, n_jobs=None,
    )

    def matrix(examples):
        return np.asarray([item.features for item in examples], dtype=np.float64)

    with threadpool_limits(limits=1):
        _check_thread_pools(threadpool_info)
        train_matrix = scaler.fit_transform(matrix(train))
        if not all(np.isfinite(value).all() for value in (train_matrix, scaler.mean_, scaler.var_, scaler.scale_)):
            raise RuntimeError("nonfinite fitted scaling")
        with warnings.catch_warnings():
            warnings.simplefilter("error", ConvergenceWarning)
            try:
                model.fit(train_matrix, [item.label for item in train])
            except (ConvergenceWarning, ValueError, ArithmeticError) as exc:
                raise RuntimeError("logistic fit failed") from exc
        if tuple(model.classes_) != (0, 1) or np.any(model.n_iter_ >= _MODEL["maxIter"]):
            raise RuntimeError("unexpected class order or iteration count")
        if not np.isfinite(model.coef_).all() or not np.isfinite(model.intercept_).all():
            raise RuntimeError("nonfinite fitted model")
        predictions = []
        for examples in (validation, test):
            transformed = scaler.transform(matrix(examples))
            if not np.isfinite(transformed).all():
                raise RuntimeError("nonfinite transformed features")
            probabilities = model.predict_proba(transformed)
            if probabilities.shape != (len(examples), 2) or not np.isfinite(probabilities).all():
                raise RuntimeError("invalid logistic probabilities")
            if np.any(probabilities < 0) or np.any(probabilities > 1):
                raise RuntimeError("logistic probabilities outside bounds")
            predictions.append(tuple(map(float, probabilities[:, 1])))
        _check_thread_pools(threadpool_info)
    return tuple(predictions)


def _method_results(examples, logistic, prior):
    labels = tuple(item.label for item in examples)
    probabilities = {
        "logistic": logistic,
        "trainPrior": (prior,) * len(examples),
        "pastDirection": tuple(float(item.past_direction) for item in examples),
    }
    return MappingProxyType({
        method: MethodResult(values, tuple(map(_direction, values)), MappingProxyType(score(labels, values)))
        for method, values in probabilities.items()
    })


def evaluate(
    train: Sequence[Example], validation: Sequence[Example], test: Sequence[Example],
) -> Evaluation:
    """Fit on train alone and score the three fixed methods on the later slices."""
    for examples in (train, validation, test):
        _validate_examples(examples)
    slices = (train, validation, test)
    if any(later[0].time_utc - earlier[-1].time_utc < 2 * _HOUR
           for earlier, later in zip(slices, slices[1:])):
        raise ValueError("a split is out of order or its target crosses a boundary")
    positive = sum(item.label for item in train)
    if not 0 < positive < len(train):
        raise ValueError("training requires both classes")
    prior = positive / len(train)
    validation_p, test_p = _logistic_probabilities(train, validation, test)
    return Evaluation(_method_results(validation, validation_p, prior), _method_results(test, test_p, prior))


def _hex_digest(value, length):
    return isinstance(value, str) and re.fullmatch(rf"[0-9a-f]{{{length}}}", value) is not None


def _python_version(value):
    return isinstance(value, str) and re.fullmatch(r"3\.13\.(?:0|[1-9][0-9]*)", value) is not None


def _split_identity(window):
    start, end = window
    count = (end - start) // _HOUR
    return {
        "startUtc": start.strftime(_STAMP), "endExclusiveUtc": end.strftime(_STAMP),
        "candleCount": count, "eligibleCount": count - 1,
    }


def _split_support(split, window):
    identity = _split_identity(window)
    _keys(split, (*identity, "negativeCount", "positiveCount"))
    _matches(split, identity)
    support = split["negativeCount"], split["positiveCount"]
    if any(type(count) is not int or count < 0 for count in support) or sum(support) != identity["eligibleCount"]:
        raise ValueError("invalid split support")
    return support


def _metric_text(value):
    rounded = Decimal(str(float(value))).quantize(Decimal("0.000001"), context=Context(rounding=ROUND_HALF_EVEN))
    return "0.000000" if rounded.is_zero() else format(rounded, "f")


def _encode_scores(scores, support):
    _keys(scores, (*_COUNTS, *_METRIC_LIMITS, "balancedAccuracyReason"))
    counts = tuple(scores[key] for key in _COUNTS)
    if any(type(count) is not int or count < 0 for count in counts):
        raise ValueError("invalid confusion count")
    tn, fp, fn, tp = counts
    if (tn + fp, fn + tp) != support:
        raise ValueError("confusion counts do not match support")
    accuracy, balanced = _direction_scores(*counts)
    reason = "ONE_CLASS" if balanced is None else None
    if scores["balancedAccuracyReason"] != reason or (scores["balancedAccuracy"] is None) != (balanced is None):
        raise ValueError("invalid balanced accuracy state")
    encoded = dict(scores)
    for key, ceiling in _METRIC_LIMITS.items():
        value = scores[key]
        if key == "balancedAccuracy" and balanced is None:
            continue
        if not _bounded_real(value, ceiling):
            raise ValueError("metric outside bounds")
        encoded[key] = _metric_text(value)
    if encoded["accuracy"] != _metric_text(accuracy):
        raise ValueError("accuracy disagrees with confusion counts")
    if balanced is not None and encoded["balancedAccuracy"] != _metric_text(balanced):
        raise ValueError("balanced accuracy disagrees with confusion counts")
    return encoded


def canonical_report(report: dict) -> bytes:
    """Validate, round and encode the assembled v1 report without mutating it."""
    _keys(report, (*_REPORT_IDENTITY, "features", "source", "provenance", "model", "splits", "results"))
    _matches(report, _REPORT_IDENTITY)
    if report["features"] != list(_FEATURES):
        raise ValueError("unexpected features")
    for key, expected in (("source", _SOURCE), ("model", _MODEL)):
        _keys(report[key], expected)
        _matches(report[key], expected)
    provenance = report["provenance"]
    _keys(provenance, (*_REPORT_RUNTIME_FIELDS, "experimentSourceCommit", "python"))
    _matches(provenance, _REPORT_RUNTIME_FIELDS)
    if not _hex_digest(provenance["experimentSourceCommit"], 40) or not _python_version(provenance["python"]):
        raise ValueError("invalid experiment provenance")
    _keys(report["splits"], _WINDOWS)
    support = {name: _split_support(report["splits"][name], bounds) for name, bounds in _WINDOWS.items()}
    if not all(support["train"]):
        raise ValueError("training requires both classes")
    _keys(report["results"], ("validation", "test"))
    results = {}
    for name, methods in report["results"].items():
        _keys(methods, _METHODS)
        results[name] = {method: _encode_scores(scores, support[name]) for method, scores in methods.items()}
    raw = (json.dumps({**report, "results": results}, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")
    if len(raw) > _REPORT_LIMIT:
        raise ValueError("report exceeds byte limit")
    return raw


def _runtime_identity(commit):
    version = platform.python_version()
    if (sys.platform != "linux" or platform.machine() != "x86_64"
            or platform.python_implementation() != "CPython" or version != _EXPECTED_CPYTHON
            or sys.version_info.releaselevel != "final"):
        raise RuntimeError("unsupported evaluation runtime")
    for package, expected in _DEPENDENCIES.items():
        distribution = "scikit-learn" if package == "scikitLearn" else package
        if metadata.version(distribution) != expected:
            raise RuntimeError("unexpected evaluation dependency version")
    # WP02-C (#486) must attest the actual immutable image and evaluator revision
    # independently. Neither the declared base pin nor the supplied commit does so.
    return {**_REPORT_RUNTIME_FIELDS, "python": version, "experimentSourceCommit": commit}


def _report(candles, provenance):
    examples = {name: prepare_split(candles, *bounds) for name, bounds in _WINDOWS.items()}
    result = evaluate(examples["train"], examples["validation"], examples["test"])
    splits = {}
    for name, bounds in _WINDOWS.items():
        positive = sum(item.label for item in examples[name])
        splits[name] = {**_split_identity(bounds), "negativeCount": len(examples[name]) - positive,
                        "positiveCount": positive}
    return canonical_report({
        **_REPORT_IDENTITY, "features": list(_FEATURES), "source": _SOURCE, "model": _MODEL,
        "provenance": provenance, "splits": splits,
        "results": {
            name: {method: dict(value.scores) for method, value in getattr(result, name).items()}
            for name in ("validation", "test")
        },
    })


def _check_output(output):
    parent = output.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
        raise OSError("output directory must be private")
    if os.path.lexists(output):
        raise FileExistsError("output already exists")


def _rename_noreplace(source, destination):
    import ctypes

    # Linux renameat2 moves the staged name and installs the final name in a
    # single operation. Unsupported libc or filesystems must fail closed.
    at_fdcwd, rename_noreplace = -100, 1
    try:
        renameat2 = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError as exc:
        raise OSError("atomic no-clobber rename unavailable") from exc
    renameat2.argtypes = (
        ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint,
    )
    renameat2.restype = ctypes.c_int
    if renameat2(at_fdcwd, os.fsencode(source), at_fdcwd, os.fsencode(destination), rename_noreplace) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def _publish(output, raw):
    _check_output(output)
    fd, temporary = tempfile.mkstemp(prefix=".ml-evaluation-", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        # Commit point. All fallible staging work is complete and a successful
        # rename consumes the temporary name without a separate cleanup step.
        _rename_noreplace(temporary, output)
    except BaseException as publication_error:
        try:
            os.unlink(temporary)
        except OSError as cleanup_error:
            # Only the staging name can remain. The runner invalidates the
            # entire output directory on failure or interruption.
            raise publication_error from cleanup_error
        raise


class _Parser(argparse.ArgumentParser):
    def error(self, _):
        self.exit(2, "evaluation usage rejected\n")


def main(argv=None) -> int:
    """Evaluate only the fixed experiment and atomically publish its aggregate JSON."""
    parser = _Parser(allow_abbrev=False)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--experiment-source-commit", required=True)
    args = parser.parse_args(argv)
    if (args.source != str(_SOURCE_ROOT) or args.output != str(_OUTPUT_PATH)
            or not _hex_digest(args.experiment_source_commit, 40)):
        print("evaluation usage rejected", file=sys.stderr)
        return 2
    try:
        _check_output(_OUTPUT_PATH)
    except OSError:
        print("evaluation output rejected", file=sys.stderr)
        return 5
    for name in _THREAD_VARIABLES:
        os.environ[name] = "1"
    try:
        provenance = _runtime_identity(args.experiment_source_commit)
        candles = read_source(_SOURCE_ROOT)
    except (ValueError, RuntimeError, ImportError):
        print("evaluation source or provenance rejected", file=sys.stderr)
        return 3
    try:
        raw = _report(candles, provenance)
    except (ValueError, RuntimeError, ArithmeticError, ImportError):
        print("evaluation fit or metrics rejected", file=sys.stderr)
        return 4
    try:
        _publish(_OUTPUT_PATH, raw)
    except OSError:
        print("evaluation output rejected", file=sys.stderr)
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main())
