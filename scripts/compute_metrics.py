#!/usr/bin/env python3
"""Read chat_requests.jsonl and print success/error/latency metrics."""

import argparse
import json
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_LOG = Path(__file__).parent.parent / "backend" / "logs" / "chat_requests.jsonl"


def load_entries(log_file: Path, days: int | None) -> list[dict]:
    if not log_file.exists():
        print(f"Log file not found: {log_file}", file=sys.stderr)
        return []

    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=days) if days is not None else None
    )
    entries = []
    with log_file.open() as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                print(f"Skipping malformed line {lineno}", file=sys.stderr)
                continue
            if cutoff is not None:
                try:
                    ts = datetime.fromisoformat(entry["timestamp"])
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                    if ts < cutoff:
                        continue
                except (KeyError, ValueError):
                    pass
            entries.append(entry)
    return entries


def print_summary(entries: list[dict], label: str = "All time") -> None:
    total = len(entries)
    if total == 0:
        print(f"No entries ({label}).")
        return

    outcomes = [e.get("outcome", "unknown") for e in entries]
    success_count = outcomes.count("success")
    error_count = outcomes.count("error")
    timeout_count = outcomes.count("timeout")

    success_durations = [
        e["duration_ms"]
        for e in entries
        if e.get("outcome") == "success" and "duration_ms" in e
    ]

    print(f"\n{'─' * 40}")
    print(f"  {label}")
    print(f"{'─' * 40}")
    print(f"  Total requests   : {total}")
    print(f"  Success          : {success_count}  ({success_count / total * 100:.1f}%)")
    print(f"  Error            : {error_count}  ({error_count / total * 100:.1f}%)")
    print(f"  Timeout          : {timeout_count}  ({timeout_count / total * 100:.1f}%)")

    if success_durations:
        avg = statistics.mean(success_durations)
        sorted_d = sorted(success_durations)
        n = len(sorted_d)
        p50 = sorted_d[int(n * 0.50)]
        p95 = sorted_d[min(int(n * 0.95), n - 1)]
        print(f"\n  Latency (success requests only, ms):")
        print(f"    avg  : {avg:,.1f}")
        print(f"    p50  : {p50:,.1f}")
        print(f"    p95  : {p95:,.1f}")
    else:
        print("\n  No successful requests to compute latency.")
    print(f"{'─' * 40}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute metrics from chat_requests.jsonl")
    parser.add_argument(
        "--days", type=int, default=None, metavar="N",
        help="Filter to the last N days (default: all time)",
    )
    parser.add_argument(
        "--file", type=Path, default=DEFAULT_LOG, metavar="PATH",
        help=f"Path to the JSONL log file (default: {DEFAULT_LOG})",
    )
    args = parser.parse_args()

    entries = load_entries(args.file, args.days)
    label = f"Last {args.days} day(s)" if args.days is not None else "All time"
    print_summary(entries, label)


if __name__ == "__main__":
    main()
