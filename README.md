# NECRO-DOS v0.94

> **A haunted retro terminal OS simulation & forensic mystery game** — play in your browser's CRT workstation or directly inside your terminal, with zero external dependencies.

You are **Operator #07**, dropped into the emergency shell of **Blacksite Workstation #07**. A sentient ring-0 daemon (`SYS_WRAITH`) has hijacked the kernel. Investigate archived operator emails, inspect tampered binaries, trace disguised processes, sever all three persistence anchors, and purge the daemon before Kernel Integrity hits `0%` — or uncover the secret third ending.

---

## Features

- **Two Playable Editions (Zero External Dependencies)**
  - **Browser CRT Edition (`--web`)**: Full 1994 phosphor CRT desktop with scanlines, chromatic glitch effects, Web Audio API retro synth sounds, clickable virtual file explorer, mail client, live process monitor, and interactive terminal.
  - **Terminal CRT Edition**: Full-screen ANSI split-pane TUI with BIOS POST boot sequence, live telemetry sidebar, Tab autocompletion, command history, scrollback, and optional Windows PC-speaker cues (`--classic` fallback included).
- **Reactive `SYS_WRAITH` Daemon AI**:
  - Escalates across threat states (`DORMANT` → `WATCHING` → `SUSPICIOUS` → `HOSTILE` → `PANIC`).
  - Mutates files after you read them, drops spoofed decoy logs, rotates disguised host PIDs/names, and drains Kernel Integrity under high threat.
- **Forensic & Recovery Toolkit**:
  - Virtual filesystem with hidden dot-directories, locked devices, SHA-12 integrity verification, hex/strings inspection, XOR decryption, process syscall tracing, and sector patching.
- **3 Distinct Endings**:
  - **Ending A**: Clean Purge
  - **Ending B**: Total Assimilation
  - **Ending C**: Secret Symbiosis

---

## Quick Start

Requires **Python 3.10+** (pure standard library — no `pip install` or `npm install` needed).

```bash
git clone <your-repo-url>
cd necro-dos
```

### 1. Browser CRT Edition (Recommended)

```bash
python run.py --web
```

Then open **`http://127.0.0.1:8094`** in your browser.  
*(Optional: specify a custom port with `python run.py --web --port 9000`.)*

### 2. Terminal Edition

```bash
python run.py
```

Optional CLI flags:
- `--fast` — Skip the BIOS POST boot sequence
- `--mute` — Disable Windows PC-speaker sound effects
- `--classic` — Run in classic line-by-line mode instead of full-screen TUI
- `--seed <int>` — Deterministic RNG seed for daemon events

---

## Essential Commands

Start inside the console by typing `cat README.txt`, `mail`, or `help`:

| Category | Commands |
| :--- | :--- |
| **Navigation & Files** | `ls [-a] [-l] [path]`, `cd <path>`, `pwd`, `cat <file>`, `mail [id]`, `echo <txt> [> dev]` |
| **Forensics & Repair** | `ps`, `trace <pid>`, `kill <pid>`, `checksum <file>`, `hex <file>`, `strings <file>`, `quarantine <file>` |
| **Recovery & Endgame** | `mount <dir> <sector>`, `decrypt <file> <key>`, `patch <file>`, `fsck`, `status`, `purge <token>`, `merge` |

### Terminal Controls
- `Tab` — Autocomplete commands and paths
- `Up` / `Down` — Navigate command history
- `PgUp` / `PgDn` — Scroll terminal output
- `Ctrl+L` — Clear shell output
- `Ctrl+C` or `exit` — Quit

---

## Project Structure

```text
necro-dos/
├── run.py                  # Entry launcher
├── necro_dos/
│   ├── vfs.py              # In-memory virtual filesystem with corruption & cloaking
│   ├── lore.py             # Initial filesystem, operator emails, encrypted payloads
│   ├── daemon.py           # SYS_WRAITH AI, process mimicry & haunting events
│   ├── commands.py         # OS shell & forensic command implementations
│   ├── audio.py            # Non-blocking Windows PC-speaker audio cues
│   ├── tui.py              # Full-screen ANSI CRT TUI + classic REPL
│   ├── web_server.py       # Stdlib ThreadingHTTPServer + JSON API
│   ├── main.py             # CLI argument parser & mode router
│   └── static/
│       ├── index.html      # Haunted CRT desktop layout
│       ├── style.css       # Scanlines, phosphor glow & glitch animations
│       └── app.js          # Web Audio synth, live polling & terminal UI
└── tests/
    ├── test_necro_dos.py   # VFS, forensics, daemon AI & all 3 endings tests
    └── test_web_server.py  # HTTP server & JSON API integration tests
```

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```
