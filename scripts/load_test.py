#!/usr/bin/env python3
"""
Load test for /api/v1/chat/stream.

Usage:
    DISTROIQ_TEST_JWT=<token> python scripts/load_test.py \
        [--url https://distroiq.onrender.com] \
        [--n 30] \
        [--out scripts/load_test_results.jsonl] \
        [--verbose]

Requires: httpx  (pip install httpx)
"""

import argparse
import asyncio
import itertools
import json
import os
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

try:
    import httpx
except ImportError:
    print("httpx is required. Install it with: pip install httpx", file=sys.stderr)
    sys.exit(1)

QUERIES = [
    "Which SKUs are critically low right now?",
    "Which customers haven't reordered in 60 days?",
    "Draft a reorder email to our supplier for SKU MO-7",
    "Which warehouses are above 85% capacity?",
    "Show me all open orders with a ship date in the next 48 hours",
]

REQUEST_TIMEOUT = 90.0


async def run_one(
    base_url: str,
    jwt: str,
    message: str,
    request_id: str,
    verbose: bool = False,
) -> dict:
    url = f"{base_url}/api/v1/chat/stream"
    headers = {"Authorization": f"Bearer {jwt}"}
    start = time.monotonic()
    outcome = "pending"  # resolved to success/error/timeout below
    error_message: str | None = None

    try:
        async with httpx.AsyncClient() as client:
            async with client.stream(
                "GET",
                url,
                params={"message": message},
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            ) as response:
                if response.status_code != 200:
                    error_message = f"HTTP {response.status_code}"
                    outcome = "error"
                    if verbose:
                        print(f"\n    → [http-error] {error_message}")
                else:
                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        try:
                            data = json.loads(line[6:].strip())
                        except json.JSONDecodeError:
                            if verbose:
                                print(f"\n    → [unparseable] {line[:80]}")
                            continue
                        event_type = data.get("type")
                        if event_type == "delta":
                            if verbose:
                                snippet = str(data.get("content", ""))[:60].replace("\n", "\\n")
                                print(f"\n    → [delta] {snippet}", end="", flush=True)
                        elif event_type == "error":
                            outcome = "error"
                            error_message = data.get("message") or ""
                            if verbose:
                                print(f"\n    → [error] {error_message}")
                        elif event_type == "done":
                            if outcome != "error":
                                outcome = "success"
                            if verbose:
                                print(f"\n    → [done]")
                        elif verbose:
                            print(f"\n    → [{event_type}] {str(data)[:60]}")
    except httpx.TimeoutException:
        outcome = "timeout"
        error_message = f"client timeout after {REQUEST_TIMEOUT:.0f}s"
        if verbose:
            print(f"\n    → [client-timeout] {error_message}")
    except Exception as exc:
        outcome = "error"
        error_message = str(exc)
        if verbose:
            print(f"\n    → [exception] {error_message}")

    # Stream ended without a done event (connection dropped, no events, etc.)
    if outcome == "pending":
        outcome = "error"
        error_message = error_message or "stream closed without a done event"

    if outcome == "error" and error_message and (
        "timeout" in error_message.lower() or "timed out" in error_message.lower()
    ):
        outcome = "timeout"

    duration_ms = (time.monotonic() - start) * 1000
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id,
        "duration_ms": round(duration_ms, 2),
        "outcome": outcome,
        **({"error_message": error_message} if error_message is not None else {}),
    }


def print_summary(entries: list[dict], label: str = "This run") -> None:
    total = len(entries)
    if total == 0:
        print("No results to summarize.")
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
        import statistics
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


async def main() -> None:
    parser = argparse.ArgumentParser(description="Load test for /api/v1/chat/stream")
    parser.add_argument(
        "--url", default="https://distroiq.onrender.com",
        help="Backend base URL (default: https://distroiq.onrender.com)",
    )
    parser.add_argument(
        "--n", type=int, default=30, metavar="N",
        help="Number of requests to send (default: 30)",
    )
    parser.add_argument(
        "--out", type=Path,
        default=Path(__file__).parent / "load_test_results.jsonl",
        help="Output JSONL file (default: scripts/load_test_results.jsonl)",
    )
    parser.add_argument(
        "--verbose", action="store_true",
        help="Print each SSE event as it arrives (useful for diagnosing errors)",
    )
    args = parser.parse_args()

    jwt = os.environ.get("DISTROIQ_TEST_JWT")
    if not jwt:
        print(
            "Error: DISTROIQ_TEST_JWT environment variable is not set.\n"
            "Export a valid Supabase JWT before running:\n"
            "  export DISTROIQ_TEST_JWT=<your-token>",
            file=sys.stderr,
        )
        sys.exit(1)

    base_url = args.url.rstrip("/")
    print(f"Target : {base_url}/api/v1/chat/stream")
    print(f"Sending: {args.n} request(s)")
    print(f"Output : {args.out}\n")

    query_cycle = itertools.cycle(QUERIES)
    results: list[dict] = []

    for i in range(args.n):
        query = next(query_cycle)
        request_id = str(uuid4())
        short_q = query[:50] + ("…" if len(query) > 50 else "")
        print(f"  [{i + 1:>3}/{args.n}] {short_q}", end="", flush=True)

        entry = await run_one(base_url, jwt, query, request_id, verbose=args.verbose)
        results.append(entry)

        status_icon = {"success": "✓", "error": "✗", "timeout": "⏱"}.get(
            entry["outcome"], "?"
        )
        print(f"  {status_icon}  {entry['duration_ms']:,.0f} ms")

        if i < args.n - 1:
            delay = random.uniform(0.5, 2.0)
            await asyncio.sleep(delay)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("a") as f:
        for entry in results:
            f.write(json.dumps(entry) + "\n")

    print(f"\nResults appended to: {args.out}")
    print_summary(results, label=f"Load test — {args.n} requests")


if __name__ == "__main__":
    asyncio.run(main())
