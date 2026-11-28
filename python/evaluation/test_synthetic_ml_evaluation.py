"""Independent WP02-B checks against the frozen evaluator contract."""

import json
import math
import unittest
import warnings
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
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


if __name__ == "__main__":
    unittest.main()
