"""CLI entry point for NECRO-DOS v0.94."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from .audio import RetroAudio
from .commands import ShellEngine
from .daemon import WraithDaemon
from .lore import build_initial_vfs
from .tui import NecroTUI, run_classic_repl
from .web_server import serve_web


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="necro-dos",
        description="NECRO-DOS v0.94 — Haunted Retro Terminal OS Simulation",
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="Launch the browser-based haunted CRT interface.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8094,
        help="Port for --web mode (default: 8094).",
    )
    parser.add_argument(
        "--classic",
        action="store_true",
        help="Run in classic line-by-line mode instead of full-screen CRT TUI.",
    )
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Skip BIOS POST boot sequence.",
    )
    parser.add_argument(
        "--mute",
        action="store_true",
        help="Disable PC-speaker sound effects.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional RNG seed for deterministic haunting events.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    if args.web:
        serve_web(port=args.port, seed=args.seed)
        return 0

    vfs = build_initial_vfs()
    daemon = WraithDaemon(vfs, seed=args.seed)
    shell = ShellEngine(vfs, daemon)
    audio = RetroAudio(muted=args.mute)

    use_classic = args.classic or not (sys.stdin.isatty() and sys.stdout.isatty())
    if use_classic:
        run_classic_repl(vfs, daemon, shell)
    else:
        tui = NecroTUI(vfs, daemon, shell, audio, fast_boot=args.fast)
        tui.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
