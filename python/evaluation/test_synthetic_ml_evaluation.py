"""Independent WP02-B checks against the frozen evaluator contract."""

import hashlib
import io
import json
import math
import os
import unittest
import warnings
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from python.evaluation import synthetic_ml_evaluation as evaluator


START = datetime(2024, 1, 1, tzinfo=UTC)
HOUR = timedelta(hours=1)
METHODS = {"logistic", "trainPrior", "pastDirection"}


def candles(*closes):
    return tuple(
        evaluator.Candle(
            time_utc=START + index * HOUR,
            close=Decimal(close),
            volume=Decimal(index + 2),
            sma20=Decimal("101.25"),
            ema20=Decimal("103.5"),
            rsi14=Decimal("42.75"),
            macd=Decimal("-0.5"),
            macd_histogram=Decimal("-0.25"),
            atr14=Decimal("1.75"),
        )
        for index, close in enumerate(closes)
    )


def split(rows, start, end):
    return evaluator.prepare_split(rows, START + start * HOUR, START + end * HOUR)


class PrepareSplitTests(unittest.TestCase):
    def test_feature_order_and_decimal_labels_before_float_conversion(self):
        rows = candles("100.000000000000001", "100.000000000000002", "100.000000000000002")
        first, second = split(rows, 0, 3)

        self.assertEqual(first.features, (100.0, 2.0, 101.25, 103.5, 42.75, -0.5, -0.25, 1.75))
        self.assertEqual(second.features[0], 100.0)
        self.assertEqual((first.label, second.label), (1, 0))
        self.assertEqual((first.past_direction, second.past_direction), (0, 1))

    def test_each_split_purges_its_last_candle_and_retains_prior_context(self):
        rows = candles(10, 11, 8, 20, 20, 4, 5, 6, 2)
        expected = (
            ((0, 1, 0), (1, 0, 1)),
            ((3, 0, 1), (4, 0, 0)),
            ((6, 1, 1), (7, 0, 1)),
        )
        for start, end, examples in zip((0, 3, 6), (3, 6, 9), expected, strict=True):
            with self.subTest(start=start):
                self.assertEqual(
                    tuple((row.time_utc, row.label, row.past_direction) for row in split(rows, start, end)),
                    tuple((START + index * HOUR, label, past) for index, label, past in examples),
                )

    def test_rejects_shuffled_gapped_and_duplicate_candles(self):
        first, second, third, fourth = candles(10, 11, 12, 13)
        for name, rows in (
            ("shuffled", (first, third, second, fourth)),
            ("gap", (first, third, fourth)),
            ("duplicate", (first, second, second, fourth)),
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                split(rows, 0, 4)

    def test_rejects_empty_incomplete_and_misaligned_bounds(self):
        rows = candles(10, 11, 12)
        for start, end in (
            (START, START),
            (START - HOUR, START + 3 * HOUR),
            (START, START + 4 * HOUR),
            (START, START + HOUR / 2),
            (START.replace(tzinfo=None), START + 3 * HOUR),
            (START.astimezone(timezone(HOUR)), START + 3 * HOUR),
        ):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                evaluator.prepare_split(rows, start, end)


class ScoreTests(unittest.TestCase):
    def test_confusion_orientation_strict_threshold_and_probability_metrics(self):
        scores = evaluator.score((0, 0, 0, 1), (0.5, 0.75, 0.25, 0.5))

        # True negatives are the tie and 1/4. The positive tie is a false negative.
        # The observed-class probabilities are 1/2, 1/4, 3/4, 1/2.
        self.assertEqual(
            scores.keys(),
            {"tn", "fp", "fn", "tp", "accuracy", "balancedAccuracy",
             "balancedAccuracyReason", "logLoss", "brier"},
        )
        self.assertEqual(tuple(scores[key] for key in ("tn", "fp", "fn", "tp")), (2, 1, 1, 0))
        self.assertEqual(scores["accuracy"], 1 / 2)
        self.assertAlmostEqual(scores["balancedAccuracy"], 1 / 3, delta=1e-12)
        self.assertIsNone(scores["balancedAccuracyReason"])
        self.assertAlmostEqual(scores["logLoss"], math.log(64 / 3) / 4, delta=1e-12)
        self.assertAlmostEqual(scores["brier"], 9 / 32, delta=1e-12)

    def test_log_loss_clips_both_ends_and_brier_uses_original_probabilities(self):
        epsilon = 1e-15
        for label, probability, clipped_observed_probability in (
            (1, 0.0, epsilon),
            (0, 1.0, 1.0 - (1.0 - epsilon)),
        ):
            with self.subTest(label=label):
                scores = evaluator.score((label,), (probability,))
                self.assertAlmostEqual(
                    scores["logLoss"], -math.log(clipped_observed_probability), delta=1e-12
                )
                self.assertEqual(scores["brier"], 1.0)

    def test_one_class_only_balanced_accuracy_is_undefined(self):
        for label, counts in ((0, (1, 1, 0, 0)), (1, (0, 0, 1, 1))):
            with self.subTest(label=label):
                scores = evaluator.score((label, label), (0.25, 0.75))
                self.assertEqual(tuple(scores[key] for key in ("tn", "fp", "fn", "tp")), counts)
                self.assertIsNone(scores["balancedAccuracy"])
                self.assertEqual(scores["balancedAccuracyReason"], "ONE_CLASS")
                self.assertEqual(scores["accuracy"], 1 / 2)
                self.assertAlmostEqual(scores["logLoss"], math.log(16 / 3) / 2, delta=1e-12)
                self.assertEqual(scores["brier"], 5 / 16)

    def test_rejects_invalid_score_inputs(self):
        for labels, probabilities in (
            ((), ()),
            ((0, 1), (0.5,)),
            ((2,), (0.5,)),
            ((0,), (-0.01,)),
            ((1,), (1.01,)),
            ((0,), (float("nan"),)),
            ((1,), (float("inf"),)),
        ):
            with self.subTest(labels=labels, probabilities=probabilities), self.assertRaises(ValueError):
                evaluator.score(labels, probabilities)


class EvaluateTests(unittest.TestCase):
    def setUp(self):
        self.rows = candles(10, 11, 9, 12, 8, 20, 20, 22, 100, 120, 110)
        self.train = split(self.rows, 0, 5)
        self.validation = split(self.rows, 5, 8)
        self.test = split(self.rows, 8, 11)

    def test_comparator_predictions_use_train_prior_and_past_direction(self):
        result = evaluator.evaluate(self.train, self.validation, self.test)

        for methods, past in ((result.validation, (1, 0)), (result.test, (1, 1))):
            self.assertEqual(methods.keys(), METHODS)
            self.assertEqual(methods["trainPrior"].probabilities, (0.5, 0.5))
            self.assertEqual(methods["trainPrior"].predictions, (0, 0))
            self.assertEqual(methods["pastDirection"].probabilities, tuple(map(float, past)))
            self.assertEqual(methods["pastDirection"].predictions, past)
            logistic = methods["logistic"]
            self.assertEqual(len(logistic.probabilities), 2)
            self.assertTrue(all(0.0 <= value <= 1.0 for value in logistic.probabilities))
            self.assertEqual(logistic.predictions, tuple(int(p > 0.5) for p in logistic.probabilities))

    def test_future_mutation_leaves_training_fit_and_validation_unchanged(self):
        mutated = candles(10, 11, 9, 12, 8, 20, 20, 22, 9000, 40, 30)
        fit_rows = []
        scaled_training = []
        scaler_fit = StandardScaler.fit
        model_fit = LogisticRegression.fit

        def capture_scaler_fit(scaler, features, *args, **kwargs):
            fit_rows.append(tuple(tuple(row) for row in features))
            return scaler_fit(scaler, features, *args, **kwargs)

        def capture_model_fit(model, features, labels, *args, **kwargs):
            scaled_training.append((tuple(tuple(row) for row in features), tuple(labels)))
            return model_fit(model, features, labels, *args, **kwargs)

        mutated_test = split(mutated, 8, 11)
        self.assertEqual(tuple(row.label for row in self.test), (1, 0))
        self.assertEqual(tuple(row.label for row in mutated_test), (0, 0))
        self.assertEqual(split(mutated, 0, 5), self.train)
        self.assertEqual(split(mutated, 5, 8), self.validation)
        with (
            patch.object(StandardScaler, "fit", capture_scaler_fit),
            patch.object(LogisticRegression, "fit", capture_model_fit),
        ):
            original = evaluator.evaluate(self.train, self.validation, self.test)
            changed = evaluator.evaluate(self.train, self.validation, mutated_test)

        expected_fit = tuple(
            (close, volume, 101.25, 103.5, 42.75, -0.5, -0.25, 1.75)
            for close, volume in ((10.0, 2.0), (11.0, 3.0), (9.0, 4.0), (12.0, 5.0))
        )
        self.assertEqual(fit_rows, [expected_fit, expected_fit])
        self.assertEqual(len(scaled_training), 2)
        for features, labels in scaled_training:
            self.assertEqual(labels, (1, 0, 1, 0))
            # Both varying columns have population variance 5/4.
            expected_offsets = ((-0.5, -1.5), (0.5, -0.5), (-1.5, 0.5), (1.5, 1.5))
            self.assertEqual(len(features), 4)
            for row, offsets in zip(features, expected_offsets, strict=True):
                self.assertAlmostEqual(row[0], offsets[0] / math.sqrt(1.25), delta=1e-12)
                self.assertAlmostEqual(row[1], offsets[1] / math.sqrt(1.25), delta=1e-12)
                self.assertEqual(row[2:], (0.0,) * 6)

        for method in METHODS:
            with self.subTest(method=method):
                first = original.validation[method]
                second = changed.validation[method]
                self.assertEqual(first.predictions, second.predictions)
                self.assertEqual(len(first.probabilities), len(second.probabilities))
                for left, right in zip(first.probabilities, second.probabilities, strict=True):
                    self.assertAlmostEqual(left, right, delta=1e-10)
        self.assertEqual(changed.test["trainPrior"].probabilities, (0.5, 0.5))

    def test_rejects_one_class_training_before_fitting(self):
        for closes in ((10, 11, 12), (12, 11, 10)):
            train = split(candles(*closes), 0, 3)
            with self.subTest(closes=closes), patch.object(LogisticRegression, "fit") as fit:
                with self.assertRaises(ValueError):
                    evaluator.evaluate(train, self.validation, self.test)
                fit.assert_not_called()

    def test_fit_warning_and_iteration_cap_each_fail_without_retry(self):
        model_fit = LogisticRegression.fit

        for fault in ("warning", "iteration cap"):
            calls = []

            def fit_with_fault(model, *args, **kwargs):
                calls.append(model)
                fitted = model_fit(model, *args, **kwargs)
                if fault == "warning":
                    warnings.warn("invented nonconvergence", ConvergenceWarning, stacklevel=2)
                else:
                    fitted.n_iter_.fill(200)
                return fitted

            with self.subTest(fault=fault), patch.object(LogisticRegression, "fit", fit_with_fault):
                with self.assertRaises(RuntimeError):
                    evaluator.evaluate(self.train, self.validation, self.test)
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0].max_iter, 200)


class ProvenanceTests(unittest.TestCase):
    def test_rejects_alternate_source_root_even_with_named_inputs(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifest.json").write_bytes(b'{"schema":"invented"}\n')
            (root / "1h-90D.json").write_bytes(b'{}\n')
            with self.assertRaises(ValueError):
                evaluator.read_source(root)

    def test_encoder_rejects_nonfinite_provenance_value(self):
        report = report_fixture()
        report["provenance"]["experimentSourceCommit"] = float("nan")
        with self.assertRaises(ValueError):
            evaluator.canonical_report(report)

    def test_canonical_encoding_preserves_identity_and_rounds_half_even(self):
        report = report_fixture()
        expected = report_fixture()
        for methods in expected["results"].values():
            for scores in methods.values():
                scores.update(
                    accuracy="0.498840",
                    balancedAccuracy="0.500000",
                    logLoss="0.765432",
                    brier="0.234568",
                )

        encoded = evaluator.canonical_report(report)

        expected_json = json.dumps(expected, sort_keys=True, separators=(",", ":"))
        self.assertEqual(encoded, (expected_json + "\n").encode("ascii"))


def report_fixture():
    """Assemble invented aggregates with the frozen report schema and identity."""
    scores = {
        "tn": 215, "fp": 0, "fn": 216, "tp": 0,
        "accuracy": 215 / 431, "balancedAccuracy": 0.5, "balancedAccuracyReason": None,
        "logLoss": 0.7654325, "brier": 0.2345675,
    }
    partitions = (
        ("train", "2026-07-03", "2026-08-26", 1296, 647),
        ("validation", "2026-08-26", "2026-09-13", 432, 215),
        ("test", "2026-09-13", "2026-10-01", 432, 215),
    )
    return {
        "schema": "aiq-synthetic-ml-report-v1",
        "experimentId": "aiq-synthetic-direction-v1",
        "featureVersion": "aiq-direction-features-v1",
        "labelVersion": "aiq-next-close-up-v1",
        "splitVersion": "aiq-utc-60-20-20-purge-v1",
        "features": ["close", "volume", "sma20", "ema20", "rsi14", "macd", "macdHistogram", "atr14"],
        "provenance": {
            "experimentSourceCommit": "0123456789" * 4,
            "platform": "linux/amd64",
            "python": "3.13.14",
            "numpy": "2.5.1",
            "scipy": "1.18.1",
            "scikitLearn": "1.9.0",
            "threadpoolctl": "3.7.0",
            "pythonBaseDigest": "sha256:8fb4cfa1a2616d7b8e0c2175cc6ad68f5729c34ea8488c0b360d2934b7be9024",
        },
        "source": {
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
        },
        "model": {
            "scaler": "standard-scaler-v1", "candidate": "logistic", "solver": "lbfgs",
            "regularization": "l2", "c": "1.0", "maxIter": 200, "tol": "1e-8",
            "seed": 114, "threads": 1,
        },
        "splits": {
            name: {
                "startUtc": start + "T00:00:00Z",
                "endExclusiveUtc": end + "T00:00:00Z",
                "candleCount": count,
                "eligibleCount": count - 1,
                "negativeCount": negatives,
                "positiveCount": count - 1 - negatives,
            }
            for name, start, end, count, negatives in partitions
        },
        "results": {
            partition: {method: scores.copy() for method in METHODS}
            for partition in ("validation", "test")
        },
    }

SOURCE_ROOT = Path("/input/immutable-chart")
COMMIT = "cafe" * 10
LOCKED_PACKAGES = {
    "numpy": "2.5.1",
    "scipy": "1.18.1",
    "scikit-learn": "1.9.0",
    "threadpoolctl": "3.7.0",
}


def fixture_cli(output, python_version="3.13.16", machine="x86_64", packages=None,
                implementation="CPython"):
    """Call the release entry point with controlled runtime probes and private output."""
    versions = LOCKED_PACKAGES if packages is None else packages
    stdout, stderr = io.StringIO(), io.StringIO()
    with (
        patch.object(evaluator, "_OUTPUT_PATH", output),
        patch.object(evaluator.sys, "platform", "linux"),
        patch.object(evaluator.platform, "machine", return_value=machine),
        patch.object(evaluator.platform, "python_implementation", return_value=implementation),
        patch.object(evaluator.platform, "python_version", return_value=python_version),
        patch.object(evaluator.metadata, "version", side_effect=versions.__getitem__),
        patch.dict(os.environ, {}),
        redirect_stdout(stdout),
        redirect_stderr(stderr),
    ):
        status = evaluator.main([
            "--source", str(SOURCE_ROOT),
            "--output", str(output),
            "--experiment-source-commit", COMMIT,
        ])
    return status, stdout.getvalue(), stderr.getvalue()


class RuntimeIdentityTests(unittest.TestCase):
    def test_runtime_mismatch_stops_before_reading_source_or_building_report(self):
        for mismatch in (
            {"python_version": "3.13.18"},
            {"implementation": "PyPy"},
            {"machine": "aarch64"},
            {"packages": {**LOCKED_PACKAGES, "scikit-learn": "1.9.1"}},
        ):
            with (
                self.subTest(mismatch=mismatch),
                TemporaryDirectory() as directory,
                patch.object(evaluator, "read_source") as read,
                patch.object(evaluator, "_report") as report,
            ):
                status, stdout, stderr = fixture_cli(Path(directory) / "ml-evaluation.json", **mismatch)
                self.assertEqual(status, 3)
                read.assert_not_called()
                report.assert_not_called()
                self.assertEqual(tuple(Path(directory).iterdir()), ())
                self.assertEqual(stdout, "")
                self.assertTrue(0 < len(stderr) < 256)


def wire_bytes(value):
    return (json.dumps(value, separators=(",", ":"), ensure_ascii=True) + "\n").encode("utf-8")


def invented_member():
    row = {
        "timeUtc": "2026-07-03T00:00:00Z",
        "open": "10.0000", "high": "12.0000", "low": "9.0000", "close": "11.0000",
        "volume": "2.000",
        "sma20": "10.000000000000", "ema20": "10.500000000000",
        "rsi14": "42.000000000000", "atr14": "1.500000000000",
        "bollingerLower": "8.000000000000", "bollingerMiddle": "10.000000000000",
        "bollingerUpper": "12.000000000000",
        "macd": "-0.500000000000", "macdSignal": "-0.250000000000",
        "macdHistogram": "-0.250000000000",
    }
    return {
        "instrument": "btc-like-simulation", "interval": "1h", "range": "90D",
        "datasetFingerprint": "5b187d5bea1fd202077c33713855f9c0518446ce6a8864a5249daa0e7e45dc29",
        "windowFingerprint": "0346dcb017ad45a4867d34d458db777d02215843f1a555ef7038bf9b80140d9e",
        "calculationVersion": "aiq-ta-v1", "atrCalculationVersion": "aiq-atr-wilder-v1",
        "warmup": 250, "calculationCount": 2410,
        "label": "BTC-like Market Simulation — Synthetic Historical OHLCV",
        "coverageStartUtc": "2025-10-26T00:00:00Z", "endExclusiveUtc": "2026-10-01T00:00:00Z",
        "calculationStartUtc": "2026-06-22T14:00:00Z", "publicRuntimeVerified": False,
        "candles": [row],
    }


def invented_manifest(member):
    entries = []
    for interval in ("1h", "4h", "1d"):
        for window in ("1D", "7D", "30D", "90D"):
            name = f"{interval}-{window}.json"
            raw = member if name == "1h-90D.json" else b"{}\n"
            entries.append({"name": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
    return {
        "schema": "aiq-chart-handoff-candidate-v4",
        "generatorVersion": "aiq-synthetic-ohlcv-v1",
        "seed": 114,
        "files": entries,
    }


class HandoffRejectionTests(unittest.TestCase):
    def read_fixture(self, manifest, member, *, expected_manifest=None, expected_member=None,
                     rejected=False, member_read=True):
        """Substitute fixture pins and file I/O while running the real read/validation path."""
        expected_manifest = manifest if expected_manifest is None else expected_manifest
        expected_member = member if expected_member is None else expected_member
        files = {"manifest.json": manifest, "1h-90D.json": member}
        pins = {
            "manifestSha256": hashlib.sha256(expected_manifest).hexdigest(),
            "memberSha256": hashlib.sha256(expected_member).hexdigest(),
            "visibleCount": 1,
        }
        with TemporaryDirectory() as directory:
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with (
                    patch.dict(evaluator._SOURCE, pins),
                    patch.object(evaluator, "_MEMBER_BYTES", len(expected_member)),
                    patch.object(evaluator, "_open_source_root", side_effect=lambda _: os.dup(fd)),
                    patch.object(evaluator, "_read_member", side_effect=lambda _, name, limit: files[name]) as read,
                    patch.object(evaluator.os, "geteuid", return_value=1000),
                    patch.object(evaluator.os, "fstatvfs", return_value=SimpleNamespace(f_flag=os.ST_RDONLY)),
                ):
                    if rejected:
                        with self.assertRaises(ValueError):
                            evaluator.read_source(SOURCE_ROOT)
                    else:
                        result = evaluator.read_source(SOURCE_ROOT)
                        self.assertEqual(tuple(row.close for row in result), (Decimal("11.0000"),))
                    expected_reads = [("manifest.json", 8192)]
                    if member_read:
                        expected_reads.append(("1h-90D.json", 1048576))
                    self.assertEqual([entry.args[1:] for entry in read.call_args_list], expected_reads)
            finally:
                os.close(fd)

    def test_single_invented_member_is_accepted_at_fixture_boundary(self):
        member = wire_bytes(invented_member())
        self.read_fixture(wire_bytes(invented_manifest(member)), member)

    def test_manifest_digest_and_malformed_inventory_are_rejected_before_reading_member(self):
        member = wire_bytes(invented_member())
        manifest = invented_manifest(member)
        clean = wire_bytes(manifest)
        self.read_fixture(clean.replace(b"114", b"115", 1), member, expected_manifest=clean,
                          rejected=True, member_read=False)
        for malformed in (
            clean.replace(b'"seed":114', b'"seed":114,"seed":114'),
            wire_bytes({**manifest, "generatorVersion": "invented-generator"}),
            wire_bytes({**manifest, "files": manifest["files"][::-1]}),
            wire_bytes({**manifest, "files": manifest["files"][:-1]}),
        ):
            with self.subTest(manifest=malformed[:120]):
                self.read_fixture(malformed, member, rejected=True, member_read=False)

    def test_member_digest_and_length_are_checked_against_fixture_pins(self):
        member = wire_bytes(invented_member())
        manifest = wire_bytes(invented_manifest(member))
        for changed in (member[:-1], member.replace(b"11.0000", b"10.0000")):
            with self.subTest(length=len(changed)):
                self.read_fixture(manifest, changed, expected_member=member, rejected=True)

    def test_authenticated_member_with_malformed_payload_or_row_is_rejected(self):
        clean = wire_bytes(invented_member())
        for name, raw in (
            ("duplicate", clean.replace(b'"warmup":250', b'"warmup":250,"warmup":250')),
            ("unknown field", clean.replace(b'"warmup":250', b'"warmup":250,"unknown":0')),
            ("wrong window", clean.replace(b'"90D"', b'"30D"')),
            ("bad grid", clean.replace(b"2026-07-03T00:00:00Z", b"2026-07-03T00:30:00Z")),
            ("bad decimal", clean.replace(b'"11.0000"', b'"11.0"')),
            ("nonfinite", clean.replace(b'"11.0000"', b"NaN")),
        ):
            with self.subTest(name=name):
                self.read_fixture(wire_bytes(invented_manifest(raw)), raw, rejected=True)


class PublicationTests(unittest.TestCase):
    RAW = b'{"fixture":true}\n'

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.directory = Path(directory)
        self.output = self.directory / "ml-evaluation.json"
        self.enterContext(patch.object(evaluator, "read_source", return_value=()))
        self.enterContext(patch.object(evaluator, "_report", return_value=self.RAW))

    def test_success_publishes_complete_bytes_and_removes_staging(self):
        status, stdout, stderr = fixture_cli(self.output)
        self.assertEqual((status, stdout, stderr), (0, "", ""))
        self.assertEqual(self.output.read_bytes(), self.RAW)
        self.assertEqual(list(self.directory.iterdir()), [self.output])

    def test_staging_sync_failure_returns_five_and_leaves_directory_empty(self):
        with patch.object(evaluator.os, "fsync", side_effect=OSError("invented sync failure")) as sync:
            status, stdout, stderr = fixture_cli(self.output)
        sync.assert_called()
        self.assertEqual(status, 5)
        self.assertEqual(stdout, "")
        self.assertTrue(0 < len(stderr) < 256)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_promotion_failure_returns_five_and_removes_staging(self):
        def fail_promotion(staged, final):
            self.assertEqual(Path(final), self.output)
            self.assertFalse(self.output.exists())
            self.assertEqual(Path(staged).read_bytes(), self.RAW)
            raise PermissionError("invented promotion failure")

        with patch.object(evaluator, "_rename_noreplace", side_effect=fail_promotion) as promote:
            status, stdout, stderr = fixture_cli(self.output)
        promote.assert_called_once()
        self.assertEqual(status, 5)
        self.assertEqual(stdout, "")
        self.assertTrue(0 < len(stderr) < 256)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_commit_consumes_staging_without_requiring_unlink(self):
        with patch.object(evaluator.os, "unlink", side_effect=PermissionError("invented unlink fault")) as unlink:
            status, stdout, stderr = fixture_cli(self.output)
        unlink.assert_not_called()
        self.assertEqual((status, stdout, stderr), (0, "", ""))
        self.assertEqual(self.output.read_bytes(), self.RAW)
        self.assertEqual(list(self.directory.iterdir()), [self.output])

    def test_concurrent_output_wins_without_overwrite_or_staging_residue(self):
        promote = evaluator._rename_noreplace
        competing = b"competitor\n"

        def race(staged, final):
            self.assertEqual(Path(staged).read_bytes(), self.RAW)
            self.assertFalse(Path(final).exists())
            Path(final).write_bytes(competing)
            return promote(staged, final)

        with patch.object(evaluator, "_rename_noreplace", side_effect=race) as rename:
            status, _, _ = fixture_cli(self.output)
        rename.assert_called_once()
        self.assertEqual(status, 5)
        self.assertEqual(self.output.read_bytes(), competing)
        self.assertEqual(list(self.directory.iterdir()), [self.output])

    def test_failed_promotion_and_failed_cleanup_cannot_leave_a_final_report(self):
        with (
            patch.object(evaluator, "_rename_noreplace", side_effect=PermissionError("invented rename fault")),
            patch.object(evaluator.os, "unlink", side_effect=PermissionError("invented cleanup fault")) as unlink,
        ):
            status, stdout, stderr = fixture_cli(self.output)
        unlink.assert_called_once()
        self.assertEqual(status, 5)
        self.assertEqual(stdout, "")
        self.assertTrue(0 < len(stderr) < 256)
        self.assertFalse(self.output.exists())
        staged = Path(unlink.call_args.args[0])
        self.assertEqual(list(self.directory.iterdir()), [staged])
        # Withheld unlink leaves an uncommitted name for runner-level invalidation.
        self.assertEqual(staged.read_bytes(), self.RAW)

    def test_existing_output_is_preserved(self):
        self.output.write_bytes(b"existing\n")
        status, _, _ = fixture_cli(self.output)
        self.assertEqual(status, 5)
        self.assertEqual(self.output.read_bytes(), b"existing\n")
        self.assertEqual(list(self.directory.iterdir()), [self.output])


if __name__ == "__main__":
    unittest.main()
