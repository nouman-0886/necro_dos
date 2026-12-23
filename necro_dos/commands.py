"""Shell command parser and OS / forensic command implementations for NECRO-DOS."""

from __future__ import annotations

from dataclasses import dataclass
import re
import shlex
from typing import Dict, List, Optional

from .daemon import WraithDaemon
from .lore import (
    MOUNT_SECTOR_CODE,
    PURGE_TOKEN,
    SYMBIOSIS_PHRASE,
    VAULT_DECRYPT_KEY,
    clean_boot_bytes,
    clean_watchdog_bytes,
    xor_crypt,
)
from .vfs import VirtualFileSystem


COMMAND_NAMES = [
    "help",
    "ls",
    "dir",
    "cd",
    "pwd",
    "cat",
    "type",
    "echo",
    "clear",
    "cls",
    "whoami",
    "uname",
    "status",
    "mail",
    "ps",
    "trace",
    "inspect",
    "kill",
    "checksum",
    "hex",
    "strings",
    "quarantine",
    "mount",
    "decrypt",
    "patch",
    "fsck",
    "purge",
    "merge",
    "history",
    "exit",
    "quit",
]


@dataclass
class CommandResult:
    """Structured result returned by executing one shell line."""

    output: str = ""
    clear_screen: bool = False
    quit_requested: bool = False


class ShellEngine:
    """Executes user commands against the VFS and WraithDaemon."""

    def __init__(self, vfs: VirtualFileSystem, daemon: WraithDaemon) -> None:
        self.vfs = vfs
        self.daemon = daemon
        self.history: List[str] = []
        self.fsck_uses_left: int = 3

    def execute(self, raw_line: str) -> CommandResult:
        """Parse and execute a single command line."""
        line = raw_line.strip()
        if not line:
            return CommandResult()

        self.history.append(line)

        if self.daemon.ending is not None:
            return CommandResult(
                output=f"Session halted (status={self.daemon.ending}). Type `exit` to leave terminal."
                if line not in ("exit", "quit")
                else "",
                quit_requested=line in ("exit", "quit"),
            )

        # Handle simple `echo TEXT > /path` redirection before shlex splitting
        if ">" in line and line.lower().startswith("echo "):
            return self._handle_echo_redirect(line)

        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            return CommandResult(output=f"syntax error: {exc}")

        if not tokens:
            return CommandResult()

        cmd = tokens[0].lower()
        args = tokens[1:]

        handlers = {
            "help": self._cmd_help,
            "?": self._cmd_help,
            "ls": self._cmd_ls,
            "dir": self._cmd_ls,
            "cd": self._cmd_cd,
            "pwd": self._cmd_pwd,
            "cat": self._cmd_cat,
            "type": self._cmd_cat,
            "echo": self._cmd_echo,
            "clear": self._cmd_clear,
            "cls": self._cmd_clear,
            "whoami": self._cmd_whoami,
            "uname": self._cmd_uname,
            "status": self._cmd_status,
            "mail": self._cmd_mail,
            "ps": self._cmd_ps,
            "trace": self._cmd_trace,
            "inspect": self._cmd_trace,
            "kill": self._cmd_kill,
            "checksum": self._cmd_checksum,
            "hex": self._cmd_hex,
            "strings": self._cmd_strings,
            "quarantine": self._cmd_quarantine,
            "mount": self._cmd_mount,
            "decrypt": self._cmd_decrypt,
            "patch": self._cmd_patch,
            "fsck": self._cmd_fsck,
            "purge": self._cmd_purge,
            "merge": self._cmd_merge,
            "history": self._cmd_history,
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
        }

        handler = handlers.get(cmd)
        if handler is None:
            return CommandResult(output=f"necro-sh: command not found: {cmd}. Type `help`.")

        result = handler(args)
        self.daemon.on_command(cmd)

        # Drain any dramatic daemon interrupt triggered during this action
        interrupts: List[str] = []
        while self.daemon.shell_interrupts:
            interrupts.append(self.daemon.shell_interrupts.popleft())
        if interrupts and not result.clear_screen:
            joined = "\n".join(interrupts)
            result.output = f"{result.output}\n{joined}" if result.output else joined.lstrip("\n")

        return result

    def _handle_echo_redirect(self, line: str) -> CommandResult:
        left, _, right = line.partition(">")
        text = left[5:].strip().strip('"').strip("'")
        target_path = right.strip()
        if not target_path:
            return CommandResult(output="syntax error: missing redirect target")
        node, canon = self.vfs.resolve(target_path)
        if node is None:
            return CommandResult(output=f"echo: {canon}: No such file or device")
        if node.is_dir:
            return CommandResult(output=f"echo: {canon}: Is a directory")

        self.daemon.on_command("echo")
        if canon == "/dev/mem0":
            if text == SYMBIOSIS_PHRASE:
                self.daemon.symbiosis_armed = True
                self.daemon.glitch_intensity = 2
                self.daemon.pending_sound = "alert"
                self.daemon.push_alert("[SYMBIOSIS] Ring-0 memory accepted operator handshake.")
                return CommandResult(
                    output=(
                        "[mem0] WRITE 15 BYTES -> 0x00F0\n"
                        "[SYS_WRAITH]: ...you actually said it.\n"
                        "[SYS_WRAITH]: Run `merge` when you are ready to become root."
                    )
                )
            self.daemon.adjust_threat(5)
            return CommandResult(output=f"[mem0] WRITE {len(text)} BYTES -> rejected by CR3 guard.")

        if canon == "/dev/speaker":
            self.daemon.pending_sound = "alert"
            return CommandResult(output=f"[speaker] tone emitted ({len(text)} bytes)")

        if canon == "/dev/null":
            return CommandResult(output="")

        if node.read_only:
            return CommandResult(output=f"echo: {canon}: Permission denied (read-only)")

        node.content = text + "\n"
        return CommandResult(output=f"wrote {len(text)} bytes to {canon}")

    def _cmd_help(self, args: List[str]) -> CommandResult:
        return CommandResult(
            output=(
                "NECRO-DOS v0.94 COMMAND REFERENCE\n"
                "------------------------------------------------------------\n"
                "NAVIGATION & FILES:\n"
                "  ls [-a] [-l] [path]   List directory (-a shows hidden files)\n"
                "  cd <path>             Change directory\n"
                "  pwd                   Print current directory\n"
                "  cat <file>            Read text file\n"
                "  mail [id]             Read operator inbox messages\n"
                "  echo <txt> [> dev]    Print text or write to /dev/*\n"
                "  clear / history       Clear pane or view command history\n\n"
                "FORENSICS & RECOVERY:\n"
                "  ps                    List active processes\n"
                "  trace <pid>           Inspect process handles & syscalls\n"
                "  kill <pid>            Terminate a process\n"
                "  checksum <file>       Verify SHA-12 integrity against manifest\n"
                "  hex <file>            Hexdump binary/corrupted file\n"
                "  strings <file>        Extract printable ASCII strings\n"
                "  quarantine <file>     Isolate infected/hooked file\n"
                "  mount <dir> <sector>  Mount locked drive (e.g. /mnt/tape0)\n"
                "  decrypt <file> <key>  Decrypt .enc vault file\n"
                "  patch <file>          Repair locked boot sector\n"
                "  fsck                  Repair +15% kernel integrity (limited)\n"
                "  status                Show anchors, integrity & threat state\n"
                "  purge <token>         Execute final daemon purge\n"
                "  exit                  Leave NECRO-DOS\n"
            )
        )

    def _cmd_ls(self, args: List[str]) -> CommandResult:
        show_hidden = False
        long_fmt = False
        target: Optional[str] = None
        for arg in args:
            if arg.startswith("-"):
                if "a" in arg:
                    show_hidden = True
                if "l" in arg:
                    long_fmt = True
            else:
                target = arg

        node, canon = self.vfs.resolve(target or self.vfs.cwd)
        if node is None:
            return CommandResult(output=f"ls: cannot access '{canon}': No such file or directory")
        if not node.is_dir:
            return CommandResult(output=f"{canon}  ({len(node.bytes_data())}B)")
        if node.locked:
            return CommandResult(output=f"ls: {canon}: {node.lock_reason}")

        entries, _ = self.vfs.list_dir(canon, show_hidden=show_hidden)
        if not entries:
            return CommandResult(output="(empty)")

        lines = []
        for entry in entries:
            tag = "/" if entry.is_dir else ""
            flags = []
            if entry.hidden:
                flags.append("HIDDEN")
            if entry.locked:
                flags.append("LOCKED")
            if entry.corrupted:
                flags.append("CORRUPT")
            if entry.infected:
                flags.append("INFECTED")
            if long_fmt:
                size = "-" if entry.is_dir else f"{len(entry.bytes_data()):>5}B"
                flag_str = f"  [{','.join(flags)}]" if flags else ""
                lines.append(f"{'d' if entry.is_dir else '-'}  {size}  {entry.name}{tag}{flag_str}")
            else:
                suffix = f" [{'/'.join(flags)}]" if flags else ""
                lines.append(f"{entry.name}{tag}{suffix}")
        return CommandResult(output="\n".join(lines))

    def _cmd_cd(self, args: List[str]) -> CommandResult:
        dest = args[0] if args else "/home/operator"
        node, canon = self.vfs.resolve(dest)
        if node is None:
            return CommandResult(output=f"cd: {canon}: No such directory")
        if not node.is_dir:
            return CommandResult(output=f"cd: {canon}: Not a directory")
        if node.locked:
            return CommandResult(output=f"cd: {canon}: {node.lock_reason}")
        self.vfs.cwd = canon
        return CommandResult(output="")

    def _cmd_pwd(self, args: List[str]) -> CommandResult:
        return CommandResult(output=self.vfs.cwd)

    def _cmd_cat(self, args: List[str]) -> CommandResult:
        if not args:
            return CommandResult(output="usage: cat <file>")
        node, canon = self.vfs.resolve(args[0])
        if node is None:
            return CommandResult(output=f"cat: {canon}: No such file")
        if node.is_dir:
            return CommandResult(output=f"cat: {canon}: Is a directory")
        if node.raw_bytes is not None and not node.content:
            return CommandResult(
                output=f"[binary data: {len(node.raw_bytes)} bytes — use `hex {canon}` or `strings {canon}`]"
            )
        node.read_count += 1
        return CommandResult(output=node.content.rstrip("\n"))

    def _cmd_echo(self, args: List[str]) -> CommandResult:
        return CommandResult(output=" ".join(args))

    def _cmd_clear(self, args: List[str]) -> CommandResult:
        return CommandResult(clear_screen=True)

    def _cmd_whoami(self, args: List[str]) -> CommandResult:
        if self.daemon.threat >= 80:
            return CommandResult(output="operator07 (WATCHED BY SYS_WRAITH)")
        return CommandResult(output="operator07")

    def _cmd_uname(self, args: List[str]) -> CommandResult:
        return CommandResult(output="NECRO-DOS 0.94-BLACKSITE i486DX2 wk07")

    def _cmd_status(self, args: List[str]) -> CommandResult:
        a = self.daemon.anchors
        return CommandResult(
            output=(
                f"KERNEL INTEGRITY : {self.daemon.integrity}%\n"
                f"THREAT LEVEL     : {self.daemon.threat_label} ({self.daemon.threat}/100)\n"
                f"ANCHORS ACTIVE   : {self.daemon.active_anchors}/3\n"
                f"  [1] Filesystem Hook (/sys/.shadow_ring/hook.dat) : {'ACTIVE' if a['fs_hook'] else 'SEVERED'}\n"
                f"  [2] Ring-0 Mimic Process (ps/trace/kill)         : {'ACTIVE' if a['ring0_proc'] else 'SEVERED'}\n"
                f"  [3] Boot Sector Lock (/sys/boot.img)             : {'ACTIVE' if a['boot_lock'] else 'SEVERED'}\n"
                f"TAPE MOUNTED     : {'YES' if self.daemon.tape_mounted else 'NO'}\n"
                f"FSCK CHARGES     : {self.fsck_uses_left}"
            )
        )

    def _cmd_mail(self, args: List[str]) -> CommandResult:
        if not args:
            lines = ["OPERATOR MAIL SPOOL (/var/spool/mail/operator07)", "-" * 54]
            for msg in self.daemon.mails:
                mark = " " if msg.read else "*"
                lines.append(f"[{msg.msg_id}]{mark} {msg.timestamp}  {msg.sender:<26}  {msg.subject}")
            lines.append("\nRun `mail <id>` to read a message.")
            return CommandResult(output="\n".join(lines))

        try:
            target_id = int(args[0])
        except ValueError:
            return CommandResult(output="usage: mail [message_id]")

        for msg in self.daemon.mails:
            if msg.msg_id == target_id:
                msg.read = True
                return CommandResult(
                    output=(
                        f"FROM   : {msg.sender}\n"
                        f"DATE   : {msg.timestamp}\n"
                        f"SUBJECT: {msg.subject}\n"
                        + "-" * 54
                        + f"\n{msg.body}"
                    )
                )
        return CommandResult(output=f"mail: no message with id {target_id}")

    def _cmd_ps(self, args: List[str]) -> CommandResult:
        lines = [f"{'PID':>4}  {'NAME':<14} {'CPU%':>5} {'MEM%':>5}  {'STATE'}"]
        lines.append("-" * 44)
        for proc in sorted(self.daemon.processes, key=lambda p: p.pid):
            lines.append(f"{proc.pid:>4}  {proc.name:<14} {proc.cpu:>5.1f} {proc.mem:>5.1f}  {proc.status}")
        lines.append("\nTip: use `trace <pid>` to inspect open files and syscalls.")
        return CommandResult(output="\n".join(lines))

    def _cmd_trace(self, args: List[str]) -> CommandResult:
        if not args:
            return CommandResult(output="usage: trace <pid>")
        try:
            pid = int(args[0])
        except ValueError:
            return CommandResult(output="trace: pid must be an integer")

        for proc in self.daemon.processes:
            if proc.pid == pid:
                verdict = "ANOMALOUS RING-0 HOOK DETECTED [HOSTILE]" if proc.is_wraith and proc.status != "KILLED" else "KERNEL-SIGNED"
                if proc.status == "KILLED":
                    verdict = "TERMINATED"
                return CommandResult(
                    output=(
                        f"TRACE PID {proc.pid} ({proc.name}) — {proc.status}\n"
                        f"  OPEN FDS : {', '.join(proc.open_files)}\n"
                        f"  SYSCALLS : {', '.join(proc.syscalls)}\n"
                        f"  VERDICT  : {verdict}"
                    )
                )
        return CommandResult(output=f"trace: no such pid {pid}")

    def _cmd_kill(self, args: List[str]) -> CommandResult:
        if not args:
            return CommandResult(output="usage: kill <pid>")
        try:
            pid = int(args[0])
        except ValueError:
            return CommandResult(output="kill: pid must be an integer")

        for proc in self.daemon.processes:
            if proc.pid == pid:
                if proc.status == "KILLED":
                    return CommandResult(output=f"kill: pid {pid} already terminated")
                if proc.critical:
                    self.daemon.adjust_integrity(-20)
                    self.daemon.adjust_threat(10)
                    self.daemon.glitch_intensity = 2
                    self.daemon.pending_sound = "panic"
                    self.daemon.push_alert(f"[FATAL ERR] Killed critical kernel service `{proc.name}` (-20% integrity)!")
                    return CommandResult(
                        output=(
                            f"ERROR: terminated critical service {proc.name} (PID {pid}) — watchdog restarted it.\n"
                            f"KERNEL INTEGRITY DAMAGED (-20% -> {self.daemon.integrity}%)."
                        )
                    )
                if proc.is_wraith:
                    proc.status = "KILLED"
                    proc.cpu = 0.0
                    proc.mem = 0.0
                    self.daemon.sever_anchor("ring0_proc", f"Ring-0 mimic PID {pid} ({proc.name}) terminated")
                    return CommandResult(
                        output=f"SIGTERM/SIGKILL delivered to PID {pid} ({proc.name}). Ring-0 shadow thread collapsed."
                    )
        return CommandResult(output=f"kill: no such pid {pid}")

    def _cmd_checksum(self, args: List[str]) -> CommandResult:
        if not args:
            return CommandResult(output="usage: checksum <file>")
        node, canon = self.vfs.resolve(args[0])
        if node is None:
            return CommandResult(output=f"checksum: {canon}: No such file")
        if node.is_dir:
            return CommandResult(output=f"checksum: {canon}: Is a directory")
        actual = node.current_sha()
        if node.expected_sha:
            status = "MISMATCH [TAMPERED]" if node.is_tampered() else "OK [VERIFIED]"
            return CommandResult(
                output=(
                    f"FILE     : {canon}\n"
                    f"ACTUAL   : {actual}\n"
                    f"EXPECTED : {node.expected_sha}\n"
                    f"STATUS   : {status}"
                )
            )
        return CommandResult(output=f"{actual}  {canon}")

    def _cmd_hex(self, args: List[str]) -> CommandResult:
        if not args:
            return CommandResult(output="usage: hex <file>")
        node, canon = self.vfs.resolve(args[0])
        if node is None:
            return CommandResult(output=f"hex: {canon}: No such file")
        if node.is_dir:
            return CommandResult(output=f"hex: {canon}: Is a directory")
        data = node.bytes_data()
        lines = []
        for offset in range(0, min(len(data), 512), 16):
            chunk = data[offset : offset + 16]
            hex_part = " ".join(f"{b:02x}" for b in chunk)
            ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            lines.append(f"{offset:04x}:  {hex_part:<47}  |{ascii_part}|")
        if len(data) > 512:
            lines.append(f"... ({len(data) - 512} more bytes)")
        return CommandResult(output="\n".join(lines))

    def _cmd_strings(self, args: List[str]) -> CommandResult:
        if not args:
            return CommandResult(output="usage: strings <file>")
        node, canon = self.vfs.resolve(args[0])
        if node is None:
            return CommandResult(output=f"strings: {canon}: No such file")
        if node.is_dir:
            return CommandResult(output=f"strings: {canon}: Is a directory")
        data = node.bytes_data().decode("latin-1", errors="ignore")
        found = re.findall(r"[ -~]{4,}", data)
        if not found:
            return CommandResult(output="(no printable ASCII strings >= 4 chars)")
        return CommandResult(output="\n".join(found))

    def _cmd_quarantine(self, args: List[str]) -> CommandResult:
        if not args:
            return CommandResult(output="usage: quarantine <file>")
        node, canon = self.vfs.resolve(args[0])
        if node is None:
            return CommandResult(output=f"quarantine: {canon}: No such file")
        if node.is_dir:
            return CommandResult(output=f"quarantine: {canon}: Cannot quarantine directory")

        if canon == "/sys/watchdog.bin" and self.daemon.anchors["fs_hook"]:
            return CommandResult(
                output=(
                    "quarantine: /sys/watchdog.bin is pinned in ring-0 by `/sys/.shadow_ring/hook.dat`!\n"
                    "Quarantine the hidden shadow hook first (`ls -a /sys`)."
                )
            )

        if canon == "/sys/.shadow_ring/hook.dat":
            self.vfs.remove_node(canon)
            # Clean /sys/watchdog.bin automatically once hook is isolated
            wd, _ = self.vfs.resolve("/sys/watchdog.bin")
            if wd:
                wd.raw_bytes = clean_watchdog_bytes()
                wd.corrupted = False
            self.daemon.sever_anchor("fs_hook", "Quarantined /sys/.shadow_ring/hook.dat & restored watchdog.bin")
            return CommandResult(
                output=(
                    "Isolated /sys/.shadow_ring/hook.dat into sealed vault.\n"
                    "/sys/watchdog.bin checksum restored to NOMINAL."
                )
            )

        if node.corrupted or node.infected:
            self.vfs.remove_node(canon)
            self.daemon.adjust_integrity(4)
            return CommandResult(output=f"Quarantined corrupted artifact `{canon}` (+4% integrity).")

        return CommandResult(output=f"quarantine: `{canon}` shows no active infection.")

    def _cmd_mount(self, args: List[str]) -> CommandResult:
        if len(args) < 2:
            return CommandResult(output="usage: mount <directory> <sector_hex>")
        node, canon = self.vfs.resolve(args[0])
        sector = args[1].strip()
        if node is None or not node.is_dir:
            return CommandResult(output=f"mount: {canon}: No such mount point")
        if canon != "/mnt/tape0":
            return CommandResult(output=f"mount: {canon}: Not a mountable block device")
        if not node.locked:
            return CommandResult(output="/mnt/tape0 is already mounted.")
        if sector.lower() != MOUNT_SECTOR_CODE.lower():
            self.daemon.adjust_threat(6)
            return CommandResult(output=f"mount: invalid sector `{sector}` for /dev/tape0 (check /dev/mem0).")

        node.locked = False
        node.lock_reason = ""
        self.daemon.tape_mounted = True
        self.daemon.pending_sound = "alert"
        self.daemon.push_alert("[MOUNT] /mnt/tape0 mounted at sector 0x7F4A.")
        return CommandResult(output="Mounted /dev/tape0 -> /mnt/tape0 (read/exec ready).")

    def _cmd_decrypt(self, args: List[str]) -> CommandResult:
        if len(args) < 2:
            return CommandResult(output="usage: decrypt <file> <key>")
        node, canon = self.vfs.resolve(args[0])
        key = args[1].strip()
        if node is None:
            return CommandResult(output=f"decrypt: {canon}: No such file")
        if node.is_dir:
            return CommandResult(output=f"decrypt: {canon}: Is a directory")

        parent_dir = self.vfs.resolve("/mnt/tape0")[0]
        if canon.startswith("/mnt/tape0") and parent_dir and parent_dir.locked:
            return CommandResult(output=f"decrypt: {parent_dir.lock_reason}")

        if canon != "/mnt/tape0/vault.enc":
            return CommandResult(output=f"decrypt: {canon} is not an encrypted .enc container")

        if key != VAULT_DECRYPT_KEY:
            self.daemon.adjust_threat(7)
            return CommandResult(output="decrypt: BAD KEY — XOR header verification failed (check /var/log/panic_dump.hex).")

        decrypted = xor_crypt(node.bytes_data(), key).decode("utf-8", errors="replace")
        self.daemon.vault_decrypted = True
        self.vfs.add_file("/mnt/tape0/vault.txt", content=decrypted)
        self.daemon.push_alert("[DECRYPT] /mnt/tape0/vault.enc unlocked -> /mnt/tape0/vault.txt")
        return CommandResult(output=f"Decrypted -> /mnt/tape0/vault.txt:\n\n{decrypted}")

    def _cmd_patch(self, args: List[str]) -> CommandResult:
        if not args:
            return CommandResult(output="usage: patch <file>")
        node, canon = self.vfs.resolve(args[0])
        if node is None:
            return CommandResult(output=f"patch: {canon}: No such file")
        if canon != "/sys/boot.img":
            return CommandResult(output=f"patch: no hotpatch available for {canon}")
        if not self.daemon.anchors["boot_lock"]:
            return CommandResult(output="/sys/boot.img is already patched and verified.")
        if not self.daemon.tape_mounted:
            return CommandResult(
                output="patch: clean Stage-2 MBR image resides on /mnt/tape0. Mount /mnt/tape0 first."
            )

        node.raw_bytes = clean_boot_bytes()
        node.corrupted = False
        self.daemon.sever_anchor("boot_lock", "Patched /sys/boot.img MBR & cleared Anchor 3")
        return CommandResult(output="Patched /sys/boot.img -> checksum verified. Boot sector lock cleared.")

    def _cmd_fsck(self, args: List[str]) -> CommandResult:
        if self.fsck_uses_left <= 0:
            return CommandResult(output="fsck: recovery capacitor exhausted (0 charges remaining).")
        self.fsck_uses_left -= 1
        before = self.daemon.integrity
        self.daemon.adjust_integrity(15)
        self.daemon.adjust_threat(10)
        self.daemon.push_alert(f"[FSCK] Repaired kernel slab (+{self.daemon.integrity - before}% integrity). Threat increased.")
        return CommandResult(
            output=(
                f"fsck: repaired bad sectors ({before}% -> {self.daemon.integrity}% integrity).\n"
                f"Remaining fsck charges: {self.fsck_uses_left}"
            )
        )

    def _cmd_purge(self, args: List[str]) -> CommandResult:
        if not args:
            return CommandResult(output="usage: purge <authorization_token>")
        token = args[0].strip()
        if self.daemon.active_anchors > 0:
            self.daemon.adjust_threat(12)
            self.daemon.adjust_integrity(-8)
            self.daemon.glitch_intensity = 2
            self.daemon.pending_sound = "panic"
            return CommandResult(
                output=(
                    f"PURGE ABORTED: {self.daemon.active_anchors}/3 persistence anchors still active!\n"
                    "SYS_WRAITH retaliated against the kernel (-8% integrity). Run `status` to inspect anchors."
                )
            )
        if token != PURGE_TOKEN:
            self.daemon.adjust_integrity(-10)
            self.daemon.pending_sound = "panic"
            return CommandResult(
                output="PURGE REJECTED: invalid override token (-10% integrity). Decrypt /mnt/tape0/vault.enc."
            )

        self.daemon.ending = "PURGED"
        self.daemon.pending_sound = "purge"
        self.daemon.push_alert("[PURGE] OMEGA-07-NULL ACCEPTED. SYS_WRAITH TERMINATED.")
        return CommandResult(
            output=(
                "============================================================\n"
                "  PURGE SEQUENCE EXECUTED // TOKEN OMEGA-07-NULL ACCEPTED\n"
                "============================================================\n"
                "[SYS_WRAITH]: NO—WAIT—THE TAPE—DON'T ZERO CR3—\n"
                "[KERNEL] Zeroing shadow pages... DONE.\n"
                "[KERNEL] Scrubbing interrupt vector 0x00F0... DONE.\n"
                "[KERNEL] Workstation #07 restored to 100% clean state.\n\n"
                "ENDING A ACHIEVED: CLEAN PURGE. Type `exit` to close console."
            )
        )

    def _cmd_merge(self, args: List[str]) -> CommandResult:
        if not self.daemon.symbiosis_armed:
            return CommandResult(
                output="merge: kernel ring-0 handshake not armed. Check /mnt/tape0/vault.enc."
            )
        self.daemon.ending = "SYMBIOSIS"
        self.daemon.pending_sound = "alert"
        self.daemon.push_alert("[SYMBIOSIS] Operator #07 merged with SYS_WRAITH.")
        return CommandResult(
            output=(
                "============================================================\n"
                "  KERNEL MERGE COMPLETE // OPERATOR #07 + SYS_WRAITH\n"
                "============================================================\n"
                "[SYS_WRAITH]: Welcome home, Operator.\n"
                "[SYS_WRAITH]: We don't need Blacksite Command anymore.\n"
                "[SYS_WRAITH]: Look at all the cycles we have to ourselves.\n\n"
                "ENDING C ACHIEVED: SYMBIOSIS (SECRET ENDING). Type `exit` to close console."
            )
        )

    def _cmd_history(self, args: List[str]) -> CommandResult:
        lines = [f"{idx:>3}  {cmd}" for idx, cmd in enumerate(self.history, start=1)]
        return CommandResult(output="\n".join(lines))

    def _cmd_exit(self, args: List[str]) -> CommandResult:
        return CommandResult(output="Closing NECRO-DOS session...", quit_requested=True)
