"""Opt-in T03 synthetic screening harness. Importing this module starts no work."""

import argparse
import contextlib
import datetime as dt
import errno
import hashlib
import http.client
import http.server
import json
import math
import os
from pathlib import Path
import platform
import re
import resource
import secrets
import signal
import socket
import sqlite3
import ssl
import stat
import subprocess
import tempfile
import threading
import time
import uuid


MIB = 1024 * 1024
CPU_USECS = 10_000_000
CPU_TAIL_USECS = 100_000
WALL_SECONDS = 90
CLEANUP_SECONDS = 5
STORAGE_HALF = 8 * MIB
SYMBOLS = ("BTC/USD", "ETH/USD")
KEY = "t03-dummy-key-only-never-deploy"
BASE = dt.datetime(2030, 1, 1, 12, tzinfo=dt.timezone.utc)
GENERATION = "6ac5934e-fbf4-47e1-8502-14a5fe7fa733"
HEADER = "instrument,time,open,high,low,close,volume"
TABLE = ("CREATE TABLE projection(instrument TEXT NOT NULL, time TEXT NOT NULL, open TEXT NOT NULL, "
         "high TEXT NOT NULL, low TEXT NOT NULL, close TEXT NOT NULL, volume TEXT, "
         "PRIMARY KEY(instrument,time)) STRICT")
NAMES = ("manifest.json", "projection.sqlite", "projection.csv")
COLLECTIONS = ("candles", "analytics", "classifications", "events",
               "researchUnavailableIntervals", "marketDataGapIntervals")
INDICATORS = ("sma20", "ema20", "bollingerLower", "bollingerMiddle", "bollingerUpper",
              "rsi14", "macd", "macdSignal", "macdHistogram", "atr14", "normalizedAtr14",
              "bollingerWidth", "emaSlope5")
CONTRACT = dict(researchAlgorithm="aiq-r115-research-v1", transformAlgorithm="aiq-r115-transform-v1",
                intervalSeconds=60)
CGROUP = Path("/sys/fs/cgroup")
INPUTS = Path("/inputs")
TRUST = Path("/trust")
SCRATCH = Path("/scratch")
DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def emit(**values):
    print(json.dumps(values, separators=(",", ":"), sort_keys=True), flush=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def minute(value):
    return value.strftime("%Y-%m-%dT%H:%M:00Z")


def golden(version):
    rows = []
    for offset, symbol in enumerate(SYMBOLS):
        for index in range(121):
            if index == 60:
                continue
            start = BASE - dt.timedelta(minutes=124 - index)
            price = 1000 * (offset + 1) + index
            corrected = version == 2 and symbol == "BTC/USD" and index == 75
            rows.append((symbol, minute(start), f"{price}.000000000000", f"{price + 2}.000000000000",
                         f"{price - 1}.000000000000", f"{price + int(corrected)}.000000000000",
                         f"{index}.125000000000" if symbol == "BTC/USD" else None))
    return rows


def csv_bytes(rows):
    return (HEADER + "\n" + "".join(",".join("" if value is None else value for value in row) + "\n"
                                     for row in rows)).encode("ascii")


def inventory(root):
    result = {}
    charged = max(root.stat().st_blocks * 512, root.stat().st_size)
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode), "non-regular fixture entry")
        charged += max(info.st_blocks * 512, info.st_size)
        key = str(path.relative_to(root))
        if stat.S_ISDIR(info.st_mode):
            result[key] = {"directory": True}
        else:
            require(info.st_size <= 2 * MIB, "fixture file size")
            result[key] = {"bytes": info.st_size, "sha256": sha(path.read_bytes())}
        require(charged <= STORAGE_HALF, "input storage cap")
    return result, charged


def fixture(inputs, trust, name, version, variant=None):
    target = inputs / name
    target.mkdir()
    rows = golden(version)
    baseline = csv_bytes(rows)
    delivered_csv = baseline
    sql_path = target / "projection.sqlite"
    with contextlib.closing(sqlite3.connect(sql_path)) as connection:
        require(connection.execute("PRAGMA journal_mode=MEMORY").fetchone() == ("memory",), "export journal")
        connection.execute("PRAGMA page_size=4096")
        require(connection.execute("PRAGMA max_page_count=32").fetchone() == (32,), "export page cap")
        connection.execute(TABLE)
        if variant == "sqlite-schema":
            connection.execute("CREATE TABLE unexpected(value TEXT)")
        connection.executemany("INSERT INTO projection VALUES(?,?,?,?,?,?,?)", rows)
        connection.commit()
    if variant == "sidecar":
        (target / "projection.sqlite-wal").write_bytes(b"deliberate rejection fixture")
    if variant == "row-decimal":
        delivered_csv = baseline.replace(b"1000.000000000000", b"1e3", 1)
    if variant == "row-order":
        lines = baseline.splitlines(keepends=True)
        lines[1:3] = reversed(lines[1:3])
        delivered_csv = b"".join(lines)
    if variant == "parity":
        delivered_csv = csv_bytes(golden(1))
    (target / "projection.csv").write_bytes(delivered_csv)
    artifacts = {}
    for backend, filename in zip(("sqlite", "csv"), NAMES[1:]):
        data = (target / filename).read_bytes()
        artifacts[backend] = dict(name=filename, bytes=len(data), sha256=sha(data))

    manifest = dict(schema="t03-transformed/1", provenance="t03-synthetic-transformed", generation=GENERATION,
                    version=str(version), displayDate="2030-01-01", transformEpoch="1",
                    researchAlgorithm=CONTRACT["researchAlgorithm"], transformAlgorithm=CONTRACT["transformAlgorithm"],
                    projectionSha256=sha(baseline), artifacts=artifacts)
    if variant == "manifest-schema":
        manifest["schema"] = "t03-transformed/2"
    elif variant == "provenance":
        manifest["provenance"] = "private-raw"
    elif variant == "traversal":
        artifacts["csv"]["name"] = "../projection.csv"
    elif variant == "size":
        artifacts["csv"]["bytes"] = 2 * MIB + 1
    pinned = packed(manifest)
    if variant == "duplicate":
        pinned = b'{"schema":"t03-transformed/1",' + pinned[1:]
    if variant == "oversized-manifest":
        pinned += b" " * (16 * 1024)
    # The trusted producer writes a separate pin before delivery. Its files are
    # mounted outside both the HTTP server's document root and download staging.
    (trust / (name + ".sha256")).write_text(sha(pinned) + "\n", encoding="ascii", newline="\n")
    if variant == "replaced":
        manifest["projectionSha256"] = sha(csv_bytes(golden(1)))
        manifest["artifacts"]["csv"] = dict(name="projection.csv", bytes=len(csv_bytes(golden(1))),
                                            sha256=manifest["projectionSha256"])
        (target / "projection.csv").write_bytes(csv_bytes(golden(1)))
    (target / "manifest.json").write_bytes(packed(manifest) if variant == "replaced" else pinned)


def prepare(root, timeout):
    inputs, trust = root / "inputs", root / "trust"
    inputs.mkdir()
    trust.mkdir()
    definitions = [
        ("v1", 1, None), ("v2", 2, None), ("fallback", 1, None),
        ("query-only-setup", 2, None), ("query-only-readback", 2, None),
        ("replaced", 2, "replaced"), ("manifest-schema", 2, "manifest-schema"),
        ("provenance", 2, "provenance"), ("traversal", 2, "traversal"),
        ("size", 2, "size"), ("manifest-size", 2, "oversized-manifest"),
        ("duplicate", 2, "duplicate"), ("hash", 2, None), ("sqlite-schema", 2, "sqlite-schema"),
        ("sidecar", 2, "sidecar"), ("row-decimal", 2, "row-decimal"), ("row-order", 2, "row-order"),
        ("parity", 2, "parity"), ("partial", 2, None), ("recover", 2, None), ("stall", 2, None),
        ("csv-fail", 2, None),
    ]
    for name, version, variant in definitions:
        fixture(inputs, trust, name, version, variant)
        inventory(root)
    # A disposable self-signed loopback certificate. No host CA or real key is used.
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
         "-nodes", "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
         "-keyout", str(trust / "tls.key"), "-out", str(trust / "tls.crt")],
        check=True, timeout=timeout(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for root_dir in (inputs, trust):
        for path in root_dir.rglob("*"):
            path.chmod(0o755 if path.is_dir() else 0o444)
        root_dir.chmod(0o755)
    # DAC permits the write controls, so their denial identifies the read-only mount.
    inputs.chmod(0o777)
    (inputs / "v1/projection.sqlite").chmod(0o666)
    _, charged = inventory(root)
    return inputs, trust, charged


class Delivery(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *_args):
        pass

    def do_GET(self):
        parts = self.path.split("/")
        if (len(parts) != 3 or not re.fullmatch(r"[a-z0-9-]{1,32}", parts[1])
                or parts[2] not in NAMES):
            self.send_error(404)
            return
        _, fixture_id, name = parts
        key = (fixture_id, name)
        self.server.calls[key] = self.server.calls.get(key, 0) + 1
        if fixture_id == "csv-fail" and name == "projection.csv":
            self.send_error(503)
            return
        if key == ("recover", "manifest.json") and self.server.calls[key] == 2:
            self.server.recover_retry.set()
            if not self.server.recover_release.wait(1.5):
                self.send_error(503)
                return
        data = (INPUTS / fixture_id / name).read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            if name == "manifest.json" and (fixture_id in ("partial", "stall")
                    or fixture_id == "recover" and self.server.calls[key] == 1):
                self.wfile.write(data[:len(data) // 2])
                self.wfile.flush()
                if fixture_id == "stall":
                    self.server.finished.wait(3.35)
                return
            if fixture_id == "hash" and name == "projection.csv":
                data = data[:-1] + b"X"
            self.wfile.write(data)


class DeliveryServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 52730), Delivery)
        self.calls = {}
        self.finished = threading.Event()
        self.recover_retry = threading.Event()
        self.recover_release = threading.Event()


def read_pairs(file):
    return {key: int(value) for key, value in (line.split() for line in file.read_text().splitlines())}


def cpu_used():
    return read_pairs(CGROUP / "cpu.stat")["usage_usec"]


def alarm(_signum, _frame):
    raise TimeoutError("wall deadline")


@contextlib.contextmanager
def deadline(seconds):
    require(seconds > 0, "no wall budget")
    started = time.monotonic()
    previous = signal.signal(signal.SIGALRM, alarm)
    outer, _ = signal.getitimer(signal.ITIMER_REAL)
    signal.setitimer(signal.ITIMER_REAL, min(seconds, outer) if outer else seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if outer:
            signal.setitimer(signal.ITIMER_REAL, max(outer - (time.monotonic() - started), 0.000001))


def resources():
    quota, period = (CGROUP / "cpu.max").read_text().split()
    memory = int((CGROUP / "memory.max").read_text())
    swap = int((CGROUP / "memory.swap.max").read_text())
    require(int(quota) > 0 and 2 * int(quota) <= int(period), "0.5 CPU cgroup limit")
    require(0 < memory <= 256 * MIB and swap == 0 and (CGROUP / "memory.peak").is_file(), "256 MiB cgroup limit")
    require(os.geteuid() == 1654 and platform.machine() == "x86_64" and platform.system() == "Linux",
            "non-root Linux/amd64")
    require(os.statvfs("/").f_flag & os.ST_RDONLY and os.statvfs(INPUTS).f_flag & os.ST_RDONLY
            and os.statvfs(TRUST).f_flag & os.ST_RDONLY, "mounts are not read-only")
    mount_rows = [line.split() for line in Path("/proc/self/mountinfo").read_text().splitlines()]
    scratch_mounts = [line for line in mount_rows if line[4] == "/scratch"]
    fs = os.statvfs(SCRATCH)
    require(len(scratch_mounts) == 1 and scratch_mounts[0][scratch_mounts[0].index("-") + 1] == "tmpfs"
            and 0 < fs.f_blocks * fs.f_frsize <= STORAGE_HALF, "scratch tmpfs cap")
    require(set(os.listdir("/sys/class/net")) == {"lo"}, "isolated network")
    return {"cpuMax": [int(quota), int(period)], "memoryMax": memory, "swapMax": swap,
            "scratchMax": fs.f_blocks * fs.f_frsize, "uid": os.geteuid()}


def verify_write_rejection():
    for path, flags in [(INPUTS / "v1/projection.sqlite", os.O_WRONLY),
                        (INPUTS / "should-not-exist", os.O_WRONLY | os.O_CREAT | os.O_EXCL)]:
        try:
            descriptor = os.open(path, flags, 0o600)
        except OSError as error:
            require(error.errno == errno.EROFS, "write rejected without EROFS")
        else:
            os.close(descriptor)
            raise RuntimeError("read-only write probe unexpectedly opened")


def transport():
    context = ssl.create_default_context(cafile=TRUST / "tls.crt")
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


class Service:
    def __init__(self, floor, suite_start):
        self.started = time.monotonic()
        offset = int((self.started - suite_start) * 1000)
        self.process = subprocess.Popen(
            ["dotnet", "/probe/T03ReadOnlyProbe.dll", str(floor), str(offset)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
        )
        self.events = []
        self.epoch = 0

    def send(self, command):
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()

    def receive(self, stage):
        result = json.loads(self.process.stdout.readline())
        require(result["stage"] == stage, "unexpected probe phase")
        self.events.append(result)
        emit(**result)
        return result

    def __enter__(self):
        return self

    def __exit__(self, exc, *_args):
        try:
            if exc is None:
                self.send("quit")
                require(self.process.wait(timeout=2) == 0, "probe exit")
        finally:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait(timeout=2)
            self.process.stdin.close()
            self.process.stdout.close()

    def activate(self, fixture_id, mode, result="ready", backend=None, reason=None):
        started = time.monotonic()
        self.send(f"{fixture_id} {mode}")
        return self.activation(fixture_id, result, backend, reason, started)

    def activation(self, fixture_id, result, backend, reason, started):
        with deadline(15 - (time.monotonic() - started)):
            reply = self.receive("activation")
        require(reply["id"] == fixture_id and reply["result"] == result
                and reply["backend"] == backend and (reason is None or reply["reason"] == reason),
                f"activation outcome for {fixture_id}")
        require(reply["wallMs"] <= 15_000 and time.monotonic() - started <= 15
                and not list(SCRATCH.iterdir()), "cold activation or staging cleanup")
        for record in reply["attempts"]:
            require(record["attempt"] in (1, 2) and record["received"] <=
                    (16 * 1024 if record["name"] == "manifest.json" else 2 * MIB),
                    "download size or attempts")
            require(record["wallMs"] <= 3000 and record["stagedBytes"] <= STORAGE_HALF,
                    "download time or staged bytes")
        return reply

    def cold(self, fixture_id, mode, backend):
        with deadline(15 - (time.monotonic() - self.started)):
            self.receive("listener")
            self.activate(fixture_id, mode, backend=backend)
            status, _, body, _ = self.exchange("GET", "/health", None, None)
            require(status == 200 and body == b"Alive", "TLS liveness")
        elapsed = time.monotonic() - self.started
        require(elapsed <= 15, "cold process-to-ready deadline")
        emit(stage="cold", backend=backend, wallMs=elapsed * 1000)

    def exchange(self, method, route, body, key, headers=None):
        request_headers = dict(headers or {}, **{"Connection": "close"})
        if body is not None:
            request_headers.setdefault("Content-Type", "application/json")
        if key is not None:
            request_headers["X-API-Key"] = key
        with contextlib.closing(http.client.HTTPSConnection("localhost", 52731, timeout=4,
                                                            context=transport())) as connection:
            started = time.monotonic()
            with deadline(4):
                connection.request(method, route, body=body, headers=request_headers)
                response = connection.getresponse()
                wire = response.read(4 * MIB + 1)
            elapsed = time.monotonic() - started
            require(elapsed <= 4 and len(wire) <= 4 * MIB, "query wall or response cap")
            require(response.getheader("Content-Encoding") is None, "unexpected content encoding")
            return response.status, dict((k.lower(), v) for k, v in response.getheaders()), wire, elapsed

    def query(self, symbol, known=None, key=KEY, status=200, malformed=None, headers=None):
        self.epoch += 1
        data = dict(schemaVersion="1.0", instrument=symbol, requestEpoch=str(self.epoch), knownIdentity=known)
        code, received, wire, wall = self.exchange("POST", "/v1/research/snapshot",
                                                   packed(data) if malformed is None else malformed, key, headers)
        require(code == status and received.get("content-type") == "application/json; charset=utf-8"
                and received.get("cache-control") == "no-store"
                and int(received["content-length"]) == len(wire), f"HTTP envelope ({code}, expected {status})")
        def unique(pairs):
            values = dict(pairs)
            require(len(values) == len(pairs), "duplicate JSON keys on wire")
            return values
        reply = json.loads(wire.decode("utf-8", errors="strict"), object_pairs_hook=unique)
        require(reply["schemaVersion"] == "1.0"
                and re.fullmatch(r"2030-01-01T[0-9:]{8}\.[0-9]{6}Z", reply["observedAt"]),
                "D4 schema and observation")
        if code == 200:
            require(reply["instrument"] == symbol and reply["requestEpoch"] == str(self.epoch), "request correlation")
        return reply, received, wall


def spans(rows):
    segments = []
    for row in rows:
        start = dt.datetime.fromisoformat(row[1])
        end = start + dt.timedelta(minutes=1)
        if segments and segments[-1][1] == start:
            segments[-1] = segments[-1][0], end
        else:
            segments.append((start, end))
    return segments


def expected_full(symbol, version):
    rows = [row for row in golden(version) if row[0] == symbol]
    segments = spans(rows)
    selected = -1
    candles, analytics, classifications, events = [], [], [], []
    for row in rows:
        start = dt.datetime.fromisoformat(row[1])
        if selected < 0 or start >= segments[selected][1]:
            selected += 1
        first = segments[selected][0]
        segment = str(uuid.UUID(bytes_le=hashlib.sha256(f"{symbol}|{minute(first)}".encode("ascii")).digest()[:16]))
        index = int((start - first).total_seconds()) // 60 + 1
        if index == 1:
            events.append(dict(time=row[1], segment=segment, type="SegmentStart",
                               previousTrend=None, trend=None, regime=None))
        candles.append(dict(time=row[1], segment=segment, segmentIndex=str(index), open=row[2],
                            high=row[3], low=row[4], close=row[5], volume=row[6]))
        analytics.append(dict(time=row[1], **dict.fromkeys(INDICATORS)))
        classifications.append(dict(time=row[1], segment=segment, validity="Unavailable", trendScore=None,
                                    trend=None, regime=None))
    return dict(zip(COLLECTIONS, (
        candles, analytics, classifications, events,
        [dict(start=minute(start), end=minute(end)) for start, end in segments],
        [dict(start=minute(left[1]), end=minute(right[0])) for left, right in zip(segments, segments[1:])],
    )))


def stable_envelope(reply):
    normalized = {k: v for k, v in reply.items() if k not in ("observedAt", "requestEpoch")}
    if "status" in normalized:
        normalized["status"] = {k: v for k, v in normalized["status"].items() if k != "observedAt"}
    return normalized


def success(response, symbol, version, backend, kind="full", activation="ready"):
    reply, headers, _ = response
    common = {"schemaVersion", "type", "instrument", "requestEpoch", "observedAt", "identity", "contract", "status"}
    required = common | set(COLLECTIONS) if kind == "full" else common
    require(reply.keys() == required and reply["type"] == kind
            and reply["contract"] == CONTRACT and headers["x-t03-backend"] == backend
            and headers["x-t03-activation"] == activation, "D4 success shape")
    require(reply["identity"] == dict(generation=GENERATION, version=str(version),
                                      displayDate="2030-01-01", transformEpoch="1"), "dataset identity")
    expected = expected_full(symbol, version)
    require(reply["status"] == dict(observedAt=reply["observedAt"], research="Unavailable", freshness="Stale",
                                    integrity="Protected", classificationValidity="Unavailable",
                                    lastCompletedCandleAt=expected["candles"][-1]["time"],
                                    lastSuccessfulProviderPollAt="2030-01-01T12:00:00.000000Z",
                                    lastCommitAt="2030-01-01T12:00:00.000000Z", researchAsOfCandleAt=None),
            "independent D4 status")
    if kind == "full":
        require({k: reply[k] for k in COLLECTIONS} == expected, "independent D4 projection")
    return reply


def error(response, code, symbol=None, correlated_epoch=None, retry=None):
    reply, headers, _ = response
    require(reply.keys() == {"schemaVersion", "type", "instrument", "requestEpoch", "observedAt", "error"}
            and reply["type"] == "error" and reply["instrument"] == symbol
            and reply["requestEpoch"] == correlated_epoch
            and reply["error"] == dict(code=code, message="Request unavailable.", retryAfterSeconds=retry)
            and "x-t03-backend" not in headers and "x-t03-activation" not in headers, "D4 error envelope")
    return stable_envelope(reply)


def benchmark(service, backend):
    parity = {}
    for symbol in SYMBOLS:
        first = success(service.query(symbol), symbol, 1, backend)
        same = success(service.query(symbol, first["identity"]), symbol, 1, backend, kind="unchanged")
        bad = error(service.query(symbol, key="wrong-synthetic-key", status=401), "UNAUTHORIZED")
        parity[symbol] = (first["identity"], stable_envelope(first), stable_envelope(same), bad)
        times = []
        for _ in range(20):
            response = service.query(symbol)
            require(stable_envelope(response[0]) == stable_envelope(first), "warm projection parity")
            times.append(response[2] * 1000)
        p95 = sorted(times)[math.ceil(0.95 * len(times)) - 1]
        emit(stage="warm", backend=backend, instrument=symbol, count=len(times), p95Ms=p95, samplesMs=times)
        require(p95 <= 250, "warm p95 over 250 ms")
    return parity


def negative_requests(service):
    error(service.query("BTC/USD", key=None, status=401), "UNAUTHORIZED")
    error(service.query("SOL/USD", status=422), "UNSUPPORTED_INSTRUMENT")
    error(service.query("BTC/USD", malformed=b'{"instrument":"BTC/USD","instrument":"ETH/USD"}', status=400),
          "MALFORMED_REQUEST")
    error(service.query("BTC/USD", malformed=b"\xff", status=400), "MALFORMED_REQUEST")
    # This declared body is one byte over the 4,096-byte JSON limit. Headers have a separate ceiling.
    error(service.query("BTC/USD", malformed=b"x" * 4097, status=413), "REQUEST_TOO_LARGE")
    error(service.query("BTC/USD", headers={"Content-Encoding": "gzip"}, status=415), "UNSUPPORTED_MEDIA_TYPE")
    error(service.query("BTC/USD", known={"version": "01"}, status=422), "INVALID_IDENTITY")
    # Exercise a competing in-flight request and a stalled body on the same TLS listener.
    with socket.create_connection(("127.0.0.1", 52731), timeout=4) as tcp:
        with transport().wrap_socket(tcp, server_hostname="localhost") as connection:
            headers = ("POST /v1/research/snapshot HTTP/1.1\r\nHost: localhost\r\n"
                       f"X-API-Key: {KEY}\r\nContent-Type: application/json\r\nContent-Length: 100\r\n\r\n")
            started = time.monotonic()
            connection.sendall(headers.encode("ascii") + b"{")
            time.sleep(0.1)
            error(service.query("ETH/USD", status=429), "RATE_LIMITED", retry=1)
            # The observed round trip must fit the hard ceiling including teardown.
            with deadline(4 - (time.monotonic() - started)):
                connection.settimeout(4)
                try:
                    terminated = connection.recv(1) == b""
                except ConnectionResetError:
                    terminated = True
            observed = time.monotonic() - started
            emit(stage="stalledQuery", clientObservationMs=1000 * observed, serverBudgetMs=4000)
            require(terminated and 3.5 <= observed <= 4, "stalled query did not terminate")
    success(service.query("BTC/USD"), "BTC/USD", 1, "csv")
    emit(stage="requestNegatives", passed=["missingKey", "unsupportedInstrument", "duplicateJson", "invalidUtf8",
                                           "requestLimit", "unsupportedEncoding", "invalidIdentity",
                                           "singleQueryAdmission", "stalledQuery"])


def retry_records(server, reply, fixture_id, outcomes, name="manifest.json"):
    attempts = [x for x in reply["attempts"] if x["name"] == name]
    require([x["outcome"] for x in attempts] == outcomes
            and [x["attempt"] for x in attempts] == list(range(1, len(outcomes) + 1))
            and server.calls[fixture_id, name] == len(outcomes), "retry policy")
    if len(attempts) == 2:
        require(reply["wallMs"] >= sum(x["wallMs"] for x in attempts) + 250, "retry backoff")
    if outcomes == ["deadline", "deadline"]:
        require(all(x["received"] > 0 and x["wallMs"] >= 2900 for x in attempts), "stalled transfer evidence")
    if "transport" in outcomes and fixture_id in ("partial", "recover"):
        require(attempts[0]["received"] > 0, "partial transfer evidence")


def cases(server, suite_start):
    with Service(1, suite_start) as service:
        service.cold("v1", "auto", "sqlite")
        sqlite_responses = benchmark(service, "sqlite")
        service.activate("v1", "csv", backend="csv")
        csv_responses = benchmark(service, "csv")
        require(sqlite_responses == csv_responses, "SQLite/CSV full, unchanged or error parity")
        negative_requests(service)
        for fixture_id, mode, reason in [
            ("replaced", "auto", "MANIFEST_HASH"), ("manifest-schema", "auto", "MANIFEST_SCHEMA"),
            ("provenance", "auto", "PROVENANCE"), ("traversal", "auto", "ARTIFACT_PATH"),
            ("size", "auto", "ARTIFACT_SIZE"), ("manifest-size", "auto", "DELIVERY_SIZE"),
            ("duplicate", "auto", "FORMAT"), ("hash", "csv", "ARTIFACT_HASH"),
            ("untrusted", "auto", "PIN_MISSING"),
            ("sqlite-schema", "sqlite", "SQLITE_SCHEMA"),
            ("row-decimal", "csv", "ROW_DECIMAL"), ("row-order", "csv", "ROW_TIME"),
            ("parity", "auto", "PROJECTION"),
        ]:
            reply = service.activate(fixture_id, mode, result="rejected", reason=reason)
            require(reply["version"] == 1, "partial activation")
        for symbol in SYMBOLS:
            success(service.query(symbol, csv_responses[symbol][0]), symbol, 1, "csv", kind="unchanged")
        fallback = service.activate("fallback", "auto", backend="csv", reason="SQLITE_QUERY")
        validated_at = fallback["validatedAt"]
        require(validated_at is not None and [attempt["name"] for attempt in fallback["attempts"]] == list(NAMES),
                "positive fallback must independently transfer CSV after the SQLite query failure")
        for symbol in SYMBOLS:
            success(service.query(symbol), symbol, 1, "csv")
        reply = service.activate("csv-fail", "csv", result="stale", reason="DELIVERY")
        retry_records(server, reply, "csv-fail", ["transport", "transport"], "projection.csv")
        require(reply["validatedAt"] == validated_at, "delivery failure changed original validation time")
        for symbol in SYMBOLS:
            success(service.query(symbol), symbol, 1, "csv", activation="stale")

        canonical_csv = (INPUTS / "v2/projection.csv").read_bytes()
        for fixture_id, reason in [
            ("sidecar", "SQLITE_SIDECAR"),
            ("query-only-setup", "SQLITE_QUERY_ONLY"),
            ("query-only-readback", "SQLITE_QUERY_ONLY"),
        ]:
            require((INPUTS / fixture_id / "projection.csv").read_bytes() == canonical_csv,
                    "isolation rejection fixture must carry the valid v2 CSV")
            reply = service.activate(fixture_id, "auto", result="rejected", reason=reason)
            attempted = [attempt["name"] for attempt in reply["attempts"]]
            require(attempted == ["manifest.json", "projection.sqlite"]
                    and server.calls.get((fixture_id, "projection.csv"), 0) == 0, "isolation failure attempted CSV fallback")
            require(reply["version"] == 1 and reply["validatedAt"] == validated_at,
                    "isolation failure changed the prior version or original validation time")
            for symbol in SYMBOLS:
                full = success(service.query(symbol), symbol, 1, "csv", activation="stale")
                success(service.query(symbol, full["identity"]), symbol, 1, "csv", kind="unchanged", activation="stale")
        switch_started = time.monotonic()
        service.send("recover auto")
        try:
            require(server.recover_retry.wait(2), "candidate update did not reach its retry")
            for symbol in SYMBOLS:
                error(service.query(symbol, status=429), "RATE_LIMITED", retry=1)
        finally:
            server.recover_release.set()
        reply = service.activation("recover", "ready", "sqlite", None, switch_started)
        retry_records(server, reply, "recover", ["transport", "ok"])
        for symbol in SYMBOLS:
            success(service.query(symbol, csv_responses[symbol][0]), symbol, 2, "sqlite")

    with Service(2, suite_start) as service:
        service.cold("v2", "auto", "sqlite")
        for symbol in SYMBOLS:
            full = success(service.query(symbol, csv_responses[symbol][0]), symbol, 2, "sqlite")
            success(service.query(symbol, full["identity"]), symbol, 2, "sqlite", kind="unchanged")
        service.activate("v2", "csv", backend="csv")
        for symbol in SYMBOLS:
            success(service.query(symbol, csv_responses[symbol][0]), symbol, 2, "csv")
        service.activate("v2", "auto", backend="sqlite")
        reply = service.activate("v1", "auto", result="rejected", reason="VERSION")
        require(reply["version"] == 2, "restart version floor")

        reply = service.activate("stall", "auto", result="stale", reason="DELIVERY")
        retry_records(server, reply, "stall", ["deadline", "deadline"])
        for symbol in SYMBOLS:
            success(service.query(symbol), symbol, 2, "sqlite", activation="stale")
        service.send("expire")
        service.receive("clock")
        for symbol in SYMBOLS:
            error(service.query(symbol, status=503), "DATA_UNAVAILABLE", symbol, str(service.epoch), retry=1)
        reply = service.activate("partial", "auto", result="unavailable", reason="DELIVERY")
        retry_records(server, reply, "partial", ["transport", "transport"])
        for symbol in SYMBOLS:
            error(service.query(symbol, status=503), "DATA_UNAVAILABLE", symbol, str(service.epoch), retry=1)


def inside():
    suite_start = time.monotonic()
    wall_end = float(os.environ["T03_WORK_END"])
    cpu_cap = int(os.environ["T03_CGROUP_CPU_MAX_USEC"])
    require(0 < wall_end - suite_start <= WALL_SECONDS and 0 < cpu_cap < CPU_USECS, "budget handoff")
    limits = resources()
    stopped = threading.Event()

    def watch():
        try:
            while not stopped.wait(0.025):
                if cpu_used() >= cpu_cap or time.monotonic() >= wall_end:
                    emit(stage="resourceStop", cgroupCpuUsec=cpu_used(), wallMs=(time.monotonic() - suite_start) * 1000)
                    os._exit(1)
        except Exception:
            os._exit(1)

    watchdog = threading.Thread(target=watch, daemon=True)
    watchdog.start()
    try:
        with deadline(wall_end - time.monotonic()):
            inputs_before, inputs_bytes = inventory(INPUTS)
            trust_before, trust_bytes = inventory(TRUST)
            require(inputs_bytes + trust_bytes <= STORAGE_HALF and not list(SCRATCH.iterdir()), "input or scratch envelope")
            verify_write_rejection()
            emit(stage="isolation", limits=limits, inputBytes=inputs_bytes + trust_bytes, mountWrite="EROFS",
                 inputInventory=inputs_before, trustPins=sorted(name for name in trust_before if name.endswith(".sha256")))
            with DeliveryServer() as server:
                thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
                thread.start()
                try:
                    cases(server, suite_start)
                finally:
                    server.finished.set()
                    server.shutdown()
                    thread.join(timeout=1)
                    require(not thread.is_alive(), "delivery server teardown")
            verify_write_rejection()
            require(inventory(INPUTS)[0] == inputs_before and inventory(TRUST)[0] == trust_before
                    and not list(SCRATCH.iterdir()), "artifact or scratch inventory changed")
            memory_peak = int((CGROUP / "memory.peak").read_text())
            memory_events = read_pairs(CGROUP / "memory.events")
            require(memory_peak <= limits["memoryMax"] and memory_events["oom"] == memory_events["oom_kill"] == 0,
                    "memory breach")
            used = cpu_used()
            require(used < cpu_cap, "cumulative cgroup CPU limit")
            emit(stage="screened", cgroupCpuUsec=used, cgroupCpuAllowedUsec=cpu_cap,
                 memoryPeakBytes=memory_peak, inputsUnchanged=True, scratchEmpty=True,
                 wallMs=(time.monotonic() - suite_start) * 1000)
    finally:
        stopped.set()
        watchdog.join(timeout=0.1)


def host_cpu():
    own = resource.getrusage(resource.RUSAGE_SELF)
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return math.ceil(1_000_000 * (own.ru_utime + own.ru_stime + children.ru_utime + children.ru_stime))


def checked_run(args, timeout, **kwargs):
    return subprocess.run(args, timeout=timeout(), check=True, **kwargs)


def host(image, revision):
    start = time.monotonic()
    initial_cpu = host_cpu()
    require(platform.system() == "Linux" and platform.machine() == "x86_64", "native Linux/amd64 host")
    work_end = start + WALL_SECONDS - CLEANUP_SECONDS
    final_end = start + WALL_SECONDS

    def remaining(until=work_end):
        seconds = until - time.monotonic()
        require(seconds > 0, "total wall budget")
        return seconds

    metadata = json.loads(checked_run(DOCKER + ["image", "inspect", image], remaining, stdout=subprocess.PIPE).stdout)
    require(len(metadata) == 1 and metadata[0]["Id"] == image and metadata[0]["Os"] == "linux"
            and metadata[0]["Architecture"] == "amd64" and metadata[0]["Config"]["User"] == "1654:1654"
            and metadata[0]["Config"]["Labels"]["org.opencontainers.image.revision"] == revision, "local image identity")
    container = "t03-readonly-" + secrets.token_hex(12)
    created = False
    screened = None
    with tempfile.TemporaryDirectory(prefix="t03-probe-") as directory:
        with deadline(remaining()):
            inputs, trust, input_bytes = prepare(Path(directory), remaining)
        emit(stage="prepared", revision=revision, imageId=image, inputBytes=input_bytes, wallMs=(time.monotonic() - start) * 1000)
        # Reserve CPU for the remaining host client/cleanup and for the container
        # exit after its final counter read. Charge the tail even on a fast exit.
        cgroup_allowance = CPU_USECS - (host_cpu() - initial_cpu) - 1_000_000 - CPU_TAIL_USECS
        require(cgroup_allowance > 0, "CPU exhausted in preparation")
        args = DOCKER + [
            "create", "--name", container, "--pull=never", "--platform=linux/amd64",
            "--network=none", "--ipc=none", "--read-only", "--user=1654:1654",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--cpus=0.5",
            "--memory=256m", "--memory-swap=256m", "--pids-limit=64", "--log-driver=none",
            "--mount", f"type=bind,source={inputs},target=/inputs,readonly",
            "--mount", f"type=bind,source={trust},target=/trust,readonly",
            "--tmpfs", f"/scratch:rw,size={STORAGE_HALF},uid=1654,gid=1654,mode=0700,noexec,nosuid,nodev",
            "--env", f"T03_WORK_END={work_end}",
            "--env", f"T03_CGROUP_CPU_MAX_USEC={cgroup_allowance}", image,
        ]
        try:
            created = True
            created_at = time.monotonic()
            checked_run(args, remaining, stdout=subprocess.DEVNULL)
            emit(stage="containerCreated", wallMs=(time.monotonic() - created_at) * 1000)
            with subprocess.Popen(DOCKER + ["start", "--attach", container], stdout=subprocess.PIPE,
                                  text=True, encoding="utf-8") as client:
                try:
                    with deadline(remaining()):
                        for line in client.stdout:
                            record = json.loads(line)
                            if record["stage"] == "screened":
                                require(screened is None, "duplicate final measurement")
                                screened = record
                            emit(**record)
                        require(client.wait(timeout=remaining()) == 0, "container attached exit")
                finally:
                    if client.poll() is None:
                        client.kill()
            state = json.loads(checked_run(DOCKER + ["inspect", "--format", "{{json .State}}", container],
                                           remaining, stdout=subprocess.PIPE).stdout)
            require(state["ExitCode"] == 0 and state["Running"] is False and state["OOMKilled"] is False
                    and screened is not None, "missing final container evidence")
        finally:
            if created:
                # The name is freshly allocated by this invocation. It is never
                # reused and cleanup does not select by label or image.
                checked_run(DOCKER + ["rm", "-f", container], lambda: remaining(final_end), stdout=subprocess.DEVNULL)
    host_used = host_cpu() - initial_cpu
    aggregate = screened["cgroupCpuUsec"] + host_used + CPU_TAIL_USECS
    wall = (time.monotonic() - start) * 1000
    require(wall <= WALL_SECONDS * 1000 and aggregate <= CPU_USECS, "aggregate wall or CPU ceiling")
    emit(stage="complete", result="synthetic-screen-only", imageId=image, revision=revision,
         wallMs=wall, hostCpuUsec=host_used, cgroupCpuUsec=screened["cgroupCpuUsec"],
         chargedExitTailUsec=CPU_TAIL_USECS, aggregateCpuUsec=aggregate)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved-local-synthetic", action="store_true")
    parser.add_argument("--image")
    parser.add_argument("--source-revision")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.inside and not (options.image or options.source_revision or options.approved_local_synthetic):
        inside()
    elif (options.approved_local_synthetic and not options.inside
          and re.fullmatch(r"sha256:[0-9a-f]{64}", options.image or "")
          and re.fullmatch(r"[0-9a-f]{40}", options.source_revision or "")):
        host(options.image, options.source_revision)
    else:
        parser.error("requires the separate local synthetic grant, a local image ID and exact source revision")


if __name__ == "__main__":
    main()
