"""One bounded WP02-C invented-byte transport preflight per invocation.

The adapter uses only a pre-existing, digest-addressed local fixture image and
one explicitly selected Linux Engine socket. It fails closed until a separate
owner-authorized check establishes that the endpoint reaches the authorized
daemon directly. It has no network-capable container, arbitrary command,
mount, port, input-data or retry option. The reviewed WP02-C Engine
implementation is loaded from its exact pinned Git blob.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import select
import socket
import stat
import struct
import subprocess
import sys
import time


_RUNNER_COMMIT = "9d1fc9dccf32ef2d354fa7611ba0bb4d5d60a885"
_RUNNER_PATH = "eng/qualification/release-2.0/synthetic_ml_qualification.py"
_RUNNER_BLOB = "37788571dc73ab5c19e7fd739e388402251bc4c7"
_PRODUCER_PATH = Path(__file__).with_name("wp02c_transport_producer.py")
_PRODUCER_SHA256 = "6bfd29a43ab083efe8e15247741698926a6295319bfcb997b4954366db30dee9"
_API = "v1.47"
_LABEL = "com.aiquanttradingresearch.wp02c-transport-fixture"
_IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
_DAEMON_ID = re.compile(r"[A-Za-z0-9:._-]{1,128}\Z")
_SCENARIOS = ("success", "bad-ack", "no-ack", "archive-stall")
# Do not enable from a caller-provided flag; this requires a separate owner grant.
_DIRECT_ENDPOINT_VERIFIED = False
_MEMORY = 128 * 1024 * 1024
_CPU_NANOS = 500_000_000
_PIDS = 32
_OUTPUT_TMPFS = "rw,noexec,nosuid,nodev,size=1048576,mode=0700,uid=1000,gid=1000"
_START_BUDGET = 45.0
_WATCHDOG_AFTER = 24.0
_STOP_ISSUE_SECONDS = 2.0
_STOP_CONFIRM_SECONDS = 3.0
_REMOVAL_SECONDS = 4.0
_QUIESCENCE_SECONDS = 1.0
_WATCHDOG_REPORT_LIMIT = 512
_FRAME_LIMIT = 131_072
_REPORT_LIMIT = 262_144


class _Rejected(Exception):
    pass


def _require(condition):
    if not condition:
        raise _Rejected("transport fixture rejected")


def _git_blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw,
                        usedforsecurity=False).hexdigest()


def _load_runner():
    root = Path(__file__).resolve().parents[3]
    try:
        completed = subprocess.run(
            ["git", "show", f"{_RUNNER_COMMIT}:{_RUNNER_PATH}"],
            cwd=root, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5.0, close_fds=True,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise _Rejected("pinned runner unavailable") from error
    source = completed.stdout
    _require(len(source) <= 262_144 and _git_blob(source) == _RUNNER_BLOB)
    source.decode("utf-8", errors="strict")
    module_name = "_aiqr_wp02c_reviewed_runner"
    module = type(sys)(module_name)
    module.__file__ = f"{_RUNNER_COMMIT}:{_RUNNER_PATH}"
    module.__package__ = ""
    sys.modules[module_name] = module
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


def _load_producer():
    try:
        source = _PRODUCER_PATH.read_bytes()
        source.decode("utf-8", errors="strict")
    except (OSError, UnicodeDecodeError) as error:
        raise _Rejected("fixed fixture producer unavailable") from error
    _require(len(source) <= 32_768 and b"\r" not in source and b"\0" not in source
             and source.endswith(b"\n")
             and hashlib.sha256(source).hexdigest() == _PRODUCER_SHA256)
    return source.decode("utf-8", errors="strict")


def _api_json(runner, engine, method, endpoint, deadline, statuses, body=None, limit=65_536):
    raw_body = None if body is None else json.dumps(
        body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")
    if raw_body is None:
        status, raw = engine._exchange(method, endpoint, deadline, limit)
    else:
        status, raw = engine._exchange_json(endpoint, deadline, limit, raw_body)
    try:
        _require(status in statuses and len(raw) <= limit)
        if status == 404:
            if raw:
                error = json.loads(bytes(raw).decode("utf-8"), object_pairs_hook=runner._unique_object,
                                   parse_constant=runner._reject_number)
                _require(type(error) is dict and set(error) == {"message"}
                         and type(error["message"]) is str and len(error["message"]) <= 1024)
            return status, None
        _require(raw)
        value = json.loads(bytes(raw).decode("utf-8"), object_pairs_hook=runner._unique_object,
                           parse_constant=runner._reject_number)
        _require(type(value) is dict)
        return status, value
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise _Rejected("bounded Engine response rejected") from error
    finally:
        runner._wipe(raw)


def _socket_identity(path):
    _require(type(path) is str and path.startswith("/") and "\0" not in path
             and "//" not in path and "/../" not in path and not path.endswith("/.."))
    parts = path.split("/")[1:]
    _require(parts and all(part not in ("", ".", "..") for part in parts))
    current = ""
    identity = []
    for index, part in enumerate(parts):
        current += "/" + part
        try:
            info = os.lstat(current)
        except OSError as error:
            raise _Rejected("selected Engine endpoint unavailable") from error
        _require(not stat.S_ISLNK(info.st_mode))
        if index < len(parts) - 1:
            _require(stat.S_ISDIR(info.st_mode))
        else:
            _require(stat.S_ISSOCK(info.st_mode))
        identity.append((info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid))
    return (path, tuple(identity))


def _bound_engine(runner, socket_path, endpoint_identity, daemon_id, peer_identity=None):
    _require(_DAEMON_ID.fullmatch(daemon_id) is not None)
    peer_credentials = struct.Struct("3i")

    class BoundEngine(runner.Engine):
        def __init__(self, selected_socket, api_version):
            super().__init__(selected_socket, api_version)
            self._peer_identity = peer_identity

        def _connect(self, deadline):
            _require(_socket_identity(self._socket_path) == endpoint_identity)
            sock = super()._connect(deadline)
            try:
                _require(_socket_identity(self._socket_path) == endpoint_identity)
                credentials = peer_credentials.unpack(sock.getsockopt(
                    socket.SOL_SOCKET, socket.SO_PEERCRED, peer_credentials.size,
                ))
                _require(credentials[0] > 0 and credentials[1] >= 0 and credentials[2] >= 0)
                if self._peer_identity is None:
                    self._peer_identity = credentials
                else:
                    _require(credentials == self._peer_identity)
                return sock
            except BaseException:
                runner._close_socket(sock)
                raise

        def _daemon_matches(self, deadline):
            status, raw = super()._exchange("GET", "/info", deadline, 65_536)
            try:
                _require(status == 200 and raw)
                info = json.loads(bytes(raw).decode("utf-8"),
                                  object_pairs_hook=runner._unique_object,
                                  parse_constant=runner._reject_number)
                _require(type(info) is dict and info.get("ID") == daemon_id)
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
                raise _Rejected("selected Engine daemon identity rejected") from error
            finally:
                runner._wipe(raw)

        def _exchange(self, method, endpoint, deadline, limit, body=None):
            self._daemon_matches(deadline)
            status, raw = super()._exchange(method, endpoint, deadline, limit, body)
            try:
                self._daemon_matches(deadline)
            except BaseException:
                runner._wipe(raw)
                raise
            return status, raw

        def _exchange_json(self, endpoint, deadline, limit, body):
            self._daemon_matches(deadline)
            sock = self._connect(deadline)
            raw = bytearray()
            try:
                headers = [
                    f"POST {self._api}{endpoint} HTTP/1.1", "Host: localhost",
                    "Accept-Encoding: identity", "Connection: close",
                    "Content-Type: application/json", f"Content-Length: {len(body)}",
                ]
                runner._write_all(sock, ("\r\n".join(headers) + "\r\n\r\n").encode("ascii"),
                                  deadline, sock.send)
                runner._write_all(sock, body, deadline, sock.send)
                with runner._EngineStream(sock, deadline, limit).reader() as stream:
                    status = runner._http_response(stream, raw, limit)
                runner._remaining(deadline)
            except BaseException:
                runner._wipe(raw)
                raise
            finally:
                runner._close_socket(sock)
            try:
                self._daemon_matches(deadline)
            except BaseException:
                runner._wipe(raw)
                raise
            return status, raw

    return BoundEngine(socket_path, _API)


def _image_preflight(runner, engine, image, deadline):
    _require(_IMAGE.fullmatch(image) is not None)
    status, info = _api_json(runner, engine, "GET", f"/images/{image}/json", deadline, (200,))
    _require(status == 200 and info.get("Id") == image
             and info.get("Os") == "linux" and info.get("Architecture") == "amd64")


def _inspect_named(runner, engine, name, token, deadline):
    status, info = _api_json(
        runner, engine, "GET", f"/containers/{name}/json", deadline, (200, 404), limit=131_072,
    )
    if status == 404:
        return None
    _require(info.get("Id") and re.fullmatch(r"[0-9a-f]{64}", info["Id"]))
    labels = info.get("Config", {}).get("Labels")
    _require(type(labels) is dict and labels.get(_LABEL) == token)
    _require(info.get("HostConfig", {}).get("AutoRemove") is False)
    return info


def _cleanup_cutoffs(trigger_at):
    stop_issue = trigger_at + _STOP_ISSUE_SECONDS
    stop_confirm = stop_issue + _STOP_CONFIRM_SECONDS
    removal = stop_confirm + _REMOVAL_SECONDS
    quiescence = removal + _QUIESCENCE_SECONDS
    return {
        "stopIssue": stop_issue,
        "stopConfirm": stop_confirm,
        "removal": removal,
        "quiescence": quiescence,
    }


def _new_cleanup_state():
    return {
        "containerId": None,
        "ownership": "not-observed",
        "nativeStop": "not-needed",
        "removal": "not-yet-observed",
        "watchdogCriterion": "not-applicable",
        "cleanupPhase": "not-started",
        "cleanupCutoff": "none",
        "lookupUnconfirmed": False,
        "ownershipConflict": False,
        "stopIssued": False,
        "watchdogKillIssued": False,
    }


def _cleanup_owned(runner, engine, name, token, cutoffs, cleanup_state,
                   *, require_watchdog_kill=False):
    now = time.monotonic()
    native_stopped = cleanup_state["nativeStop"] == "confirmed"
    safe_remove_phase = (cleanup_state["containerId"] is not None
                         and (native_stopped or cleanup_state["nativeStop"] == "not-needed"))
    if safe_remove_phase:
        phase, cutoff_name = "removal", "removal"
    elif cleanup_state["stopIssued"] and now < cutoffs["stopConfirm"]:
        phase, cutoff_name = "stop-confirm", "stopConfirm"
    elif now < cutoffs["stopIssue"]:
        phase, cutoff_name = "stop-issue", "stopIssue"
    else:
        phase, cutoff_name = "removal", "removal"
    cleanup_state["cleanupPhase"] = phase
    cleanup_state["cleanupCutoff"] = cutoff_name
    lookup_deadline = cutoffs[cutoff_name]
    try:
        info = _inspect_named(runner, engine, name, token, lookup_deadline)
    except BaseException:
        cleanup_state["lookupUnconfirmed"] = True
        if cleanup_state["containerId"] is not None:
            cleanup_state["ownershipConflict"] = True
        cleanup_state["ownership"] = "unconfirmed"
        cleanup_state["removal"] = "unconfirmed"
        return cleanup_state
    if info is None:
        if cleanup_state["containerId"] is None:
            if not cleanup_state["lookupUnconfirmed"]:
                cleanup_state["ownership"] = "not-observed"
                cleanup_state["removal"] = "not-yet-observed"
        else:
            if cleanup_state["ownershipConflict"]:
                cleanup_state["ownership"] = "unconfirmed"
                cleanup_state["removal"] = "unconfirmed"
            else:
                cleanup_state["ownership"] = "verified"
                cleanup_state["removal"] = "absence-verified"
        return cleanup_state

    container_id = info["Id"]
    if cleanup_state["containerId"] is None:
        cleanup_state["containerId"] = container_id
        cleanup_state["lookupUnconfirmed"] = False
    elif cleanup_state["containerId"] != container_id:
        cleanup_state["lookupUnconfirmed"] = True
        cleanup_state["ownershipConflict"] = True
        cleanup_state["ownership"] = "unconfirmed"
        cleanup_state["removal"] = "unconfirmed"
        return cleanup_state
    else:
        cleanup_state["lookupUnconfirmed"] = False
    if cleanup_state["ownershipConflict"]:
        cleanup_state["ownership"] = "unconfirmed"
        cleanup_state["removal"] = "unconfirmed"
        return cleanup_state
    cleanup_state["ownership"] = "verified"
    state = info.get("State")
    if type(state) is not dict:
        cleanup_state["nativeStop"] = "unconfirmed"
        cleanup_state["removal"] = "unconfirmed"
        return cleanup_state

    now = time.monotonic()
    if state.get("Running") is True:
        if cleanup_state["nativeStop"] == "confirmed":
            cleanup_state["cleanupPhase"] = "removal"
            cleanup_state["cleanupCutoff"] = "removal"
            cleanup_state["removal"] = "unconfirmed"
            return cleanup_state
        if not cleanup_state["stopIssued"]:
            if now >= cutoffs["stopIssue"]:
                cleanup_state["cleanupPhase"] = "removal"
                cleanup_state["cleanupCutoff"] = "removal"
                cleanup_state["nativeStop"] = "unconfirmed"
                cleanup_state["removal"] = "unconfirmed"
                return cleanup_state
            cleanup_state["cleanupPhase"] = "stop-issue"
            cleanup_state["cleanupCutoff"] = "stopIssue"
            cleanup_state["stopIssued"] = True
            try:
                if require_watchdog_kill:
                    status, raw = engine._exchange(
                        "POST", f"/containers/{container_id}/kill?signal=SIGKILL",
                        cutoffs["stopIssue"], 4096,
                    )
                    cleanup_state["watchdogKillIssued"] = status == 204 and not raw
                    runner._wipe(raw)
                else:
                    engine.stop(container_id, cutoffs["stopIssue"])
            except BaseException:
                cleanup_state["nativeStop"] = "unconfirmed"
                cleanup_state["removal"] = "unconfirmed"
                return cleanup_state
        if time.monotonic() >= cutoffs["stopConfirm"]:
            cleanup_state["cleanupPhase"] = "removal"
            cleanup_state["cleanupCutoff"] = "removal"
            cleanup_state["nativeStop"] = "unconfirmed"
            cleanup_state["removal"] = "unconfirmed"
            return cleanup_state
        cleanup_state["cleanupPhase"] = "stop-confirm"
        cleanup_state["cleanupCutoff"] = "stopConfirm"
        try:
            state = runner._native_exit(engine, container_id, cutoffs["stopConfirm"])
            cleanup_state["nativeStop"] = "confirmed"
        except BaseException:
            cleanup_state["nativeStop"] = "unconfirmed"
            cleanup_state["removal"] = "unconfirmed"
            return cleanup_state
    elif state.get("Status") == "exited" and state.get("Running") is False:
        if cleanup_state["nativeStop"] != "confirmed":
            late_confirmation = now >= cutoffs["stopConfirm"]
            cleanup_state["cleanupPhase"] = "removal" if late_confirmation else "stop-confirm"
            cleanup_state["cleanupCutoff"] = "removal" if late_confirmation else "stopConfirm"
            if late_confirmation:
                safe_late_remove = (
                    state.get("Status") == "exited"
                    and state.get("Running") is False
                    and state.get("Restarting") is False
                    and state.get("Paused") is False
                    and type(state.get("ExitCode")) is int
                    and type(state.get("OOMKilled")) is bool
                    and type(state.get("Error")) is str
                )
                if not safe_late_remove:
                    cleanup_state["nativeStop"] = "unconfirmed"
                    cleanup_state["removal"] = "unconfirmed"
                    return cleanup_state
                cleanup_state["nativeStop"] = "unconfirmed"
            else:
                try:
                    state = runner._native_exit(engine, container_id, cutoffs["stopConfirm"])
                    cleanup_state["nativeStop"] = "confirmed"
                except BaseException:
                    cleanup_state["nativeStop"] = "unconfirmed"
                    cleanup_state["removal"] = "unconfirmed"
                    return cleanup_state
    elif state.get("Status") == "created" and state.get("Running") is False:
        cleanup_state["nativeStop"] = "not-needed"
        cleanup_state["cleanupPhase"] = "removal"
        cleanup_state["cleanupCutoff"] = "removal"
    else:
        cleanup_state["nativeStop"] = "unconfirmed"
        cleanup_state["removal"] = "unconfirmed"
        return cleanup_state

    if require_watchdog_kill:
        clean_stop = (state.get("OOMKilled") is False and state.get("Error") == "")
        if (cleanup_state["nativeStop"] == "confirmed" and state.get("ExitCode") == 137
                and clean_stop and cleanup_state["watchdogKillIssued"] is True):
            cleanup_state["watchdogCriterion"] = "met"
        elif cleanup_state["nativeStop"] == "unconfirmed":
            cleanup_state["watchdogCriterion"] = "unconfirmed"
        else:
            cleanup_state["watchdogCriterion"] = "failed"
    elif state.get("OOMKilled") is False and state.get("Error") == "":
        cleanup_state["watchdogCriterion"] = "not-applicable"
    else:
        cleanup_state["watchdogCriterion"] = "failed"

    cleanup_state["cleanupPhase"] = "removal"
    cleanup_state["cleanupCutoff"] = "removal"
    for attempt in range(2):
        if time.monotonic() >= cutoffs["removal"]:
            cleanup_state["removal"] = "unconfirmed"
            return cleanup_state
        delete_returned = True
        try:
            engine.remove(container_id, cutoffs["removal"])
        except BaseException:
            delete_returned = False
        try:
            remaining = _inspect_named(runner, engine, name, token, cutoffs["removal"])
        except BaseException:
            cleanup_state["removal"] = "unconfirmed"
            return cleanup_state
        if remaining is None:
            cleanup_state["removal"] = (
                "removed-and-verified" if delete_returned else "absence-verified"
            )
            return cleanup_state
        if remaining.get("Id") != container_id:
            cleanup_state["ownership"] = "unconfirmed"
            cleanup_state["removal"] = "unconfirmed"
            return cleanup_state
        remaining_state = remaining.get("State")
        if (type(remaining_state) is not dict or remaining_state.get("Running") is True
                or remaining_state.get("Status") not in ("created", "exited")):
            cleanup_state["removal"] = "unconfirmed"
            return cleanup_state
        if attempt == 1:
            cleanup_state["removal"] = "unconfirmed"
            return cleanup_state
    cleanup_state["removal"] = "unconfirmed"
    return cleanup_state


def _watchdog_report(cleanup_state, outcome):
    return {
        "ownership": cleanup_state["ownership"],
        "nativeStop": cleanup_state["nativeStop"],
        "removal": cleanup_state["removal"],
        "watchdogCriterion": cleanup_state["watchdogCriterion"],
        "cleanupPhase": cleanup_state["cleanupPhase"],
        "cleanupCutoff": cleanup_state["cleanupCutoff"],
        "watchdogOutcome": outcome,
    }


def _watchdog_report_pairs(pairs):
    value = {}
    duplicates = set()
    for key, item in pairs:
        if key in value:
            duplicates.add(key)
        value[key] = item
    if duplicates:
        value["_duplicateKeys"] = tuple(sorted(duplicates))
    return value


def _write_status(fd, report):
    try:
        payload = json.dumps(report, sort_keys=True, separators=(",", ":")).encode("ascii")
        if len(payload) <= _WATCHDOG_REPORT_LIMIT:
            return os.write(fd, payload) == len(payload)
    except OSError:
        return False
    return False


def _watchdog_child(command_fd, status_fd, socket_path, endpoint_identity, daemon_id,
                    peer_identity, name, token, trigger_at, cutoffs, runner):
    cleanup_state = _new_cleanup_state()
    outcome = "failed"
    try:
        timeout = max(0.0, trigger_at - time.monotonic())
        readable, _, _ = select.select([command_fd], [], [], timeout)
        message = os.read(command_fd, 1) if readable else None
        timed_out = message is None
        if timed_out:
            outcome = "triggered-incomplete"
        elif message == b"C":
            outcome = "parent-cleanup-incomplete"
        elif message == b"":
            outcome = "parent-failure-incomplete"
        else:
            outcome = "invalid-command-cleanup"
        engine = _bound_engine(
            runner, socket_path, endpoint_identity, daemon_id, peer_identity,
        )
        while time.monotonic() < cutoffs["removal"]:
            cleanup_state = _cleanup_owned(
                runner, engine, name, token, cutoffs, cleanup_state,
                require_watchdog_kill=timed_out,
            )
            if cleanup_state["removal"] in ("removed-and-verified", "absence-verified"):
                break
            current = time.monotonic()
            if cleanup_state["containerId"] is None:
                next_cutoff = (cutoffs["stopIssue"] if current < cutoffs["stopIssue"]
                               else cutoffs["removal"])
            elif (cleanup_state["nativeStop"] == "unconfirmed"
                  and not cleanup_state["stopIssued"] and current < cutoffs["stopIssue"]):
                next_cutoff = cutoffs["stopIssue"]
            elif (cleanup_state["nativeStop"] == "unconfirmed"
                  and cleanup_state["stopIssued"] and current < cutoffs["stopConfirm"]):
                next_cutoff = cutoffs["stopConfirm"]
            else:
                next_cutoff = cutoffs["removal"]
            time.sleep(min(0.1, max(0.0, next_cutoff - current)))
        if cleanup_state["containerId"] is None:
            cleanup_state["cleanupPhase"] = "removal"
            cleanup_state["cleanupCutoff"] = "removal"
            cleanup_state["ownership"] = (
                "unconfirmed" if cleanup_state["lookupUnconfirmed"] else "not-observed"
            )
            cleanup_state["nativeStop"] = "unconfirmed"
            cleanup_state["removal"] = "indeterminate-at-removal-cutoff"
            if cleanup_state["watchdogCriterion"] == "not-applicable":
                cleanup_state["watchdogCriterion"] = "unconfirmed"
        elif time.monotonic() >= cutoffs["removal"]:
            cleanup_state["cleanupPhase"] = "removal"
            cleanup_state["cleanupCutoff"] = "removal"
        if timed_out:
            if cleanup_state["watchdogCriterion"] == "not-applicable":
                cleanup_state["watchdogCriterion"] = "unconfirmed"
            if cleanup_state["watchdogCriterion"] != "met":
                outcome = "triggered-criterion-failed"
            elif cleanup_state["removal"] in ("removed-and-verified", "absence-verified"):
                outcome = "triggered-cleaned"
        elif cleanup_state["removal"] in ("removed-and-verified", "absence-verified"):
            outcome = "parent-cleanup-verified" if message == b"C" else "parent-failure-cleaned"
    except BaseException:
        outcome = "failed"
    finally:
        _write_status(status_fd, _watchdog_report(cleanup_state, outcome))
        for fd in (command_fd, status_fd):
            try:
                os.close(fd)
            except OSError:
                pass


def _arm_watchdog(socket_path, endpoint_identity, daemon_id, peer_identity,
                  name, token, trigger_at, cutoffs, runner):
    _require(hasattr(os, "fork") and os.name == "posix")
    command_read, command_write = os.pipe()
    status_read, status_write = os.pipe()
    try:
        pid = os.fork()
    except BaseException:
        for fd in (command_read, command_write, status_read, status_write):
            os.close(fd)
        raise
    if pid == 0:
        os.close(command_write)
        os.close(status_read)
        try:
            os.setsid()
        except OSError:
            _write_status(status_write, {
                "ownership": "unconfirmed",
                "nativeStop": "unconfirmed",
                "removal": "unconfirmed",
                "watchdogCriterion": "unconfirmed",
                "cleanupPhase": "not-started",
                "cleanupCutoff": "none",
                "watchdogOutcome": "failed",
            })
            os._exit(1)
        _watchdog_child(command_read, status_write, socket_path, endpoint_identity, daemon_id,
                        peer_identity, name, token, trigger_at, cutoffs, runner)
        os._exit(0)
    os.close(command_read)
    os.close(status_write)
    return pid, command_write, status_read


def _valid_watchdog_report(payload):
    try:
        value = json.loads(payload.decode("ascii"), object_pairs_hook=_watchdog_report_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if type(value) is not dict:
        return None
    duplicate_keys = ()
    if "_duplicateKeys" in value:
        marker = value.pop("_duplicateKeys")
        if type(marker) is not tuple:
            return None
        duplicate_keys = marker
    allowed = {
        "ownership": {"not-applicable", "not-observed", "verified", "unconfirmed"},
        "nativeStop": {"not-applicable", "not-needed", "confirmed", "unconfirmed"},
        "removal": {"not-applicable", "not-yet-observed",
                    "indeterminate-at-removal-cutoff", "absence-verified",
                    "removed-and-verified", "unconfirmed"},
        "watchdogCriterion": {"not-applicable", "unconfirmed", "met", "failed"},
        "cleanupPhase": {"not-started", "stop-issue", "stop-confirm", "removal", "unknown"},
        "cleanupCutoff": {"none", "stopIssue", "stopConfirm", "removal", "unknown"},
        "watchdogOutcome": {"parent-cleanup-verified", "triggered-cleaned", "triggered-incomplete",
                            "triggered-criterion-failed", "parent-failure-cleaned",
                            "parent-failure-incomplete", "invalid-command-cleanup", "failed"},
    }
    defaults = {
        "ownership": "unconfirmed",
        "nativeStop": "unconfirmed",
        "removal": "unconfirmed",
        "watchdogCriterion": "unconfirmed",
        "cleanupPhase": "unknown",
        "cleanupCutoff": "unknown",
        "watchdogOutcome": "failed",
    }
    normalized = {}
    malformed = bool(duplicate_keys or set(value) - set(allowed))
    for key, choices in allowed.items():
        item = value.get(key)
        if (key in duplicate_keys or type(item) is not str or item not in choices):
            normalized[key] = defaults[key]
            malformed = True
        else:
            normalized[key] = item
    if normalized["watchdogOutcome"] == "parent-cleanup-verified" and (
            normalized["watchdogCriterion"] != "not-applicable"
            or normalized["ownership"] != "verified"
            or normalized["nativeStop"] not in ("confirmed", "not-needed")
            or normalized["removal"] not in ("removed-and-verified", "absence-verified")
            or normalized["cleanupPhase"] != "removal"
            or normalized["cleanupCutoff"] != "removal"):
        malformed = True
    if normalized["watchdogOutcome"] == "triggered-cleaned" and (
            normalized["watchdogCriterion"] != "met"
            or normalized["ownership"] != "verified"
            or normalized["nativeStop"] != "confirmed"
            or normalized["removal"] not in ("removed-and-verified", "absence-verified")):
        malformed = True
    if malformed:
        normalized["watchdogOutcome"] = "failed"
        if "watchdogCriterion" in duplicate_keys:
            normalized["watchdogCriterion"] = "unconfirmed"
    return normalized


def _finish_watchdog(pid, command_fd, status_fd, message, report_cutoff,
                     quiescence_cutoff):
    report = {
        "ownership": "unconfirmed",
        "nativeStop": "unconfirmed",
        "removal": "unconfirmed",
        "watchdogCriterion": "not-applicable",
        "cleanupPhase": "not-started",
        "cleanupCutoff": "none",
        "watchdogOutcome": "failed",
        "reportAdmission": "unread",
        "childQuiescence": "unconfirmed",
    }
    command_open = command_fd is not None
    status_open = status_fd is not None
    try:
        if command_open and message is not None:
            try:
                written = os.write(command_fd, message)
                if written != len(message):
                    report["watchdogOutcome"] = "failed"
            except OSError:
                # The child may already have closed its command end after
                # completing cleanup. Continue reading its report below.
                report["watchdogOutcome"] = "failed"
        if command_open:
            try:
                os.close(command_fd)
            finally:
                command_open = False
        readable, _, _ = select.select(
            [status_fd], [], [], max(0.0, report_cutoff - time.monotonic()),
        )
        if readable:
            payload = os.read(status_fd, _WATCHDOG_REPORT_LIMIT + 1)
            received_at = time.monotonic()
            parsed = _valid_watchdog_report(payload)
            if parsed is not None:
                report.update(parsed)
                if received_at < report_cutoff:
                    report["reportAdmission"] = "timely"
                else:
                    report["reportAdmission"] = "late"
                    report["watchdogOutcome"] = "failed"
            else:
                report["reportAdmission"] = "malformed"
        if status_open:
            try:
                os.close(status_fd)
            finally:
                status_open = False
        while time.monotonic() < quiescence_cutoff:
            try:
                waited, wait_status = os.waitpid(pid, os.WNOHANG)
            except OSError:
                report["childQuiescence"] = "unconfirmed"
                report["watchdogOutcome"] = "failed"
                break
            if waited == pid:
                if os.WIFEXITED(wait_status) and os.WEXITSTATUS(wait_status) == 0:
                    report["childQuiescence"] = "reaped"
                else:
                    report["watchdogOutcome"] = "failed"
                break
            time.sleep(min(0.01, max(0.0, quiescence_cutoff - time.monotonic())))
        return report
    except BaseException:
        report["childQuiescence"] = "unconfirmed"
        report["watchdogOutcome"] = "failed"
        return report
    finally:
        if command_open:
            try:
                os.close(command_fd)
            except OSError:
                pass
        if status_open:
            try:
                os.close(status_fd)
            except OSError:
                pass


def _container_body(image, token, producer_source, scenario, nonce):
    command = ["-I", "-B", "-c", producer_source, "--case", scenario, "--nonce", nonce]
    return {
        "Image": image,
        "Entrypoint": ["python3"],
        "Cmd": command,
        "User": "1000:1000",
        "AttachStdin": False,
        "AttachStdout": False,
        "AttachStderr": False,
        "OpenStdin": False,
        "Tty": False,
        "NetworkDisabled": True,
        "Labels": {_LABEL: token},
        "HostConfig": {
            "AutoRemove": False,
            "RestartPolicy": {"Name": "no"},
            "NetworkMode": "none",
            "ReadonlyRootfs": True,
            "Privileged": False,
            "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges:true"],
            "LogConfig": {"Type": "none", "Config": {}},
            "Memory": _MEMORY,
            "MemorySwap": _MEMORY,
            "NanoCpus": _CPU_NANOS,
            "PidsLimit": _PIDS,
            "Tmpfs": {"/output": _OUTPUT_TMPFS},
            "Binds": [],
            "Devices": [],
            "PortBindings": {},
        },
    }


def _verify_container(info, image, name, token, command):
    _require(info.get("Name") == "/" + name and info.get("Image") == image)
    config = info.get("Config", {})
    host = info.get("HostConfig", {})
    _require(config.get("User") == "1000:1000" and config.get("Entrypoint") == ["python3"]
             and config.get("Cmd") == command and config.get("NetworkDisabled") is True
             and config.get("AttachStdout") is False and config.get("AttachStderr") is False)
    _require(config.get("Labels") == {_LABEL: token})
    _require(host.get("AutoRemove") is False and host.get("RestartPolicy", {}).get("Name") == "no"
             and host.get("NetworkMode") == "none" and host.get("ReadonlyRootfs") is True
             and host.get("Privileged") is False
             and host.get("CapDrop") == ["ALL"] and host.get("SecurityOpt") == ["no-new-privileges:true"]
             and host.get("LogConfig", {}).get("Type") == "none"
             and host.get("Memory") == _MEMORY and host.get("MemorySwap") == _MEMORY
             and host.get("NanoCpus") == _CPU_NANOS and host.get("PidsLimit") == _PIDS
             and host.get("Tmpfs") == {"/output": _OUTPUT_TMPFS}
             and host.get("Binds") in (None, []) and host.get("Devices") in (None, [])
             and host.get("PortBindings") in (None, {}))
    mounts = info.get("Mounts")
    _require(type(mounts) is list and len(mounts) == 1
             and mounts[0].get("Type") == "tmpfs" and mounts[0].get("Destination") == "/output")


def _fixture(runner, args):
    endpoint_identity = _socket_identity(args.engine_socket)
    producer_source = _load_producer()
    engine = _bound_engine(runner, args.engine_socket, endpoint_identity, args.daemon_id)
    _image_preflight(runner, engine, args.fixture_image_digest, time.monotonic() + 5.0)
    peer_identity = engine._peer_identity
    _require(type(peer_identity) is tuple and len(peer_identity) == 3)
    overall_end = time.monotonic() + _START_BUDGET

    token = os.urandom(16).hex()
    name = "aiqr-wp02c-transport-" + os.urandom(6).hex()
    nonce = os.urandom(16).hex()
    started = time.monotonic()
    watchdog_at = started + _WATCHDOG_AFTER
    cleanup_cutoffs = _cleanup_cutoffs(watchdog_at)
    cleanup_reserve = cleanup_cutoffs["quiescence"] - watchdog_at
    work_deadline = min(overall_end, watchdog_at - cleanup_reserve - 1.0)
    pid, command_fd, status_fd = _arm_watchdog(
        args.engine_socket, endpoint_identity, args.daemon_id, peer_identity,
        name, token, watchdog_at, cleanup_cutoffs, runner,
    )
    frame = report = None
    primary_failed = False
    primary_stage = "create"
    watchdog_report = {
        "ownership": "unconfirmed",
        "nativeStop": "unconfirmed",
        "removal": "unconfirmed",
        "watchdogCriterion": "unconfirmed",
        "cleanupPhase": "not-started",
        "cleanupCutoff": "none",
        "watchdogOutcome": "failed",
        "reportAdmission": "unread",
        "childQuiescence": "unconfirmed",
    }
    parent_native_exit = {
        "status": "unconfirmed",
        "exitCode": None,
        "expectedExit": None,
        "expectedExitMatch": False,
        "oomKilled": None,
        "errorEmpty": None,
    }
    try:
        create_deadline = work_deadline
        body = _container_body(args.fixture_image_digest, token, producer_source, args.scenario, nonce)
        endpoint = "/containers/create?name=" + name
        status, created = _api_json(runner, engine, "POST", endpoint, create_deadline, (201,), body)
        _require(status == 201 and type(created.get("Id")) is str
                 and re.fullmatch(r"[0-9a-f]{64}", created["Id"]))
        container_id = created["Id"]
        command = body["Cmd"]
        primary_stage = "container-inspect"
        info = _inspect_named(runner, engine, name, token, work_deadline)
        _require(info is not None and info.get("Id") == container_id)
        _verify_container(info, args.fixture_image_digest, name, token, command)
        primary_stage = "container-start"
        engine.start(container_id, work_deadline)

        end = work_deadline
        primary_stage = "frame-transfer"
        while frame is None:
            frame = engine.get_archive(container_id, Path("/output/private.json"), end,
                                       _FRAME_LIMIT, pending=True)
            if frame is None:
                _require(runner._running(runner._container_state(engine, container_id, end)))
                time.sleep(min(0.05, max(0.0, end - time.monotonic())))
        primary_stage = "report-transfer"
        report = engine.get_archive(container_id, Path("/output/ml-evaluation.json"), end,
                                     _REPORT_LIMIT)
        fixture_frame = b'{"case":"invented-only","kind":"frame","schema":"aiq-wp02c-transport-v1"}\n'
        fixture_report = b'{"case":"invented-only","kind":"report","schema":"aiq-wp02c-transport-v1"}\n'
        _require(bytes(frame) == fixture_frame and bytes(report) == fixture_report)
        expected_exit = 0
        ack_put_confirmed = True
        ack_outcome = "matched"
        primary_stage = "acknowledgement"
        if args.scenario == "no-ack":
            expected_exit = 43
            ack_put_confirmed = False
            ack_outcome = "timeout"
        else:
            marker = runner._ack_bytes(nonce, runner._sha(frame), runner._sha(report))
            if args.scenario == "bad-ack":
                marker = bytearray(marker)
                offset = len(nonce) + 1
                marker[offset] = ord("0") if marker[offset] != ord("0") else ord("1")
                marker = bytes(marker)
                expected_exit = 42
                ack_outcome = "mismatch"
            primary_stage = "acknowledgement"
            engine.put_marker(container_id, marker, end)
        primary_stage = "native-exit"
        state = runner._native_exit(engine, container_id, end)
        parent_native_exit = {
            "status": "confirmed",
            "exitCode": state["ExitCode"],
            "expectedExit": expected_exit,
            "expectedExitMatch": state["ExitCode"] == expected_exit,
            "oomKilled": state["OOMKilled"],
            "errorEmpty": state["Error"] == "",
        }
        _require(parent_native_exit["expectedExitMatch"] is True
                 and parent_native_exit["status"] == "confirmed"
                 and parent_native_exit["oomKilled"] is False
                 and parent_native_exit["errorEmpty"] is True)
        primary_stage = "cleanup-handoff"
        finish_command_fd, finish_status_fd = command_fd, status_fd
        command_fd = status_fd = None
        watchdog_report = _finish_watchdog(
            pid, finish_command_fd, finish_status_fd, b"C", cleanup_cutoffs["removal"],
            cleanup_cutoffs["quiescence"],
        )
        _require(watchdog_report["ownership"] == "verified"
                 and watchdog_report["nativeStop"] in ("confirmed", "not-needed")
                 and watchdog_report["removal"] in ("removed-and-verified", "absence-verified")
                 and watchdog_report["watchdogCriterion"] == "not-applicable"
                 and watchdog_report["cleanupPhase"] == "removal"
                 and watchdog_report["cleanupCutoff"] == "removal"
                 and watchdog_report["watchdogOutcome"] == "parent-cleanup-verified"
                 and watchdog_report["reportAdmission"] == "timely"
                 and watchdog_report["childQuiescence"] == "reaped")
        return {"scenario": args.scenario, "passed": True, "archiveGets": 2,
                "ackPutConfirmed": ack_put_confirmed, "expectedExitConfirmed": True,
                "parentNativeExit": parent_native_exit,
                "ackOutcome": ack_outcome,
                "watchdogArmed": True, "watchdogTriggered": False,
                "ownership": watchdog_report["ownership"],
                "nativeStop": watchdog_report["nativeStop"],
                "removal": watchdog_report["removal"],
                "watchdogCriterion": watchdog_report["watchdogCriterion"],
                "cleanupPhase": watchdog_report["cleanupPhase"],
                "cleanupCutoff": watchdog_report["cleanupCutoff"],
                "watchdogOutcome": watchdog_report["watchdogOutcome"],
                "reportAdmission": watchdog_report["reportAdmission"],
                "childQuiescence": watchdog_report["childQuiescence"],
                "inventedBytesOnly": True}
    except BaseException:
        primary_failed = True
    finally:
        if type(frame) is bytearray:
            runner._wipe(frame)
        if type(report) is bytearray:
            runner._wipe(report)
        if command_fd is not None and status_fd is not None:
            finish_command_fd, finish_status_fd = command_fd, status_fd
            command_fd = status_fd = None
            watchdog_report = _finish_watchdog(
                pid, finish_command_fd, finish_status_fd,
                None, cleanup_cutoffs["removal"], cleanup_cutoffs["quiescence"],
            )
    if primary_failed:
        effective_cleanup = {
            "ownership": watchdog_report["ownership"],
            "nativeStop": watchdog_report["nativeStop"],
            "removal": watchdog_report["removal"],
            "watchdogCriterion": watchdog_report["watchdogCriterion"],
            "cleanupPhase": watchdog_report["cleanupPhase"],
            "cleanupCutoff": watchdog_report["cleanupCutoff"],
        }
        raise _FixtureFailure(primary_stage, effective_cleanup, watchdog_report,
                              parent_native_exit)


class _FixtureFailure(Exception):
    def __init__(self, primary_stage, cleanup_state, watchdog_report, parent_native_exit):
        super().__init__("transport fixture failed")
        self.primary_stage = primary_stage
        self.cleanup_state = cleanup_state
        self.watchdog_report = watchdog_report
        self.parent_native_exit = parent_native_exit.copy()


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "transport preflight usage rejected\n")


def _arguments(argv):
    parser = _Parser(allow_abbrev=False)
    parser.add_argument("--scenario", choices=_SCENARIOS, required=True)
    parser.add_argument("--engine-socket", required=True)
    parser.add_argument("--daemon-id", required=True)
    parser.add_argument("--fixture-image-digest", required=True)
    return parser.parse_args(argv)


def main(argv=None):
    try:
        args = _arguments(sys.argv[1:] if argv is None else argv)
        if args.scenario == "archive-stall":
            sys.stdout.write(json.dumps({
                "scenario": args.scenario,
                "status": "BLOCKED",
                "reason": "in-flight-daemon-stall-not-proven",
                "daemonOperationStarted": False,
            }, sort_keys=True, separators=(",", ":")) + "\n")
            return 2
        if not _DIRECT_ENDPOINT_VERIFIED:
            sys.stdout.write(json.dumps({
                "scenario": args.scenario,
                "status": "BLOCKED",
                "reason": "direct-endpoint-owner-verification-required",
                "daemonOperationStarted": False,
            }, sort_keys=True, separators=(",", ":")) + "\n")
            return 2
        runner = _load_runner()
        summary = _fixture(runner, args)
        if summary.get("passed") is not True:
            raise _Rejected("transport fixture did not pass")
        sys.stdout.write(json.dumps(summary, sort_keys=True, separators=(",", ":")) + "\n")
        return 0
    except _FixtureFailure as error:
        scenario = args.scenario if "args" in locals() else "unknown"
        cleanup = error.cleanup_state
        watchdog = error.watchdog_report
        sys.stdout.write(json.dumps({
            "scenario": scenario,
            "status": "FAILED",
            "reason": "transport-preflight-failed",
            "primaryStage": error.primary_stage,
            "ownership": cleanup.get("ownership", "unconfirmed"),
            "nativeStop": cleanup.get("nativeStop", "unconfirmed"),
            "removal": cleanup.get("removal", "unconfirmed"),
            "watchdogCriterion": cleanup.get("watchdogCriterion", "unconfirmed"),
            "cleanupPhase": cleanup.get("cleanupPhase", "not-started"),
            "cleanupCutoff": cleanup.get("cleanupCutoff", "none"),
            "parentNativeExit": error.parent_native_exit,
            "watchdogOutcome": watchdog.get("watchdogOutcome", "failed"),
            "reportAdmission": watchdog.get("reportAdmission", "unread"),
            "childQuiescence": watchdog.get("childQuiescence", "unconfirmed"),
        }, sort_keys=True, separators=(",", ":")) + "\n")
        return 1
    except KeyboardInterrupt:
        sys.stderr.write("transport preflight interrupted; cleanup status unavailable\n")
        return 1
    except SystemExit:
        raise
    except BaseException:
        sys.stderr.write("transport preflight failed; no private payload emitted\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
