"""Independent Linux candidate qualification. See --help for runtime inputs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import http.client
import math
import os
from pathlib import Path
import signal
import socket
import stat
from threading import Lock
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from itertools import product
import json
import re
import shutil

INTERVALS = {"1h": 1, "4h": 4, "1d": 24}
RANGES = {"1D": 1, "7D": 7, "30D": 30, "90D": 90}
END = datetime(2026, 10, 1, tzinfo=timezone.utc)
# Use Plotly trace names. Some disabled overlays are present with visible=false.
FAMILIES = {
    "SMA (20)": ("SMA (20)",),
    "EMA (20)": ("EMA (20)",),
    "Bollinger Bands (20, 2)": (
        "Bollinger lower (20, 2)", "Bollinger middle (20)", "Bollinger upper (20, 2)",
    ),
    "RSI (14)": ("RSI (14)",),
    "MACD (12, 26, 9)": ("MACD (12, 26)", "MACD signal (9)", "MACD histogram"),
    "ATR (14)": ("ATR (14)",),
}
EXPECTED_COUNTS = {
    "matrix": 768, "focused_transitions": 36, "csharp_alignment": 12,
    "browser_interactions": 11, "negative_controls": 2, "http": 19,
    "runtime": 8, "regressions": 4,
}
REPORT = {
    "heading": "Synthetic ML evaluation",
    "disclosure": "Synthetic simulation evaluation — not real market data or trading advice.",
    "experiment_id": "aiq-synthetic-direction-v1",
    "interval": "1h",
    "range": "90D",
    "methods": ["logistic", "trainPrior", "pastDirection"],
    "result_slices": ["validation", "test"],
    "eligible_counts": {"train": 1295, "validation": 431, "test": 431},
    "unavailable": "Synthetic ML evaluation unavailable",
    "binary_expander": False,
}


def utc_text(value):
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def chart_expectation(interval, chart_range, mask):
    toggles = {
        label: bool(mask & (1 << index))
        for index, label in enumerate(FAMILIES)
    }
    step = timedelta(hours=INTERVALS[interval])
    start = END - timedelta(days=RANGES[chart_range])
    return {
        "market": "btc-like-simulation",
        "interval": interval,
        "range": chart_range,
        "toggles": toggles,
        "visible_traces": ["OHLC", "Volume"] + [
            trace for label, traces in FAMILIES.items() if toggles[label] for trace in traces
        ],
        "utc_first": utc_text(start),
        "utc_last": utc_text(END - step),
        "step_seconds": int(step.total_seconds()),
        "rows": (END - start) // step,
        "report": "accepted-and-stable",
    }


def chart_inventory():
    matrix = []
    alignments = []
    for interval, chart_range in product(INTERVALS, RANGES):
        selection = f"{interval}-{chart_range}"
        alignments.append({
            "id": selection,
            "member": f"{selection}.json",
            "expected": chart_expectation(interval, chart_range, 63),
            "observe": "Compare all visible timestamps, OHLC, volume and six C# indicator families "
                       "against this exact manifest member. Verify subplots and exclude hidden warmup.",
        })
        for ordinal in range(64):
            mask = ordinal ^ (ordinal >> 1)
            matrix.append({
                "id": f"{selection}-{mask:02x}",
                **chart_expectation(interval, chart_range, mask),
            })

    transitions = []
    for chart_range, (index, label) in product(("1D", "30D"), enumerate(FAMILIES)):
        for phase, mask in (("initial-off", 0), ("on", 1 << index), ("final-off", 0)):
            transitions.append({
                "id": f"1h-{chart_range}-family-{index}-{phase}",
                "phase": phase,
                "family": label,
                **chart_expectation("1h", chart_range, mask),
            })
    return matrix, transitions, alignments


def http_inventory():
    checks = (
        ("GET", "/", 200, None),
        ("GET", "/_stcore/health", 200, None),
        ("GET", "/api/v1/health", 200, "OK"),
        ("GET", "/api/v1/status", 200, "DATASET_NOT_READY"),
        ("GET", "/api/v1/diagnostics", 200, "DATASET_NOT_READY"),
        ("GET", "/api/v1/dataset", 503, "DATASET_NOT_READY"),
        ("GET", "/api/v1/candles", 503, "DATASET_NOT_READY"),
        ("GET", "/api/v1/indicators", 503, "DATASET_NOT_READY"),
        ("GET", "/api/v1/unknown", 404, "NOT_FOUND"),
        ("GET", "/api/v1/ml-evaluation", 404, "NOT_FOUND"),
        ("GET", "/api/v1/regenerate", 404, "NOT_FOUND"),
        ("GET", "/admin", 404, "NOT_FOUND"),
        ("GET", "/admin/recovery", 404, "NOT_FOUND"),
        ("GET", "/api/v1/candles?instrument=BTC%2FUSD", 400, "INVALID_INSTRUMENT"),
        ("POST", "/api/v1/dataset", 405, "METHOD_NOT_ALLOWED"),
    )
    return [
        {"id": f"{method} {path}", "method": method, "path": path, "status": status, "code": code}
        for method, path, status, code in checks
    ] + [
        {"id": "asset-boundary", "observe": "Fetch the app's referenced local assets; verify they load "
         "and the server exposes neither the source bundle nor the ML report as static files."},
        {"id": "second-rate-limit", "observe": "On a fresh local instance, two data reads within one second "
         "retain their contract; the third returns 429 RATE_LIMITED and Retry-After: 1."},
        {"id": "minute-rate-limit", "observe": "On a fresh local instance, spread 30 reads over "
         "less than 60 seconds without exceeding two per second. The next read returns 429 "
         "RATE_LIMITED and Retry-After: 1; verify admission after the oldest read expires."},
        {"id": "health-during-rate-limit", "observe": "API and Streamlit liveness stay 200 during the "
         "bounded data-read burst. Pace ordinary data probes below both existing limits."},
    ]


def named_checks(checks):
    return [{"id": key, "observe": observation} for key, observation in checks.items()]


def make_plan():
    matrix, transitions, alignments = chart_inventory()
    cases = {
        "matrix": matrix,
        "focused_transitions": transitions,
        "csharp_alignment": alignments,
        "browser_interactions": named_checks({
            "labels": "See synthetic-only market, chart and illustrative-price/activity disclosures.",
            "keyboard": "Use Tab and native keys to open Technical Analysis and toggle a checkbox. "
                        "Observe the checked state and corresponding trace transition.",
            "focus": "Observe visible focus through selectors and popover, including focus on dismiss.",
            "layout": "At approved desktop and narrow viewports, use selectors and toolbox without "
                      "overlap or horizontal clipping. Capture representative screenshots.",
            "hover": "Hover visible candles, volume and enabled indicators. Verify UTC timestamp, "
                     "synthetic disclosure and plotted values in the hover labels.",
            "utc": "Compare UTC axis and hover times with the accepted C# member's timestamp grid.",
            "modebar": "Reveal the native Plotly modebar by pointer and observe usable labeled tools.",
            "zoom": "Use native zoom and reset; observe plotted x-axis range narrowing and restoring.",
            "pan": "Drag with native pan; observe a shifted x-axis range. Record the accepted viewport "
                   "reset if an indicator toggle triggers it.",
            "volume": "Observe the separate Volume subplot and its alignment with the candle grid.",
            "system-health": "Navigate to System Health, verify its governed status text and return "
                             "to an operable synthetic chart.",
        }),
        "negative_controls": [
            {"id": fault, "observe": "In a separately identified control container, see the unavailable "
             "message and no ML values. Verify the synthetic chart, a trace toggle and liveness still work."}
            for fault in ("missing-report", "corrupt-report")
        ],
        "http": http_inventory(),
        "runtime": named_checks({
            "identity": "Bind source SHA to approved OCI index, linux/amd64 manifest and config bytes. "
                        "Hash the platform manifest and verify its config digest matches the local image "
                        "and the launched container. Use the named local image with pulling disabled.",
            "assets": "Verify report and detached hash in the fixed code-adjacent directory as regular "
                      "root-owned read-only assets and check ancestry. Hash bounded stored report bytes "
                      "including LF against the accepted digest. Bind visible results to those bytes.",
            "startup": "Start the exact image on an unused 127.0.0.1 host port mapped to 8501. Record "
                       "the startup/liveness duration and actual loopback-only listener.",
            "identity-drop": "Read /proc status of the actual Streamlit-serving process. Verify all "
                             "UID/GID slots equal 1000, no supplemental groups, CapEff=0 and NoNewPrivs=1.",
            "cgroups": "Verify effective CPU quota/period is one CPU, memory.max=536870912, "
                       "memory.swap.max=0 and pids.max=64. Record CPU usage and memory high-water.",
            "mounts": "Verify read-only root and writable tmpfs capped at 32 MiB using mount evidence.",
            "timing": "Use a preapproved baseline, sample count and concurrency for fixed cold/warm "
                      "runs. Require chart p95 <= max(3 seconds, 1.2 * baseline p95).",
            "cleanup": "On success or failure remove and verify absence of owned containers, listeners, "
                       "networks, browser profiles and temporary files. Retain bounded evidence outside "
                       "the checkout, without secrets or raw rows.",
        }),
        "regressions": named_checks({
            "application": "Run TechnicalIndicatorCalculatorTests in the pinned Linux SDK test container.",
            "infrastructure": "Run ImmutableSyntheticChartHandoffTests and existing selection/projection "
                              "regressions in the pinned Linux SDK test container.",
            "python-offline": "Run independent evaluator and report/reader contract and negative-path "
                              "tests in the authorized Linux test stage. Require #486's locked "
                              "reproducibility and resource evidence before image qualification.",
            "python-image": "Run existing immutable/local synthetic chart, UI, and preview API/shell "
                            "regressions in the integrated Linux image or approved Linux test stage.",
        }),
    }
    validate_inventory(cases)
    return {
        "mode": "dry-run",
        "qualification": "blocked",
        "report": REPORT,
        "tool_inventory": {
            tool: "found on PATH" if shutil.which(tool) else "unavailable"
            for tool in ("docker", "chromium", "google-chrome", "chromedriver", "ss")
        },
        "browser_protocol": {
            "design": "Native Linux Chromium with the existing Playwright CDP transport. "
                      "Prior Chromium/CDP use is documented in repository history.",
            "actions": "Use native selectors, checkbox and modebar interactions. Use read-only "
                       "observations of rendered Plotly state and accessible controls. Wait for the "
                       "expected settled state after each action. No DOM mutation or injected workaround.",
            "matrix_acceptance": "Verify selected controls, checkbox states, rendered trace visibility, "
                                 "exact candle grid, volume and stable visible ML results in each case. "
                                 "Compare visible split timing, supports, method results and caveats "
                                 "with the accepted report. An action alone does not pass a case.",
        },
        "http_acceptance": "Verify root HTML and Streamlit liveness. For API responses verify JSON, "
                           "4 KiB maximum body, chart-preview-v1, expected code, Cache-Control: no-store "
                           "and X-Content-Type-Options: nosniff. Require null data for 4xx/503 "
                           "and the frozen metadata-only dataset contract.",
        "counts": {
            name: {"expected": len(group), "executed": 0, "passed": 0, "failed": 0, "skipped": 0}
            for name, group in cases.items()
        },
        "evidence": "Record case IDs, observed state, outcome and representative screenshots; commands, "
                    "exits and test counts; exact image/report digests and bounded resource measurements. "
                    "Runtime success requires every expected case to be executed and passed.",
        "blockers": [
            "Integrated #487 candidate and accepted platform-manifest and report digests are pending.",
            "Approved native automation, local Docker enforcement and timing parameters are unverified.",
            "Image/browser execution requires separate owner authority and an approved run configuration.",
        ],
        "cases": cases,
    }


def require(condition, message):
    if not condition:
        raise ValueError(message)


def utc_grid(case):
    start = datetime.fromisoformat(case["utc_first"])
    step = timedelta(seconds=case["step_seconds"])
    return [utc_text(start + index * step) for index in range(case["rows"])]


def validate_inventory(cases):
    require({name: len(group) for name, group in cases.items()} == EXPECTED_COUNTS,
            "qualification group counts changed")
    ids = [case["id"] for group in cases.values() for case in group]
    require(len(set(ids)) == len(ids), "duplicate qualification ID")
    for index, (interval, chart_range) in enumerate(product(INTERVALS, RANGES)):
        block = cases["matrix"][index * 64:(index + 1) * 64]
        masks = []
        for record in block:
            values = record["toggles"]
            require(tuple(values) == tuple(FAMILIES) and all(type(v) is bool for v in values.values()),
                    "matrix toggle schema")
            mask = sum(1 << bit for bit, value in enumerate(values.values()) if value)
            require(record == {"id": f"{interval}-{chart_range}-{mask:02x}",
                               **chart_expectation(interval, chart_range, mask)}, "matrix expectation")
            masks.append(mask)
        require(set(masks) == set(range(64)) and masks[0] == 0 and
                all((a ^ b).bit_count() == 1 for a, b in zip(masks, masks[1:] + masks[:1])),
                "incomplete or nonadjacent Gray-code cycle")
        alignment = cases["csharp_alignment"][index]
        require(alignment["id"] == f"{interval}-{chart_range}" and
                alignment["member"] == f"{interval}-{chart_range}.json" and
                alignment["expected"] == chart_expectation(interval, chart_range, 63),
                "C# alignment expectation")
    expected_transitions = [
        {"id": f"1h-{chart_range}-family-{index}-{phase}", "phase": phase, "family": label,
         **chart_expectation("1h", chart_range, mask)}
        for chart_range, (index, label) in product(("1D", "30D"), enumerate(FAMILIES))
        for phase, mask in (("initial-off", 0), ("on", 1 << index), ("final-off", 0))
    ]
    require(cases["focused_transitions"] == expected_transitions, "invalid focused transitions")

    expected_ids = {
        "browser_interactions": ("labels", "keyboard", "focus", "layout", "hover", "utc",
                                 "modebar", "zoom", "pan", "volume", "system-health"),
        "negative_controls": ("missing-report", "corrupt-report"),
        "http": tuple(case["id"] for case in http_inventory()),
        "runtime": ("identity", "assets", "startup", "identity-drop", "cgroups", "mounts",
                    "timing", "cleanup"),
        "regressions": ("application", "infrastructure", "python-offline", "python-image"),
    }
    for group, expected in expected_ids.items():
        require(tuple(case["id"] for case in cases[group]) == expected,
                f"qualification IDs changed for {group}")


DIGEST = r"sha256:[0-9a-f]{64}"
HEX = r"[0-9a-f]{64}"
MANIFEST_PIN = "0c7b3a415d551dde753382c741f581d8aab4683880228bcfd904e53a0823cf84"
APP = "/app/python/presentation"
REPORT_DIR = f"{APP}/_immutable_ml_evaluation"
CHART_DIR = f"{APP}/_immutable_chart_candidate"
ROOT = Path(__file__).resolve().parents[3]
REPORT_TITLE = "Fixed experiment: BTC-like simulation · 1h/90D · aiq-synthetic-direction-v1"
METHOD_LABELS = ("Logistic regression", "Training prior baseline", "Past direction baseline")
REPORT_EXPLANATIONS = (
    "Predicts whether the next hourly close is higher. Logistic regression uses eight "
    "features available at the hourly close and is fitted on train only. The training "
    "prior baseline uses the fraction of up moves in train. The past direction baseline "
    "uses whether the close just rose. A probability of 0.5 predicts no rise.",
    "One simulated series and one time window reflect the generator’s temporal structure. "
    "These results do not establish performance on real markets.",
)
REPORT_COLUMNS = ("Method", "Accuracy", "Balanced accuracy", "Log loss", "Brier score",
                  "TN", "FP", "FN", "TP")


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def decode(raw):
    def invalid_constant(_):
        raise ValueError("nonfinite JSON constant")

    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=invalid_constant)


def read_bounded(path, limit):
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    require(stat.S_ISREG(os.lstat(path).st_mode), "input must be a regular file")
    with os.fdopen(os.open(path, flags), "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode), "input must be a regular file")
        require(before.st_size <= limit, "input exceeded byte limit")
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    require(len(raw) == before.st_size == after.st_size and before.st_ctime_ns == after.st_ctime_ns,
            "input changed during bounded read")
    return raw


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def evidence_dir(value):
    path = Path(value).resolve()
    require(not path.is_relative_to(ROOT), "evidence must be outside checkout")
    path.mkdir(mode=0o700)
    return path


def checkpoint(path, value):
    # Replace only a harness-owned evidence filename. Readers retain the last
    # complete checkpoint if a write is interrupted.
    with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
        staged = Path(scratch) / path.name
        write_json(staged, value)
        staged.replace(path)


def failure_status(error):
    return "interrupted" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "failed"


class Ledger:
    def __init__(self, directory, groups):
        self.directory = directory
        cases = make_plan()["cases"]
        self.groups = {group: {case["id"] for case in cases[group]} for group in groups}
        self.records = {}

    def journal(self, record):
        with (self.directory / "observations.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")

    def check(self, group, case_id, action, *args, summarize=None):
        require(case_id in self.groups[group] and case_id not in self.records, "unexpected outcome ID")
        record = {"group": group, "id": case_id, "status": "running"}
        self.records[case_id] = record
        self.journal(record)
        try:
            result = action(*args)
            record["observation"] = summarize(result) if summarize else result
        except BaseException as error:
            record.update(status=failure_status(error), reason=type(error).__name__)
            if type(error) is ValueError:
                record["reason"] = str(error)[:200]
            self.journal(record)
            raise
        record["status"] = "passed"
        self.journal(record)
        return result

    def counts(self):
        result = {}
        for group, cases in self.groups.items():
            records = [record for record in self.records.values() if record["group"] == group]
            result[group] = {
                "expected": len(cases), "executed": len(records),
                "passed": sum(r["status"] == "passed" for r in records),
                "failed": sum(r["status"] == "failed" for r in records),
                "interrupted": sum(r["status"] in ("running", "interrupted") for r in records),
                "skipped": len(cases) - len(records),
            }
        return result

    def finish(self, name, *, success_allowed=True):
        counts = self.counts()
        complete = success_allowed and all(item["passed"] == item["expected"] for item in counts.values())
        checkpoint(self.directory / name,
                   {"complete": complete, "counts": counts, "cases": list(self.records.values())})
        return complete


def loopback(value):
    parsed = urlsplit(value)
    require(parsed.scheme == "http" and parsed.hostname == "127.0.0.1" and parsed.port and
            value == f"http://127.0.0.1:{parsed.port}", "base URL must be an explicit loopback origin")
    return parsed.port


def command(args, *, limit=1048576, timeout=20, check=True, on_exit=None):
    # Stop noisy commands as soon as the pipe crosses the evidence limit.
    raw, exit_record = bytearray(), {"exit": None}
    try:
        capture_command(args, raw, limit, timeout, exit_record)
    except BaseException as error:
        if on_exit:
            on_exit(exit_record["exit"], bytes(raw[:limit]), failure_status(error), type(error).__name__)
        raise
    status = exit_record["exit"]
    if on_exit:
        on_exit(status, bytes(raw), "exited", None)
    if check:
        require(status == 0, f"{Path(args[0]).name} command failed with exit {status}")
    return status, bytes(raw)


def capture_command(args, raw, limit, timeout, exit_record):
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          start_new_session=True) as process:
        import selectors
        deadline = time.monotonic() + timeout
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    require(remaining > 0 and selector.select(remaining), "command timed out")
                    chunk = os.read(process.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    raw.extend(chunk)
                    require(len(raw) <= limit, "command output exceeded byte limit")
            process.wait(timeout=max(0, deadline - time.monotonic()))
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            exit_record["exit"] = process.returncode


def docker(*args, **options):
    # Bypass environment-selected remote daemons. The owner must approve the
    # local Docker context and it must resolve to a Unix socket.
    return command(["docker", *args], **options)[1]


def local_docker():
    require(sys.platform == "linux", "Linux host required")
    endpoint = os.environ.get("DOCKER_HOST") or docker(
        "context", "inspect", "--format", "{{.Endpoints.docker.Host}}").decode().strip()
    require(endpoint.startswith("unix:///") and not (
        os.environ.get("DOCKER_CONTEXT") and os.environ.get("DOCKER_HOST")),
        "select a local Unix-socket Docker context")
    info = decode(docker("info", "--format", "{{json .}}"))
    require(info["OSType"] == "linux" and info["Architecture"] in ("amd64", "x86_64")
            and str(info["CgroupVersion"]) == "2" and
            all(info.get(key) is True for key in ("CPUCfsQuota", "MemoryLimit", "SwapLimit", "PidsLimit")),
            "local Docker daemon cannot enforce required cgroup v2 limits")


OCI = "application/vnd.oci.image."
OCI_LAYER_TYPES = {OCI + "layer.v1.tar" + suffix for suffix in ("", "+gzip", "+zstd")}


def oci_descriptor(value):
    require(isinstance(value, dict) and isinstance(value.get("mediaType"), str) and
            isinstance(value.get("digest"), str) and re.fullmatch(DIGEST, value["digest"]) and
            type(value.get("size")) is int and value["size"] > 0, "invalid OCI descriptor")
    platform = value.get("platform")
    if "platform" in value:
        require(isinstance(platform, dict) and all(isinstance(platform.get(key), str) and
                platform[key] for key in ("os", "architecture")), "invalid OCI platform descriptor")
    return value


def verify_image(spec, expected_digest=None):
    index = read_bounded(spec["index"], 1048576)
    manifest = read_bounded(spec["manifest"], 1048576)
    config = read_bounded(spec["config"], 1048576)
    index_digest = "sha256:" + sha(index)
    manifest_digest = "sha256:" + sha(manifest)
    config_digest = "sha256:" + sha(config)
    require(index_digest == spec["index_digest"] and
            manifest_digest == (expected_digest or spec["manifest_digest"]), "OCI digest mismatch")
    idx, mf, cfg = (decode(raw) for raw in (index, manifest, config))
    require(isinstance(idx, dict) and isinstance(mf, dict) and isinstance(cfg, dict) and
            type(idx.get("schemaVersion")) is int and idx["schemaVersion"] == 2 and
            type(mf.get("schemaVersion")) is int and mf["schemaVersion"] == 2 and
            idx.get("mediaType") == OCI + "index.v1+json" and
            mf.get("mediaType") == OCI + "manifest.v1+json" and
            isinstance(idx.get("manifests"), list) and isinstance(mf.get("layers"), list) and
            mf["layers"], "invalid OCI index or manifest shape")
    descriptors = [oci_descriptor(item) for item in idx["manifests"]]
    require(all(item["mediaType"] in (OCI + "manifest.v1+json", OCI + "index.v1+json")
                for item in descriptors), "invalid OCI index member media type")
    matches = [d for d in descriptors if d.get("platform", {}).get("os") == "linux" and
               d.get("platform", {}).get("architecture") == "amd64"]
    config_desc = oci_descriptor(mf.get("config"))
    require(len(matches) == 1 and matches[0]["mediaType"] == OCI + "manifest.v1+json" and
            matches[0]["digest"] == manifest_digest and matches[0]["size"] == len(manifest) and
            config_desc["mediaType"] == OCI + "config.v1+json" and
            config_desc["digest"] == config_digest and config_desc["size"] == len(config),
            "OCI descriptor mismatch")
    layers = [oci_descriptor(item) for item in mf["layers"]]
    rootfs = cfg.get("rootfs")
    require(isinstance(rootfs, dict) and rootfs.get("type") == "layers" and
            isinstance(rootfs.get("diff_ids"), list) and len(rootfs["diff_ids"]) == len(layers) and
            all(layer["mediaType"] in OCI_LAYER_TYPES for layer in layers) and
            all(isinstance(item, str) and re.fullmatch(DIGEST, item) for item in rootfs["diff_ids"]),
            "invalid OCI layer inventory")
    require(all(layer["mediaType"] != OCI + "layer.v1.tar" or layer["digest"] == diff_id
                for layer, diff_id in zip(layers, rootfs["diff_ids"])), "uncompressed OCI layer digest mismatch")
    require(cfg["os"] == "linux" and cfg["architecture"] == "amd64" and
            cfg["config"]["Labels"]["org.opencontainers.image.revision"] == spec["source"] and
            re.fullmatch(r"[0-9a-f]{40}", spec["source"]), "OCI platform/source mismatch")
    require(not spec["image"].startswith("-"), "invalid local image reference")
    # The accepted manifest commits to the verified config bytes. Docker's
    # daemon-reported config ID and ordered uncompressed diff IDs match that
    # config. This does not rehash local layer contents, verify compressed
    # blobs, or authenticate a remote record.
    image, = decode(docker("image", "inspect", spec["image"]))
    require(image["Id"] == config_digest and image["Os"] == "linux" and
            image["Architecture"] == "amd64" and image["RootFS"]["Type"] == "layers" and
            image["RootFS"]["Layers"] == rootfs["diff_ids"],
            "local image does not match accepted OCI config")
    return {"index": index_digest, "manifest": manifest_digest, "config": config_digest,
            "source": spec["source"], "layers": len(layers)}


def http_request(base, path, method="GET", limit=4096):
    with_connection = http.client.HTTPConnection("127.0.0.1", loopback(base), timeout=5)
    try:
        with_connection.request(method, path)
        response = with_connection.getresponse()
        raw = response.read(limit + 1)
        require(len(raw) <= limit, "HTTP response exceeded cap")
        return response.status, dict((key.lower(), val) for key, val in response.getheaders()), raw
    finally:
        with_connection.close()


def check_http(base, method, path, wanted, code):
    status, headers, raw = http_request(base, path, method, 131072 if path == "/" else 4096)
    require(status == wanted, "HTTP status mismatch")
    if code is not None:
        require(headers.get("content-type") == "application/json; charset=utf-8" and
                headers.get("cache-control") == "no-store" and
                headers.get("x-content-type-options") == "nosniff", "API response headers")
        body = decode(raw)
        dataset = path == "/api/v1/dataset" and wanted == 503
        envelope = {"apiVersion", "state", "code", "data"}
        require(set(body) == (envelope | {"contract"} if dataset else envelope) and
                body["apiVersion"] == "chart-preview-v1" and body["code"] == code,
                "API response envelope")
        public_data = {
            "/api/v1/health": ("alive", {"service": "public-preview"}),
            "/api/v1/status": ("degraded", {"web": "ready", "dataset": "unavailable",
                                            "indicators": "unavailable", "generationEnabled": False}),
            "/api/v1/diagnostics": ("degraded", {"categories": ["DATASET_NOT_READY"],
                                                "retryAutomatically": False}),
        }
        state, data = public_data.get(path, ("unavailable", None)) if wanted == 200 else (
            "unavailable", None)
        require(body["state"] == state and body["data"] == data, "API public data boundary")
        if dataset:
            require(body["contract"] == {
                "label": "BTC-like Market Simulation — Synthetic Historical OHLCV",
                "identity": {"instrument": "btc-like-simulation", "source": "independent-synthetic",
                             "status": "simulated", "marketType": "simulation",
                             "priceUnit": "illustrative-price-unit",
                             "volumeUnit": "illustrative-activity-unit"},
                "generatorVersion": "aiq-synthetic-ohlcv-v1", "seed": 114,
                "qualifiedReferenceStartUtc": "2025-10-26T00:00:00Z",
                "qualifiedReferenceEndExclusiveUtc": utc_text(END),
                "maximumVisibleDays": 90, "intervals": list(INTERVALS), "ranges": list(RANGES),
                "hiddenWarmupCandles": 250, "actualCoverage": None,
                "datasetFingerprint": None, "rollingRefreshEnabled": False,
            }, "dataset metadata boundary")
    if path == "/":
        require("text/html" in headers.get("content-type", "") and b"<html" in raw.lower(), "root HTML")
    if wanted == 429:
        require(headers.get("retry-after") == "1", "HTTP Retry-After")
    return {"status": status, "code": code}


# Read from the running container namespace with a separate non-root observer.
# The app's actual PID 1 must own the 8501 listening socket.
PROCESS_PROBE = r"""
import json, os
from pathlib import Path
p = Path('/proc/1')
status = dict(line.split(':', 1) for line in (p / 'status').read_text().splitlines())
argv = (p / 'cmdline').read_bytes().split(b'\0')
listeners = set()
for row in (p / 'net/tcp').read_text().splitlines()[1:]:
    columns = row.split()
    if columns[1] == '00000000:2135' and columns[3] == '0A':
        listeners.add('socket:[' + columns[9] + ']')
owns_listener = False
for fd in (p / 'fd').iterdir():
    try:
        if os.readlink(fd) in listeners:
            owns_listener = True
            break
    except FileNotFoundError:
        continue
fields = {k: status[k].split() for k in ('Uid','Gid','Groups','CapEff','NoNewPrivs')}
fields['streamlit_listener'] = owns_listener and any(
    os.path.basename(arg) == b'streamlit' for arg in argv
) and b'/app/python/presentation/public_preview_app.py' in argv
cgroup = (p / 'cgroup').read_text().strip()
root = Path('/sys/fs/cgroup')
fields['cgroup'] = {}
if cgroup == '0::/':
    for name in ('cpu.max','memory.max','memory.swap.max','pids.max','cpu.stat','memory.peak'):
        fields['cgroup'][name] = (root / name).read_text().strip()
mounts = {line.split()[4]: line.split() for line in (p / 'mountinfo').read_text().splitlines()}
fields['readonly_root'] = 'ro' in mounts['/'][5].split(',')
tmp = mounts['/tmp']
fields['tmpfs'] = tmp[tmp.index('-') + 1] == 'tmpfs'
fields['tmpfs_rw'] = 'rw' in tmp[5].split(',')
vfs = os.statvfs('/proc/1/root/tmp')
fields['tmpfs_bytes'] = vfs.f_blocks * vfs.f_frsize
fields['private_roots_absent'] = all(not os.path.lexists(path) for path in
    ('/runtime','/home/aiq-private-research-cache','/home/aiq-market-cache'))
print(json.dumps(fields))
"""

ASSET_PROBE = r"""
import os, stat, sys
from pathlib import Path
p = Path(sys.argv[1])
limit = int(sys.argv[2])
for parent in reversed(p.parents):
    st = parent.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
        raise ValueError('unsafe asset ancestor')
fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
with os.fdopen(fd, 'rb') as stream:
    st = os.fstat(stream.fileno())
    if not os.fstatvfs(stream.fileno()).f_flag & os.ST_RDONLY:
        raise ValueError('immutable asset mount is writable')
    if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o222:
        raise ValueError('unsafe immutable asset')
    raw = stream.read(limit + 1)
    if len(raw) != st.st_size or len(raw) > limit:
        raise ValueError('asset size')
    sys.stdout.buffer.write(raw)
"""


def asset(container, path, limit):
    return docker("exec", "--user", "1000:1000", container, "python", "-I", "-c", ASSET_PROBE,
                  path, str(limit), limit=limit)


def report_bytes(raw, detached, expected):
    require(0 < len(raw) <= 262144 and raw.endswith(b"\n") and b"\r" not in raw and
            sha(raw) == expected and detached == (expected + "\n").encode("ascii"),
            "accepted report digest or detached digest mismatch")
    report = decode(raw)
    require(report["schema"] == "aiq-synthetic-ml-report-v1" and
            report["experimentId"] == REPORT["experiment_id"] and
            (report["source"]["interval"], report["source"]["range"]) == ("1h", "90D") and
            {key: split["eligibleCount"] for key, split in report["splits"].items()} ==
            REPORT["eligible_counts"] and set(report["results"]) == {"validation", "test"} and
            all(set(methods) == set(REPORT["methods"]) for methods in report["results"].values()),
            "report identity mismatch")
    return report


def chart_members(container):
    raw = asset(container, f"{CHART_DIR}/manifest.json", 8192)
    require(sha(raw) == MANIFEST_PIN, "C# manifest digest mismatch")
    manifest = decode(raw)
    names = [f"{i}-{r}.json" for i, r in product(INTERVALS, RANGES)]
    require([entry["name"] for entry in manifest["files"]] == names, "C# manifest inventory mismatch")
    members = {}
    total = len(raw)
    for item in manifest["files"]:
        name = item["name"]
        raw = asset(container, f"{CHART_DIR}/{name}", 1048576)
        total += len(raw)
        require(total <= 4194304 and len(raw) == item["bytes"] and sha(raw) == item["sha256"],
                "C# member integrity mismatch")
        members[name] = decode(raw)["candles"]
    return members


def wait_ready(base):
    start = time.monotonic()
    while time.monotonic() - start < 90:
        try:
            if http_request(base, "/_stcore/health")[0] == 200:
                return time.monotonic() - start
        except OSError:
            pass
        time.sleep(0.25)
    raise ValueError("candidate startup deadline")


class OwnedContainers:
    def __init__(self):
        self.label = uuid4().hex
        self.names = {}

    def remove(self, name):
        owned = docker("ps", "-aq", "--no-trunc", "--filter", f"label=aiq.qualify={self.label}",
                       "--filter", f"name=^/{name}$").decode().split()
        require(len(owned) <= 1, "ambiguous owned container")
        if owned:
            docker("rm", "--force", "--volumes", owned[0])
        require(not docker("ps", "-aq", "--filter", f"label=aiq.qualify={self.label}",
                           "--filter", f"name=^/{name}$").strip(), "owned container remains")
        port = self.names[name]
        if port:
            require(not listeners(port), "owned loopback listener remains")
        del self.names[name]

    def cleanup(self):
        failure = None
        for name in list(self.names):
            try:
                self.remove(name)
            except Exception as error:
                failure = error
        if failure:
            raise failure
        return {"owned_containers_remaining": 0, "owned_listeners_remaining": 0}

    @contextmanager
    def start(self, identity, *, keep=False):
        name = f"aiq-qualify-{uuid4().hex}"
        self.names[name] = None
        args = ["run", "--detach", "--pull", "never", "--name", name,
                "--label", f"aiq.qualify={self.label}", "--platform", "linux/amd64",
                "--publish", "127.0.0.1::8501", "--cpus", "1", "--memory", "512m",
                "--memory-swap", "512m", "--pids-limit", "64", "--read-only",
                "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
                "--cap-add", "SETUID", "--cap-add", "SETGID", "--log-driver", "none",
                "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=32m",
                "--env", "AIQ_RUNTIME_MODE=local-candidate",
                "--env", "AIQ_LOCAL_IMAGE_QUALIFICATION=1"]
        start = time.monotonic()
        try:
            container = docker(*args, identity["config"]).decode().strip()
            require(re.fullmatch(HEX, container), "invalid launched container ID")
            info, = decode(docker("inspect", container))
            require(info["Image"] == identity["config"], "runtime image identity changed")
            require(all(m["Destination"] == "/tmp" and m["Type"] == "tmpfs" for m in info["Mounts"]),
                    "unexpected runtime mounts")
            bindings = info["NetworkSettings"]["Ports"]
            require(set(bindings) == {"8501/tcp"} and len(bindings["8501/tcp"]) == 1 and
                    bindings["8501/tcp"][0]["HostIp"] == "127.0.0.1", "non-loopback publish")
            port = int(bindings["8501/tcp"][0]["HostPort"])
            self.names[name] = port
            base = f"http://127.0.0.1:{port}"
            wait_ready(base)
            require(listeners(port) == {"127.0.0.1"}, "effective listener is missing or not loopback")
            yield container, base, round(time.monotonic() - start, 3)
        finally:
            if not keep:
                self.remove(name)


def listeners(port):
    output = command(["ss", "-H", "-ltn", "sport", "=", f":{port}"])[1].decode()
    return {line.split()[3].rsplit(":", 1)[0] for line in output.splitlines()}


def process_limits(probe):
    require(probe["streamlit_listener"] and probe["Uid"] == probe["Gid"] == ["1000"] * 4 and
            not probe["Groups"] and int(probe["CapEff"][0], 16) == 0 and probe["NoNewPrivs"] == ["1"],
            "serving process identity/capabilities")
    return {key: probe[key] for key in ("Uid", "Gid", "Groups", "CapEff", "NoNewPrivs")}


def cgroup_limits(probe):
    cg = probe["cgroup"]
    quota, period = map(int, cg.get("cpu.max", "0 1").split())
    require(quota == period > 0 and cg.get("memory.max") == "536870912" and
            cg.get("memory.swap.max") == "0" and cg.get("pids.max") == "64",
            "effective cgroup CPU/memory/swap/PID limits")
    return cg


def mount_limits(probe):
    require(probe["readonly_root"] and probe["tmpfs"] and probe["tmpfs_rw"] and
            probe["tmpfs_bytes"] == 33554432 and probe["private_roots_absent"],
            "effective filesystem boundaries")
    return {key: probe[key] for key in ("readonly_root", "tmpfs_bytes", "private_roots_absent")}


def process_probe(container):
    return decode(docker("exec", "--user", "1000:1000", container, "python", "-I", "-c", PROCESS_PROBE))


PLOT = ".st-key-market_chart .js-plotly-plot"
TRACE_FIELDS = {
    "Volume": "volume", "SMA (20)": "sma20", "EMA (20)": "ema20",
    "Bollinger lower (20, 2)": "bollingerLower", "Bollinger middle (20)": "bollingerMiddle",
    "Bollinger upper (20, 2)": "bollingerUpper", "RSI (14)": "rsi14",
    "MACD (12, 26)": "macd", "MACD signal (9)": "macdSignal",
    "MACD histogram": "macdHistogram", "ATR (14)": "atr14",
}
# Read-only projection of Plotly's live figure. Native input drives every change.
PLOT_STATE = """(element, values) => {
    if (!element._fullLayout || !element._fullData || !element.querySelector('.main-svg')) return null;
    const traces = element._fullData.filter(t => t.visible !== false && t.visible !== 'legendonly');
    return {
        traces: traces.map(t => ({name: t.name, x: Array.from(t.x || []),
            xaxis: t.xaxis || 'x', yaxis: t.yaxis || 'y',
            values: values ? Object.fromEntries((t.type === 'candlestick'
                ? ['open','high','low','close'] : ['y']).map(k => [k, Array.from(t[k] || [])])) : null})),
        axes: Object.fromEntries(Object.entries(element._fullLayout)
            .filter(([k]) => /^[xy]axis\\d*$/.test(k))
            .map(([k, a]) => [k, {range: a.range, title: a.title?.text, domain: a.domain}])),
        dragmode: element._fullLayout.dragmode,
        title: element._fullLayout.title.text
    };
}"""
UTC_STAMP = re.compile(r"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d:\d\d(?:\.0+)?(?:Z|\+00:00)?)?")


def normalized_utc(value):
    require(isinstance(value, str) and UTC_STAMP.fullmatch(value), "unexpected Plotly UTC timestamp")
    return utc_text(datetime.fromisoformat(value).replace(tzinfo=timezone.utc))


def chart_matches(state, expected):
    if not state:
        return False
    traces = state["traces"]
    if [trace["name"] for trace in traces] != expected["visible_traces"]:
        return False
    grid = utc_grid(expected)
    return all([normalized_utc(x) for x in trace["x"]] == grid for trace in traces)


def compare_csharp(state, expected, rows):
    require(chart_matches(state, expected) and len(rows) == expected["rows"] and
            [row["openTimeUtc"] for row in rows] == utc_grid(expected), "C# row grid mismatch")
    axes = state["axes"]
    require(axes["yaxis"]["title"] == "Price" and axes["yaxis2"]["title"] == "Volume" and
            axes["yaxis3"]["title"] == "RSI (14)" and
            axes["yaxis4"]["title"] == "MACD (12, 26, 9)" and
            axes["yaxis5"]["title"] == "ATR (14) volatility", "chart subplot labels")
    expected_axes = {
        **dict.fromkeys(expected["visible_traces"][:1], "y"),
        "Volume": "y2", "RSI (14)": "y3", "MACD (12, 26)": "y4",
        "MACD signal (9)": "y4", "MACD histogram": "y4", "ATR (14)": "y5",
    }
    for trace in state["traces"]:
        name = trace["name"]
        axis = expected_axes.get(name, "y")
        require(trace["yaxis"] == axis and trace["xaxis"] == "x" + axis[1:], "C# subplot mismatch")
        fields = (("open", "open"), ("high", "high"), ("low", "low"), ("close", "close")) if (
            name == "OHLC") else (("y", TRACE_FIELDS[name]),)
        for plotted, source in fields:
            expected_values = [float(row[source]) for row in rows]
            require(trace["values"][plotted] == expected_values, f"C# value mismatch for {source}")
    return {"rows": len(rows), "traces": len(state["traces"]), "subplots": 5}


def until(probe, message, seconds=12):
    deadline = time.monotonic() + seconds
    while True:
        result = probe()
        if result:
            return result
        require(time.monotonic() < deadline, message)
        time.sleep(0.10)


def browser_tool():
    from importlib.util import find_spec
    executable = shutil.which("chromium") or shutil.which("google-chrome")
    require(executable and find_spec("playwright"), "existing Chromium and Playwright CDP tooling required")
    return executable


@contextmanager
def browser_page(base, viewport=None):
    from playwright.sync_api import sync_playwright

    browser_path = browser_tool()
    with tempfile.TemporaryDirectory(prefix="aiq-chromium-") as profile, sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=profile, executable_path=browser_path, headless=True,
            args=["--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
            timezone_id="UTC", locale="en-US", service_workers="block",
            viewport=viewport or {"width": 1440, "height": 1000},
        )
        try:
            context.route("**/*", lambda route: route.continue_() if (
                route.request.url.startswith(base + "/")) else route.abort())
            context.route_web_socket("**/*", lambda route: route.connect_to_server() if (
                route.url.startswith(base.replace("http:", "ws:", 1) + "/")) else route.close())
            page = context.pages[0]
            page.set_default_timeout(10000)
            yield page
        finally:
            context.close()
    require(not Path(profile).exists(), "owned Chromium profile remains")


def screenshot(page, path):
    session = page.context.new_cdp_session(page)
    try:
        import base64
        data = session.send("Page.captureScreenshot", {"format": "jpeg", "quality": 65})["data"]
        raw = base64.b64decode(data, validate=True)
        require(len(raw) <= 524288, "screenshot exceeded cap")
        with path.open("xb") as stream:
            stream.write(raw)
    finally:
        session.detach()


class ChartBrowser:
    def __init__(self, page, report, *, base=None, reference_report=None):
        self.page = page
        self.report = report
        self.base = base
        self.reference_report = reference_report
        self.plot = page.locator(PLOT)
        self.toolbox = page.get_by_role("button", name="Technical Analysis", exact=True)

    def state(self, values=False):
        if self.plot.count() != 1 or not self.plot.is_visible():
            return None
        return self.plot.evaluate(PLOT_STATE, values)

    def select(self, label, choice):
        target = self.page.get_by_role("combobox", name=label, exact=True)
        target.wait_for()
        if target.input_value() != choice:
            target.locator("..").get_by_role("button", name="Open", exact=True).click()
            self.page.get_by_role("option", name=choice, exact=True).click()
        until(lambda: target.input_value() == choice, "selection did not settle")

    def toggle(self, label):
        control = self.page.get_by_role("checkbox", name=label, exact=True)
        if not control.is_visible():
            self.toolbox.click()
        return control

    def set_case(self, case):
        market = self.page.get_by_role("combobox", name="Market", exact=True)
        require(market.input_value() == case["market"], "unexpected market selector")
        self.select("Interval", case["interval"])
        self.select("Range", case["range"])
        for label, desired in case["toggles"].items():
            control = self.toggle(label)
            if control.is_checked() != desired:
                # Target the checkbox itself, even when its text also appears
                # in Plotly's legend.
                control.press("Space")
                until(lambda: control.is_checked() == desired, "checkbox did not settle")
        state = self.check_controls(case)
        self.page.keyboard.press("Escape")
        self.check_report()
        return {"visible_traces": [trace["name"] for trace in state["traces"]],
                "rows": len(state["traces"][0]["x"]), "utc_first": case["utc_first"],
                "utc_last": case["utc_last"], "report": "accepted" if self.report else "unavailable",
                "liveness": self.check_liveness()}

    def check_controls(self, expected):
        # Snapshot all six visible inputs and the live figure in one browser
        # evaluation. A rerun may replace either after an individual keypress.
        def observation():
            snapshot = self.plot.evaluate("""plot => {
                const inputs = Array.from(document.querySelectorAll('input[type=checkbox]'))
                    .filter(input => input.getClientRects().length)
                    .map(input => [Array.from(input.labels || [], label => label.innerText.trim()), input.checked]);
                const project = """ + PLOT_STATE + """;
                return {inputs, figure: project(plot, false)};
            }""")
            values = [(label, checked) for labels, checked in snapshot["inputs"]
                      for label in labels if label in FAMILIES]
            if (len(values) == len(FAMILIES) and dict(values) == expected["toggles"] and
                    chart_matches(snapshot["figure"], expected)):
                return snapshot["figure"]
            return None

        # A Streamlit rerun can close the toolbox. Open it natively to inspect
        # the settled controls, without altering their values.
        self.toggle(next(iter(FAMILIES)))
        return until(observation, "settled checkbox values and Plotly trace/grid disagree")

    def settled(self, expected):
        state = self.state()
        return state if chart_matches(state, expected) else None

    def visible_text(self, text):
        return self.page.get_by_text(text, exact=True).filter(visible=True)

    def check_report(self):
        page = self.page
        heading = page.get_by_role("heading", name=REPORT["heading"], exact=True)
        require(heading.is_visible() and self.visible_text(REPORT["disclosure"]).is_visible(),
                "ML panel heading/disclosure")
        require(heading.evaluate("(e) => !e.closest('[data-testid=stExpander]')"),
                "ML panel is under an expander")
        unavailable = self.visible_text(REPORT["unavailable"]).is_visible()
        tables = page.get_by_role("table").filter(has_text="Balanced accuracy").filter(visible=True)
        if self.report is None:
            require(unavailable and tables.count() == 0, "negative ML panel leaked result values")
            self.check_no_results()
            return
        require(not unavailable and self.visible_text(REPORT_TITLE).is_visible() and
                tables.count() == 2, "accepted ML panel missing")
        for name, label in (("train", "Train"), ("validation", "Validation"), ("test", "Holdout test")):
            split = self.report["splits"][name]
            expected = (f"{label} · {split['startUtc'][:10]} to {split['endExclusiveUtc'][:10]} UTC "
                        f"(end exclusive) · {split['eligibleCount']} examples · "
                        f"{split['negativeCount']} no rise, {split['positiveCount']} rise")
            require(self.visible_text(expected).is_visible(), "ML split timing/support")
        for explanation in REPORT_EXPLANATIONS:
            require(self.visible_text(explanation).count() == 1, "ML method or sample explanation missing")
        for index, split_name in enumerate(("validation", "test")):
            table = tables.nth(index)
            headers = table.get_by_role("columnheader").all_inner_texts()
            require(tuple(headers[-9:]) == REPORT_COLUMNS and table.get_by_role("row").count() == 4,
                    "ML result table headings or inventory mismatch")
            for key, label in zip(REPORT["methods"], METHOD_LABELS):
                result = self.report["results"][split_name][key]
                row = table.get_by_role("row").filter(has=page.get_by_role("cell", name=label, exact=True))
                cells = row.get_by_role("cell").all_inner_texts()
                expected_cells = [label, result["accuracy"], result["balancedAccuracy"] or
                                  "Unavailable (one class)", result["logLoss"], result["brier"],
                                  *[str(result[key]) for key in ("tn", "fp", "fn", "tp")]]
                require(cells[-9:] == expected_cells and row.is_visible(), "ML rendered method row mismatch")
        test = self.report["results"]["test"]
        candidate_correct = test["logistic"]["tn"] + test["logistic"]["tp"]
        for key, label in zip(REPORT["methods"][1:], METHOD_LABELS[1:]):
            baseline_correct = test[key]["tn"] + test[key]["tp"]
            outcome = ("beats" if candidate_correct > baseline_correct else
                       "trails" if candidate_correct < baseline_correct else "ties")
            require(self.visible_text(f"Holdout accuracy: Logistic regression {outcome} the {label.lower()}.")
                    .count() == 1, "ML holdout comparison missing or wrong")

    def check_no_results(self):
        # The chart legitimately contains numeric axis and hover values
        # even when the report is unavailable.
        visible = self.page.locator("[data-testid=stMain]").evaluate("""main => {
            const walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
            const values = [];
            for (let node; (node = walker.nextNode());) {
                const parent = node.parentElement;
                if (parent.closest('.st-key-market_chart, script, style')) continue;
                const range = document.createRange();
                range.selectNode(node);
                if (range.getClientRects().length && getComputedStyle(parent).visibility === 'visible')
                    values.push(node.textContent.trim());
            }
            return values;
        }""")
        # Also detect split/support text, table labels and free-standing
        # values. An accepted reference supplies the aggregate counts that
        # could otherwise be indistinguishable from arbitrary integers.
        counts = set()
        if self.reference_report:
            for split in self.reference_report["splits"].values():
                counts.update(str(split[key]) for key in ("eligibleCount", "negativeCount", "positiveCount"))
            for methods in self.reference_report["results"].values():
                for result in methods.values():
                    counts.update(str(result[key]) for key in ("tn", "fp", "fn", "tp"))
        known = (*METHOD_LABELS, REPORT["experiment_id"], "Holdout accuracy:", "Unavailable (one class)")
        joined = " ".join(visible)
        require(not any(text in joined for text in known) and
                not re.search(r"(?<![\d.])\d+\.\d{6}(?!\d)|"
                              r"\b\d+ (?:examples|no rise|rise)\b|"
                              r"\b(?:accuracy|log loss|brier(?: score)?|TN|FP|FN|TP)\s*[:=]|"
                              r"\b(?:result|score|metric)\s*[:=]\s*[+-]?\d",
                              joined, re.IGNORECASE) and not counts.intersection(visible),
                "negative ML panel leaked result values")

    def check_liveness(self):
        check_http(self.base, "GET", "/_stcore/health", 200, None)
        return {"streamlit_health": 200}

    def align(self, case, members):
        expected = case["expected"]
        self.set_case(expected)
        return compare_csharp(self.state(values=True), expected, members[case["member"]])

    def check_interaction(self, case_id, directory):
        page = self.page
        self.set_case(chart_expectation("1h", "30D", 0 if case_id == "system-health" else 1))
        if case_id == "labels":
            require(self.visible_text("BTC-like Market Simulation — Synthetic Historical OHLCV").is_visible()
                    and "NOT REAL MARKET DATA" in self.state()["title"]
                    and page.get_by_text("Prices and activity units are illustrative", exact=False).is_visible(),
                    "synthetic labeling")
        elif case_id in ("keyboard", "focus"):
            for _ in range(50):
                page.keyboard.press("Tab")
                if self.toolbox.evaluate("(e) => e === document.activeElement"):
                    break
            else:
                raise ValueError("no native tab route to Technical Analysis")
            require(self.toolbox.evaluate("(e) => e.matches(':focus-visible')"), "toolbox focus invisible")
            page.keyboard.press("Enter")
            control = page.get_by_role("checkbox", name="SMA (20)", exact=True)
            control.wait_for()
            for _ in range(12):
                if control.evaluate("(e) => e === document.activeElement"):
                    break
                page.keyboard.press("Tab")
            else:
                raise ValueError("no native tab route to SMA")
            page.keyboard.press("Space")
            until(lambda: not control.is_checked() and self.settled(chart_expectation("1h", "30D", 0)),
                  "keyboard toggle did not change chart")
            self.check_controls(chart_expectation("1h", "30D", 0))
            page.keyboard.press("Escape")
            require(self.toolbox.evaluate("(e) => e === document.activeElement"), "popover focus not restored")
        elif case_id == "layout":
            for width in (1440, 540):
                page.set_viewport_size({"width": width, "height": 1000})
                self.toolbox.scroll_into_view_if_needed()
                require(self.toolbox.evaluate("(e) => e.getBoundingClientRect().right <= innerWidth"),
                        "toolbox clipped horizontally")
                self.toolbox.click()
                atr = page.get_by_role("checkbox", name="ATR (14)", exact=True)
                require(atr.is_visible() and atr.evaluate("(e) => e.getBoundingClientRect().right <= innerWidth"),
                        "popover not usable at viewport")
                page.keyboard.press("Escape")
                screenshot(page, directory / f"layout-{width}.jpg")
            page.set_viewport_size({"width": 1440, "height": 1000})
        elif case_id in ("hover", "utc", "modebar", "zoom", "pan"):
            if case_id == "utc":
                require(self.state()["axes"]["xaxis2"]["title"] == "Simulation time (UTC)",
                        "UTC axis label missing")
            self.plot.scroll_into_view_if_needed()
            target = self.plot.locator(".nsewdrag").first
            box = target.bounding_box()
            require(box and box["width"] > 40 and box["height"] > 40, "native plot drag area unavailable")
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(x, y)
            if case_id in ("hover", "utc"):
                # At full range adjacent hourly bars can be less than one
                # device pixel apart. Use native zoom before selecting them.
                before = self.state()["axes"]["xaxis"]["range"]
                self.plot.locator('[data-title="Zoom"]').click()
                self.drag(x, y)
                until(lambda: self.changed_range(before), "native hover zoom did not settle")
                hover = self.check_hover(case_id)
                self.plot.locator('[data-title="Reset axes"]').click()
                until(lambda: self.state()["axes"]["xaxis"]["range"] == before,
                      "hover reset did not restore viewport")
                return {"observed": case_id, "hover": hover, "liveness": self.check_liveness()}
            elif case_id == "modebar":
                for label in ("Zoom", "Pan", "Reset axes"):
                    require(self.plot.locator(f'[data-title="{label}"]').is_visible(), "modebar tool unavailable")
            else:
                mode = "Zoom" if case_id == "zoom" else "Pan"
                self.plot.locator(f'[data-title="{mode}"]').click()
                before = self.state()["axes"]["xaxis"]["range"]
                self.drag(x, y)
                after = until(lambda: self.changed_range(before), "native drag did not change x-axis range")
                span = lambda endpoints: (datetime.fromisoformat(endpoints[1]) -
                                          datetime.fromisoformat(endpoints[0])).total_seconds()
                require(span(after) < span(before) if case_id == "zoom" else
                        abs(span(after) - span(before)) < 1, "unexpected zoom/pan effect")
                self.plot.locator('[data-title="Reset axes"]').click()
                until(lambda: self.state()["axes"]["xaxis"]["range"] == before, "reset did not restore viewport")
        elif case_id == "volume":
            state = self.state()
            require(state["traces"][1]["yaxis"] == "y2" and
                    state["axes"]["yaxis2"]["title"] == "Volume" and
                    state["traces"][1]["x"] == state["traces"][0]["x"], "volume subplot alignment")
        elif case_id == "system-health":
            for label in ("System Health", "Market Research"):
                page.get_by_text(label, exact=True).filter(visible=True).first.click()
                if label == "System Health":
                    for message in ("Application interface: responding.",
                                    "Synthetic chart: available. The bundled synthetic dataset passed validation.",
                                    "Public data APIs: intentionally disabled."):
                        self.visible_text(message).wait_for()
                    self.plot.wait_for(state="hidden")
                    self.check_liveness()
            until(self.state, "chart did not return after System Health")
            self.set_case(chart_expectation("1h", "7D", 0))
        else:
            raise ValueError("unknown browser interaction")
        return {"observed": case_id, "liveness": self.check_liveness()}

    def drag(self, x, y):
        self.page.mouse.move(x - 40, y - 20)
        self.page.mouse.down()
        self.page.mouse.move(x + 40, y + 20, steps=12)
        self.page.mouse.up()

    def check_hover(self, case_id):
        observations = []
        grid = utc_grid(chart_expectation("1h", "30D", 1))
        for trace_name, next_label in (("OHLC", "Open:"), ("Volume", "Simulated activity:")):
            for offset in ((0, 1) if case_id == "utc" else (1,)):
                point = self.plot.evaluate("""(element, [name, offset]) => {
                    const trace = element._fullData.find(t => t.name === name);
                    const layout = element._fullLayout;
                    const x = layout['xaxis' + trace.xaxis.slice(1)];
                    const y = layout['yaxis' + trace.yaxis.slice(1)];
                    const index = Math.floor(trace.x.length / 2) + offset;
                    const rect = element.getBoundingClientRect();
                    return {x: rect.left + x._offset + x.d2p(trace.x[index]),
                            y: rect.top + y._offset + y._length / 2, index, utc: trace.x[index]};
                }""", [trace_name, offset])
                self.page.mouse.move(point["x"], point["y"])
                def selected_text():
                    observed = self.plot.evaluate("""(e, [name, utc]) => {
                        const point = (e._hoverdata || []).find(p => p.fullData?.name === name);
                        return point ? {index: point.pointNumber,
                            utcMatches: point.xaxis.d2l(point.x) === point.xaxis.d2l(utc),
                            text: e.querySelector('.hoverlayer').textContent} : null;
                    }""", [trace_name, point["utc"]])
                    return (observed["text"] if observed and observed["index"] == point["index"] and
                            observed["utcMatches"] and next_label in observed["text"] else None)

                text = until(selected_text, "native hover did not select the intended candle")
                if trace_name == "OHLC":
                    require(all(label in text for label in ("High:", "Low:", "Close:", "SMA (20):")),
                            "native price hover values missing")
                expected = normalized_utc(point["utc"])
                require(expected == grid[point["index"]], "hover target is outside the expected candle grid")
                stamp, rendering = self.hover_utc(text, next_label, expected)
                observations.append({"trace": trace_name, "utc": stamp,
                                     "rendering": rendering})
        return observations

    @staticmethod
    def hover_utc(text, next_label, expected):
        label = re.search(r"Simulation time \(UTC\):\s*"
                          r"([A-Za-z]{3} \d{1,2}, \d{4})(?:, (\d\d:\d\d))?\s*" +
                          re.escape(next_label), text)
        require(label, "hover UTC timestamp did not use the expected format")
        require(label[2] or expected.endswith("T00:00:00Z"), "non-midnight hover omitted the time")
        value = datetime.strptime(" ".join((label[1], label[2] or "00:00")), "%b %d, %Y %H:%M")
        stamp = utc_text(value)
        require(stamp == expected, "hover UTC disagrees with selected candle")
        return stamp, "date-and-time" if label[2] else "date-only"

    def changed_range(self, previous):
        current = self.state()["axes"]["xaxis"]["range"]
        return current if current != previous else None


@contextmanager
def visit(base, report, *, reference_report=None):
    loopback(base)
    with browser_page(base) as page:
        response = page.goto(base, wait_until="domcontentloaded")
        require(response and response.status == 200, "browser root did not load")
        chart = ChartBrowser(page, report, base=base, reference_report=reference_report)
        chart.plot.wait_for(state="visible", timeout=30000)
        yield chart


def acceptance_browser(args):
    directory = evidence_dir(args.evidence_dir)
    groups = ("matrix", "focused_transitions", "csharp_alignment", "browser_interactions")
    ledger = Ledger(directory, groups)
    completed_observations = False
    phase = "inputs"
    try:
        checkpoint(directory / "browser-phase.json", {"phase": phase, "status": "running"})
        bundle = Path(os.environ["AIQ_QUALIFICATION_BROWSER_INPUTS"])
        raw = read_bounded(bundle / "report.json", 262144)
        report = report_bytes(raw, read_bounded(bundle / "report.sha256", 65),
                              args.expected_report_sha256)
        members = decode(read_bounded(bundle / "members.json", 4194304))
        cases = make_plan()["cases"]
        phase = "native observations"
        checkpoint(directory / "browser-phase.json", {"phase": phase, "status": "running"})
        with visit(args.base_url, report) as chart:
            for group in ("matrix", "focused_transitions"):
                for case in cases[group]:
                    ledger.check(group, case["id"], chart.set_case, case)
            for case in cases["csharp_alignment"]:
                ledger.check("csharp_alignment", case["id"], chart.align, case, members)
            for case in cases["browser_interactions"]:
                ledger.check("browser_interactions", case["id"], chart.check_interaction,
                             case["id"], directory)
            chart.plot.scroll_into_view_if_needed()
            screenshot(chart.page, directory / "chart.jpg")
        checkpoint(directory / "browser-phase.json", {"phase": phase, "status": "passed"})
        completed_observations = True
    except BaseException as error:
        checkpoint(directory / "browser-phase.json",
                   {"phase": phase, "status": failure_status(error), "category": type(error).__name__})
        raise
    finally:
        complete = ledger.finish("browser.json", success_allowed=completed_observations)
    require(complete, "incomplete browser qualification")


def negative_control(owned, identity, fault, accepted, directory, reference_report):
    with owned.start(identity) as (container, base, _):
        check_http(base, "GET", "/_stcore/health", 200, None)
        if fault == "missing-report":
            docker("exec", "--user", "1000:1000", container, "python", "-I", "-c",
                   "import os,sys; sys.exit(os.path.lexists(sys.argv[1]))",
                   f"{REPORT_DIR}/ml-evaluation.json")
        else:
            raw = asset(container, f"{REPORT_DIR}/ml-evaluation.json", 262144)
            detached = asset(container, f"{REPORT_DIR}/ml-evaluation.sha256", 65)
            require(sha(raw) != accepted and detached == (accepted + "\n").encode("ascii"),
                    "negative image does not provide the corrupt-report control")
        with visit(base, None, reference_report=reference_report) as chart:
            for mask in (0, 1, 0):
                chart.set_case(chart_expectation("1h", "1D", mask))
            chart.visible_text(REPORT["unavailable"]).scroll_into_view_if_needed()
            screenshot(chart.page, directory / f"{fault}.jpg")
    return {"fault": fault, "image": identity["manifest"], "trace_observations": 3}


def assets_http(base):
    from html.parser import HTMLParser

    class Assets(HTMLParser):
        def __init__(self):
            super().__init__()
            self.paths = set()

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            path = attrs.get("src") if tag == "script" else attrs.get("href") if tag == "link" else None
            if path and path.startswith(("/static/", "./static/", "static/")):
                self.paths.add("/" + path.removeprefix("./").lstrip("/"))

    parser = Assets()
    root = http_request(base, "/", limit=131072)[2]
    parser.feed(root.decode())
    require(0 < len(parser.paths) <= 24, "expected bounded Streamlit asset inventory")
    for path in sorted(parser.paths):
        status, headers, _ = http_request(base, path, limit=8388608)
        require(status == 200 and "text/html" not in headers.get("content-type", ""),
                "referenced app asset unavailable")
    for prefix in ("/", "/static/", "/app/static/"):
        for name in ("ml-evaluation.json", "ml-evaluation.sha256", "_immutable_ml_evaluation/ml-evaluation.json",
                     "_immutable_chart_candidate/manifest.json", "_immutable_chart_candidate/1h-90D.json"):
            status, headers, raw = http_request(base, prefix + name, limit=131072)
            require(status in (403, 404) or
                    (status == 200 and "text/html" in headers.get("content-type", "") and raw == root),
                    "immutable source or report exposed as an asset")
    return {"assets": len(parser.paths), "private_asset_paths": 15}


def rate_http(owned, identity, case_id):
    path = "/api/v1/candles"
    with owned.start(identity) as (_, base, __):
        minute = case_id == "minute-rate-limit"
        allowed = 30 if minute else 2
        start = time.monotonic()
        for i in range(allowed):
            if minute:
                time.sleep(max(0, start + 0.60 * i - time.monotonic()))
            check_http(base, "GET", path, 503, "DATASET_NOT_READY")
        check_http(base, "GET", path, 429, "RATE_LIMITED")
        elapsed = time.monotonic() - start
        require(elapsed < (60 if minute else 1), "rate-limit observation escaped window")
        if case_id == "health-during-rate-limit":
            check_http(base, "GET", "/api/v1/health", 200, "OK")
            check_http(base, "GET", "/_stcore/health", 200, None)
        elif minute:
            # Expire the earliest admitted read without waiting for the entire window.
            time.sleep(max(0, start + 60.25 - time.monotonic()))
            check_http(base, "GET", path, 503, "DATASET_NOT_READY")
    return {"admitted": allowed, "throttled": 1}


def http_suite(ledger, owned, identity, base):
    for case in http_inventory():
        case_id = case["id"]
        if "method" in case:
            if case["path"] in ("/api/v1/status", "/api/v1/diagnostics", "/api/v1/dataset",
                                "/api/v1/candles", "/api/v1/indicators") or case["status"] in (400, 405):
                time.sleep(0.60)
            ledger.check("http", case_id, check_http, base, case["method"], case["path"],
                         case["status"], case["code"])
        elif case_id == "asset-boundary":
            ledger.check("http", case_id, assets_http, base)
        else:
            ledger.check("http", case_id, rate_http, owned, identity, case_id)


def timing_sample(base, record=lambda **update: None):
    # Navigation starts after app readiness and browser launch. Routing
    # disables HTTP caching in both phases. Warm reload reuses the context
    # and already-running app.
    record(phase="browser launch", status="running")
    try:
        with browser_page(base) as page:
            samples = []
            for phase, navigate in (("cold", page.goto), ("warm", page.reload)):
                record(phase=phase, status="running")
                start = time.monotonic()
                response = (navigate(base, wait_until="domcontentloaded") if phase == "cold" else
                            navigate(wait_until="domcontentloaded"))
                require(response and response.status == 200, "timing root failed")
                chart = ChartBrowser(page, None)
                expected = chart_expectation("1h", "30D", 0)
                until(lambda: chart.settled(expected), "timing chart did not settle", 30)
                samples.append(time.monotonic() - start)
                record(**{phase + "_seconds": samples[-1]})
        record(status="passed")
        return samples
    except BaseException as error:
        record(status=failure_status(error), category=type(error).__name__)
        raise


def timing_suite(owned, candidate, baseline, config, directory):
    count, concurrency = config["samples"], config["concurrency"]
    lock = Lock()
    path = directory / "timing.json"
    evidence = {"status": "running", **config,
                "measurement": "First navigation after app readiness and browser launch, then same-context "
                               "reload on the running app. Request routing disables HTTP caching.",
                "images": {"baseline": baseline["manifest"], "candidate": candidate["manifest"]},
                "batches": []}

    def record_sample(sample, **update):
        with lock:
            sample.update(update)
            checkpoint(path, evidence)

    try:
        results = {}
        for label, identity in (("baseline", baseline), ("candidate", candidate)):
            samples = []
            for index in range(count // concurrency):
                batch = {"image": label, "batch": index + 1, "status": "running",
                         "phase": "app startup",
                         "samples": [{"slot": slot + 1, "status": "unattempted"} for slot in range(concurrency)]}
                evidence["batches"].append(batch)
                checkpoint(path, evidence)
                try:
                    with owned.start(identity) as (container, base, startup):
                        batch.update(phase="navigation", startup_seconds=startup,
                                     resources_before=cgroup_limits(process_probe(container)))
                        checkpoint(path, evidence)
                        with ThreadPoolExecutor(max_workers=concurrency) as pool:
                            samples.extend(pool.map(
                                lambda sample: timing_sample(base, lambda **update: record_sample(sample, **update)),
                                batch["samples"]))
                        batch.update(phase="resource recheck",
                                     resources_after=cgroup_limits(process_probe(container)))
                        checkpoint(path, evidence)
                    batch["status"] = "passed"
                except BaseException as error:
                    batch.update(status=failure_status(error), category=type(error).__name__)
                    raise
                finally:
                    checkpoint(path, evidence)
            results[label] = {name: sorted(sample[i] for sample in samples)[math.ceil(count * 0.95) - 1]
                              for i, name in enumerate(("cold", "warm"))}
        thresholds = {name: max(3, 1.2 * value) for name, value in results["baseline"].items()}
        evidence.update(p95_seconds=results, threshold_seconds=thresholds)
        require(all(value <= thresholds[name] for name, value in results["candidate"].items()),
                "cold or warm p95 exceeded approved relative budget")
        evidence["status"] = "passed"
    except BaseException as error:
        evidence.update(status=failure_status(error), category=type(error).__name__)
        raise
    finally:
        checkpoint(path, evidence)
    return {"samples": count, "concurrency": concurrency, "p95_seconds": results,
            "threshold_seconds": thresholds}


REGRESSION_COMMANDS = {
    "application": ("dotnet", "test", "tests/AIQuantTradingResearch.Application.Tests",
                    "--no-build", "--no-restore", "--filter", "FullyQualifiedName~TechnicalIndicatorCalculatorTests"),
    "infrastructure": ("dotnet", "test", "tests/AIQuantTradingResearch.Infrastructure.Tests",
                       "--no-build", "--no-restore", "--filter",
                       "FullyQualifiedName~ImmutableSyntheticChartHandoffTests|FullyQualifiedName~LocalSyntheticChart"),
    "python-offline": ("python", "-m", "unittest",
                       "python.evaluation.test_synthetic_ml_evaluation",
                       "python.presentation.test_ml_evaluation"),
    "python-image": ("python", "-m", "unittest", "test_immutable_synthetic_chart",
                     "test_local_synthetic_chart", "test_public_preview_api", "test_public_preview_shell"),
}


def regression_counts(case_id, raw):
    if case_id in ("application", "infrastructure"):
        matches = re.findall(rb"Failed:\s*(\d+),\s*Passed:\s*(\d+),\s*Skipped:\s*(\d+),\s*Total:\s*(\d+)", raw)
        require(matches, "missing dotnet test summary")
        failed, passed, skipped, total = (sum(map(int, column)) for column in zip(*matches))
        require(total == failed + passed + skipped, "inconsistent dotnet counters")
    else:
        ran = re.findall(rb"(?m)^Ran (\d+) tests? in [0-9.]+s\r?$", raw)
        summary = re.findall(rb"(?m)^(OK|FAILED)(?: \(([a-z0-9=, ]+)\))?\r?$", raw)
        require(len(ran) == len(summary) == 1, "missing or ambiguous unittest test summary")
        total = int(ran[0])
        outcome, details = summary[0]
        parts = details.split(b", ") if details else []
        require(all(re.fullmatch(rb"(?:failures|errors|skipped|expected failures|unexpected successes)=\d+", part)
                    for part in parts), "malformed unittest test summary")
        stats = dict(part.split(b"=") for part in parts)
        require(len(parts) == len(stats), "duplicate unittest test counters")
        skipped = int(stats.get(b"skipped", 0))
        failed = sum(int(value) for key, value in stats.items() if key != b"skipped")
        passed = total - failed - skipped
        require(passed >= 0 and (outcome == b"OK" or failed > 0), "inconsistent unittest test counters")
    return {"executed": total, "passed": passed, "failed": failed, "skipped": skipped}


def regression(owned, case_id, identity, expected_tests, directory):
    require(type(expected_tests) is int and expected_tests > 0, "approved regression test count required")
    invocation = REGRESSION_COMMANDS[case_id]
    workdir = "/app/python/presentation" if case_id == "python-image" else (
        "/src" if case_id in ("application", "infrastructure") else "/app")
    name = f"aiq-qualify-{uuid4().hex}"
    owned.names[name] = None
    # Fixed commands only, no restore/build, no network and no holdout CLI.
    args = ["docker", "run", "--pull", "never", "--network", "none",
            "--name", name, "--label", f"aiq.qualify={owned.label}", "--platform", "linux/amd64",
            "--workdir", workdir, "--entrypoint", "/bin/sh", "--log-driver", "none",
            identity["config"], "-c", 'exec "$@" 2>&1', "qualification-test", *invocation]
    path = directory / f"{case_id}.json"
    result = {"image_config": identity["config"], "argv": list(invocation),
              "expected_tests": expected_tests, "status": "running", "exit": None}

    def record_exit(exit_code, raw, outcome, category):
        # Only counters and fixed categories are extracted. Raw test output
        # can contain payloads, host paths and environment details.
        result.update(exit=exit_code, command_outcome=outcome, command_category=category,
                      captured_bytes=len(raw),
                      diagnostic_markers={name: len(re.findall(pattern, raw, re.MULTILINE))
                                          for name, pattern in (
                                              ("unittest_failures", rb"^FAIL: "),
                                              ("unittest_errors", rb"^ERROR: "),
                                              ("dotnet_failures", rb"^\s*Failed "),
                                              ("tracebacks", rb"^Traceback \(most recent call last\):"))})
        checkpoint(path, result)

    try:
        checkpoint(path, result)
        exit_code, raw = command(args, limit=1048576, timeout=180, check=False, on_exit=record_exit)
        counts = regression_counts(case_id, raw)
        result["counts"] = counts
        require(exit_code == 0 and counts["passed"] == expected_tests and counts["skipped"] == 0 and
                counts["failed"] == 0, "regression failure or incomplete underlying test coverage")
        result["status"] = "passed"
        return result
    except BaseException as error:
        result.update(status=failure_status(error), category=type(error).__name__,
                      reason=str(error)[:200] if type(error) is ValueError else None)
        raise
    finally:
        try:
            checkpoint(path, result)
        finally:
            owned.remove(name)


CONFIG_HELP = """The shell runtime requires AIQ_QUALIFICATION_CONFIG pointing to owner-approved JSON:
  approval: owner execution approval comment URL, recorded as operator-supplied
    provenance; its shape is checked here. Verify the actual grant and the
    accepted digest records before invoking the harness.
  candidate: OCI inputs (image and platform manifest digest supplied by CLI)
  baseline: OCI inputs
  controls: missing-report and corrupt-report OCI inputs
  regressions: application, infrastructure, python-offline and python-image
    objects with an 'oci' descriptor and positive 'expected_tests'
  timing: samples, concurrency, selection (1h-30D)
OCI inputs are image (local image ref), source (full revision), index,
manifest and config (paths to raw OCI JSON), index_digest and manifest_digest.
The owner must approve the external configuration, exact images and digests,
tools, regression counts, timing baseline, workload, sample count, concurrency
and measurement protocol before execution. Cold navigation begins after app
readiness and browser launch. Warm reload reuses the same context and running
app. Request routing disables HTTP caching in both phases.
The Python runtime consumes private verified report/chart inputs staged by the
shell runtime. External input files must be bounded regular files.
"""


def config_object(value, required, optional=()):
    require(isinstance(value, dict) and set(required) <= value.keys() <= set(required) | set(optional),
            "qualification configuration has missing or unexpected fields")


def config_text(value, limit):
    return isinstance(value, str) and 0 < len(value) <= limit and value.strip() == value and not any(
        ord(char) < 32 or ord(char) == 127 for char in value)


def config_image(value, *, candidate=False):
    cli_fields = ("image", "manifest_digest")
    common = ("source", "index", "manifest", "config", "index_digest")
    config_object(value, common if candidate else (*common, *cli_fields), cli_fields if candidate else ())
    require(all(config_text(value[key], 4096) for key in ("index", "manifest", "config")) and
            config_text(value["source"], 40) and re.fullmatch(r"[0-9a-f]{40}", value["source"]) and
            all(config_text(value[key], 71) and re.fullmatch(DIGEST, value[key])
                for key in ("index_digest", "manifest_digest") if key in value) and
            ("image" not in value or (config_text(value["image"], 1024) and
                                      not value["image"].startswith("-") and
                                      not any(char.isspace() for char in value["image"]))),
            "invalid OCI configuration")


def read_config(args):
    value = os.environ.get("AIQ_QUALIFICATION_CONFIG")
    require(value, "missing owner-approved AIQ_QUALIFICATION_CONFIG")
    config = decode(read_bounded(value, 32768))
    config_object(config, ("approval", "candidate", "baseline", "controls", "regressions", "timing"))
    require(config_text(config["approval"], 512) and
            re.fullmatch(r"https://github\.com/samuel-santos-engineer/AIQuantTradingResearch/"
                         r"(?:issues|pull)/\d+/?#issuecomment-\d+", config["approval"]),
            "candidate execution approval comment URL required")
    config_image(config["candidate"], candidate=True)
    require(config["candidate"].get("image", args.image) == args.image and
            config["candidate"].get("manifest_digest", args.expected_image_digest) == args.expected_image_digest,
            "candidate configuration disagrees with CLI identity")
    config_image(config["baseline"])
    config_object(config["controls"], ("missing-report", "corrupt-report"))
    for spec in config["controls"].values():
        config_image(spec)
    config_object(config["regressions"], REGRESSION_COMMANDS)
    for spec in config["regressions"].values():
        config_object(spec, ("oci", "expected_tests"))
        config_image(spec["oci"])
        require(type(spec["expected_tests"]) is int and spec["expected_tests"] > 0,
                "approved regression counts required")
    config_object(config["timing"], ("samples", "concurrency", "selection"))
    count, concurrency = config["timing"]["samples"], config["timing"]["concurrency"]
    require(type(count) is int and type(concurrency) is int and
            1 <= concurrency <= min(count, 8) and count <= 100 and count % concurrency == 0 and
            config["timing"]["selection"] == "1h-30D", "approved timing configuration required")
    return config


def verify_inputs(config, args):
    candidate = verify_image({**config["candidate"], "image": args.image}, args.expected_image_digest)
    baseline = verify_image(config["baseline"])
    controls = {fault: verify_image(spec) for fault, spec in config["controls"].items()}
    regressions = {name: verify_image(spec["oci"]) for name, spec in config["regressions"].items()}
    require(len({candidate["config"], baseline["config"],
                 *(item["config"] for item in controls.values())}) == 4,
            "candidate, baseline and control images must be distinct")
    require(all(control["source"] == candidate["source"] for control in controls.values())
            and all(identity["source"] == candidate["source"] for identity in regressions.values()),
            "control and regression sources must match integrated candidate")
    return candidate, baseline, controls, regressions


def browser_child(base, expected, report, detached, members, directory, ledger):
    with tempfile.TemporaryDirectory(prefix="aiq-qualification-inputs-") as scratch:
        root = Path(scratch)
        (root / "report.json").write_bytes(report)
        (root / "report.sha256").write_bytes(detached)
        write_json(root / "members.json", members)
        # Run the frozen browser entry point with private verified inputs. Local
        # execution shares the lifecycle so signals unwind browser and containers.
        previous = os.environ.get("AIQ_QUALIFICATION_BROWSER_INPUTS")
        os.environ["AIQ_QUALIFICATION_BROWSER_INPUTS"] = scratch
        child_dir = directory / "browser"
        try:
            args = parse_cli(["--base-url", base, "--expected-report-sha256", expected,
                              "--evidence-dir", str(child_dir)], local=False)
            acceptance_browser(args)
        finally:
            if previous is None:
                del os.environ["AIQ_QUALIFICATION_BROWSER_INPUTS"]
            else:
                os.environ["AIQ_QUALIFICATION_BROWSER_INPUTS"] = previous
            result = child_dir / "browser.json"
            if result.exists():
                records = decode(read_bounded(result, 1048576))["cases"]
                for record in records:
                    group, case_id = record["group"], record["id"]
                    require(case_id in ledger.groups[group] and case_id not in ledger.records,
                            "unexpected browser outcome ID")
                    ledger.records[case_id] = record
                    ledger.journal(record)
    require(not root.exists(), "private browser inputs remain")


def accepted_assets(container, expected):
    report = asset(container, f"{REPORT_DIR}/ml-evaluation.json", 262144)
    detached = asset(container, f"{REPORT_DIR}/ml-evaluation.sha256", 65)
    report_bytes(report, detached, expected)
    return report, detached, chart_members(container)


def run_local(args):
    directory = evidence_dir(args.evidence_dir)
    ledger = Ledger(directory, EXPECTED_COUNTS)
    owned = OwnedContainers()
    failure = None
    try:
        def identity_inputs():
            config = read_config(args)
            local_docker()
            executable = browser_tool()
            require(shutil.which("ss"), "ss is required for listener verification")
            version = command([executable, "--version"], limit=512)[1].decode().strip()
            identities = verify_inputs(config, args)
            return config, version, identities

        def identity_evidence(result):
            config, version, (candidate, baseline, controls, regressions) = result
            return {"candidate": candidate, "baseline": baseline, "controls": controls,
                    "regressions": regressions, "operator_approval_reference": config["approval"],
                    "browser": version}

        config, _, (candidate, baseline, controls, regressions) = ledger.check(
            "runtime", "identity", identity_inputs, summarize=identity_evidence)
        container, base, startup = ledger.check("runtime", "startup", start_candidate, owned, candidate,
                                               summarize=lambda result: {"startup_seconds": result[2]})

        def serving_process():
            probe = process_probe(container)
            process_limits(probe)
            return probe

        probe = ledger.check("runtime", "identity-drop", serving_process, summarize=process_limits)
        before = ledger.check("runtime", "cgroups", cgroup_limits, probe)
        ledger.check("runtime", "mounts", mount_limits, probe)
        resources_path = directory / "runtime-resources.json"
        resources = {"startup_seconds": startup, "before": before, "recheck": "unattempted"}
        checkpoint(resources_path, resources)
        assets = ledger.check("runtime", "assets", accepted_assets, container, args.expected_report_sha256,
                              summarize=lambda _: {"report_sha256": args.expected_report_sha256,
                                                   "chart_manifest_sha256": MANIFEST_PIN})
        http_suite(ledger, owned, candidate, base)
        browser_child(base, args.expected_report_sha256, *assets, directory, ledger)
        reference = decode(assets[0])
        for fault, identity in controls.items():
            ledger.check("negative_controls", fault, negative_control, owned, identity,
                         fault, args.expected_report_sha256, directory, reference)
        for name, identity in regressions.items():
            ledger.check("regressions", name, regression, owned, name, identity,
                         config["regressions"][name]["expected_tests"], directory)
        ledger.check("runtime", "timing", timing_suite, owned, candidate, baseline,
                     config["timing"], directory)
        resources["recheck"] = "running"
        checkpoint(resources_path, resources)
        try:
            final_probe = serving_process()
            mount_limits(final_probe)
            resources.update(after=cgroup_limits(final_probe), recheck="passed")
        except BaseException as error:
            resources.update(recheck=failure_status(error), category=type(error).__name__)
            raise
        finally:
            checkpoint(resources_path, resources)
    except BaseException as error:
        failure = error
    finally:
        try:
            ledger.check("runtime", "cleanup", owned.cleanup)
        except BaseException as cleanup_error:
            if failure is None:
                failure = cleanup_error
        if failure:
            # Keep evidence bounded and avoid copying tool errors, environment,
            # host paths, or potentially sensitive application content.
            write_json(directory / "failure.json", {"category": type(failure).__name__,
                       "reason": str(failure)[:200] if type(failure) is ValueError else None})
        complete = ledger.finish("qualification.json", success_allowed=failure is None)
    if failure:
        raise failure
    require(complete, "incomplete qualification")
    print("PASS: all 860 qualification outcomes observed")
    return 0


def start_candidate(owned, identity):
    with owned.start(identity, keep=True) as result:
        return result


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f"duplicate option {option_string}")
        setattr(namespace, self.dest, True if self.nargs == 0 else values)


def parse_cli(argv, *, local):
    parser = argparse.ArgumentParser(description=__doc__, epilog=CONFIG_HELP,
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     allow_abbrev=False)
    parser.add_argument("--dry-run", action=Once, nargs=0)
    parser.add_argument("--expected-report-sha256", action=Once)
    parser.add_argument("--evidence-dir", action=Once)
    if local:
        parser.add_argument("--image", action=Once)
        parser.add_argument("--expected-image-digest", action=Once)
    else:
        parser.add_argument("--base-url", action=Once)
    if any(arg in ("-h", "--help") for arg in argv) and len(argv) != 1:
        parser.error("help takes no other options")
    args = parser.parse_args(argv)
    values = [value for key, value in vars(args).items() if key != "dry_run"]
    if args.dry_run:
        if any(value is not None for value in values):
            parser.error("--dry-run takes no runtime arguments")
    elif not all(values) or not re.fullmatch(HEX, args.expected_report_sha256):
        parser.error("runtime requires every option and a lowercase 64-hex report digest")
    elif local and (not re.fullmatch(DIGEST, args.expected_image_digest) or args.image.startswith("-")):
        parser.error("invalid image or sha256: platform manifest digest")
    elif not local:
        try:
            loopback(args.base_url)
        except ValueError:
            parser.error("base URL must be an explicit HTTP origin on 127.0.0.1")
    return args


def main():
    argv = sys.argv[1:]
    local = argv[:1] == ["--local-runner"]
    args = parse_cli(argv[1:] if local else argv, local=local)
    if args.dry_run:
        print(json.dumps(make_plan(), sort_keys=True, separators=(",", ":")))
        return 0

    def interrupted(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    try:
        if local:
            return run_local(args)
        acceptance_browser(args)
        return 0
    except (OSError, ValueError, KeyError, RuntimeError, KeyboardInterrupt) as error:
        message = str(error)[:200] if type(error) is ValueError else type(error).__name__
        print(f"BLOCKED/FAILED: {message}", file=sys.stderr)
        return 3
    except Exception as error:
        print(f"BLOCKED/FAILED: {type(error).__name__}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
