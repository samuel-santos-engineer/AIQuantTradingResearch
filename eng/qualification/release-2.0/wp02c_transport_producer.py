"""Fixed invented-byte producer for the WP02-C transport preflight.

This module is sent as a fixed argv element to one isolated, no-network
fixture container. It never accepts report, frame, path, or command bytes from
the caller. The only scenarios are the three transport controls in the grant.
"""

import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import sys
import time


_OUTPUT = Path("/output")
_FRAME = b'{"case":"invented-only","kind":"frame","schema":"aiq-wp02c-transport-v1"}\n'
_REPORT = b'{"case":"invented-only","kind":"report","schema":"aiq-wp02c-transport-v1"}\n'
_CASES = ("success", "bad-ack", "archive-stall")
_NONCE = re.compile(r"[0-9a-f]{32}\Z")
_ACK_SECONDS = 9.0
_EXIT_BAD_ACK = 42
_EXIT_NO_ACK = 43


def _require(condition):
    if not condition:
        raise ValueError("fixture rejected")


def _output_directory():
    fd = os.open(_OUTPUT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        space = os.fstatvfs(fd)
        _require((os.geteuid(), os.getegid()) == (1000, 1000))
        _require((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (1000, 1000, 0o700))
        _require(space.f_blocks * space.f_frsize == 1_048_576)
        _require(os.listdir(fd) == [])
        with open(f"/proc/self/fdinfo/{fd}", "rb") as stream:
            descriptor = stream.read(4097)
        _require(len(descriptor) <= 4096)
        mount_id = re.search(rb"(?m)^mnt_id:\s*([0-9]+)$", descriptor)
        _require(mount_id is not None)
        with open("/proc/self/mountinfo", "rb") as stream:
            mounts = stream.read(262_145)
        _require(len(mounts) <= 262_144)
        entries = [line for line in mounts.splitlines()
                   if line.split(b" ", 1)[0] == mount_id[1]]
        _require(len(entries) == 1)
        before, after = entries[0].split(b" - ", 1)
        _require(before.split()[3:5] == [b"/", b"/output"] and after.split()[0] == b"tmpfs")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _write_fixed(fd, name, payload):
    target = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=fd)
    try:
        view = memoryview(payload)
        offset = 0
        while offset < len(view):
            count = os.write(target, view[offset:])
            _require(count > 0)
            offset += count
        os.fsync(target)
        info = os.fstat(target)
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                 and (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (1000, 1000, 0o600)
                 and info.st_size == len(payload))
    finally:
        os.close(target)


def _ack(nonce):
    return (nonce + "\n" + hashlib.sha256(_FRAME).hexdigest() + "\n"
            + hashlib.sha256(_REPORT).hexdigest() + "\n").encode("ascii")


def _read_ack(fd, expected):
    try:
        listed = os.stat("transfer.done", dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    _require(stat.S_ISREG(listed.st_mode) and listed.st_nlink == 1
             and listed.st_size <= len(expected))
    if listed.st_size < len(expected):
        return None
    opened = os.open("transfer.done", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(opened, "rb") as stream:
        info = os.fstat(stream.fileno())
        _require(os.path.samestat(listed, info)
                 and (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (0, 0, 0o644))
        raw = stream.read(len(expected) + 1)
        current = os.stat("transfer.done", dir_fd=fd, follow_symlinks=False)
        _require((info.st_dev, info.st_ino, info.st_mode, info.st_size,
                  info.st_ctime_ns, info.st_mtime_ns)
                 == (current.st_dev, current.st_ino, current.st_mode, current.st_size,
                     current.st_ctime_ns, current.st_mtime_ns))
        _require(len(raw) == len(expected))
    return raw == expected


def _wait_for_ack(fd, nonce):
    expected = _ack(nonce)
    end = time.monotonic() + _ACK_SECONDS
    required = {"ml-evaluation.json", "private.json"}
    while time.monotonic() < end:
        inventory = set(os.listdir(fd))
        _require(required <= inventory <= required | {"transfer.done"})
        current = _read_ack(fd, expected)
        if current is not None:
            _require(set(os.listdir(fd)) == required | {"transfer.done"})
            return current
        time.sleep(min(0.05, max(0.0, end - time.monotonic())))
    return False


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "fixture usage rejected\n")


def _arguments(argv):
    parser = _Parser(add_help=False, allow_abbrev=False)
    parser.add_argument("--case", required=True, choices=_CASES)
    parser.add_argument("--nonce", required=True)
    args = parser.parse_args(argv)
    _require(_NONCE.fullmatch(args.nonce) is not None)
    return args


def main(argv=None):
    try:
        args = _arguments(sys.argv[1:] if argv is None else argv)
        fd = _output_directory()
        try:
            if args.case == "archive-stall":
                while True:
                    time.sleep(30.0)
            _write_fixed(fd, "ml-evaluation.json", _REPORT)
            _write_fixed(fd, "private.json", _FRAME)
            os.fsync(fd)
            acknowledged = _wait_for_ack(fd, args.nonce)
            if acknowledged is None:
                return _EXIT_NO_ACK
            return 0 if acknowledged else _EXIT_BAD_ACK
        finally:
            os.close(fd)
    except SystemExit:
        raise
    except KeyboardInterrupt:
        return 70
    except Exception:
        return 70


if __name__ == "__main__":
    raise SystemExit(main())
