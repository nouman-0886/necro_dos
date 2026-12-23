"""Full-screen ANSI CRT TUI and classic REPL runner for NECRO-DOS."""

from __future__ import annotations

import os
import random
import re
import shutil
import sys
import time
from typing import List, Optional, Tuple

from .audio import RetroAudio
from .commands import COMMAND_NAMES, ShellEngine
from .daemon import WraithDaemon
from .vfs import VirtualFileSystem


ANSI_RESET = "\x1b[0m"
ANSI_BOLD = "\x1b[1m"
ANSI_DIM = "\x1b[2m"
ANSI_GREEN = "\x1b[38;5;46m"
ANSI_DIM_GREEN = "\x1b[38;5;34m"
ANSI_AMBER = "\x1b[38;5;214m"
ANSI_CYAN = "\x1b[38;5;51m"
ANSI_RED = "\x1b[38;5;196m"
ANSI_DARK_RED = "\x1b[38;5;124m"
ANSI_WHITE = "\x1b[38;5;252m"
ANSI_BG_DARK = "\x1b[48;5;233m"
ANSI_REVERSE = "\x1b[7m"

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_GLITCH_CHARS = "@#$%&*?!~^"


def enable_windows_vt100() -> bool:
    """Enable ANSI VT100 escape sequences on Windows consoles."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def vis_len(text: str) -> int:
    """Return printable column width ignoring ANSI CSI color codes."""
    return len(_ANSI_RE.sub("", text))


def clip_ansi(text: str, width: int) -> str:
    """Clip plain or ANSI-colored text to at most `width` visible characters."""
    if width <= 0:
        return ""
    out: List[str] = []
    visible = 0
    i = 0
    n = len(text)
    while i < n and visible < width:
        if text[i] == "\x1b":
            m = _ANSI_RE.match(text, i)
            if m:
                out.append(m.group(0))
                i = m.end()
                continue
        out.append(text[i])
        visible += 1
        i += 1
    out.append(ANSI_RESET)
    return "".join(out)


def pad_ansi(text: str, width: int) -> str:
    """Clip and right-pad ANSI text to exact `width` visible columns."""
    clipped = clip_ansi(text, width)
    gap = max(0, width - vis_len(clipped))
    return clipped + (" " * gap)


def wrap_plain(text: str, width: int) -> List[str]:
    """Wrap multiline plain text into fixed-width lines."""
    if width <= 1:
        return [text]
    lines: List[str] = []
    for raw_line in text.splitlines() or [""]:
        if len(raw_line) <= width:
            lines.append(raw_line)
            continue
        cur = raw_line
        while len(cur) > width:
            lines.append(cur[:width])
            cur = cur[width:]
        lines.append(cur)
    return lines


def glitch_text(line: str, intensity: int, rng: random.Random) -> str:
    """Apply subtle CRT character corruption when SYS_WRAITH attacks."""
    if intensity <= 0 or not line:
        return line
    chars = list(line)
    prob = 0.03 * intensity
    for idx, ch in enumerate(chars):
        if ch != " " and rng.random() < prob:
            chars[idx] = rng.choice(_GLITCH_CHARS)
    return "".join(chars)


class KeyReader:
    """Cross-platform non-blocking single-key reader."""

    def __init__(self) -> None:
        self._posix_fd: Optional[int] = None
        self._posix_old = None

    def __enter__(self) -> "KeyReader":
        if sys.platform != "win32":
            import termios
            import tty
            self._posix_fd = sys.stdin.fileno()
            self._posix_old = termios.tcgetattr(self._posix_fd)
            tty.setcbreak(self._posix_fd)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if sys.platform != "win32" and self._posix_fd is not None and self._posix_old is not None:
            import termios
            termios.tcsetattr(self._posix_fd, termios.TCSADRAIN, self._posix_old)

    def poll_key(self, timeout: float = 0.12) -> Optional[str]:
        """Return a normalized key token or None if no key pressed within timeout."""
        if sys.platform == "win32":
            import msvcrt
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    if ch in ("\x00", "\xe0"):
                        ext = msvcrt.getwch()
                        mapping = {
                            "H": "UP",
                            "P": "DOWN",
                            "K": "LEFT",
                            "M": "RIGHT",
                            "G": "HOME",
                            "O": "END",
                            "S": "DEL",
                            "I": "PGUP",
                            "Q": "PGDN",
                        }
                        return mapping.get(ext, "")
                    if ch == "\r":
                        return "ENTER"
                    if ch in ("\x08", "\x7f"):
                        return "BACKSPACE"
                    if ch == "\t":
                        return "TAB"
                    if ch == "\x03":
                        return "CTRL_C"
                    if ch == "\x0c":
                        return "CTRL_L"
                    if ch == "\x1b":
                        return "ESC"
                    return ch
                time.sleep(0.015)
            return None

        import select
        rlist, _, _ = select.select([sys.stdin], [], [], timeout)
        if not rlist:
            return None
        ch = sys.stdin.read(1)
        if ch == "\x1b":
            # Check escape sequence
            r2, _, _ = select.select([sys.stdin], [], [], 0.02)
            if not r2:
                return "ESC"
            seq = ch + sys.stdin.read(1)
            if seq == "\x1b[":
                code = sys.stdin.read(1)
                if code == "A":
                    return "UP"
                if code == "B":
                    return "DOWN"
                if code == "C":
                    return "RIGHT"
                if code == "D":
                    return "LEFT"
                if code == "H":
                    return "HOME"
                if code == "F":
                    return "END"
                if code in ("3", "5", "6"):
                    _ = sys.stdin.read(1)
                    return {"3": "DEL", "5": "PGUP", "6": "PGDN"}[code]
            return ""
        if ch in ("\n", "\r"):
            return "ENTER"
        if ch in ("\x7f", "\x08"):
            return "BACKSPACE"
        if ch == "\t":
            return "TAB"
        if ch == "\x03":
            return "CTRL_C"
        if ch == "\x0c":
            return "CTRL_L"
        return ch


class NecroTUI:
    """Interactive split-pane CRT terminal for NECRO-DOS."""

    def __init__(
        self,
        vfs: VirtualFileSystem,
        daemon: WraithDaemon,
        shell: ShellEngine,
        audio: RetroAudio,
        fast_boot: bool = False,
    ) -> None:
        self.vfs = vfs
        self.daemon = daemon
        self.shell = shell
        self.audio = audio
        self.fast_boot = fast_boot
        self.rng = random.Random()

        self.log_lines: List[Tuple[str, str]] = []  # (color_ansi, text)
        self.input_buf: str = ""
        self.cursor_pos: int = 0
        self.history_idx: Optional[int] = None
        self.scroll_offset: int = 0
        self.assimilation_shown: bool = False

        self._append_output(
            "NECRO-DOS v0.94 // BLACKSITE WORKSTATION #07 READY.\n"
            "Type `cat README.txt`, `mail`, or `help` to begin.",
            ANSI_GREEN,
        )

    def _append_output(self, text: str, color: str = ANSI_WHITE) -> None:
        for line in text.splitlines() or [""]:
            self.log_lines.append((color, line))
        if len(self.log_lines) > 600:
            self.log_lines = self.log_lines[-600:]

    def _run_boot_sequence(self, keys: KeyReader) -> None:
        if self.fast_boot:
            return
        self.audio.play("boot")
        boot_lines = [
            (ANSI_DIM_GREEN, "PHOENIX-NECRO BIOS v4.06 (C) 1994 BLACKSITE SYSTEMS"),
            (ANSI_GREEN, "CPU: i486DX2-66MHz  |  BASE MEM: 640K OK  |  EXT MEM: 16384K OK"),
            (ANSI_GREEN, "Mounting /sys ... OK"),
            (ANSI_GREEN, "Mounting /var/log ... OK"),
            (ANSI_AMBER, "Checking /dev/tape0 ... UNMOUNTED [SECTOR LOCKED]"),
            (ANSI_RED, "WARNING: Unexpected CR3 vector at 0x00F0 [SYS_WRAITH?]"),
            (ANSI_GREEN, "Dropping to emergency shell tty0 (Operator #07)..."),
        ]
        sys.stdout.write("\x1b[2J\x1b[H")
        for color, line in boot_lines:
            sys.stdout.write(f"{color}{line}{ANSI_RESET}\r\n")
            sys.stdout.flush()
            if keys.poll_key(0.18) is not None:
                break

    def _autocomplete(self) -> None:
        before_cursor = self.input_buf[: self.cursor_pos]
        parts = before_cursor.split(" ")
        if len(parts) <= 1:
            prefix = parts[0]
            matches = [c for c in COMMAND_NAMES if c.startswith(prefix)]
            if len(matches) == 1:
                completed = matches[0] + " "
                self.input_buf = completed + self.input_buf[self.cursor_pos :]
                self.cursor_pos = len(completed)
            elif len(matches) > 1:
                self._append_output("  ".join(matches), ANSI_CYAN)
        else:
            partial = parts[-1]
            matches = self.vfs.complete_path(partial)
            if len(matches) == 1:
                prefix_head = " ".join(parts[:-1]) + " "
                new_head = prefix_head + matches[0]
                self.input_buf = new_head + self.input_buf[self.cursor_pos :]
                self.cursor_pos = len(new_head)
            elif len(matches) > 1:
                self._append_output("  ".join(matches), ANSI_CYAN)

    def _threat_color(self) -> str:
        lbl = self.daemon.threat_label
        return {
            "DORMANT": ANSI_GREEN,
            "WATCHING": ANSI_CYAN,
            "SUSPICIOUS": ANSI_AMBER,
            "HOSTILE": ANSI_RED,
            "PANIC": ANSI_BOLD + ANSI_RED,
        }.get(lbl, ANSI_WHITE)

    def _integrity_bar(self, width: int = 12) -> str:
        pct = self.daemon.integrity
        filled = round((pct / 100.0) * width)
        bar = "█" * filled + "░" * (width - filled)
        col = ANSI_GREEN if pct >= 60 else (ANSI_AMBER if pct >= 30 else ANSI_RED)
        return f"{col}[{bar}] {pct:>3}%{ANSI_RESET}"

    def _render(self) -> None:
        cols, rows = shutil.get_terminal_size((100, 30))
        cols = max(60, cols)
        rows = max(18, rows)

        show_sidebar = cols >= 94
        side_w = 34 if show_sidebar else 0
        main_w = cols - side_w - (3 if show_sidebar else 2)
        inner_h = rows - 5  # header (3) + footer (2)

        # Header frame
        t_col = self._threat_color()
        title_str = f"{ANSI_BOLD}{ANSI_GREEN} NECRO-DOS v0.94 // WK-07{ANSI_RESET}"
        integ_str = f"INTEGRITY {self._integrity_bar(10)}"
        threat_str = f"THREAT: {t_col}{self.daemon.threat_label}{ANSI_RESET}"
        anch_str = f"ANCHORS: {ANSI_AMBER if self.daemon.active_anchors else ANSI_GREEN}{self.daemon.active_anchors}/3{ANSI_RESET}"
        header_content = f"{title_str}  |  {integ_str}  |  {threat_str}  |  {anch_str}"

        out: List[str] = ["\x1b[H"]
        out.append(f"{ANSI_DIM_GREEN}╔{'═' * (cols - 2)}╗{ANSI_RESET}\n")
        out.append(f"{ANSI_DIM_GREEN}║{ANSI_RESET}{pad_ansi(header_content, cols - 2)}{ANSI_DIM_GREEN}║{ANSI_RESET}\n")
        if show_sidebar:
            out.append(f"{ANSI_DIM_GREEN}╠{'═' * main_w}╦{'═' * side_w}╣{ANSI_RESET}\n")
        else:
            out.append(f"{ANSI_DIM_GREEN}╠{'═' * (cols - 2)}╣{ANSI_RESET}\n")

        # Prepare wrapped shell history lines
        shell_body_h = max(4, inner_h - 1)  # reserve 1 line for active prompt
        wrapped_log: List[Tuple[str, str]] = []
        for col, txt in self.log_lines:
            for wline in wrap_plain(txt, main_w - 2):
                if self.daemon.glitch_intensity > 0 and self.rng.random() < 0.18:
                    wline = glitch_text(wline, self.daemon.glitch_intensity, self.rng)
                wrapped_log.append((col, wline))

        max_scroll = max(0, len(wrapped_log) - shell_body_h)
        self.scroll_offset = max(0, min(self.scroll_offset, max_scroll))
        end_idx = len(wrapped_log) - self.scroll_offset
        start_idx = max(0, end_idx - shell_body_h)
        visible_log = wrapped_log[start_idx:end_idx]

        # Build prompt line
        prompt_prefix = f"op07@wk07:{self.vfs.cwd}$ "
        before = self.input_buf[: self.cursor_pos]
        at_cursor = self.input_buf[self.cursor_pos : self.cursor_pos + 1] or " "
        after = self.input_buf[self.cursor_pos + 1 :]
        prompt_render = (
            f"{ANSI_GREEN}{prompt_prefix}{ANSI_WHITE}{before}"
            f"{ANSI_REVERSE}{at_cursor}{ANSI_RESET}{ANSI_WHITE}{after}{ANSI_RESET}"
        )

        main_rows: List[str] = []
        for col, wline in visible_log:
            main_rows.append(f" {col}{wline}{ANSI_RESET}")
        while len(main_rows) < shell_body_h:
            main_rows.append("")
        main_rows.append(" " + prompt_render)

        # Build sidebar rows
        side_rows: List[str] = []
        if show_sidebar:
            a = self.daemon.anchors
            side_rows.append(f" {ANSI_BOLD}{ANSI_CYAN}[ PERSISTENCE ANCHORS ]{ANSI_RESET}")
            side_rows.append(
                f"  1. FS Hook   : {ANSI_RED + '[ACTIVE]' if a['fs_hook'] else ANSI_GREEN + '[SEVERED]'}{ANSI_RESET}"
            )
            side_rows.append(
                f"  2. Ring0 PID : {ANSI_RED + '[ACTIVE]' if a['ring0_proc'] else ANSI_GREEN + '[SEVERED]'}{ANSI_RESET}"
            )
            side_rows.append(
                f"  3. Boot MBR  : {ANSI_RED + '[ACTIVE]' if a['boot_lock'] else ANSI_GREEN + '[SEVERED]'}{ANSI_RESET}"
            )
            side_rows.append(f" {ANSI_DIM_GREEN}{'─' * (side_w - 2)}{ANSI_RESET}")
            side_rows.append(f" {ANSI_BOLD}{ANSI_CYAN}[ LIVE PROCESSES ]{ANSI_RESET}")
            for p in sorted(self.daemon.processes, key=lambda x: x.pid)[:5]:
                pcol = ANSI_DIM if p.status == "KILLED" else ANSI_WHITE
                side_rows.append(f"  {pcol}{p.pid:>3} {p.name:<11} {p.cpu:>4.1f}% {p.status}{ANSI_RESET}")
            side_rows.append(f" {ANSI_DIM_GREEN}{'─' * (side_w - 2)}{ANSI_RESET}")
            side_rows.append(f" {ANSI_BOLD}{ANSI_AMBER}[ KERNEL TELEMETRY ]{ANSI_RESET}")
            alerts_space = max(2, inner_h - len(side_rows))
            recent = list(self.daemon.alerts)[-alerts_space:]
            wrapped_alerts: List[str] = []
            for al in recent:
                acol = ANSI_RED if any(k in al for k in ("CRIT", "ATTACK", "FATAL", "PANIC")) else (
                    ANSI_AMBER if any(k in al for k in ("WARN", "ALERT", "ANCHOR")) else ANSI_DIM_GREEN
                )
                for wl in wrap_plain(al, side_w - 2):
                    wrapped_alerts.append(f" {acol}{wl}{ANSI_RESET}")
            side_rows.extend(wrapped_alerts[-alerts_space:])

        for row_idx in range(inner_h):
            left = pad_ansi(main_rows[row_idx], main_w)
            if show_sidebar:
                right_raw = side_rows[row_idx] if row_idx < len(side_rows) else ""
                right = pad_ansi(right_raw, side_w)
                out.append(f"{ANSI_DIM_GREEN}║{ANSI_RESET}{left}{ANSI_DIM_GREEN}║{ANSI_RESET}{right}{ANSI_DIM_GREEN}║{ANSI_RESET}\n")
            else:
                out.append(f"{ANSI_DIM_GREEN}║{ANSI_RESET}{left}{ANSI_DIM_GREEN}║{ANSI_RESET}\n")

        # Footer
        if show_sidebar:
            out.append(f"{ANSI_DIM_GREEN}╚{'═' * main_w}╩{'═' * side_w}╝{ANSI_RESET}\n")
        else:
            out.append(f"{ANSI_DIM_GREEN}╚{'═' * (cols - 2)}╝{ANSI_RESET}\n")

        hint = " TAB: complete | UP/DOWN: history | PGUP/PGDN: scroll | CTRL+L: clear | `help` or `exit`"
        if self.daemon.ending == "PURGED":
            hint = " ENDING A: CLEAN PURGE ACHIEVED — Type `exit` to leave."
        elif self.daemon.ending == "ASSIMILATED":
            hint = " ENDING B: KERNEL ASSIMILATED — Type `exit` to leave."
        elif self.daemon.ending == "SYMBIOSIS":
            hint = " ENDING C: SYMBIOSIS ACHIEVED — Type `exit` to leave."
        out.append(pad_ansi(f"{ANSI_DIM}{hint}{ANSI_RESET}", cols))

        sys.stdout.write("".join(out))
        sys.stdout.flush()

    def _submit_command(self) -> bool:
        """Execute current input buffer; return False if quit requested."""
        cmd_line = self.input_buf
        self.input_buf = ""
        self.cursor_pos = 0
        self.history_idx = None
        self.scroll_offset = 0

        self._append_output(f"op07@wk07:{self.vfs.cwd}$ {cmd_line}", ANSI_DIM_GREEN)
        res = self.shell.execute(cmd_line)
        if res.clear_screen:
            self.log_lines.clear()
        elif res.output:
            color = ANSI_WHITE
            if "ERROR" in res.output or "ABORTED" in res.output or "REJECTED" in res.output or "[SYS_WRAITH]" in res.output:
                color = ANSI_RED if "ERROR" in res.output or "ABORTED" in res.output else ANSI_AMBER
            elif "ENDING A" in res.output or "ENDING C" in res.output:
                color = ANSI_BOLD + ANSI_GREEN
            self._append_output(res.output, color)

        if self.daemon.pending_sound:
            self.audio.play(self.daemon.pending_sound)
            self.daemon.pending_sound = None

        return not res.quit_requested

    def run(self) -> None:
        """Run the interactive CRT event loop."""
        enable_windows_vt100()
        sys.stdout.write("\x1b[?25l\x1b[2J")
        sys.stdout.flush()
        try:
            with KeyReader() as keys:
                self._run_boot_sequence(keys)
                sys.stdout.write("\x1b[2J")
                last_tick = time.monotonic()
                dirty = True
                while True:
                    if self.daemon.ending == "ASSIMILATED" and not self.assimilation_shown:
                        self.assimilation_shown = True
                        self._append_output(
                            "============================================================\n"
                            "  FATAL KERNEL PANIC // INTEGRITY 0% — CR3 OVERWRITTEN\n"
                            "============================================================\n"
                            "[SYS_WRAITH]: Thank you for the cycles, Operator #07.\n"
                            "[SYS_WRAITH]: You join Operators #04, #05, and #06 now.\n\n"
                            "ENDING B ACHIEVED: TOTAL ASSIMILATION. Type `exit` to close.",
                            ANSI_BOLD + ANSI_RED,
                        )
                        dirty = True

                    if dirty:
                        self._render()
                        dirty = False

                    key = keys.poll_key(0.12)
                    now = time.monotonic()
                    if now - last_tick >= 1.8:
                        last_tick = now
                        self.daemon.tick()
                        if self.daemon.pending_sound:
                            self.audio.play(self.daemon.pending_sound)
                            self.daemon.pending_sound = None
                        dirty = True

                    if key is None or key == "":
                        continue

                    dirty = True
                    if key == "CTRL_C":
                        break
                    elif key == "CTRL_L":
                        self.log_lines.clear()
                    elif key == "ENTER":
                        if not self._submit_command():
                            break
                    elif key == "BACKSPACE":
                        if self.cursor_pos > 0:
                            self.input_buf = (
                                self.input_buf[: self.cursor_pos - 1]
                                + self.input_buf[self.cursor_pos :]
                            )
                            self.cursor_pos -= 1
                    elif key == "DEL":
                        if self.cursor_pos < len(self.input_buf):
                            self.input_buf = (
                                self.input_buf[: self.cursor_pos]
                                + self.input_buf[self.cursor_pos + 1 :]
                            )
                    elif key == "LEFT":
                        self.cursor_pos = max(0, self.cursor_pos - 1)
                    elif key == "RIGHT":
                        self.cursor_pos = min(len(self.input_buf), self.cursor_pos + 1)
                    elif key == "HOME":
                        self.cursor_pos = 0
                    elif key == "END":
                        self.cursor_pos = len(self.input_buf)
                    elif key == "PGUP":
                        self.scroll_offset += 4
                    elif key == "PGDN":
                        self.scroll_offset = max(0, self.scroll_offset - 4)
                    elif key == "TAB":
                        self._autocomplete()
                    elif key == "UP":
                        if self.shell.history:
                            if self.history_idx is None:
                                self.history_idx = len(self.shell.history) - 1
                            else:
                                self.history_idx = max(0, self.history_idx - 1)
                            self.input_buf = self.shell.history[self.history_idx]
                            self.cursor_pos = len(self.input_buf)
                    elif key == "DOWN":
                        if self.history_idx is not None:
                            if self.history_idx < len(self.shell.history) - 1:
                                self.history_idx += 1
                                self.input_buf = self.shell.history[self.history_idx]
                            else:
                                self.history_idx = None
                                self.input_buf = ""
                            self.cursor_pos = len(self.input_buf)
                    elif len(key) == 1 and key.isprintable():
                        self.input_buf = (
                            self.input_buf[: self.cursor_pos]
                            + key
                            + self.input_buf[self.cursor_pos :]
                        )
                        self.cursor_pos += 1
        finally:
            sys.stdout.write("\x1b[0m\x1b[?25h\n")
            sys.stdout.flush()


def run_classic_repl(vfs: VirtualFileSystem, daemon: WraithDaemon, shell: ShellEngine) -> None:
    """Line-by-line fallback REPL for non-TTY or --classic launches."""
    print("NECRO-DOS v0.94 // BLACKSITE WORKSTATION #07 (CLASSIC MODE)")
    print("Type `cat README.txt`, `mail`, or `help` to begin.\n")
    while True:
        try:
            line = input(f"op07@wk07:{vfs.cwd}$ ")
        except (EOFError, KeyboardInterrupt):
            print("\nClosing NECRO-DOS session...")
            break
        res = shell.execute(line)
        if res.clear_screen:
            print("\n" * 40)
        elif res.output:
            print(res.output)
        daemon.tick()
        if daemon.ending == "ASSIMILATED":
            print(
                "\nFATAL KERNEL PANIC // INTEGRITY 0%\n"
                "[SYS_WRAITH]: You join Operators #04, #05, and #06 now.\n"
                "ENDING B ACHIEVED: TOTAL ASSIMILATION."
            )
            break
        if res.quit_requested:
            break
