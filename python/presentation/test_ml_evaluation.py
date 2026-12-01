"""Independent inline fixture checks for the frozen report and Streamlit panel."""
import hashlib
import json
import os
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import ml_evaluation as panel


def method(tn, fp, fn, tp, accuracy, balanced, loss, brier):
    return dict(tn=tn, fp=fp, fn=fn, tp=tp, accuracy=accuracy, balancedAccuracy=balanced,
                balancedAccuracyReason="ONE_CLASS" if balanced is None else None,
                logLoss=loss, brier=brier)


def fixture():
    return {
        "schema": "aiq-synthetic-ml-report-v1",
        "experimentId": "aiq-synthetic-direction-v1",
        "featureVersion": "aiq-direction-features-v1",
        "labelVersion": "aiq-next-close-up-v1",
        "splitVersion": "aiq-utc-60-20-20-purge-v1",
        "features": ["close", "volume", "sma20", "ema20", "rsi14", "macd", "macdHistogram", "atr14"],
        "source": {
            "instrument": "btc-like-simulation", "interval": "1h", "range": "90D",
            "generatorVersion": "aiq-synthetic-ohlcv-v1", "seed": 114,
            "manifestSha256": "0c7b3a415d551dde753382c741f581d8aab4683880228bcfd904e53a0823cf84",
            "memberSha256": "7da286b98089c5a3524f32dbda2b4c8a8b96320680ae7a766a5f6a13900472b2",
            "datasetFingerprint": "5b187d5bea1fd202077c33713855f9c0518446ce6a8864a5249daa0e7e45dc29",
            "windowFingerprint": "0346dcb017ad45a4867d34d458db777d02215843f1a555ef7038bf9b80140d9e",
            "calculationVersion": "aiq-ta-v1", "atrCalculationVersion": "aiq-atr-wilder-v1",
            "visibleCount": 2160, "warmup": 250,
        },
        "provenance": {
            "experimentSourceCommit": "1234567890abcdef1234567890abcdef12345678",
            "platform": "linux/amd64", "python": "3.13.16",
            "numpy": "2.5.1", "scipy": "1.18.1", "scikitLearn": "1.9.0", "threadpoolctl": "3.7.0",
            "pythonBaseDigest": "sha256:8fb4cfa1a2616d7b8e0c2175cc6ad68f5729c34ea8488c0b360d2934b7be9024",
        },
        "model": {
            "scaler": "standard-scaler-v1", "candidate": "logistic", "solver": "lbfgs",
            "regularization": "l2", "c": "1.0", "maxIter": 200, "tol": "1e-8", "seed": 114, "threads": 1,
        },
        "splits": {
            "train": dict(startUtc="2026-07-03T00:00:00Z", endExclusiveUtc="2026-08-26T00:00:00Z",
                          candleCount=1296, eligibleCount=1295, negativeCount=648, positiveCount=647),
            "validation": dict(startUtc="2026-08-26T00:00:00Z", endExclusiveUtc="2026-09-13T00:00:00Z",
                               candleCount=432, eligibleCount=431, negativeCount=431, positiveCount=0),
            "test": dict(startUtc="2026-09-13T00:00:00Z", endExclusiveUtc="2026-10-01T00:00:00Z",
                         candleCount=432, eligibleCount=431, negativeCount=231, positiveCount=200),
        },
        "results": {
            "validation": {
                "logistic": method(431, 0, 0, 0, "1.000000", None, "0.693147", "0.250000"),
                "trainPrior": method(431, 0, 0, 0, "1.000000", None, "0.692375", "0.249614"),
                "pastDirection": method(431, 0, 0, 0, "1.000000", None, "0.000000", "0.000000"),
            },
            "test": {
                "logistic": method(231, 0, 200, 0, "0.535963", "0.500000", "0.693147", "0.250000"),
                "trainPrior": method(231, 0, 200, 0, "0.535963", "0.500000", "0.693092", "0.249972"),
                "pastDirection": method(231, 0, 0, 200, "1.000000", "1.000000", "0.000000", "0.000000"),
            },
        },
    }


def encode(report):
    return (json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class ReportTests(unittest.TestCase):
    def test_accepts_canonical_report_and_one_class_validation(self):
        report = fixture()
        raw = encode(report)
        self.assertEqual(panel.parse_report(raw, digest(raw)), report)

    def test_hash_and_size_checked_before_decoding(self):
        raw = encode(fixture())
        with patch.object(panel.json, "loads") as loads:
            for value, sha in ((raw, "0" * 64), (raw, digest(raw).upper()),
                               (b"", digest(b"")), (b"x" * 262_145, "0" * 64)):
                with self.subTest(size=len(value), sha=sha), self.assertRaises(ValueError):
                    panel.parse_report(value, sha)
            loads.assert_not_called()

    def test_rejects_noncanonical_or_malformed_json_with_matching_digest(self):
        raw = encode(fixture())
        for value in (raw[:-1], raw + b"\n", raw.replace(b"\n", b"\r\n"), b"\xef\xbb\xbf" + raw,
                      b"\xff", b"{}\n", b"[]\n", b'{"x":NaN}\n', b"[" * 10_000,
                      b'{"schema":1,' + raw[1:], b" " + raw):
            with self.subTest(prefix=value[:24]), self.assertRaises(ValueError):
                panel.parse_report(value, digest(value))

    def test_rejects_invalid_schema_provenance_and_math_even_with_matching_digest(self):
        mutations = (
            (("schema",), "v2"), (("features", 0), "price"),
            (("source", "range"), "30D"), (("source", "memberSha256"), "0" * 64),
            (("source", "warmup"), 250.0), (("provenance", "python"), "3.13.15"),
            (("provenance", "experimentSourceCommit"), "Z" * 40),
            (("provenance", "pythonBaseDigest"), "sha256:" + "0" * 64),
            (("model", "threads"), True), (("splits", "test", "startUtc"), "2026-09-13"),
            (("splits", "test", "eligibleCount"), 432), (("splits", "test", "negativeCount"), 232),
            (("results", "train"), {}),
            (("results", "test", "logistic", "tn"), 230),
            (("results", "test", "logistic", "fp"), False),
            (("results", "test", "logistic", "fn"), -1),
            (("results", "test", "logistic", "accuracy"), "0.535964"),
            (("results", "test", "logistic", "balancedAccuracy"), None),
            (("results", "validation", "logistic", "balancedAccuracyReason"), None),
            (("results", "validation", "logistic", "balancedAccuracy"), "1.000000"),
            (("results", "test", "logistic", "logLoss"), "35.000001"),
            (("results", "test", "logistic", "brier"), "-0.000000"),
            (("results", "test", "logistic", "brier"), "0.25"),
            (("results", "test", "logistic", "brier"), "1.000001"),
            (("results", "test", "logistic", "predictions"), []),
        )
        for path, value in mutations:
            with self.subTest(path=path):
                report = fixture()
                parent = report
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = value
                raw = encode(report)
                with self.assertRaises(ValueError):
                    panel.parse_report(raw, digest(raw))

    def test_rejects_missing_keys_and_one_class_training(self):
        report = fixture()
        del report["results"]["test"]["pastDirection"]
        raw = encode(report)
        with self.assertRaises(ValueError):
            panel.parse_report(raw, digest(raw))
        report = fixture()
        report["splits"]["train"].update(negativeCount=1295, positiveCount=0)
        raw = encode(report)
        with self.assertRaises(ValueError):
            panel.parse_report(raw, digest(raw))


@unittest.skipUnless(os.name == "posix", "Report assets are a Linux image contract")
class AssetTests(unittest.TestCase):
    def test_fixed_read_uses_detached_digest_and_limits(self):
        raw = encode(fixture())
        for detached, report_bytes, expected in (
            (digest(raw).encode() + b"\n", raw, fixture()),
            (b"0" * 64 + b"\n", raw, None),
            (digest(raw).encode(), raw, None),
            (digest(raw).upper().encode() + b"\n", raw, None),
            (digest(raw).encode() + b"\n", b"invalid", None),
        ):
            with self.subTest(detached=detached, length=len(report_bytes)), ExitStack() as stack:
                opened = stack.enter_context(patch.object(panel, "_open_directory", return_value=123))
                close = stack.enter_context(patch.object(panel.os, "close"))
                read = stack.enter_context(patch.object(panel, "_read_asset", side_effect=(detached, report_bytes)))
                self.assertEqual(panel.read_report(), expected)
                self.assertEqual(opened.call_args.args, ("_immutable_ml_evaluation", 123))
                self.assertEqual(close.call_count, opened.call_count)
                self.assertEqual(read.call_args_list[0].args, (123, "ml-evaluation.sha256", 65))
                if detached.endswith(b"\n") and detached.islower():
                    self.assertEqual(read.call_args_list[1].args, (123, "ml-evaluation.json", 262_144))

    def test_missing_directory_or_file_is_unavailable(self):
        with patch.object(panel, "_open_directory", side_effect=FileNotFoundError):
            self.assertIsNone(panel.read_report())
        with patch.object(panel, "_open_directory", return_value=123), patch.object(panel.os, "close"), \
             patch.object(panel, "_read_asset", side_effect=FileNotFoundError):
            self.assertIsNone(panel.read_report())

    def test_directory_rejects_unsafe_owner_permissions_and_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            link = root / "link"
            link.symlink_to(root, target_is_directory=True)
            with self.assertRaises(OSError):
                panel._open_directory(link)
            for uid, mode in ((0, 0o775), (1000, 0o755)):
                with self.subTest(uid=uid, mode=mode), patch.object(
                    panel.os, "fstat", return_value=SimpleNamespace(st_uid=uid, st_mode=mode)
                ), self.assertRaises(ValueError):
                    panel._open_directory(root)

    def test_asset_checks_symlink_fifo_permissions_size_and_inode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            asset = root / "report"
            link = root / "linked"
            link.symlink_to(asset)
            os.mkfifo(root / "fifo")
            directory_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with self.assertRaises(OSError):
                    panel._read_asset(directory_fd, "linked", 65)
                with self.assertRaises(ValueError):
                    panel._read_asset(directory_fd, "fifo", 65)
                asset.write_bytes(b"payload")
                for uid, mode, limit in ((0, 0o644, 7), (0, 0o444, 6), (1000, 0o444, 7)):
                    asset.chmod(mode)
                    info = asset.stat()
                    trusted = SimpleNamespace(
                        st_uid=uid, st_mode=info.st_mode, st_size=info.st_size,
                        st_dev=info.st_dev, st_ino=info.st_ino, st_ctime_ns=info.st_ctime_ns,
                    )
                    with self.subTest(uid=uid, mode=mode, limit=limit), patch.object(
                        panel.os, "fstat", return_value=trusted
                    ), self.assertRaises(ValueError):
                        panel._read_asset(directory_fd, "report", limit)
                trusted.st_uid = 0
                with patch.object(panel.os, "fstat", return_value=trusted):
                    self.assertEqual(panel._read_asset(directory_fd, "report", 7), b"payload")
                    trusted.st_ino += 1
                    with self.assertRaises(ValueError):
                        panel._read_asset(directory_fd, "report", 7)
            finally:
                os.close(directory_fd)


class PanelTests(unittest.TestCase):
    def render_page(self):
        return AppTest.from_string(
            "import streamlit as st\n"
            "from ml_evaluation import render_ml_evaluation\n"
            "st.selectbox('Chart range', ('1D', '30D'))\n"
            "render_ml_evaluation()\n"
            "st.write('Independent chart content')\n"
        ).run()

    def test_panel_shows_fixed_results_and_comparisons_across_chart_selections(self):
        raw = encode(fixture())
        with patch.object(panel, "read_report", side_effect=lambda: panel.parse_report(raw, digest(raw))):
            app = self.render_page()
            for chart_range in ("1D", "30D"):
                current = app.selectbox[0].select(chart_range).run()
                self.assertEqual(current.selectbox[0].value, chart_range)
                self.assertFalse(current.exception)
                self.assertEqual(current.selectbox[0].options, ["1D", "30D"])
                self.assertEqual(current.subheader[0].value, "Synthetic ML evaluation")
                self.assertEqual(current.caption[0].value,
                                 "Synthetic simulation evaluation — not real market data or trading advice.")
                self.assertIn("generator’s temporal structure", current.caption[2].value)
                self.assertEqual(len(current.table), 2)
                self.assertEqual(current.table[0].value["Method"].tolist(), [
                    "Logistic regression", "Training prior baseline", "Past direction baseline",
                ])
                self.assertEqual(current.table[0].value["Balanced accuracy"].tolist(),
                                 ["Unavailable (one class)"] * 3)
                self.assertEqual(current.table[1].value["Accuracy"].tolist(),
                                 ["0.535963", "0.535963", "1.000000"])
                self.assertFalse(current.expander)
                visible = "\n".join(item.value for item in current.markdown)
                for phrase in ("1h/90D", "2026-07-03 to 2026-08-26 UTC", "431 no rise, 0 rise",
                               "ties the training prior baseline", "trails the past direction baseline"):
                    self.assertIn(phrase, visible)

    def test_corrupt_report_displays_unavailable_and_page_continues(self):
        raw = encode(fixture())
        for error in (ValueError("invalid report"), FileNotFoundError()):
            with self.subTest(error=type(error)), patch.object(panel, "_open_directory", return_value=123), \
                 patch.object(panel.os, "close"), patch.object(panel, "_read_asset", side_effect=(
                     (digest(raw).encode() + b"\n", b"tampered") if isinstance(error, ValueError) else error
                 )):
                app = self.render_page()
                self.assertFalse(app.exception)
                self.assertEqual(app.info[0].value, "Synthetic ML evaluation unavailable")
                self.assertFalse(app.table)
                self.assertEqual([item.value for item in app.markdown], ["Independent chart content"])
