#!/usr/bin/env python3
"""Per-task and per-harness effort for a harness matrix run.

Parallel rows share their endpoint, so wall time says more about the load than
about the harness. The effort a harness spends is counted instead: model
requests (through the proxy log of open-weight rows), tool calls (from each
harness's own event stream) and tokens.

Usage: scripts/harness_metrics.py OUTPUT_DIR [--tasks]
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

NON_TOOL_CODEX_ITEMS = {"agent_message", "reasoning", "error"}


def archive_files(archive: Path) -> dict[str, bytes]:
    """stages/* members of a row archive (zstd tar), read without unpacking."""
    listing = subprocess.run(["tar", "--zstd", "-tf", str(archive)], capture_output=True, text=True, check=False).stdout.split()
    wanted = [name for name in listing if name.startswith("stages/") and not name.endswith("/")]
    files = {}
    for name in wanted:
        files[name] = subprocess.run(["tar", "--zstd", "-xOf", str(archive), name], capture_output=True, check=False).stdout
    return files


def json_lines(data: bytes):
    for line in io.StringIO(data.decode("utf-8", "replace")):
        line = line.strip()
        if line.startswith("{"):
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def tool_calls(agent: str, stdout: bytes, trajectory: bytes | None) -> int:
    events = list(json_lines(stdout))
    if agent == "hackl":
        return sum(1 for e in events if e.get("type") == "tool_result")
    if agent == "pi":
        return sum(1 for e in events if e.get("type") == "tool_execution_end")
    if agent == "opencode":
        return sum(1 for e in events if e.get("type") == "tool_use")
    if agent == "codex":
        return sum(1 for e in events if e.get("type") == "item.completed"
                   and (e.get("item") or {}).get("type") not in NON_TOOL_CODEX_ITEMS)
    if agent == "mini" and trajectory:
        try:
            messages = json.loads(trajectory).get("messages", [])
        except json.JSONDecodeError:
            return 0
        # Each assistant message carries one bash action; the last one submits.
        return max(0, sum(1 for m in messages if m.get("role") == "assistant") - 1)
    return 0


def proxy_usage(protocol: bytes) -> tuple[int, int, int]:
    requests = prompt = completion = 0
    for record in json_lines(protocol):
        if record.get("type") == "request_start":
            requests += 1
        elif record.get("type") == "success":
            usage = (record.get("response") or {}).get("usage") or {}
            prompt += int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
            completion += int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
    return requests, prompt, completion


def codex_usage(stdout: bytes) -> tuple[int, int, int]:
    turns = prompt = completion = 0
    for event in json_lines(stdout):
        if event.get("type") == "turn.completed":
            turns += 1
            usage = event.get("usage") or {}
            prompt += int(usage.get("input_tokens") or 0)
            completion += int(usage.get("output_tokens") or 0)
    return turns, prompt, completion


def task_metrics(result: dict, archive: Path) -> dict:
    files = archive_files(archive) if archive.exists() else {}
    agent = result.get("agent", "")
    totals = {"requests": 0, "tool_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
    for stage in result.get("stage_results") or []:
        prefix = f"stages/stage-{stage['stage']}/"
        stdout = files.get(prefix + "stdout.log", b"")
        protocol = files.get(prefix + "protocol.jsonl")
        totals["tool_calls"] += tool_calls(agent, stdout, files.get(prefix + "trajectory.json"))
        # Codex reports its own usage; its protocol log is not the proxy's.
        requests, prompt, completion = codex_usage(stdout) if agent == "codex" else proxy_usage(protocol) if protocol else (0, 0, 0)
        totals["requests"] += requests
        totals["prompt_tokens"] += prompt
        totals["completion_tokens"] += completion
    return {
        "task": result["task_id"],
        "row": result["row_name"],
        "solved": result.get("final_status") == "solved",
        "stages": len(result.get("stage_results") or []),
        "seconds": round(result.get("runtime_seconds_total") or 0),
        **totals,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--tasks", action="store_true", help="also print one line per task")
    args = parser.parse_args()
    rows: dict[str, list[dict]] = defaultdict(list)
    for results in sorted(args.output_dir.glob("*/results.json")):
        for result in json.loads(results.read_text()):
            archive = results.parent / "artifacts" / f"{result['task_id']}__{result['row_name']}" / "row-artifacts.tar.zst"
            rows[result["row_name"]].append(task_metrics(result, archive))
    print("| Row | Solved | Stages | Model requests | Tool calls | Prompt tokens | Output tokens | Minutes |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for row, tasks in sorted(rows.items(), key=lambda item: -sum(t["solved"] for t in item[1])):
        solved = sum(t["solved"] for t in tasks)
        def mean(key: str) -> float:
            return sum(t[key] for t in tasks) / len(tasks)
        print(f"| {row} | {solved}/{len(tasks)} | {mean('stages'):.1f} | {mean('requests'):.0f} | {mean('tool_calls'):.0f} | "
              f"{mean('prompt_tokens') / 1000:.0f}k | {mean('completion_tokens') / 1000:.1f}k | {mean('seconds') / 60:.1f} |")
    print("\nMeans per task. Codex rows count model turns from its own events, other rows count proxy requests.")
    if args.tasks:
        for row, tasks in sorted(rows.items()):
            for t in tasks:
                print(json.dumps(t))
    return 0


if __name__ == "__main__":
    sys.exit(main())
