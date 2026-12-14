"""One bounded WP02-C invented-byte transport preflight per invocation.

The adapter uses only a pre-existing, digest-addressed local fixture image and
one explicitly selected Linux Engine socket. It has no network-capable
container, arbitrary command, mount, port, input-data or retry option. The
reviewed WP02-C Engine implementation is loaded from its exact pinned Git blob.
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
_MEMORY = 128 * 1024 * 1024
_CPU_NANOS = 500_000_000
_PIDS = 32
_OUTPUT_TMPFS = "rw,noexec,nosuid,nodev,size=1048576,mode=0700,uid=1000,gid=1000"
_START_BUDGET = 45.0
_WATCHDOG_AFTER = 24.0
_STOP_RESERVE = 2.0
_CONFIRM_SECONDS = 3.0
_CLEANUP_SECONDS = 4.0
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


def _cleanup_owned(runner, engine, name, token, deadline, *, require_watchdog_kill=False):
    try:
        info = _inspect_named(runner, engine, name, token, deadline)
    except BaseException:
        return "U"
    if info is None:
        return "A"
    container_id = info["Id"]
    state = info.get("State")
    if type(state) is not dict:
        return "U"
    stop_confirmed = False
    criterion_ok = True
    try:
        if state.get("Running") is True:
            stop_deadline = deadline - _STOP_RESERVE
            if time.monotonic() >= stop_deadline:
                return "U"
            engine.stop(container_id, stop_deadline)
            state = runner._native_exit(engine, container_id, deadline)
            stop_confirmed = True
        elif state.get("Status") == "exited" and state.get("Running") is False:
            state = runner._native_exit(engine, container_id, deadline)
            stop_confirmed = True
        elif state.get("Status") == "created" and state.get("Running") is False:
            stop_confirmed = True
        else:
            return "U"
    except BaseException:
        return "U"
    if state.get("OOMKilled") is not False or state.get("Error") != "":
        criterion_ok = False
    if require_watchdog_kill and state.get("ExitCode") != 137:
        criterion_ok = False
    for attempt in range(2):
        try:
            engine.remove(container_id, deadline)
        except BaseException:
            try:
                remaining = _inspect_named(runner, engine, name, token, deadline)
            except BaseException:
                return "S" if stop_confirmed else "U"
        else:
            try:
                remaining = _inspect_named(runner, engine, name, token, deadline)
            except BaseException:
                return "S" if stop_confirmed else "U"
        if remaining is None:
            return "R" if criterion_ok else "C"
        if remaining.get("Id") != container_id:
            return "U"
        remaining_state = remaining.get("State")
        if (type(remaining_state) is not dict or remaining_state.get("Running") is True
                or remaining_state.get("Status") not in ("created", "exited")):
            return "S" if stop_confirmed else "U"
        if attempt == 1:
            return "S" if stop_confirmed else "U"
    return "S" if stop_confirmed else "U"


def _write_status(fd, value):
    try:
        os.write(fd, value)
    except OSError:
        pass


def _watchdog_child(command_fd, status_fd, socket_path, endpoint_identity, daemon_id,
                    peer_identity, name, token, trigger_at, runner):
    status = b"F"
    try:
        timeout = max(0.0, trigger_at - time.monotonic())
        readable, _, _ = select.select([command_fd], [], [], timeout)
        message = os.read(command_fd, 1) if readable else None
        if message == b"D":
            status = b"D"
        else:
            timed_out = message is None
            engine = _bound_engine(
                runner, socket_path, endpoint_identity, daemon_id, peer_identity,
            )
            end = max(time.monotonic(), trigger_at) + _STOP_RESERVE + _CONFIRM_SECONDS + _CLEANUP_SECONDS
            uncertain = False
            while time.monotonic() < end:
                result = _cleanup_owned(
                    runner, engine, name, token, end, require_watchdog_kill=timed_out,
                )
                if result == "A":
                    time.sleep(min(0.25, max(0.0, end - time.monotonic())))
                    continue
                if result == "U":
                    uncertain = True
                    time.sleep(min(0.25, max(0.0, end - time.monotonic())))
                    continue
                status = result.encode("ascii")
                break
            else:
                status = b"U" if uncertain else b"A"
    except BaseException:
        status = b"F"
    finally:
        _write_status(status_fd, status)
        for fd in (command_fd, status_fd):
            try:
                os.close(fd)
            except OSError:
                pass


def _arm_watchdog(socket_path, endpoint_identity, daemon_id, peer_identity,
                  name, token, trigger_at, runner):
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
            _write_status(status_write, b"F")
            os._exit(1)
        _watchdog_child(command_read, status_write, socket_path, endpoint_identity, daemon_id,
                        peer_identity, name, token, trigger_at, runner)
        os._exit(0)
    os.close(command_read)
    os.close(status_write)
    return pid, command_write, status_read


def _finish_watchdog(pid, command_fd, status_fd, message, deadline, *, keep_command_open=False):
    if command_fd is not None:
        if message is not None:
            os.write(command_fd, message)
        if message is not None or not keep_command_open:
            os.close(command_fd)
            command_fd = None
    readable, _, _ = select.select([status_fd], [], [], max(0.0, deadline - time.monotonic()))
    status = os.read(status_fd, 1) if readable else b""
    os.close(status_fd)
    if status not in (b"D", b"R", b"S", b"A", b"U", b"C", b"F"):
        status = b"F"
    while time.monotonic() < deadline:
        waited, wait_status = os.waitpid(pid, os.WNOHANG)
        if waited == pid:
            if command_fd is not None:
                os.close(command_fd)
            return status if os.WIFEXITED(wait_status) and os.WEXITSTATUS(wait_status) == 0 else b"F"
        time.sleep(min(0.01, max(0.0, deadline - time.monotonic())))
    if command_fd is not None:
        os.close(command_fd)
    raise _Rejected("independent watchdog did not quiesce")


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
    watchdog_deadline = watchdog_at + _STOP_RESERVE + _CONFIRM_SECONDS + _CLEANUP_SECONDS + 1.0
    work_deadline = min(overall_end, watchdog_at - _STOP_RESERVE - _CONFIRM_SECONDS
                        - _CLEANUP_SECONDS - 1.0)
    pid, command_fd, status_fd = _arm_watchdog(
        args.engine_socket, endpoint_identity, args.daemon_id, peer_identity,
        name, token, watchdog_at, runner,
    )
    frame = report = None
    own_cleanup = False
    primary_failed = False
    watch_status = b"F"
    try:
        create_deadline = work_deadline
        body = _container_body(args.fixture_image_digest, token, producer_source, args.scenario, nonce)
        endpoint = "/containers/create?name=" + name
        status, created = _api_json(runner, engine, "POST", endpoint, create_deadline, (201,), body)
        _require(status == 201 and type(created.get("Id")) is str
                 and re.fullmatch(r"[0-9a-f]{64}", created["Id"]))
        container_id = created["Id"]
        command = body["Cmd"]
        info = _inspect_named(runner, engine, name, token, work_deadline)
        _require(info is not None and info.get("Id") == container_id)
        _verify_container(info, args.fixture_image_digest, name, token, command)
        engine.start(container_id, work_deadline)

        end = work_deadline
        while frame is None:
            frame = engine.get_archive(container_id, Path("/output/private.json"), end,
                                       _FRAME_LIMIT, pending=True)
            if frame is None:
                _require(runner._running(runner._container_state(engine, container_id, end)))
                time.sleep(min(0.05, max(0.0, end - time.monotonic())))
        report = engine.get_archive(container_id, Path("/output/ml-evaluation.json"), end,
                                     _REPORT_LIMIT)
        fixture_frame = b'{"case":"invented-only","kind":"frame","schema":"aiq-wp02c-transport-v1"}\n'
        fixture_report = b'{"case":"invented-only","kind":"report","schema":"aiq-wp02c-transport-v1"}\n'
        _require(bytes(frame) == fixture_frame and bytes(report) == fixture_report)
        expected_exit = 0
        ack_put_confirmed = True
        ack_outcome = "matched"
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
            engine.put_marker(container_id, marker, end)
        state = runner._native_exit(engine, container_id, end)
        _require(state.get("ExitCode") == expected_exit and state.get("OOMKilled") is False
                 and state.get("Error") == "")
        cleanup_status = _cleanup_owned(
            runner, engine, name, token,
            min(overall_end, time.monotonic() + _CLEANUP_SECONDS),
        )
        _require(cleanup_status == "R")
        own_cleanup = True
        watch_status = _finish_watchdog(
            pid, command_fd, status_fd, b"D", min(watchdog_deadline,
                                                   time.monotonic() + _CLEANUP_SECONDS),
        )
        command_fd = status_fd = None
        _require(watch_status == b"D")
        return {"scenario": args.scenario, "passed": True, "archiveGets": 2,
                "ackPutConfirmed": ack_put_confirmed, "expectedExitConfirmed": True,
                "ackOutcome": ack_outcome,
                "watchdogArmed": True, "watchdogTriggered": False,
                "taskCleanupConfirmed": True, "inventedBytesOnly": True}
    except BaseException:
        primary_failed = True
    finally:
        if type(frame) is bytearray:
            runner._wipe(frame)
        if type(report) is bytearray:
            runner._wipe(report)
        if command_fd is not None and status_fd is not None:
            try:
                watch_status = _finish_watchdog(
                    pid, command_fd, status_fd, b"D" if own_cleanup else None,
                    watchdog_deadline,
                )
            except BaseException:
                watch_status = b"F"
            command_fd = status_fd = None
    if primary_failed:
        raise _FixtureFailure(_cleanup_disposition(watch_status))


class _FixtureFailure(Exception):
    def __init__(self, cleanup_disposition):
        super().__init__("transport fixture failed")
        self.cleanup_disposition = cleanup_disposition


def _cleanup_disposition(status):
    return {
        b"D": "parent-cleanup-verified",
        b"R": "task-removed-and-verified",
        b"S": "native-stop-confirmed-removal-unconfirmed",
        b"A": "not-observed-by-cutoff-indeterminate",
        b"U": "ownership-or-daemon-state-indeterminate",
        b"C": "removed-watchdog-criterion-failed",
        b"F": "watchdog-outcome-unconfirmed",
    }.get(status, "watchdog-outcome-unconfirmed")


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
        runner = _load_runner()
        summary = _fixture(runner, args)
        if summary.get("passed") is not True:
            raise _Rejected("transport fixture did not pass")
        sys.stdout.write(json.dumps(summary, sort_keys=True, separators=(",", ":")) + "\n")
        return 0
    except _FixtureFailure as error:
        scenario = args.scenario if "args" in locals() else "unknown"
        sys.stdout.write(json.dumps({
            "scenario": scenario,
            "status": "FAILED",
            "reason": "transport-preflight-failed",
            "cleanupDisposition": error.cleanup_disposition,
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
