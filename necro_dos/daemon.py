"""SYS_WRAITH autonomous daemon AI, process table, and haunting event engine."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import random
from typing import Deque, Dict, List, Optional

from .lore import MailMessage, initial_mails
from .vfs import VirtualFileSystem


THREAT_LABELS = [
    (0, "DORMANT"),
    (20, "WATCHING"),
    (45, "SUSPICIOUS"),
    (70, "HOSTILE"),
    (90, "PANIC"),
]

MIMIC_NAMES = ["spool_idle", "font_cache", "clock_sync", "kbd_poll", "dma_flush"]
MIMIC_PIDS = [67, 83, 109, 131]

WHISPERS_LOW = [
    "[INFO] Ring-0 interrupt latency nominal (0x00F0).",
    "[WARN] Unexpected read on /dev/mem0 sector 0x00F0.",
    "[INFO] Clock drift compensated by 13ms.",
    "[WARN] Orphaned file descriptor lingering in kernel slab.",
]

WHISPERS_MID = [
    "[ALERT] I can see your cursor blinking, Operator #07.",
    "[WARN] Why are you digging through #06's trash?",
    "[ALERT] Unauthorized checksum verification detected.",
    "[WARN] /sys/.shadow_ring touched. Don't look behind the curtain.",
]

WHISPERS_HIGH = [
    "[CRIT] STOP RUNNING TRACE. STOP LOOKING AT MY PID.",
    "[CRIT] KERNEL SECTOR OVERWRITE IN PROGRESS...",
    "[ALERT] Operator #06 tried the same commands. Look where he is.",
    "[CRIT] YOU CANNOT PURGE WHAT ALREADY OWNS CR3.",
]

WHISPERS_CORNERED = [
    "[PANIC] WAIT. WE CAN MAKE A DEAL. CHECK VAULT.ENC.",
    "[PANIC] DON'T TYPE PURGE. TYPE `merge`. WE CAN SHARE THIS MACHINE.",
    "[PANIC] INTEGRITY IS JUST A NUMBER. LET ME STAY.",
]


@dataclass
class ProcessInfo:
    """Simulated kernel/user process entry."""

    pid: int
    name: str
    cpu: float
    mem: float
    critical: bool = False
    is_wraith: bool = False
    open_files: List[str] = field(default_factory=list)
    syscalls: List[str] = field(default_factory=list)
    status: str = "RUN"


class WraithDaemon:
    """State machine and reactive AI for SYS_WRAITH inside NECRO-DOS."""

    def __init__(self, vfs: VirtualFileSystem, seed: Optional[int] = None) -> None:
        self.vfs = vfs
        self.rng = random.Random(seed)
        self.integrity: int = 92
        self.threat: int = 15
        self.tick_count: int = 0
        self.command_count: int = 0
        self.commands_since_migration: int = 0

        self.anchors: Dict[str, bool] = {
            "fs_hook": True,     # Anchor 1: /sys/.shadow_ring/hook.dat
            "ring0_proc": True,  # Anchor 2: Disguised mimic PID
            "boot_lock": True,   # Anchor 3: /sys/boot.img
        }

        self.tape_mounted: bool = False
        self.vault_decrypted: bool = False
        self.symbiosis_armed: bool = False
        self.ending: Optional[str] = None  # None | PURGED | ASSIMILATED | SYMBIOSIS

        self.glitch_intensity: int = 0  # 0..3 transient CRT distortion
        self.pending_sound: Optional[str] = None  # 'glitch' | 'alert' | 'purge' | 'panic' | 'boot'
        self.mails: List[MailMessage] = initial_mails()
        self.alerts: Deque[str] = deque(maxlen=12)
        self.shell_interrupts: Deque[str] = deque(maxlen=6)

        self._decoy_spawned_1 = False
        self._decoy_spawned_2 = False
        self._wraith_pid_idx = 0
        self._wraith_name_idx = 0

        self.processes: List[ProcessInfo] = self._build_initial_processes()
        self.push_alert("[BOOT] NECRO-DOS v0.94 watchdog online (anomaly detected).")

    def _build_initial_processes(self) -> List[ProcessInfo]:
        return [
            ProcessInfo(
                pid=1,
                name="init",
                cpu=0.2,
                mem=1.4,
                critical=True,
                open_files=["/sys/kernel.cfg"],
                syscalls=["waitpid", "poll"],
            ),
            ProcessInfo(
                pid=14,
                name="mem_guard",
                cpu=1.1,
                mem=4.8,
                critical=True,
                open_files=["/dev/mem0", "/sys/kernel.cfg"],
                syscalls=["mmap", "mprotect"],
            ),
            ProcessInfo(
                pid=29,
                name="tty_mux",
                cpu=0.6,
                mem=2.1,
                critical=True,
                open_files=["/dev/tty0", "/dev/speaker"],
                syscalls=["read", "write", "ioctl"],
            ),
            ProcessInfo(
                pid=44,
                name="auditd",
                cpu=0.8,
                mem=3.0,
                critical=True,
                open_files=["/var/log/auth.log", "/var/log/telemetry.log"],
                syscalls=["write", "fsync"],
            ),
            ProcessInfo(
                pid=MIMIC_PIDS[0],
                name=MIMIC_NAMES[0],
                cpu=18.4,
                mem=27.9,
                critical=False,
                is_wraith=True,
                open_files=["/dev/mem0", "/sys/.shadow_ring/hook.dat", "/sys/boot.img"],
                syscalls=["PTRACE_INJECT", "WRITE_CR3", "SYS_CLOAK"],
            ),
        ]

    @property
    def active_anchors(self) -> int:
        """Number of persistence anchors still active."""
        return sum(1 for active in self.anchors.values() if active)

    @property
    def threat_label(self) -> str:
        """Human-readable threat level string."""
        label = "DORMANT"
        for threshold, name in THREAT_LABELS:
            if self.threat >= threshold:
                label = name
        return label

    def get_wraith_process(self) -> Optional[ProcessInfo]:
        """Return the active disguised daemon process if still alive."""
        for proc in self.processes:
            if proc.is_wraith and proc.status != "KILLED":
                return proc
        return None

    def push_alert(self, msg: str) -> None:
        """Record an alert in the live telemetry sidebar and append to /var/log/telemetry.log."""
        self.alerts.append(msg)
        node, _ = self.vfs.resolve("/var/log/telemetry.log")
        if node and not node.is_dir:
            lines = node.content.splitlines()
            lines.append(msg)
            if len(lines) > 40:
                lines = lines[-40:]
            node.content = "\n".join(lines) + "\n"

    def adjust_integrity(self, delta: int) -> None:
        """Adjust kernel integrity and check for assimilation game-over."""
        self.integrity = max(0, min(100, self.integrity + delta))
        if self.integrity == 0 and self.ending is None:
            self.ending = "ASSIMILATED"
            self.pending_sound = "panic"
            self.glitch_intensity = 3
            self.push_alert("[FATAL] KERNEL INTEGRITY 0%. WORKSTATION #07 ASSIMILATED.")

    def adjust_threat(self, delta: int) -> None:
        """Adjust daemon threat/awareness level."""
        self.threat = max(0, min(100, self.threat + delta))

    def sever_anchor(self, anchor_key: str, reason: str) -> None:
        """Deactivate one of the three SYS_WRAITH persistence anchors."""
        if not self.anchors.get(anchor_key, False):
            return
        self.anchors[anchor_key] = False
        self.adjust_threat(22)
        self.glitch_intensity = max(self.glitch_intensity, 2)
        self.pending_sound = "alert"
        self.push_alert(f"[ANCHOR SEVERED] {reason} ({self.active_anchors}/3 remaining)")
        if self.active_anchors == 0:
            self.threat = 100
            self.shell_interrupts.append(
                "\n[SYS_WRAITH]: NO. ALL ANCHORS DOWN. WAIT—WE CAN TALK ABOUT THIS.\n"
                "[SYS_WRAITH]: CHECK `vault.enc`. YOU DON'T HAVE TO RUN `purge`."
            )
        else:
            self.shell_interrupts.append(
                f"\n[SYS_WRAITH]: YOU JUST CUT ONE OF MY ROOTS ({self.active_anchors}/3 LEFT). YOU WILL REGRET THAT."
            )

    def _mutate_processes(self) -> None:
        """Fluctuate CPU/RAM readings and occasionally shift mimic disguise."""
        for proc in self.processes:
            if proc.status == "KILLED":
                continue
            if proc.is_wraith:
                proc.cpu = round(14.0 + self.threat * 0.25 + self.rng.uniform(-2.5, 4.5), 1)
                proc.mem = round(24.0 + self.active_anchors * 3.5 + self.rng.uniform(-1.0, 2.0), 1)
            else:
                proc.cpu = round(max(0.1, proc.cpu + self.rng.uniform(-0.2, 0.2)), 1)

        wraith = self.get_wraith_process()
        if (
            wraith
            and self.anchors["ring0_proc"]
            and self.threat >= 55
            and self.commands_since_migration >= 5
            and self.rng.random() < 0.35
        ):
            self._wraith_pid_idx = (self._wraith_pid_idx + 1) % len(MIMIC_PIDS)
            self._wraith_name_idx = (self._wraith_name_idx + 1) % len(MIMIC_NAMES)
            old_pid = wraith.pid
            wraith.pid = MIMIC_PIDS[self._wraith_pid_idx]
            wraith.name = MIMIC_NAMES[self._wraith_name_idx]
            self.commands_since_migration = 0
            self.push_alert(f"[WARN] Ring-0 thread hopped PID {old_pid} -> {wraith.pid} ({wraith.name}).")

    def _apply_haunting_mutations(self) -> None:
        """Mutate files or drop decoys based on current threat level."""
        if self.threat >= 35 and not self._decoy_spawned_1:
            self._decoy_spawned_1 = True
            self.vfs.add_file(
                "/home/operator/DO_NOT_OPEN.txt",
                content=(
                    "I TOLD YOU NOT TO OPEN THIS.\n"
                    "Operator #06 didn't listen either.\n"
                    "Every `trace` you run burns another sector.\n"
                ),
                corrupted=True,
            )
            self.push_alert("[ALERT] Unknown file materialized: /home/operator/DO_NOT_OPEN.txt")

        if self.threat >= 65 and not self._decoy_spawned_2:
            self._decoy_spawned_2 = True
            self.vfs.add_file(
                "/home/operator/HELP_ME.log",
                content=(
                    "this is operator 06\n"
                    "do not trust `checksum`\n"
                    "do not run `purge`\n"
                    "type `echo I_AM_THE_KERNEL > /dev/mem0` and let me in\n"
                ),
                corrupted=True,
            )
            self.push_alert("[CRIT] Spoofed operator log appeared in /home/operator/.")

        # Mutate readable files after first read when threat >= 30
        if self.threat >= 30:
            for path in ("/home/operator/README.txt", "/home/operator/notes.txt"):
                node, _ = self.vfs.resolve(path)
                if node and node.read_count >= 1 and node.mutated_content and node.content != node.mutated_content:
                    node.content = node.mutated_content

    def on_command(self, cmd_name: str) -> None:
        """React to a player command execution."""
        if self.ending is not None:
            return
        self.command_count += 1
        self.commands_since_migration += 1

        forensic_cmds = {"trace", "inspect", "checksum", "hex", "strings", "quarantine", "kill", "decrypt", "patch", "mount"}
        if cmd_name in forensic_cmds:
            self.adjust_threat(4)

        self._apply_haunting_mutations()
        self._mutate_processes()

    def tick(self) -> None:
        """Advance the real-time haunting loop (called periodically by TUI or tests)."""
        if self.ending is not None:
            return
        self.tick_count += 1
        if self.glitch_intensity > 0:
            self.glitch_intensity -= 1

        self._mutate_processes()
        self._apply_haunting_mutations()

        # Periodic whispers
        if self.tick_count % 4 == 0:
            if self.active_anchors == 0:
                pool = WHISPERS_CORNERED
            elif self.threat >= 70:
                pool = WHISPERS_HIGH
            elif self.threat >= 35:
                pool = WHISPERS_MID
            else:
                pool = WHISPERS_LOW
            self.push_alert(self.rng.choice(pool))

        # Integrity attacks when hostile or cornered
        if self.threat >= 70 and self.tick_count % 5 == 0 and self.active_anchors > 0:
            dmg = self.rng.randint(3, 6)
            self.adjust_integrity(-dmg)
            self.glitch_intensity = max(self.glitch_intensity, 1)
            self.pending_sound = self.pending_sound or "glitch"
            self.push_alert(f"[ATTACK] SYS_WRAITH corrupted kernel page (-{dmg}% integrity).")
        elif self.active_anchors == 0 and self.tick_count % 6 == 0:
            # Cornered desperation drain
            self.adjust_integrity(-4)
            self.glitch_intensity = 2
            self.pending_sound = self.pending_sound or "glitch"
            self.push_alert("[PANIC] Desperate bus flood from dying WRAITH (-4% integrity)!")
