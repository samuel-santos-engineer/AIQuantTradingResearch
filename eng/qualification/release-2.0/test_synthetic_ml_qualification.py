"""Invented-fixture tests for the dedicated WP02-C qualification code."""

from contextlib import ExitStack, nullcontext, redirect_stderr, redirect_stdout
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import tracemalloc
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

    def test_original_report_bytes_are_decisive_within_tolerance(self):
        boundary = 0.1250005
        lower = math.nextafter(boundary, 0.0)
        upper = math.nextafter(boundary, math.inf)
        first = _pair(self.ledger, 0, brier=lower)
        second = _pair(self.ledger, 1, brier=upper)
        self.assertNotEqual(first[1], second[1])
        result = runner.compare_admitted(self.ledger, first, second)
        self.assertTrue(result["orderedEvidenceEqual"])
        self.assertLessEqual(result["maxMetricDifference"], runner._TOLERANCE)
        self.assertGreater(result["maxMetricDifference"], 0)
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
        deadline = time.monotonic() + 3
        private = runner._PrivatePairs(deadline)
        try:
            result = runner._transfer(engine, ledger.identity, ledger.slots[0], deadline, private)
            self.assertEqual(result, (frame, report))
        finally:
            private.discard()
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
                deadline = time.monotonic() + 3
                runner._transfer(engine, ledger.identity, ledger.slots[0], deadline, runner._PrivatePairs(deadline))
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


def _limits(**changes):
    return replace(runner.Limits(
        shutdown_seconds=5, cleanup_seconds=2, retention_seconds=15, transfer_seconds=3,
        host_transfer_bytes=2_000_000, daemon_transfer_bytes=2_000_000,
        comparison_seconds=3, comparison_bytes=64 * 1024 * 1024,
        confirm_stop_seconds=2, cancel_seconds=0.1,
    ), **changes)


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.ledger = _ledger()
        self.engine, self.shutdown = Mock(), Mock()
        self.engine.wait.return_value = {"StatusCode": 0, "Error": None}
        self.engine.inspect.side_effect = lambda container_id, deadline: _inspect(self._slot(container_id))
        self.shutdown.wait.return_value = {"StatusCode": 137, "Error": None}
        self.shutdown.inspect.side_effect = lambda container_id, deadline: _inspect(
            self._slot(container_id), exit_code=137,
        )
        self.private = [tuple(map(bytearray, _pair(self.ledger, i))) for i in range(2)]
        self.engine.get_archive.side_effect = self._get

        self.preflight = Mock(side_effect=lambda slot, identity, watchdog: asdict(runner.Preflight(
            identity, slot.container_id, 1, 512 * 1024 * 1024, 0, 30, True, True, True,
            {**watchdog, "armed": True, "independent": True,
             "exclusiveSupervisor": True, "hardRetentionEnforced": True},
        )))
        self.collect = Mock(side_effect=lambda slot, deadline: asdict(runner.Observation(
            slot.container_id, True, True, 1.0, 50_000_000, 1, 1.5, 60_000_000, 1_000_000, 1_000_000,
            False, True, True,
        )))
        self.cleanup = Mock(return_value=True)
        self.discard = Mock(return_value=True)
        self.launch = Mock(side_effect=lambda arguments, deadline: {
            "token": "c" * 32, "isolated": True, "privatePipesBound": True,
            "ownershipTransferred": True, "expiresAt": arguments["expiresAt"],
        })
        self.join = Mock(return_value={"token": "c" * 32, "exitCode": 0, "reaped": True,
                                      "pipesClosed": True, "privateDisposed": True})
        self.abort = Mock(return_value={"fenced": True, "reapedOrAbsent": True,
                                       "pipesClosed": True, "privateDisposed": True})
        self.host = object.__new__(runner.HostOperations)
        self.host._operations = {}
        self.host.run = Mock(side_effect=self._call)
        self.pipes = object.__new__(runner.ComparatorPipes)
        self.pipes.input_fd = self.pipes.output_fd = None
        self.pipes.exchange = Mock(side_effect=self._compare)

    def _slot(self, container_id):
        return next(slot for slot in self.ledger.slots if slot.container_id == container_id)

    def _call(self, index, command, arguments, deadline, reserve, *, invalidate=None):
        if command in ("launch", "join", "abort"):
            return getattr(self, command)(arguments, deadline)
        slot = self.ledger.slots[index - 1]
        if command == "preflight":
            return self.preflight(slot, self.ledger.identity, arguments["watchdog"])
        return getattr(self, command)(slot, deadline)

    def _get(self, container_id, path, deadline, limit, **kwargs):
        return self.private[self._slot(container_id).number - 1][int(path.name == "ml-evaluation.json")]

    def _compare(self, ledger, pairs, deadline):
        self.assertEqual(self.engine.wait.call_count, 2)
        self.assertEqual(self.cleanup.call_count, 2)
        stream = io.BytesIO(b"".join(runner._comparison_chunks(ledger, pairs)))
        self.assertEqual(json.loads(runner._read_comparison_field(stream, 4096)),
                         json.loads(_wire(asdict(self.ledger))))
        received = [
            (runner._read_comparison_field(stream, runner._FRAME_BYTES),
             runner._read_comparison_field(stream, runner._REPORT_BYTES)) for _ in range(2)
        ]
        self.assertEqual(stream.read(), b"")
        return _wire({
            **runner.compare_admitted(self.ledger, *received), "peakBytes": 30_000_000, "wallSeconds": 0.01,
        })

    def _supervisor(self, **limits):
        return runner.Supervisor(self.ledger, _limits(**limits), self.engine, self.shutdown,
                                 self.host, self.pipes)

    def assert_disposed(self, index):
        self.assertFalse(any(any(raw) for raw in self.private[index]))

    def test_admission_precedes_comparison_and_pairs_are_disposed(self):
        supervisor = self._supervisor()
        result = supervisor.run()
        self.assertTrue(result["comparison"]["passed"])
        self.assertTrue(result["privateDisposed"])
        self.assert_disposed(0)
        self.assert_disposed(1)
        self.join.assert_called_once()
        self.abort.assert_not_called()
        with self.assertRaises(ValueError):
            supervisor.run()
        self.assertEqual(self.engine.start.call_count, 2)

    def test_post_publication_nonzero_keeps_primary_and_native_facts(self):
        self.engine.wait.return_value = {"StatusCode": 4, "Error": None}
        self.engine.inspect.side_effect = lambda container_id, deadline: _inspect(
            self._slot(container_id), exit_code=4,
        )
        self.cleanup.return_value = False
        self.discard.return_value = False
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        failure = ctx.exception
        self.assertEqual(failure.stage, "native-exit")
        self.assertEqual(failure.evidence["nativeExitCode"], 4)
        self.assertEqual(failure.evidence["throughStop"]["process_cpu_seconds"], 1.0)
        self.assertEqual(failure.recovery, {"stagingCleanup": "failed", "unusedSlotDiscard": "failed"})
        self.assertTrue(failure.residue)
        self.launch.assert_not_called()
        self.engine.start.assert_called_once()
        self.assert_disposed(0)

    def test_wrong_container_closure_facts_cannot_clear_residue_or_be_reported(self):
        self.engine.wait.return_value = {"StatusCode": 4, "Error": None}
        self.engine.inspect.side_effect = lambda container_id, deadline: _inspect(
            self._slot(container_id), exit_code=4,
        )
        other = self.ledger.slots[1]
        self.collect.side_effect = None
        self.collect.return_value = asdict(runner.Observation(
            other.container_id, True, True, 1.0, 50_000_000, 1, 1.5, 60_000_000, 1_000_000, 1_000_000,
            False, True, True,
        ))
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        failure = ctx.exception
        self.assertEqual(failure.stage, "native-exit")
        self.assertIsNone(failure.evidence["throughStop"])
        self.assertIsNone(failure.evidence["hostWatchdogFired"])
        self.assertFalse(failure.evidence["watchdogAndTransportClosureConfirmed"])
        self.assertTrue(failure.residue)

    def test_matching_closure_facts_survive_other_observation_rejection(self):
        self.collect.side_effect = None
        self.collect.return_value = asdict(runner.Observation(
            self.ledger.slots[0].container_id, True, True, 1.0, 0, 1, 1.5, 60_000_000,
            1_000_000, 1_000_000, False, True, True,
        ))
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        failure = ctx.exception
        self.assertEqual(failure.stage, "throughStopCollection")
        self.assertFalse(failure.residue)
        self.assertFalse(failure.evidence["hostWatchdogFired"])
        self.assertTrue(failure.evidence["watchdogAndTransportClosureConfirmed"])
        self.assertIsNotNone(failure.evidence["throughStop"])

    def test_missing_host_watchdog_attestation_keeps_residue_visible(self):
        self.collect.side_effect = None
        measured = asdict(runner.Observation(
            self.ledger.slots[0].container_id, True, True, 1.0, 50_000_000, 1, 1.5,
            60_000_000, 1_000_000, 1_000_000, False, True, True,
        ))
        measured.pop("watchdog_fired")
        self.collect.return_value = measured
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        failure = ctx.exception
        self.assertEqual(failure.stage, "throughStopCollection")
        self.assertIsNone(failure.evidence["hostWatchdogFired"])
        self.assertFalse(failure.evidence["watchdogAndTransportClosureConfirmed"])
        self.assertTrue(failure.residue)

    def test_local_timeout_is_distinct_from_host_watchdog_attestation(self):
        self.engine.get_archive.side_effect = TimeoutError()
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        failure = ctx.exception
        self.assertEqual(failure.stage, "watchdog")
        self.assertTrue(failure.evidence["localTimeoutOccurred"])
        self.assertFalse(failure.evidence["hostWatchdogFired"])
        self.assertTrue(failure.evidence["watchdogAndTransportClosureConfirmed"])

    def test_simulated_oom_state_never_admits(self):
        self.engine.inspect.side_effect = lambda container_id, deadline: _inspect(
            self._slot(container_id), oom=True,
        )
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertEqual(ctx.exception.stage, "oom")
        self.assertIs(ctx.exception.evidence["oomKilled"], True)
        self.collect.assert_called_once()
        self.launch.assert_not_called()
        self.assert_disposed(0)

    def test_contradictory_wait_and_state_require_independent_stop(self):
        self.engine.wait.return_value = {"StatusCode": 4, "Error": None}
        with self.assertRaises(runner.QualificationFailure):
            self._supervisor().run()
        self.shutdown.stop.assert_called_once()
        self.shutdown.wait.assert_called_once()
        self.cleanup.assert_called_once()
        self.launch.assert_not_called()

    def test_kill_stall_preserves_native_confirmation_reserve(self):
        clock = SimpleNamespace(now=100.0)
        self.engine.get_archive.side_effect = TimeoutError()

        def stalled_stop(container, deadline):
            self.assertEqual(deadline, 158)
            clock.now = deadline
            raise TimeoutError()

        def timed_wait(container, deadline):
            self.assertEqual(deadline, 160)
            self.assertEqual(clock.now, 158)
            return {"StatusCode": 137, "Error": None}

        self.shutdown.stop.side_effect = stalled_stop
        self.shutdown.wait.side_effect = timed_wait
        with patch.object(runner.time, "monotonic", side_effect=lambda: clock.now), \
                self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor(retention_seconds=180).run()
        self.assertEqual(ctx.exception.stage, "watchdog")
        self.assertTrue(ctx.exception.evidence["nativeStopConfirmed"])
        self.cleanup.assert_called_once()
        self.launch.assert_not_called()

    def test_cleanup_failure_discards_both_private_outputs(self):
        self.cleanup.return_value = False
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertTrue(ctx.exception.residue)
        self.assertEqual(ctx.exception.stage, "stagingCleanup")
        self.launch.assert_not_called()
        self.assert_disposed(0)

    def test_retention_expiry_during_slot_two_disposes_both_before_cleanup(self):
        clock = SimpleNamespace(now=100.0)
        collect = self.collect.side_effect

        def late_native_wait(container, deadline):
            if self._slot(container).number == 2:
                clock.now = 102.1
            return {"StatusCode": 0, "Error": None}

        def expiring_collect(slot, deadline):
            if slot.number == 2:
                self.assertEqual(deadline, 103)
                clock.now = deadline
                raise TimeoutError()
            return collect(slot, deadline)

        def cleanup(slot, deadline):
            if slot.number == 2:
                self.assert_disposed(0)
                self.assert_disposed(1)
                self.assertAlmostEqual(deadline, 104.1)
            return True

        self.engine.wait.side_effect = late_native_wait
        self.collect.side_effect = expiring_collect
        self.cleanup.side_effect = cleanup
        with patch.object(runner.time, "monotonic", side_effect=lambda: clock.now), \
                self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor(retention_seconds=3, shutdown_seconds=0.75, confirm_stop_seconds=0.25).run()
        self.assertEqual(ctx.exception.stage, "throughStopCollection")
        self.assertEqual(ctx.exception.recovery["throughStopCollection"], "expired")
        self.launch.assert_not_called()

    def test_expiry_inside_slot_two_pair_validation_wipes_both_slots_before_ack(self):
        clock = SimpleNamespace(now=100.0)
        validate = runner._validate_pair
        checked = 0

        def expiring_validate(frame, report, identity, slot, *, checkpoint):
            if slot.number == 1:
                return validate(frame, report, identity, slot, checkpoint=checkpoint)

            def expire_inside_decode():
                nonlocal checked
                checked += 1
                if checked == 3:
                    clock.now = 115.0
                try:
                    checkpoint()
                except TimeoutError:
                    self.assert_disposed(0)
                    self.assert_disposed(1)
                    raise

            return validate(frame, report, identity, slot, checkpoint=expire_inside_decode)

        with patch.object(runner.time, "monotonic", side_effect=lambda: clock.now), \
                patch.object(runner, "_validate_pair", side_effect=expiring_validate), \
                self.assertRaises(runner.QualificationFailure):
            self._supervisor().run()
        self.assertEqual(checked, 3)
        self.engine.put_marker.assert_called_once()
        self.launch.assert_not_called()
        self.assert_disposed(0)
        self.assert_disposed(1)

    def test_watchdog_must_be_armed_before_engine_can_start(self):
        valid = self.preflight.side_effect

        def not_armed(slot, identity, watchdog):
            proof = valid(slot, identity, watchdog)
            self.assertEqual(watchdog["retentionBy"], 115)
            self.assertLess(watchdog["stopAt"], watchdog["killBy"])
            self.assertLess(watchdog["killBy"], watchdog["confirmBy"])
            proof["watchdog"]["armed"] = False
            return proof

        self.preflight.side_effect = not_armed
        with patch.object(runner.time, "monotonic", return_value=100.0), \
                self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertEqual(ctx.exception.stage, "preflight")
        self.engine.start.assert_not_called()
        self.assertEqual([call.args[0].number for call in self.discard.call_args_list], [1, 2])

    def test_short_comparator_window_never_extends_the_retention_lease(self):
        clock = SimpleNamespace(now=100.0)

        def wait(container, deadline):
            if self._slot(container).number == 2:
                clock.now = 113.7
            return {"StatusCode": 0, "Error": None}

        self.engine.wait.side_effect = wait
        with patch.object(runner.time, "monotonic", side_effect=lambda: clock.now):
            result = self._supervisor(shutdown_seconds=0.75, confirm_stop_seconds=0.25).run()
        self.assertTrue(result["privateDisposed"])
        arguments, work_deadline = self.launch.call_args.args
        self.assertEqual(arguments["retentionBy"], 115)
        self.assertLess(arguments["expiresAt"], arguments["retentionBy"])
        self.assertLess(work_deadline, arguments["expiresAt"])
        self.assertGreater(arguments["wallSeconds"], 0)
        self.assertLessEqual(arguments["wallSeconds"], arguments["retentionBy"] - 113.7)
        self.assertLess(arguments["wallSeconds"], _limits().comparison_seconds)

    def test_interrupted_recovery_preserves_native_failure_and_attempts_owned_cleanup(self):
        self.engine.wait.return_value = {"StatusCode": 4, "Error": None}
        self.engine.inspect.side_effect = lambda container_id, deadline: _inspect(
            self._slot(container_id), exit_code=4,
        )
        self.collect.side_effect = KeyboardInterrupt()
        self.shutdown.remove.side_effect = KeyboardInterrupt()
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        failure = ctx.exception
        self.assertEqual(failure.stage, "native-exit")
        self.assertEqual(failure.evidence["nativeExitCode"], 4)
        self.assertTrue(failure.evidence["nativeStopConfirmed"])
        self.assertTrue(failure.evidence["stagingCleanupConfirmed"])
        self.assertEqual(failure.recovery["throughStopCollection"], "interrupted")
        self.assertEqual(failure.recovery["containerRemoval"], "interrupted")
        self.assertTrue(failure.residue)
        self.cleanup.assert_called_once()
        self.assert_disposed(0)
        self.launch.assert_not_called()

    def test_interrupt_after_successful_native_stop_still_cleans_up(self):
        self.collect.side_effect = KeyboardInterrupt()
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertEqual(ctx.exception.stage, "throughStopCollection")
        self.assertEqual(ctx.exception.evidence["nativeExitCode"], 0)
        self.assertTrue(ctx.exception.evidence["containerRemovalConfirmed"])
        self.assertTrue(ctx.exception.evidence["stagingCleanupConfirmed"])
        self.cleanup.assert_called_once()
        self.assert_disposed(0)
        self.launch.assert_not_called()

    def test_collection_cannot_reset_absolute_post_stop_cleanup(self):
        clock = SimpleNamespace(now=100.0)

        def slow_collect(slot, deadline):
            self.assertEqual(deadline, 101)
            clock.now = deadline
            raise TimeoutError()

        def slow_cleanup(slot, deadline):
            self.assertEqual(deadline, 102)
            clock.now = deadline
            raise TimeoutError()

        self.collect.side_effect = slow_collect
        self.cleanup.side_effect = slow_cleanup
        with patch.object(runner.time, "monotonic", side_effect=lambda: clock.now), \
                self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertEqual(ctx.exception.stage, "throughStopCollection")
        self.assertEqual(ctx.exception.recovery["stagingCleanup"], "expired")
        self.assertTrue(ctx.exception.residue)
        self.launch.assert_not_called()
        self.assert_disposed(0)

    def test_rejected_preflight_passes_current_and_unused_slot_to_owned_discard(self):
        self.preflight.side_effect = ValueError()
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertEqual(ctx.exception.stage, "preflight")
        self.assertFalse(ctx.exception.residue)
        self.assertEqual([call.args[0].number for call in self.discard.call_args_list], [1, 2])
        self.engine.start.assert_not_called()
        self.shutdown.remove.assert_not_called()
        self.launch.assert_not_called()

    def test_failed_comparator_abort_does_not_replace_primary(self):
        self.pipes.exchange.side_effect = TimeoutError()
        self.abort.return_value = {"fenced": False}
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        self.assertEqual(ctx.exception.stage, "comparison")
        self.assertEqual(ctx.exception.recovery["comparatorRun"], "expired")
        self.assertEqual(ctx.exception.recovery["comparatorDisposal"], "failed")
        self.assertTrue(ctx.exception.residue)
        self.assert_disposed(0)
        self.assert_disposed(1)

    def test_unused_slot_and_host_close_interruptions_preserve_primary(self):
        self.engine.wait.return_value = {"StatusCode": 4, "Error": None}
        self.engine.inspect.side_effect = lambda container_id, deadline: _inspect(
            self._slot(container_id), exit_code=4,
        )
        self.discard.side_effect = KeyboardInterrupt()
        self.pipes.close = Mock(side_effect=OSError())
        interrupted = Mock()
        interrupted.close.side_effect = KeyboardInterrupt()
        later = Mock()
        self.host._operations = {"later": later, "interrupted": interrupted}
        with self.assertRaises(runner.QualificationFailure) as ctx:
            self._supervisor().run()
        failure = ctx.exception
        self.assertEqual(failure.stage, "native-exit")
        self.assertEqual(failure.evidence["nativeExitCode"], 4)
        self.assertEqual(failure.recovery["comparatorDisposal"], "failed")
        self.assertEqual(failure.recovery["unusedSlotDiscard"], "interrupted")
        self.assertEqual(failure.recovery["hostControlClosure"], "interrupted")
        self.assertTrue(failure.residue)
        self.discard.assert_called_once()
        interrupted.close.assert_called_once()
        later.close.assert_called_once()
        self.assertEqual(self.host._operations, {})
        self.pipes.close.assert_called_once()


class EngineFramingTests(unittest.TestCase):
    def _get(self, reply, limit=runner._FRAME_BYTES):
        local, peer = socket.socketpair()
        with local, peer:
            peer.sendall(reply)
            peer.shutdown(socket.SHUT_WR)
            local.setblocking(False)
            engine = runner.Engine("/fixture-daemon", "v1.47")
            with patch.object(engine, "_connect", return_value=local):
                return engine.get_archive("6" * 64, runner._FRAME, time.monotonic() + 2, limit)

    def _chunked_reply(self, version, name, payload):
        archive = _tar(name, payload)
        header = b"HTTP/" + version + b" 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
        chunk = f"{len(archive):x}".encode("ascii") + b"\r\n" + archive + b"\r\n"
        return header + chunk + b"0\r\n\r\n"

    def _connect_with_replies(self, replies, peers):
        pending = list(replies)

        def connect(_deadline):
            local, peer = socket.socketpair()
            peer.sendall(pending.pop(0))
            peer.shutdown(socket.SHUT_WR)
            peers.append(peer)
            return local

        return connect

    def test_complete_chunked_and_content_length_responses_bind_tar(self):
        payload = b"invented\n"
        archive = _tar("private.json", payload)
        chunked = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
        chunk = f"{len(archive):x}".encode("ascii") + b"\r\n" + archive
        fixed = f"HTTP/1.1 200 OK\r\nContent-Length: {len(archive)}\r\n\r\n".encode("ascii")
        self.assertEqual(self._get(chunked + chunk + b"\r\n0\r\n\r\n"), payload)
        self.assertEqual(self._get(fixed + archive), payload)

    def test_complete_tar_cannot_mask_malformed_http_chunk_framing(self):
        archive = _tar("private.json", b"invented\n")
        header = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
        chunk = f"{len(archive):x}".encode("ascii") + b"\r\n" + archive
        for tail in (b"\r\n", b"\r\n0\r\n", b"\r\n0\r\n\r", b"XX0\r\n\r\n",
                     b"\r\n0\r\n\r\nextra", b"\r\n0\r\nTruncated: yes"):
            with self.subTest(tail=tail), patch.object(runner, "_archive_payload") as binder:
                with self.assertRaises(ValueError):
                    self._get(header + chunk + tail)
                binder.assert_not_called()

    def test_premature_chunked_eof_stops_before_binding_and_ack(self):
        ledger = _ledger()
        local, peer = socket.socketpair()
        response = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
        peer.sendall(response)
        peer.shutdown(socket.SHUT_WR)
        engine = runner.Engine("/fixture-daemon", "v1.47")
        deadline = time.monotonic() + 2
        private = runner._PrivatePairs(deadline)
        with local, peer, patch.object(engine, "_connect", return_value=local), \
                patch.object(runner, "_archive_payload") as binder, \
                patch.object(engine, "put_marker") as acknowledgement, \
                self.assertRaises(ValueError):
            runner._transfer(engine, ledger.identity, ledger.slots[0], deadline, private)
        binder.assert_not_called()
        acknowledgement.assert_not_called()
        private.discard()

    def test_both_archive_gets_distinguish_http10_from_complete_http11_chunked(self):
        ledger = _ledger()
        frame, report = _pair(ledger, 0)
        names_and_payloads = (("private.json", frame), ("ml-evaluation.json", report))
        supported = [self._chunked_reply(b"1.1", name, payload) for name, payload in names_and_payloads]

        for rejected_index in (None, 0, 1):
            replies = list(supported)
            if rejected_index is not None:
                name, payload = names_and_payloads[rejected_index]
                replies[rejected_index] = self._chunked_reply(b"1.0", name, payload)
            peers = []
            engine = runner.Engine("/fixture-daemon", "v1.47")
            deadline = time.monotonic() + 2
            private = runner._PrivatePairs(deadline)
            try:
                with self.subTest(rejected_get=rejected_index), \\
                        patch.object(engine, "_connect", side_effect=self._connect_with_replies(replies, peers)), \\
                        patch.object(runner, "_archive_payload", wraps=runner._archive_payload) as binder, \\
                        patch.object(engine, "put_marker") as acknowledgement:
                    if rejected_index is None:
                        result = runner._transfer(engine, ledger.identity, ledger.slots[0], deadline, private)
                        self.assertEqual(tuple(map(bytes, result)), (frame, report))
                        self.assertEqual([call.args[1] for call in binder.call_args_list],
                                         ["private.json", "ml-evaluation.json"])
                        acknowledgement.assert_called_once()
                    else:
                        with self.assertRaises(ValueError):
                            runner._transfer(engine, ledger.identity, ledger.slots[0], deadline, private)
                        self.assertEqual([call.args[1] for call in binder.call_args_list],
                                         [name for name, _ in names_and_payloads[:rejected_index]])
                        acknowledgement.assert_not_called()
            finally:
                private.discard()
                for peer in peers:
                    peer.close()

    def test_premature_eof_and_wire_overhead_fail_before_tar_binding(self):
        archive = _tar("private.json", b"invented\n")
        fixed = f"HTTP/1.1 200 OK\r\nContent-Length: {len(archive) + 1}\r\n\r\n".encode("ascii")
        chunked = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
        padded_chunks = b"".join(b"000000000001\r\n" + bytes([byte]) + b"\r\n" for byte in archive)
        for response in (fixed + archive, chunked + padded_chunks + b"0\r\n\r\n"):
            with patch.object(runner, "_archive_payload") as binder, self.assertRaises(ValueError):
                self._get(response, limit=48)
            binder.assert_not_called()


class CancellableIOTests(unittest.TestCase):
    def test_stalled_archive_get_and_put_close_the_actual_sockets(self):
        for method, partial in (("GET", b""), ("GET", b"HTTP/1.1 200 OK\r\nContent-Length: 128\r\n\r\npartial"),
                                ("PUT", b"")):
            with self.subTest(method=method, partial=bool(partial)):
                local, peer = socket.socketpair()
                with peer:
                    if partial:
                        peer.sendall(partial)
                    local.setblocking(False)
                    engine = runner.Engine("/fixture-daemon", "v1.47")
                    begin = time.monotonic()
                    with patch.object(engine, "_connect", return_value=local), self.assertRaises(TimeoutError):
                        deadline = begin + 0.08
                        if method == "GET":
                            engine.get_archive("6" * 64, runner._FRAME, deadline, runner._FRAME_BYTES)
                        else:
                            engine.put_marker("6" * 64, b"fixture", deadline)
                    self.assertGreaterEqual(time.monotonic(), deadline)
                    self.assertLess(time.monotonic() - begin, 2)
                    self.assertEqual(local.fileno(), -1)
                    peer.settimeout(0.5)
                    received = bytearray()
                    while chunk := peer.recv(4096):
                        received.extend(chunk)
                    self.assertTrue(received.startswith(method.encode("ascii") + b" "))

    def test_stalled_host_launch_requires_cancellation_ack_after_join(self):
        request, service = socket.socketpair()
        cancel, control = socket.socketpair()
        observed = []
        child = subprocess.Popen([sys.executable, "-I", "-B", "-S", "-c", "import time; time.sleep(30)"])

        def serve_cancel():
            with control:
                control.settimeout(2)
                size = int.from_bytes(control.recv(4, socket.MSG_WAITALL), "big")
                observed.append(json.loads(control.recv(size, socket.MSG_WAITALL)))
                # The operation's request side must already have lost its writer.
                service.settimeout(1)
                while service.recv(4096):
                    pass
                child.kill()
                child.wait(timeout=1)
                proof = _wire({"quiescent": True, "disposed": True})
                control.sendall(len(proof).to_bytes(4, "big") + proof)

        worker = threading.Thread(target=serve_cancel)
        worker.start()
        with service:
            handle = runner.HostOperation(request, cancel)
            try:
                with self.assertRaises(TimeoutError):
                    handle.run("launch", {}, time.monotonic() + 0.8, 0.5)
            finally:
                worker.join(2)
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=1)
        self.assertFalse(worker.is_alive())
        self.assertIsNotNone(child.returncode)
        self.assertEqual(len(observed), 1)
        self.assertIs(observed[0]["cancel"], True)
        self.assertGreater(observed[0]["completeBy"], 0)
        self.assertEqual((request.fileno(), cancel.fileno()), (-1, -1))

    def test_missing_cancellation_receipt_wipes_owned_bytes_before_waiting_for_proof(self):
        request, service = socket.socketpair()
        cancel, control = socket.socketpair()
        deadline = time.monotonic() + 0.8
        private = runner._PrivatePairs(deadline)
        raw = bytearray(b"invented private bytes")
        private.take(raw)
        observed = []

        def read_cancellation():
            control.settimeout(2)
            size = int.from_bytes(control.recv(4, socket.MSG_WAITALL), "big")
            observed.append((json.loads(control.recv(size, socket.MSG_WAITALL)), not any(raw)))
            # Keep the cancellation channel open without sending a receipt.

        peer = threading.Thread(target=read_cancellation)
        with service, control:
            peer.start()
            handle = runner.HostOperation(request, cancel)
            try:
                with self.assertRaises(runner._UnconfirmedCancellation):
                    handle.run("collect", {}, deadline, 0.4, invalidate=private.discard)
            finally:
                peer.join(2)
                private.discard()
        self.assertFalse(peer.is_alive())
        self.assertEqual(observed, [({"cancel": True, "completeBy": deadline}, True)])
        self.assertEqual((request.fileno(), cancel.fileno()), (-1, -1))

    @unittest.skipUnless(sys.platform == "linux", "anonymous comparator pipe qualification requires Linux")
    def test_comparator_input_stall_reaches_deadline_and_closes_pipes(self):
        reader, writer = os.pipe()
        result, counterpart = os.pipe()
        try:
            pipes = runner.ComparatorPipes(writer, result)
            pair = tuple(map(bytearray, _pair(_ledger(), 0)))
            # Fill the nonblocking pipe before exchange. With no reader
            # consuming data, it cannot reach input EOF or any output read.
            with self.assertRaises(BlockingIOError):
                while True:
                    os.write(writer, b"x" * 4096)
            deadline = time.monotonic() + 0.08
            try:
                with patch.object(runner.os, "read", side_effect=AssertionError("output read before write timeout")), \
                        self.assertRaises(TimeoutError):
                    pipes.exchange(b"{}\n", [pair], deadline)
                self.assertGreaterEqual(time.monotonic(), deadline)
                self.assertEqual(pipes.input_fd, writer)
            finally:
                pipes.close()
                for raw in pair:
                    runner._wipe(raw)
            self.assertIsNone(pipes.input_fd)
            self.assertIsNone(pipes.output_fd)
            self.assertFalse(any(any(raw) for raw in pair))
        finally:
            os.close(reader)
            os.close(counterpart)


def _invented_rows(evaluator):
    start = datetime(2026, 7, 3, tzinfo=timezone.utc)
    return tuple(
        evaluator.Candle(
            start + timedelta(hours=i), Decimal(100 + (7 * i) % 23), Decimal(1 + i % 5),
            Decimal(100), Decimal(101), Decimal(45 + i % 10), Decimal(i % 3),
            Decimal(i % 5), Decimal(1 + i % 7),
        )
        for i in range(2160)
    )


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
        rows = _invented_rows(evaluator)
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


@unittest.skipUnless(sys.platform == "linux", "native publication fixture requires Linux")
class CliFixtureTests(unittest.TestCase):
    def test_original_and_qualification_cli_parity_and_no_clobber(self):
        from python.evaluation import synthetic_ml_evaluation as evaluator

        ledger = _ledger()
        slot = ledger.slots[0]
        commit = ledger.identity.commit
        provenance = {**runner._REPORT_RUNTIME, "experimentSourceCommit": commit}
        fixture_env = {
            "AIQ_QUALIFICATION_LOCKED_COMMIT": commit,
            "AIQ_QUALIFICATION_RUNNER_BLOB": ledger.identity.runner_blob,
            "AIQ_QUALIFICATION_SLOT": str(slot.number),
            "AIQ_QUALIFICATION_NONCE": slot.nonce,
            **dict.fromkeys(runner._THREAD_VARIABLES, "1"),
        }
        with tempfile.TemporaryDirectory() as root, ExitStack() as boundary:
            original, dedicated = Path(root) / "original", Path(root) / "dedicated"
            for path in (original, dedicated):
                path.mkdir(mode=0o700)
            original_report = original / "ml-evaluation.json"
            dedicated_report = dedicated / "ml-evaluation.json"
            frame = dedicated / "private.json"
            rows = _invented_rows(evaluator)
            boundary.enter_context(patch.dict(os.environ, fixture_env))
            boundary.enter_context(patch.object(evaluator, "_runtime_identity", return_value=provenance))
            source = boundary.enter_context(patch.object(evaluator, "read_source", return_value=rows))
            boundary.enter_context(patch.object(evaluator, "_OUTPUT_PATH", original_report))
            boundary.enter_context(patch.object(runner, "_staged_evaluator", return_value=evaluator))
            boundary.enter_context(patch.object(runner, "_output_mount"))
            boundary.enter_context(patch.object(runner, "_wait_for_transfer"))
            boundary.enter_context(patch.object(runner, "_process_evidence", return_value={"fixture": True}))
            boundary.enter_context(patch.object(runner, "_OUTPUT", dedicated))
            boundary.enter_context(patch.object(runner, "_REPORT", dedicated_report))
            boundary.enter_context(patch.object(runner, "_FRAME", frame))
            boundary.enter_context(patch.object(runner, "_ACK", dedicated / "transfer.done"))
            boundary.enter_context(patch.object(runner, "sys", SimpleNamespace(
                flags=SimpleNamespace(isolated=1, dont_write_bytecode=1), stderr=io.StringIO(),
            )))
            boundary.enter_context(redirect_stdout(io.StringIO()))
            boundary.enter_context(redirect_stderr(io.StringIO()))

            def args(report):
                return [
                    "--source", "/input/immutable-chart", "--output", str(report),
                    "--experiment-source-commit", commit,
                ]

            self.assertEqual(evaluator.main(args(original_report)), 0)
            self.assertEqual(runner.main(["evaluate", *args(dedicated_report)]), 0)
            raw = original_report.read_bytes()
            self.assertEqual(dedicated_report.read_bytes(), raw)
            runner._validate_pair(frame.read_bytes(), raw, ledger.identity, slot)
            self.assertEqual(source.call_count, 2)

            self.assertEqual(evaluator.main(args(original_report)), 5)
            self.assertEqual(runner.main(["evaluate", *args(dedicated_report)]), 5)
            self.assertEqual(dedicated_report.read_bytes(), raw)
            self.assertEqual(original_report.read_bytes(), raw)
            self.assertEqual(source.call_count, 2)
            self.assertEqual(sorted(p.name for p in dedicated.iterdir()), ["ml-evaluation.json", "private.json"])

    def test_dedicated_cli_rejects_abbreviation_before_opening_output(self):
        with patch.object(runner, "_open_directory", side_effect=AssertionError), \
                redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as status:
            runner.main([
                "evaluate", "--sou", "/input/immutable-chart", "--output", "/output/ml-evaluation.json",
                "--experiment-source-commit", "1" * 40,
            ])
        self.assertEqual(status.exception.code, 2)


class ProjectionBoundsTests(unittest.TestCase):
    def test_maximum_frozen_projection_serialization_archive_and_parse(self):
        ledger = _ledger()
        slot = ledger.slots[0]
        original, report = _pair(ledger, 0, brier=math.ulp(0.0))
        fixture = json.loads(original)
        examples = {
            name: tuple(SimpleNamespace(time_utc=datetime.fromisoformat(stamp), label=int(label))
                        for stamp, label in zip(split["times"], split["labels"], strict=True))
            for name, split in fixture["splits"].items()
        }
        method_sets = {}
        for name, methods in fixture["results"].items():
            method_sets[name] = {}
            for method, data in methods.items():
                scores = {key: value for key, value in data.items() if key != "predictions"}
                for key in runner._METRICS:
                    if scores[key] is not None:
                        scores[key] = float.fromhex(scores[key])
                method_sets[name][method] = SimpleNamespace(
                    scores=scores, predictions=tuple(map(int, data["predictions"])),
                )
        started = time.monotonic()
        tracemalloc.start()
        try:
            frame = runner._private_frame(
                examples, SimpleNamespace(**method_sets), ledger.identity.commit,
                ledger.identity.runner_blob, slot.number, slot.nonce, report,
            )
            self.assertEqual(frame, original)
            wires = (_tar("private.json", frame), _tar("ml-evaluation.json", report))
            payloads = tuple(runner._archive_payload(wire, name, limit) for wire, name, limit in zip(
                wires, ("private.json", "ml-evaluation.json"), (runner._FRAME_BYTES, runner._REPORT_BYTES), strict=True,
            ))
            try:
                runner._validate_pair(*payloads, ledger.identity, slot)
            finally:
                for raw in payloads:
                    runner._wipe(raw)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLessEqual(len(frame), runner._FRAME_BYTES)
        self.assertLessEqual(len(report), runner._REPORT_BYTES)
        self.assertLessEqual(len(wires[0]), runner._FRAME_BYTES + runner._TAR_OVERHEAD)
        self.assertLessEqual(len(wires[1]), runner._REPORT_BYTES + runner._TAR_OVERHEAD)
        self.assertLess(peak, runner._MEMORY_BYTES)
        self.assertLess(time.monotonic() - started, runner._WALL_SECONDS)


@unittest.skipUnless(sys.platform == "linux", "comparison process resource proof requires Linux")
class StandaloneComparatorTests(unittest.TestCase):
    def test_separate_interpreter_needs_only_the_runner_and_stdlib(self):
        ledger = _ledger()
        input_bytes = b"".join(runner._comparison_chunks(
            _wire(asdict(ledger)), [_pair(ledger, 0), _pair(ledger, 1)],
        ))
        with tempfile.TemporaryDirectory() as empty_root:
            staged = Path(empty_root) / "synthetic_ml_qualification.py"
            staged.write_bytes(Path(runner.__file__).read_bytes())
            command = [sys.executable, "-I", "-B", "-S", str(staged), "compare",
                       "--memory-bytes", str(128 * 1024 * 1024), "--wall-seconds", "4"]
            completed = subprocess.run(
                command, cwd=empty_root, env={}, input=input_bytes,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=6, check=False,
            )
        self.assertEqual(completed.returncode, 0)
        self.assertEqual(completed.stderr, b"")
        verified = runner._comparison_result(
            completed.stdout, _limits(comparison_seconds=4, comparison_bytes=128 * 1024 * 1024),
        )
        self.assertTrue(verified["passed"])


@unittest.skipUnless(os.environ.get("AIQR_WP02C_BOOTSTRAP_STAGE") in ("accepted", "mismatched"),
                     "requires a separately authorized fixed-mount bootstrap fixture")
class LiteralBootstrapFixtureTests(unittest.TestCase):
    def test_literal_isolated_bootstrap_from_unrelated_adversarial_directory(self):
        # The selected-host fixture must exclude the locked source and supply
        # the fixed read-only stage, UID/GID 1000 and fresh output tmpfs.
        self.assertFalse(os.path.lexists(runner._SOURCE_PATH))
        self.assertEqual(os.listdir(runner._OUTPUT), [])
        stage = os.environ["AIQR_WP02C_BOOTSTRAP_STAGE"]
        runner_blob = os.environ["AIQR_WP02C_FIXTURE_RUNNER_BLOB"]
        with tempfile.TemporaryDirectory(dir=os.environ["AIQR_WP02C_FIXTURE_SCRATCH"]) as scratch:
            wrong = Path(scratch)
            fake = wrong / "python"
            fake.mkdir()
            sentinel = wrong / "unexpected-import"
            (fake / "__init__.py").write_text(
                f"from pathlib import Path\nPath({str(sentinel)!r}).touch()\n", encoding="utf-8",
            )
            env = {
                "PYTHONPATH": scratch, "AIQ_QUALIFICATION_LOCKED_COMMIT": "1" * 40,
                "AIQ_QUALIFICATION_RUNNER_BLOB": runner_blob,
                "AIQ_QUALIFICATION_SLOT": "1", "AIQ_QUALIFICATION_NONCE": "2" * 32,
            }
            bootstrap_assertions = """
import importlib.util
import sys
spec = importlib.util.spec_from_file_location('wp02c_fixture', sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
try:
    evaluator = module._staged_evaluator(sys.argv[2])
except (OSError, ValueError, ImportError):
    assert sys.argv[3] == 'mismatched'
    assert not any(k == 'python' or k.startswith('python.') for k in sys.modules)
else:
    assert sys.argv[3] == 'accepted'
    assert evaluator.__spec__.origin == '/evaluation/python/evaluation/synthetic_ml_evaluation.py'
    assert sys.modules['python.evaluation'].__spec__.origin == '/evaluation/python/evaluation/__init__.py'
    assert 'numpy' not in sys.modules and 'sklearn' not in sys.modules
"""
            # Use an independent process for origin assertions. The literal
            # command is also exercised and must reject before any fit.
            probe = subprocess.run(
                [sys.executable, "-I", "-B", "-c", bootstrap_assertions, str(runner._RUNNER), runner_blob, stage],
                cwd=scratch, env=env, capture_output=True, timeout=5, check=False,
            )
            self.assertEqual(probe.returncode, 0)
            literal = [
                sys.executable, "-I", "-B", "/qualification/synthetic_ml_qualification.py", "evaluate",
                "--source", "/input/immutable-chart", "--output", "/output/ml-evaluation.json",
                "--experiment-source-commit", "1" * 40,
            ]
            for _ in range(2):
                rejected = subprocess.run(literal, cwd=scratch, env=env, capture_output=True, timeout=5, check=False)
                self.assertEqual(rejected.returncode, 3)
                self.assertEqual(rejected.stdout, b"")
                self.assertEqual(rejected.stderr, b"qualification code or source rejected\n")
                self.assertEqual(os.listdir(runner._OUTPUT), [])
                self.assertFalse(sentinel.exists())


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
