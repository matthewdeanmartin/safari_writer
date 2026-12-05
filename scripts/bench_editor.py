"""Measure the editor's own work per keystroke on large documents.

Usage (from the repo root):

    uv run --no-sync python scripts/bench_editor.py
    uv run --no-sync python scripts/bench_editor.py --lines 50000 --profile

It mounts a real EditorScreen in Textual's headless test harness, then times
``run_command`` + ``render_lines`` directly. It does NOT time ``pilot.press``:
the pilot waits for screen frames (~60 ms per key on Windows), which hides the
editor's real cost. See ops/performance_check.md.

Budget: median under 16 ms per keystroke (one frame at 60 Hz).
"""

from __future__ import annotations

import argparse
import asyncio
import cProfile
import pstats
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from textual.app import App  # noqa: E402

from safari_writer.editor.commands import KEYMAP, TYPE_COMMAND  # noqa: E402
from safari_writer.editor.view import EditorArea  # noqa: E402
from safari_writer.screens.editor import EditorScreen  # noqa: E402
from safari_writer.state import AppState  # noqa: E402

BUDGET_MS = 16.0

CASES: list[tuple[str, str]] = [
    ("big.txt", "short"),  # plain text
    ("big.sfw", "short"),  # formatted document
    ("big.sfw", "paragraphs"),  # long paragraphs: many wrapped rows per line
    ("big.py", "short"),  # code: no wrap, background highlighting
]


def make_buffer(kind: str, lines: int) -> list[str]:
    if kind == "paragraphs":
        return [("word " * 40).strip() for _ in range(lines)]
    return [f"Line {i}: the quick brown fox jumps" for i in range(lines)]


def measure(
    filename: str, kind: str, lines: int, profile: bool
) -> dict[str, float]:
    state = AppState()
    state.filename = filename
    state.update_file_profile()
    state.buffer = make_buffer(kind, lines)

    class Host(App[None]):
        def on_mount(self) -> None:
            self.push_screen(EditorScreen(state))

    results: dict[str, float] = {}

    async def run() -> None:
        async with Host().run_test(size=(80, 30)) as pilot:
            await pilot.pause()
            editor = pilot.app.screen.query_one(EditorArea)
            editor.run_command(KEYMAP["ctrl+end"])
            region = editor.size.region
            profiler = cProfile.Profile() if profile else None
            if profiler:
                profiler.enable()
            for label, command, char in (
                ("type", TYPE_COMMAND, "x"),
                ("move", KEYMAP["up"], ""),
                ("enter", KEYMAP["enter"], ""),
            ):
                samples = []
                for _ in range(30):
                    start = time.perf_counter()
                    editor.run_command(command, char)
                    editor.render_lines(region)
                    samples.append((time.perf_counter() - start) * 1000)
                results[label] = statistics.median(samples)
            if profiler:
                profiler.disable()
                print(f"\n--- profile: {filename} ({kind}) ---")
                pstats.Stats(profiler).sort_stats("tottime").print_stats(12)

    asyncio.run(run())
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--lines", type=int, default=10_000)
    parser.add_argument("--profile", action="store_true", help="print cProfile output")
    args = parser.parse_args()

    over_budget = False
    print(f"{args.lines} lines, median ms per keystroke (budget {BUDGET_MS} ms)")
    for filename, kind in CASES:
        results = measure(filename, kind, args.lines, args.profile)
        cells = "  ".join(f"{k}={v:6.2f}" for k, v in results.items())
        flag = ""
        if max(results.values()) > BUDGET_MS:
            flag = "  OVER BUDGET"
            over_budget = True
        print(f"{filename:8} {kind:10} {cells}{flag}")
    return 1 if over_budget else 0


if __name__ == "__main__":
    raise SystemExit(main())
