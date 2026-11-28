"""Enumerate the independently checkable WP04-A qualification plan.

The dry CLI reads no report, starts no browser, and contacts no application.
Runtime forms are reserved for #487. A future runner must attach evidence to
each observed case before marking it passed.
"""

import argparse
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
            "design": "Native Linux Chromium/CDP. Existing CDP use is documented in repository history; "
                      "approved reusable automation and usable browser observations require confirmation.",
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
            "Image/browser execution requires separate authority and implementation of the runtime runner.",
        ],
        "cases": cases,
    }


def validate_inventory(cases):
    if {name: len(group) for name, group in cases.items()} != EXPECTED_COUNTS:
        raise ValueError("qualification group counts changed")
    for name, group in cases.items():
        if len({case["id"] for case in group}) != len(group):
            raise ValueError(f"duplicate case IDs in {name}")
    expected = set(product(INTERVALS, RANGES, product((False, True), repeat=6)))
    observed = {
        (case["interval"], case["range"], tuple(case["toggles"].values()))
        for case in cases["matrix"]
    }
    if observed != expected:
        raise ValueError("matrix does not cover every selector and toggle combination")
    for initial, enabled, final in zip(
        cases["focused_transitions"][::3],
        cases["focused_transitions"][1::3],
        cases["focused_transitions"][2::3],
    ):
        if (any(initial["toggles"].values()) or any(final["toggles"].values())
                or enabled["visible_traces"] != ["OHLC", "Volume", *FAMILIES[enabled["family"]]]):
            raise ValueError("invalid off/on/off sequence")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--base-url")
    parser.add_argument("--expected-report-sha256")
    parser.add_argument("--evidence-dir")
    args = parser.parse_args()
    runtime_args = (args.base_url, args.expected_report_sha256, args.evidence_dir)
    if args.dry_run:
        if any(value is not None for value in runtime_args):
            parser.error("--dry-run takes no runtime arguments")
        print(json.dumps(make_plan(), sort_keys=True, separators=(",", ":")))
        return 0
    if not all(runtime_args) or not re.fullmatch(r"[0-9a-f]{64}", args.expected_report_sha256):
        parser.error("runtime form requires --base-url, --expected-report-sha256 and --evidence-dir")
    parser.exit(3, "BLOCKED: native browser execution awaits #487 and approved tooling.\n")


if __name__ == "__main__":
    raise SystemExit(main())
