"""Invented-fixture tests for the dedicated WP02-C qualification code."""

from contextlib import nullcontext
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import importlib.util
import io
import itertools
import json
import math
from pathlib import Path
import sys
import tarfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


spec = importlib.util.spec_from_file_location(
    "synthetic_ml_qualification", Path(__file__).with_name("synthetic_ml_qualification.py"),
)
runner = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runner
spec.loader.exec_module(runner)


def _ledger():
    return runner.Ledger(
        runner.Identity("1" * 40, "2" * 40, "sha256:" + "3" * 64, "sha256:" + "4" * 64),
        (runner.Slot(1, "5" * 32, "6" * 64), runner.Slot(2, "7" * 32, "8" * 64)),
    )


def _wire(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")


def _pair(ledger, index, *, brier=0.0, one_class=False):
    slot = ledger.slots[index]
    starts = ("2026-07-03T00:00:00Z", "2026-08-26T00:00:00Z", "2026-09-13T00:00:00Z", "2026-10-01T00:00:00Z")
    splits = {}
    private_splits = {}
    results = {}
    private_results = {}
    for i, (name, size) in enumerate((("train", 1295), ("validation", 431), ("test", 431))):
        start, end = starts[i:i + 2]
        first = datetime.fromisoformat(start.replace("Z", "+00:00"))
        labels = "0" * size if one_class and name != "train" else ("01" * size)[:size]
        negative, positive = labels.count("0"), labels.count("1")
        splits[name] = {
            "startUtc": start, "endExclusiveUtc": end, "candleCount": size + 1,
            "eligibleCount": size, "negativeCount": negative, "positiveCount": positive,
        }
        private_splits[name] = {
            "times": [(first + timedelta(hours=offset)).isoformat().replace("+00:00", "Z")
                      for offset in range(size)],
            "labels": labels,
        }
        if name == "train":
            continue
        counts = {"tn": negative, "fp": 0, "fn": 0, "tp": positive}
        reason = "ONE_CLASS" if not positive else None
        results[name], private_results[name] = {}, {}
        for method in ("logistic", "pastDirection", "trainPrior"):
            results[name][method] = {
                **counts, "accuracy": "1.000000", "balancedAccuracy": None if reason else "1.000000",
                "balancedAccuracyReason": reason, "brier": format(brier, ".6f"), "logLoss": "0.000000",
            }
            private_results[name][method] = {
                **counts, "accuracy": float(1).hex(), "balancedAccuracy": None if reason else float(1).hex(),
                "balancedAccuracyReason": reason, "brier": brier.hex(), "logLoss": float(0).hex(),
                "predictions": labels,
            }
    report = _wire({
        **runner._REPORT_IDENTITY, "source": runner._REPORT_SOURCE, "model": runner._REPORT_MODEL,
        "provenance": {**runner._REPORT_RUNTIME, "experimentSourceCommit": ledger.identity.commit},
        "splits": splits, "results": results,
    })
    frame = _wire({
        "schema": "aiq-wp02c-private-v1", "slot": slot.number, "nonce": slot.nonce,
        "commit": ledger.identity.commit, "evaluatorBlob": runner._EVALUATOR_BLOB,
        "runnerBlob": ledger.identity.runner_blob, "reportSha256": runner._sha(report),
        "reportBytes": len(report), "splits": private_splits, "results": private_results,
    })
    return frame, report


def _tar(name, payload, *, member_type=tarfile.REGTYPE, link=""):
    info = tarfile.TarInfo(name)
    info.type, info.size, info.linkname = member_type, len(payload), link
    return info.tobuf(format=tarfile.USTAR_FORMAT) + payload + bytes((-len(payload)) % 512 + 1024)


class PrivateEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.ledger = _ledger()
        self.first = _pair(self.ledger, 0)
        self.second = _pair(self.ledger, 1)

    def test_full_ordered_projection_and_original_report_bytes(self):
        result = runner.compare_admitted(self.ledger, self.first, self.second)
        self.assertTrue(result["passed"])
        self.assertEqual(result["examples"], 2157)
        self.assertEqual(result["methodResults"], 6)
        self.assertEqual(result["definedMetricPairs"], 24)
        self.assertEqual(result["reportSha256"], runner._sha(self.first[1]))
        self.assertLess(len(self.first[0]), runner._FRAME_BYTES)

    def test_inclusive_absolute_tolerance_with_identical_rounded_reports(self):
        for delta, passed in (
            (0.0, True), (math.nextafter(1e-10, 0.0), True), (1e-10, True),
            (math.nextafter(1e-10, math.inf), False),
        ):
            with self.subTest(delta=delta):
                second = _pair(self.ledger, 1, brier=delta)
                self.assertEqual(self.first[1], second[1])
                result = runner.compare_admitted(self.ledger, self.first, second)
                self.assertIs(result["passed"], passed)
                self.assertEqual(result["maxMetricDifference"], delta)

    def test_one_class_allows_balanced_null_only(self):
        a = _pair(self.ledger, 0, one_class=True)
        b = _pair(self.ledger, 1, one_class=True)
        self.assertEqual(runner.compare_admitted(self.ledger, a, b)["definedMetricPairs"], 18)
        frame = json.loads(b[0])
        frame["results"]["test"]["logistic"]["balancedAccuracyReason"] = None
        with self.assertRaises(ValueError):
            runner.compare_admitted(self.ledger, a, (_wire(frame), b[1]))

    def test_malformed_frames_rejected_before_any_comparison(self):
        frame, report = self.second
        malformed = [
            frame[:-1], frame.replace(b'"slot":2', b'"slot":true'),
            frame.replace(b'"slot":2', b'"slot":2,"slot":2'), frame + b"{}\n",
            frame.replace(b'"slot":2', b'"slot":9999999'),
            frame.replace(b'"slot":2', b'"slot":NaN'),
            b'{"a":"'+ b"a" * 1296 + b'"}\n',
            b"[" * 9 + b"0" + b"]" * 9 + b"\n",
            b" " * (runner._FRAME_BYTES + 1),
        ]
        for index, raw in enumerate(malformed):
            with self.subTest(case=index), self.assertRaises(ValueError):
                runner.compare_admitted(self.ledger, self.first, (raw, report))

    def test_reordered_missing_unknown_and_replayed_records(self):
        with self.assertRaises(ValueError):
            runner.compare_admitted(self.ledger, self.second, self.first)
        with self.assertRaises(ValueError):
            runner.compare_admitted(self.ledger, self.first, self.first)

        def reverse_times(frame):
            frame["splits"]["test"]["times"].reverse()

        def flip_prediction(frame):
            result = frame["results"]["test"]["logistic"]
            result["predictions"] = "1" + result["predictions"][1:]

        for mutate in (
            reverse_times, flip_prediction,
            lambda frame: frame["results"]["validation"].pop("trainPrior"),
            lambda frame: frame["splits"]["test"].update({"features": []}),
            lambda frame: frame["results"]["test"]["logistic"].update({"tn": True}),
        ):
            frame = json.loads(self.second[0])
            mutate(frame)
            with self.subTest(case=mutate.__name__), self.assertRaises(ValueError):
                runner.compare_admitted(self.ledger, self.first, (_wire(frame), self.second[1]))

    def test_tampered_report_with_recomputed_binding_fails_semantically(self):
        for mutate in (
            lambda report: report["results"]["test"]["logistic"].update({"brier": "0.000001"}),
            lambda report: report["results"]["test"]["logistic"].update({"accuracy": "0.999999"}),
            lambda report: report["results"]["test"]["logistic"].update({"tn": 1}),
            lambda report: report["splits"]["test"].update({"positiveCount": 1}),
            lambda report: report["provenance"].update({"python": "3.13.17"}),
            lambda report: report["source"].update({"manifestSha256": "0" * 64}),
            lambda report: report["model"].update({"threads": True}),
        ):
            frame, report = map(json.loads, self.second)
            mutate(report)
            report = _wire(report)
            frame.update(reportSha256=runner._sha(report), reportBytes=len(report))
            with self.subTest(case=mutate.__name__), self.assertRaises(ValueError):
                runner.compare_admitted(self.ledger, self.first, (_wire(frame), report))

    def test_different_valid_original_reports_fail_independently(self):
        second = _pair(self.ledger, 1, brier=0.001)
        result = runner.compare_admitted(self.ledger, self.first, second)
        self.assertFalse(result["passed"])
        self.assertFalse(result["reportBytesEqual"])
        self.assertIsNone(result["reportSha256"])

    def test_lossless_canonical_binary64_and_metric_bounds(self):
        for value in (0.0, -0.0, math.ulp(0.0), 1e-10, 0.5, 1.0):
            self.assertEqual(runner._metric(value.hex(), 1).hex(), value.hex())
        for raw in ("inf", "nan", "0x1p+0", "0X1.0000000000000P+0", float(2).hex(), "0x1p+99999"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                runner._metric(raw, 1)

    def test_half_even_uses_shortest_round_trip_decimal(self):
        self.assertEqual(runner._rounded(0.0123445), "0.012344")
        self.assertEqual(runner._rounded(0.0123455), "0.012346")
        self.assertEqual(runner._rounded(-0.0), "0.000000")


class TransferTests(unittest.TestCase):
    def test_single_complete_regular_archive(self):
        data = b"fixture\n"
        wire = _tar("private.json", data)
        self.assertEqual(runner._archive_payload(wire, "private.json", 131_072), data)

    def test_archive_rejects_links_extensions_sizes_paths_duplicates_and_truncation(self):
        wire = _tar("private.json", b"fixture\n")
        corrupted = bytearray(wire)
        corrupted[100] ^= 1
        for bad in (
            wire[:-512], wire[:-1], wire + wire, wire + b"\0" * 16384,
            _tar("../private.json", b"x"), _tar("other.json", b"x"),
            _tar("private.json", b"", member_type=tarfile.SYMTYPE, link="/outside"),
            _tar("private.json", b"", member_type=tarfile.LNKTYPE, link="ml-evaluation.json"),
            _tar("private.json", b"extended", member_type=tarfile.XHDTYPE),
            _tar("private.json", b"x" * 131_073), corrupted,
        ):
            with self.assertRaises(ValueError):
                runner._archive_payload(bad, "private.json", runner._FRAME_BYTES)

    def test_acknowledgement_fixed_ascii_and_root_readable_member(self):
        marker = runner._ack_bytes("1" * 32, "2" * 64, "3" * 64)
        self.assertEqual(marker, ("1" * 32 + "\n" + "2" * 64 + "\n" + "3" * 64 + "\n").encode("ascii"))
        wire = runner._marker_archive(marker)
        info = tarfile.TarInfo.frombuf(wire[:512], "ascii", "strict")
        self.assertEqual((info.name, info.mode, info.uid, info.gid), ("transfer.done", 0o644, 0, 0))
        self.assertEqual(runner._archive_payload(wire, "transfer.done", 163), marker)

    def test_only_pre_readiness_absence_polls_and_validates_before_ack(self):
        ledger = _ledger()
        events = []
        frame, report = _pair(ledger, 0)
        engine = Mock()
        engine.get_archive.side_effect = [None, bytearray(frame), bytearray(report)]
        engine.inspect.return_value = _inspect(ledger.slots[0], running=True)
        engine.put_marker.side_effect = lambda _, marker, deadline: events.append(marker)
        result = runner._transfer(engine, ledger.identity, ledger.slots[0], time.monotonic() + 3)
        self.assertEqual(result, (frame, report))
        self.assertEqual(engine.get_archive.call_count, 3)
        self.assertEqual(events, [runner._ack_bytes(ledger.slots[0].nonce, runner._sha(frame), runner._sha(report))])

    def test_missing_report_invalid_pair_and_put_failure_wipe_private_data(self):
        ledger = _ledger()
        for failure in ("missing-report", "invalid-pair", "failed-put"):
            frame, report = map(bytearray, _pair(ledger, 0))
            engine = Mock()
            if failure == "missing-report":
                engine.get_archive.side_effect = [frame, OSError()]
            else:
                if failure == "invalid-pair":
                    report[0] = ord("[")
                engine.get_archive.side_effect = [frame, report]
            engine.put_marker.side_effect = ValueError()
            with self.subTest(failure=failure), self.assertRaises((OSError, ValueError)):
                runner._transfer(engine, ledger.identity, ledger.slots[0], time.monotonic() + 3)
            self.assertFalse(any(frame))
            if failure != "missing-report":
                self.assertFalse(any(report))
            self.assertEqual(engine.put_marker.call_count, int(failure == "failed-put"))


def _inspect(slot, *, running=False, exit_code=0, oom=False, error=""):
    return {
        "Id": slot.container_id,
        "HostConfig": {"AutoRemove": False, "RestartPolicy": {"Name": "no"}},
        "State": {
            "Status": "running" if running else "exited", "Running": running,
            "Restarting": False, "Paused": False, "ExitCode": exit_code, "OOMKilled": oom, "Error": error,
        },
    }


def _limits():
    return runner.Limits(5, 2, 15, 3, 2_000_000, 2_000_000, 3, 64 * 1024 * 1024)


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.ledger = _ledger()
        self.engine, self.shutdown, self.host = Mock(), Mock(), Mock()
        self.host.preflight.side_effect = lambda slot, identity, deadline: runner.Preflight(
            identity, slot.container_id, 1, 512 * 1024 * 1024, 0, 30, True, True,
        )
        self.host.cleanup.return_value = True
        self.host.discard_unused.return_value = True
        self.host.dispose_comparator.return_value = True
        self.host.collect.side_effect = lambda slot, deadline: runner.Observation(
            slot.container_id, True, True, 1.0, 50_000_000, 1, 1.5, 60_000_000, 1_000_000, 1_000_000,
        )
        self.engine.wait.return_value = {"StatusCode": 0, "Error": None}
        self.engine.inspect.side_effect = lambda container_id, deadline: _inspect(self._slot(container_id))
        self.shutdown.wait.return_value = {"StatusCode": 137, "Error": None}
        self.shutdown.inspect.side_effect = lambda container_id, deadline: _inspect(
            self._slot(container_id), exit_code=137,
        )
        self.private = [tuple(map(bytearray, _pair(self.ledger, i))) for i in range(2)]
        self.engine.get_archive.side_effect = self._get

    def _slot(self, container_id):
        return next(slot for slot in self.ledger.slots if slot.container_id == container_id)

    def _get(self, container_id, path, deadline, limit, **kwargs):
        return self.private[self._slot(container_id).number - 1][int(path.name == "ml-evaluation.json")]

    def _supervisor(self):
        return runner.Supervisor(self.ledger, _limits(), self.engine, self.shutdown, self.host)

    def test_admission_precedes_comparison_and_pairs_are_disposed(self):
        def comparator(chunks, limits, deadline):
            self.assertEqual(self.engine.wait.call_count, 2)
            self.assertEqual(self.host.cleanup.call_count, 2)
            stream = io.BytesIO(b"".join(chunks))
            self.assertEqual(json.loads(runner._read_comparison_field(stream, 4096)),
                             json.loads(_wire(asdict(self.ledger))))
            pairs = [
                (runner._read_comparison_field(stream, runner._FRAME_BYTES),
                 runner._read_comparison_field(stream, runner._REPORT_BYTES)) for _ in range(2)
            ]
            self.assertEqual(stream.read(), b"")
            return _wire({
                **runner.compare_admitted(self.ledger, *pairs), "peakBytes": 30_000_000, "wallSeconds": 0.01,
            })

        self.host.compare.side_effect = comparator
        supervisor = self._supervisor()
        result = supervisor.run()
        self.assertTrue(result["comparison"]["passed"])
        self.assertTrue(result["privateDisposed"])
        self.assertFalse(any(any(raw) for raw in itertools.chain.from_iterable(self.private)))
        self.host.dispose_comparator.assert_called_once()
        with self.assertRaises(ValueError):
            supervisor.run()
        self.assertEqual(self.engine.start.call_count, 2)

    def test_post_publication_nonzero_rejects_both_outputs(self):
        self.engine.wait.return_value = {"StatusCode": 4, "Error": None}
        self.engine.inspect.side_effect = lambda container_id, deadline: _inspect(
            self._slot(container_id), exit_code=4,
        )
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertEqual(ctx.exception.stage, "native-exit")
        self.host.cleanup.assert_called_once()
        self.host.compare.assert_not_called()
        self.engine.start.assert_called_once()
        self.assertFalse(any(any(raw) for raw in self.private[0]))

    def test_simulated_oom_state_never_admits(self):
        self.engine.inspect.side_effect = lambda container_id, deadline: _inspect(
            self._slot(container_id), oom=True,
        )
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertEqual(ctx.exception.stage, "oom")
        self.assertIs(ctx.exception.evidence["oomKilled"], True)
        self.host.compare.assert_not_called()
        self.assertFalse(any(any(raw) for raw in self.private[0]))

    def test_contradictory_wait_and_state_require_independent_stop(self):
        self.engine.wait.return_value = {"StatusCode": 4, "Error": None}
        with self.assertRaises(runner.QualificationFailure):
            self._supervisor().run()
        self.shutdown.stop.assert_called_once()
        self.shutdown.wait.assert_called_once()
        self.host.cleanup.assert_called_once()
        self.host.compare.assert_not_called()

    def test_timeout_kills_and_confirms_stop_before_cleanup(self):
        def timeout(*args, **kwargs):
            raise TimeoutError()

        self.engine.get_archive.side_effect = timeout
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertIs(ctx.exception.evidence["watchdogFired"], True)
        self.assertTrue(ctx.exception.evidence["nativeStopConfirmed"])
        self.shutdown.stop.assert_called_once()
        self.shutdown.wait.assert_called_once()
        self.host.cleanup.assert_called_once()
        self.host.compare.assert_not_called()

    def test_cleanup_failure_discards_both_private_outputs(self):
        self.host.cleanup.return_value = False
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertTrue(ctx.exception.residue)
        self.assertEqual(ctx.exception.stage, "cleanup")
        self.host.compare.assert_not_called()
        self.assertFalse(any(any(raw) for raw in self.private[0]))

    def test_second_slot_failure_also_discards_first(self):
        self.host.cleanup.side_effect = [True, False]
        with self.assertRaises(runner.QualificationFailure):
            self._supervisor().run()
        self.host.compare.assert_not_called()
        self.assertFalse(any(any(raw) for raw in itertools.chain.from_iterable(self.private)))


class EvaluationTests(unittest.TestCase):
    def test_invalid_usage_before_mount_access_without_argument_echo(self):
        environment = {
            "AIQ_QUALIFICATION_LOCKED_COMMIT": "1" * 40,
            "AIQ_QUALIFICATION_RUNNER_BLOB": "2" * 40,
            "AIQ_QUALIFICATION_SLOT": "1",
            "AIQ_QUALIFICATION_NONCE": "3" * 32,
        }
        args = SimpleNamespace(source="/foreign", output=str(runner._REPORT),
                               experiment_source_commit="1" * 40)
        with patch.object(runner, "_open_directory", side_effect=AssertionError), patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(runner._run_evaluate(args, environment, time.monotonic()), 2)
            self.assertNotIn("/foreign", sys.stderr.getvalue())

    def test_bad_private_output_precedes_bootstrap(self):
        args = SimpleNamespace(source=str(runner._SOURCE_PATH), output=str(runner._REPORT),
                               experiment_source_commit="1" * 40)
        environment = {
            "AIQ_QUALIFICATION_LOCKED_COMMIT": args.experiment_source_commit,
            "AIQ_QUALIFICATION_RUNNER_BLOB": "2" * 40,
            "AIQ_QUALIFICATION_SLOT": "1",
            "AIQ_QUALIFICATION_NONCE": "3" * 32,
        }
        with patch.object(runner, "_open_directory", side_effect=OSError), \
                patch.object(runner, "_staged_evaluator", side_effect=AssertionError):
            self.assertEqual(runner._run_evaluate(args, environment, time.monotonic()), 5)

    def test_source_failure_precedes_split_and_evaluation(self):
        evaluator = Mock()
        evaluator.read_source.side_effect = ValueError("private data")
        with patch.object(runner, "_staged_evaluator", return_value=evaluator), \
                patch.object(sys, "stderr", io.StringIO()), patch.dict(runner.os.environ):
            self.assertEqual(runner._evaluate_with_output(1, "1" * 40, "2" * 40, 1, "3" * 32, 0), 3)
            self.assertNotIn("private data", sys.stderr.getvalue())
        evaluator._runtime_identity.assert_called_once()
        evaluator.read_source.assert_called_once()
        evaluator.prepare_split.assert_not_called()
        evaluator._publish.assert_not_called()

    def test_fit_failure_has_no_publication_or_transfer(self):
        evaluator = Mock()
        evaluator._WINDOWS = {"train": (0, 1), "validation": (1, 2), "test": (2, 3)}
        evaluator.evaluate.side_effect = RuntimeError("private result")
        with patch.object(runner, "_staged_evaluator", return_value=evaluator), \
                patch.object(sys, "stderr", io.StringIO()), patch.dict(runner.os.environ):
            self.assertEqual(runner._evaluate_with_output(1, "1" * 40, "2" * 40, 1, "3" * 32, 0), 4)
            self.assertNotIn("private result", sys.stderr.getvalue())
        self.assertEqual(evaluator.prepare_split.call_count, 3)
        evaluator.evaluate.assert_called_once()
        evaluator.canonical_report.assert_not_called()
        evaluator._publish.assert_not_called()

    def test_real_one_dispatch_and_accepted_report_byte_parity_on_invented_rows(self):
        # Both calls are invented-data tests. The parity oracle's fit is
        # separate from the counted dispatch and never feeds that dispatch.
        from python.evaluation import synthetic_ml_evaluation as evaluator

        for name in runner._THREAD_VARIABLES:
            self.enterContext(patch.dict(runner.os.environ, {name: "1"}))
        start = datetime(2026, 7, 3, tzinfo=timezone.utc)
        rows = tuple(
            evaluator.Candle(
                start + timedelta(hours=i), Decimal(100 + (7 * i) % 23), Decimal(1 + i % 5),
                Decimal(100), Decimal(101), Decimal(45 + i % 10), Decimal(i % 3),
                Decimal(i % 5), Decimal(1 + i % 7),
            )
            for i in range(2160)
        )
        ledger = _ledger()
        provenance = {**runner._REPORT_RUNTIME, "experimentSourceCommit": ledger.identity.commit}
        oracle = evaluator._report(rows, provenance)
        dispatched = []

        def dispatch(train, validation, test):
            dispatched.append((len(train), len(validation), len(test)))
            return evaluator.evaluate(train, validation, test)

        examples, result, report = runner._assemble(evaluator, rows, provenance, dispatch)
        self.assertEqual(dispatched, [(1295, 431, 431)])
        self.assertEqual(report, oracle)
        slot = ledger.slots[0]
        frame = runner._private_frame(
            examples, result, ledger.identity.commit, ledger.identity.runner_blob, slot.number, slot.nonce, report,
        )
        runner._validate_pair(frame, report, ledger.identity, slot)


class StagingTests(unittest.TestCase):
    def test_both_readonly_code_pins_checked_before_either_source_executes(self):
        filtered = {name: module for name, module in sys.modules.items()
                    if name != "python" and not name.startswith("python.")}
        reads = [
            b'"""Invented runner."""\n',
            b'raise AssertionError("package bytes must not execute")\n',
            ValueError("staged code pin mismatch"),
        ]
        with patch.dict(sys.modules, filtered, clear=True), patch.object(runner, "__file__", str(runner._RUNNER)), \
                patch.object(runner, "_open_directory", return_value=nullcontext(1)), \
                patch.object(runner, "_checked_code", side_effect=reads) as checked, \
                patch.object(runner._VerifiedLoader, "exec_module", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "pin mismatch"):
                runner._staged_evaluator("2" * 40)
            self.assertEqual([call.args[1] for call in checked.call_args_list], [
                runner._RUNNER.name, "__init__.py", "synthetic_ml_evaluation.py",
            ])
            self.assertNotIn("python.evaluation", sys.modules)

    def test_preloaded_python_namespace_cannot_redirect_verified_bootstrap(self):
        with patch.dict(sys.modules, {"python.unexpected": SimpleNamespace()}), \
                patch.object(runner, "_open_directory", side_effect=AssertionError), self.assertRaises(ValueError):
            runner._staged_evaluator("2" * 40)


if __name__ == "__main__":
    unittest.main()
