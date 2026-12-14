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
import stat
import subprocess
import sys
import time


_RUNNER_COMMIT = "9d1fc9dccf32ef2d354fa7611ba0bb4d5d60a885"
_RUNNER_PATH = "eng/qualification/release-2.0/synthetic_ml_qualification.py"
_RUNNER_BLOB = "37788571dc73ab5c19e7fd739e388402251bc4c7"
_PRODUCER_PATH = Path(__file__).with_name("wp02c_transport_producer.py")
_PRODUCER_SHA256 = "b433e43b0e2ab3dddaaf38e134db2f7e51bf7d5fd823a8b97f436adf20c1b1b1"
_API = "v1.47"
_LABEL = "com.aiquanttradingresearch.wp02c-transport-fixture"
_IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
_SCENARIOS = ("success", "bad-ack", "archive-stall")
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
    status, raw = engine._exchange(method, endpoint, deadline, limit, raw_body)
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


def _socket_preflight(path):
    _require(type(path) is str and path.startswith("/") and "\0" not in path)
    try:
        info = os.lstat(path)
    except OSError as error:
        raise _Rejected("selected Engine socket unavailable") from error
    _require(stat.S_ISSOCK(info.st_mode) and not stat.S_ISLNK(info.st_mode))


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


def _remove_owned(runner, engine, name, token, deadline, *, require_watchdog_kill=False):
    info = _inspect_named(runner, engine, name, token, deadline)
    if info is None:
        return False
    container_id = info["Id"]
    state = info.get("State")
    _require(type(state) is dict)
    if state.get("Running") is True:
        stop_deadline = deadline - _STOP_RESERVE
        _require(time.monotonic() < stop_deadline)
        engine.stop(container_id, stop_deadline)
        state = runner._native_exit(engine, container_id, deadline)
        _require(state.get("OOMKilled") is False and state.get("Error") == "")
        if require_watchdog_kill:
            _require(state.get("ExitCode") == 137)
    elif state.get("Status") == "exited":
        _require(not require_watchdog_kill)
        state = runner._native_exit(engine, container_id, deadline)
    else:
        _require(not require_watchdog_kill)
        _require(state.get("Status") == "created" and state.get("Running") is False)
    engine.remove(container_id, deadline)
    _require(_inspect_named(runner, engine, name, token, deadline) is None)
    return True


def _write_status(fd, value):
    try:
        os.write(fd, value)
    except OSError:
        pass


def _watchdog_child(command_fd, status_fd, socket_path, name, token, trigger_at, runner):
    status = b"F"
    try:
        timeout = max(0.0, trigger_at - time.monotonic())
        readable, _, _ = select.select([command_fd], [], [], timeout)
        message = os.read(command_fd, 1) if readable else None
        if message == b"D":
            status = b"D"
        elif message == b"":
            engine = runner.Engine(socket_path, _API)
            end = trigger_at + _STOP_RESERVE + _CONFIRM_SECONDS + _CLEANUP_SECONDS
            while time.monotonic() < end:
                if _remove_owned(runner, engine, name, token, end):
                    status = b"K"
                    break
                time.sleep(min(0.25, max(0.0, end - time.monotonic())))
        else:
            engine = runner.Engine(socket_path, _API)
            end = time.monotonic() + _STOP_RESERVE + _CONFIRM_SECONDS + _CLEANUP_SECONDS
            removed = _remove_owned(runner, engine, name, token, end, require_watchdog_kill=True)
            status = b"K" if removed else b"N"
    except BaseException:
        status = b"F"
    finally:
        _write_status(status_fd, status)
        for fd in (command_fd, status_fd):
            try:
                os.close(fd)
            except OSError:
                pass


def _arm_watchdog(socket_path, name, token, trigger_at, runner):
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
        _watchdog_child(command_read, status_write, socket_path, name, token, trigger_at, runner)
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
    while time.monotonic() < deadline:
        waited, _ = os.waitpid(pid, os.WNOHANG)
        if waited == pid:
            if command_fd is not None:
                os.close(command_fd)
            return status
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
    _socket_preflight(args.engine_socket)
    producer_source = _load_producer()
    engine = runner.Engine(args.engine_socket, _API)
    _image_preflight(runner, engine, args.fixture_image_digest, time.monotonic() + 5.0)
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
        args.engine_socket, name, token, watchdog_at, runner,
    )
    container_id = None
    frame = report = None
    own_cleanup = False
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

        if args.scenario == "archive-stall":
            poll_end = watchdog_at - 1.0
            polls = 0
            while time.monotonic() < poll_end:
                request_end = min(poll_end, time.monotonic() + 0.75)
                frame = engine.get_archive(container_id, Path("/output/private.json"), request_end,
                                           _FRAME_LIMIT, pending=True)
                _require(frame is None)
                polls += 1
                info = runner._container_state(engine, container_id, request_end)
                _require(runner._running(info))
                time.sleep(min(0.05, max(0.0, poll_end - time.monotonic())))
            _require(polls >= 2)
            frame = None
            watch_status = _finish_watchdog(
                pid, command_fd, status_fd, None, watchdog_deadline, keep_command_open=True,
            )
            command_fd = status_fd = None
            _require(watch_status == b"K")
            return {"scenario": args.scenario, "passed": True, "archiveAbsencePolls": polls,
                    "watchdogStopConfirmed": True, "taskCleanupConfirmed": True,
                    "inventedBytesOnly": True}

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
        marker = runner._ack_bytes(nonce, runner._sha(frame), runner._sha(report))
        expected_exit = 0
        if args.scenario == "bad-ack":
            marker = bytearray(marker)
            offset = len(nonce) + 1
            marker[offset] = ord("0") if marker[offset] != ord("0") else ord("1")
            marker = bytes(marker)
            expected_exit = 42
        engine.put_marker(container_id, marker, end)
        state = runner._native_exit(engine, container_id, end)
        _require(state.get("ExitCode") == expected_exit and state.get("OOMKilled") is False
                 and state.get("Error") == "")
        _require(_remove_owned(runner, engine, name, token,
                               min(overall_end, time.monotonic() + _CLEANUP_SECONDS)))
        own_cleanup = True
        watch_status = _finish_watchdog(
            pid, command_fd, status_fd, b"D", min(watchdog_deadline,
                                                   time.monotonic() + _CLEANUP_SECONDS),
        )
        command_fd = status_fd = None
        _require(watch_status == b"D")
        return {"scenario": args.scenario, "passed": True, "archiveGets": 2,
                "ackPutConfirmed": True, "expectedExitConfirmed": True,
                "watchdogArmed": True, "watchdogTriggered": False,
                "taskCleanupConfirmed": True, "inventedBytesOnly": True}
    finally:
        if type(frame) is bytearray:
            runner._wipe(frame)
        if type(report) is bytearray:
            runner._wipe(report)
        if command_fd is not None and status_fd is not None:
            if own_cleanup:
                try:
                    _finish_watchdog(pid, command_fd, status_fd, b"D", watchdog_deadline)
                except BaseException:
                    pass
            else:
                try:
                    _finish_watchdog(pid, command_fd, status_fd, None, watchdog_deadline)
                except BaseException:
                    pass


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "transport preflight usage rejected\n")


def _arguments(argv):
    parser = _Parser(allow_abbrev=False)
    parser.add_argument("--scenario", choices=_SCENARIOS, required=True)
    parser.add_argument("--engine-socket", required=True)
    parser.add_argument("--fixture-image-digest", required=True)
    return parser.parse_args(argv)


def main(argv=None):
    try:
        args = _arguments(sys.argv[1:] if argv is None else argv)
        runner = _load_runner()
        summary = _fixture(runner, args)
        if summary.get("passed") is not True:
            raise _Rejected("transport fixture did not pass")
        sys.stdout.write(json.dumps(summary, sort_keys=True, separators=(",", ":")) + "\n")
        return 0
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
