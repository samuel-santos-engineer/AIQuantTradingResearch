"""Read and display the fixed, offline synthetic ML evaluation report."""
import hashlib
import json
import os
import re
import stat
from contextlib import ExitStack
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path


_REPORT_DIR = Path(__file__).absolute().parent / "_immutable_ml_evaluation"
_MAX_REPORT_BYTES = 262_144
_HEADING = "Synthetic ML evaluation"
_DISCLOSURE = "Synthetic simulation evaluation — not real market data or trading advice."
_METHOD_LABELS = {
    "logistic": "Logistic regression",
    "trainPrior": "Training prior baseline",
    "pastDirection": "Past direction baseline",
}
_IDENTITY = {
    "schema": "aiq-synthetic-ml-report-v1",
    "experimentId": "aiq-synthetic-direction-v1",
    "featureVersion": "aiq-direction-features-v1",
    "labelVersion": "aiq-next-close-up-v1",
    "splitVersion": "aiq-utc-60-20-20-purge-v1",
    "features": ["close", "volume", "sma20", "ema20", "rsi14", "macd", "macdHistogram", "atr14"],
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
_PROVENANCE = {
    "platform": "linux/amd64",
    "python": "3.13.16",  # PYTHON_VERSION from the pinned linux/amd64 image config.
    "numpy": "2.5.1",
    "scipy": "1.18.1",
    "scikitLearn": "1.9.0",
    "threadpoolctl": "3.7.0",
    "pythonBaseDigest": "sha256:8fb4cfa1a2616d7b8e0c2175cc6ad68f5729c34ea8488c0b360d2934b7be9024",
}
_MODEL = {
    "scaler": "standard-scaler-v1", "candidate": "logistic", "solver": "lbfgs",
    "regularization": "l2", "c": "1.0", "maxIter": 200, "tol": "1e-8", "seed": 114, "threads": 1,
}
_SPLITS = {
    "train": ("2026-07-03", "2026-08-26", 1296),
    "validation": ("2026-08-26", "2026-09-13", 432),
    "test": ("2026-09-13", "2026-10-01", 432),
}


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate report key")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("nonfinite report value")


def _keys(value, expected):
    if not isinstance(value, dict) or value.keys() != set(expected):
        raise ValueError("unexpected report fields")


def _fixed(value, expected, *additional_keys):
    _keys(value, (*expected, *additional_keys))
    for key, fixed in expected.items():
        if type(value[key]) is not type(fixed) or value[key] != fixed:
            raise ValueError("incorrect frozen report value")


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError("invalid report count")
    return value


def _metric(value, maximum):
    if not isinstance(value, str) or re.fullmatch(r"(0|[1-9][0-9]?)\.[0-9]{6}", value) is None:
        raise ValueError("invalid metric format")
    if Decimal(value) > maximum:
        raise ValueError("metric out of range")


def _rounded(value):
    return str(Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN))


def _validate_method(method, negative, positive):
    _keys(method, ("tn", "fp", "fn", "tp", "accuracy", "balancedAccuracy",
                   "balancedAccuracyReason", "logLoss", "brier"))
    tn, fp, fn, tp = (_count(method[key]) for key in ("tn", "fp", "fn", "tp"))
    if tn + fp != negative or fn + tp != positive:
        raise ValueError("confusion counts disagree with class supports")
    if method["accuracy"] != _rounded((tn + tp) / (negative + positive)):
        raise ValueError("accuracy disagrees with counts")
    if negative and positive:
        balanced = _rounded((tn / negative + tp / positive) / 2)
        reason = None
    else:
        balanced = None
        reason = "ONE_CLASS"
    if method["balancedAccuracy"] != balanced or method["balancedAccuracyReason"] != reason:
        raise ValueError("invalid balanced accuracy or reason")
    _metric(method["logLoss"], 35)
    _metric(method["brier"], 1)


def parse_report(raw: bytes, expected_sha256: str) -> dict:
    """Verify the digest of bounded bytes and enforce the canonical v1 schema."""
    if not isinstance(raw, bytes) or not 0 < len(raw) <= _MAX_REPORT_BYTES:
        raise ValueError("invalid report size")
    if (not isinstance(expected_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None
            or hashlib.sha256(raw).hexdigest() != expected_sha256):
        raise ValueError("invalid report digest")
    try:
        report = json.loads(raw.decode("utf-8"), object_pairs_hook=_object, parse_constant=_reject_constant)
        canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                               allow_nan=False).encode("ascii") + b"\n"
    except RecursionError as error:
        raise ValueError("report nesting exceeds parser limits") from error
    if raw != canonical:
        raise ValueError("noncanonical report")

    _fixed(report, _IDENTITY, "source", "provenance", "model", "splits", "results")
    _fixed(report["source"], _SOURCE)
    provenance = report["provenance"]
    _fixed(provenance, _PROVENANCE, "experimentSourceCommit")
    commit = provenance["experimentSourceCommit"]
    if not isinstance(commit, str) or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        raise ValueError("invalid experiment commit")
    _fixed(report["model"], _MODEL)

    splits = report["splits"]
    results = report["results"]
    _keys(splits, _SPLITS)
    _keys(results, ("validation", "test"))
    for name, (start, end, candles) in _SPLITS.items():
        split = splits[name]
        _fixed(split, {
            "startUtc": start + "T00:00:00Z",
            "endExclusiveUtc": end + "T00:00:00Z",
            "candleCount": candles,
            "eligibleCount": candles - 1,
        }, "negativeCount", "positiveCount")
        negative, positive = (_count(split[key]) for key in ("negativeCount", "positiveCount"))
        if negative + positive != candles - 1 or (name == "train" and not (negative and positive)):
            raise ValueError("invalid split support")
        if name != "train":
            _keys(results[name], _METHOD_LABELS)
            for method in results[name].values():
                _validate_method(method, negative, positive)
    return report


def _open_directory(path, parent_fd=None):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    try:
        info = os.fstat(fd)
        if info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError("untrusted report directory")
    except (OSError, ValueError):
        os.close(fd)
        raise
    return fd


def _read_asset(directory_fd, name, limit):
    # Nonblocking open keeps nonregular inputs such as FIFOs from stalling the chart.
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != 0
                or before.st_mode & 0o222 or not 0 < before.st_size <= limit):
            raise ValueError("untrusted report asset")
        raw = stream.read(limit + 1)
        after = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
        if (len(raw) != before.st_size
                or (after.st_dev, after.st_ino, after.st_size, after.st_ctime_ns)
                != (before.st_dev, before.st_ino, before.st_size, before.st_ctime_ns)):
            raise ValueError("report asset changed during read")
    return raw


def read_report() -> dict | None:
    """Read the code-adjacent root-owned assets in the immutable Linux image."""
    if os.name != "posix":
        return None
    try:
        # Anchor traversal at the filesystem root and never follow symlinks.
        with ExitStack() as directories:
            parts = _REPORT_DIR.parts
            directory_fd = _open_directory(parts[0])
            directories.callback(os.close, directory_fd)
            for part in parts[1:]:
                directory_fd = _open_directory(part, directory_fd)
                directories.callback(os.close, directory_fd)
            digest = _read_asset(directory_fd, "ml-evaluation.sha256", 65)
            if re.fullmatch(rb"[0-9a-f]{64}\n", digest) is None:
                raise ValueError("invalid detached digest")
            raw = _read_asset(directory_fd, "ml-evaluation.json", _MAX_REPORT_BYTES)
        return parse_report(raw, digest[:-1].decode("ascii"))
    except (OSError, ValueError):
        return None


def render_ml_evaluation() -> None:
    """Render the same educational results independently of chart selections."""
    import streamlit as st

    st.subheader(_HEADING)
    st.caption(_DISCLOSURE)
    report = read_report()
    if report is None:
        st.info("Synthetic ML evaluation unavailable")
        return

    st.write("Fixed experiment: BTC-like simulation · 1h/90D · aiq-synthetic-direction-v1")
    st.caption(
        "Predicts whether the next hourly close is higher. Logistic regression uses eight "
        "features available at the hourly close and is fitted on train only. The training "
        "prior baseline uses the fraction of up moves in train. The past direction baseline "
        "uses whether the close just rose. A probability of 0.5 predicts no rise."
    )
    st.caption(
        "One simulated series and one time window reflect the generator’s temporal structure. "
        "These results do not establish performance on real markets."
    )
    for name, label in (("train", "Train"), ("validation", "Validation"), ("test", "Holdout test")):
        split = report["splits"][name]
        start, end = split["startUtc"][:10], split["endExclusiveUtc"][:10]
        st.write(
            f"**{label}** · {start} to {end} UTC (end exclusive) · "
            f"{split['eligibleCount']} examples · {split['negativeCount']} no rise, "
            f"{split['positiveCount']} rise"
        )
        if name == "train":
            continue
        methods = report["results"][name]
        rows = []
        for key, method_label in _METHOD_LABELS.items():
            method = methods[key]
            rows.append({
                "Method": method_label,
                "Accuracy": method["accuracy"],
                "Balanced accuracy": method["balancedAccuracy"] or "Unavailable (one class)",
                "Log loss": method["logLoss"],
                "Brier score": method["brier"],
                "TN": method["tn"], "FP": method["fp"], "FN": method["fn"], "TP": method["tp"],
            })
        st.table(rows)
    test = report["results"]["test"]
    correct = {key: result["tn"] + result["tp"] for key, result in test.items()}
    for key in ("trainPrior", "pastDirection"):
        difference = correct["logistic"] - correct[key]
        outcome = "beats" if difference > 0 else "trails" if difference < 0 else "ties"
        st.write(f"Holdout accuracy: Logistic regression {outcome} the {_METHOD_LABELS[key].lower()}.")
