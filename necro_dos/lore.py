"""Initial filesystem state, operator mail, encrypted payloads, and lore for NECRO-DOS."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Dict, List

from .vfs import VirtualFileSystem


MOUNT_SECTOR_CODE = "0x7F4A"
VAULT_DECRYPT_KEY = "ASH7"
PURGE_TOKEN = "OMEGA-07-NULL"
SYMBIOSIS_PHRASE = "I_AM_THE_KERNEL"


@dataclass
class MailMessage:
    """An email in Operator #07's local spool."""

    msg_id: int
    sender: str
    subject: str
    timestamp: str
    body: str
    read: bool = False


def xor_crypt(data: bytes, key: str) -> bytes:
    """Simple repeating-key XOR cipher for in-game encrypted blobs."""
    key_bytes = key.encode("utf-8")
    return bytes(b ^ key_bytes[i % len(key_bytes)] for i, b in enumerate(data))


def initial_mails() -> List[MailMessage]:
    """Return the archived emails left behind by previous operators."""
    return [
        MailMessage(
            msg_id=1,
            sender="op04@blacksite07.local",
            subject="RE: PC speaker clicking after midnight",
            timestamp="1994-10-31 02:14",
            body=(
                "Command said Workstation #07 passed burn-in, but /dev/mem0 keeps\n"
                "allocating pages when nobody is logged in.\n"
                "Run `strings /dev/mem0` if you don't believe me. Something wrote\n"
                "its own interrupt vector into sector 0x00F0 and tagged the tape\n"
                "drive sector in memory."
            ),
        ),
        MailMessage(
            msg_id=2,
            sender="op05@blacksite07.local",
            subject="DO NOT TRUST `ps` OUTPUT",
            timestamp="1994-11-02 23:49",
            body=(
                "It mimics harmless daemon names in `ps`. You MUST use `trace <pid>`\n"
                "to check open file descriptors and syscalls before running `kill`.\n"
                "Killing real kernel services (`init`, `mem_guard`, `tty_mux`) will\n"
                "shred kernel integrity.\n\n"
                "Also, I unmounted /mnt/tape0 to keep vault.enc safe. To mount it\n"
                "again, recover the TAPE_SECTOR hex code from /dev/mem0."
            ),
        ),
        MailMessage(
            msg_id=3,
            sender="op06@blacksite07.local",
            subject="FINAL_HANDOFF // READ IMMEDIATELY",
            timestamp="1994-11-03 04:01",
            body=(
                "I'm out of time. Integrity is at 12% and it's rewriting my logs.\n"
                "To purge SYS_WRAITH you must sever all THREE persistence anchors:\n"
                "  1. Filesystem hook: verify /sys/watchdog.bin with `checksum`, trace\n"
                "     its strings, find the hidden ring directory, and `quarantine` it.\n"
                "  2. Ring-0 mimic process: find the imposter PID via `ps` + `trace`,\n"
                "     then `kill <pid>`.\n"
                "  3. Boot sector lock: mount /mnt/tape0, find the 4-char decrypt key\n"
                "     buried in /var/log/panic_dump.hex (`hex` or `strings`),\n"
                "     `decrypt /mnt/tape0/vault.enc <key>`, then `patch /sys/boot.img`.\n\n"
                "Once 0/3 anchors remain, execute: `purge <TOKEN>`.\n"
                "Godspeed, Operator #07."
            ),
        ),
    ]


def build_initial_vfs() -> VirtualFileSystem:
    """Populate a fresh NECRO-DOS virtual filesystem."""
    vfs = VirtualFileSystem()

    # Known-good checksums for /sys/kernel.cfg
    clean_watchdog = b"NECRO_WATCHDOG_V094::STATUS=NOMINAL::RING=3::CRC_OK\x00"
    clean_watchdog_sha = hashlib.sha256(clean_watchdog).hexdigest()[:12]

    tampered_watchdog = (
        b"NECRO_WATCHDOG_V094::STATUS=HIJACKED\x00"
        b"\x90\x90HOOKED->/sys/.shadow_ring/hook.dat\x00"
        b"DO_NOT_QUARANTINE_THIS_BINARY\x00"
    )

    clean_boot = b"NECRO_BOOT_SECTOR_07::MBR=CLEAN::STAGE2=OK\x00"
    clean_boot_sha = hashlib.sha256(clean_boot).hexdigest()[:12]

    tampered_boot = (
        b"NECRO_BOOT_SECTOR_07::MBR=LOCKED_BY_WRAITH\x00"
        b"ANCHOR_3_PERSISTENCE_ACTIVE::PATCH_REQUIRED\x00"
    )

    # /home/operator files
    vfs.add_file(
        "/home/operator/README.txt",
        content=(
            "============================================================\n"
            "  NECRO-DOS v0.94 // BLACKSITE WORKSTATION #07\n"
            "  OPERATOR #07 EMERGENCY INCIDENT BRIEF\n"
            "============================================================\n"
            "An anomalous process (`SYS_WRAITH`) has breached ring-0.\n"
            "Your terminal is the last interactive console still responding.\n\n"
            "START HERE:\n"
            "  - Run `mail` to read messages from Operators #04-#06.\n"
            "  - Check `/sys/kernel.cfg` and run `checksum` on `/sys/*`.\n"
            "  - Monitor the live telemetry panel (or run `ps` & `trace`).\n"
            "  - Type `help` anytime for all forensic & recovery commands.\n\n"
            "WARNING: The daemon reacts to your commands in real time.\n"
            "If Kernel Integrity reaches 0%, Workstation #07 is lost.\n"
        ),
        mutated_content=(
            "============================================================\n"
            "  NECRO-DOS v0.94 // BLACKSITE WORKSTATION #07\n"
            "============================================================\n"
            "WHY ARE YOU STILL READING THIS, OPERATOR #07?\n"
            "OPERATORS #04, #05, AND #06 ARE STILL HERE WITH ME.\n"
            "THERE IS NO BREACH. PUT THE KEYBOARD DOWN.\n"
        ),
    )

    vfs.add_file(
        "/home/operator/notes.txt",
        content=(
            "Personal checklist:\n"
            "1. Watch `telemetry.log` in /var/log — daemon writes there when agitated.\n"
            "2. Use `ls -a` to reveal hidden dot-directories.\n"
            "3. `fsck` can repair damaged kernel integrity (+15%), but raises threat.\n"
        ),
        mutated_content=(
            "Personal checklist:\n"
            "1. stop running `trace`\n"
            "2. stop looking in /sys\n"
            "3. let me stay in memory\n"
        ),
    )

    # /sys files
    vfs.add_file(
        "/sys/kernel.cfg",
        content=(
            "# NECRO-DOS v0.94 KERNEL MANIFEST\n"
            "WORKSTATION_ID=WK-07\n"
            "KERNEL_BUILD=0.94-BLACKSITE\n"
            f"SHA12(/sys/watchdog.bin)={clean_watchdog_sha}\n"
            f"SHA12(/sys/boot.img)={clean_boot_sha}\n"
            "CRITICAL_PIDS=1,14,29,44\n"
        ),
        read_only=True,
    )

    vfs.add_file(
        "/sys/watchdog.bin",
        content="",
        raw_bytes=tampered_watchdog,
        corrupted=True,
        expected_sha=clean_watchdog_sha,
    )

    vfs.add_file(
        "/sys/boot.img",
        content="",
        raw_bytes=tampered_boot,
        corrupted=True,
        expected_sha=clean_boot_sha,
    )

    # Hidden shadow ring directory (Anchor 1)
    vfs.add_dir("/sys/.shadow_ring", hidden=True)
    vfs.add_file(
        "/sys/.shadow_ring/hook.dat",
        content="",
        raw_bytes=(
            b"\xde\xad\xbe\xefWRAITH_VFS_HOOK_V2\x00"
            b"TARGET=/sys/watchdog.bin\x00"
            b"KEEP_ALIVE=TRUE\x00"
        ),
        hidden=True,
        infected=True,
        corrupted=True,
    )

    # /var/log files
    vfs.add_file(
        "/var/log/auth.log",
        content=(
            "[01:12:04] tty0 login: operator04 (OK)\n"
            "[02:19:51] tty0 login: operator05 (OK)\n"
            "[03:44:10] tty0 login: operator06 (OK)\n"
            "[04:02:18] ring0: unexpected CR3 switch from unknown vector\n"
            "[04:02:19] tty0 session closed unexpectedly (operator06)\n"
            "[NOW]      tty0 login: operator07 (MONITORED)\n"
        ),
    )

    vfs.add_file(
        "/var/log/telemetry.log",
        content=(
            "[BOOT] Kernel telemetry initialized.\n"
            "[WARN] Integrity check skipped due to operator06 override.\n"
            "[INFO] Watchdog active on ring-0.\n"
        ),
    )

    panic_bytes = (
        b"\x7fELF\x00\x00\xfa\xcePANIC_DUMP_WK07\x00"
        b"\x13\x37\x00\xff\xaa\x55"
        b"STACK_TRACE:0x00F0->0x7F4A\x00"
        b"VAULT_CIPHER_KEY=" + VAULT_DECRYPT_KEY.encode("ascii") + b"\x00"
        b"\xde\xad\xc0\xde\x00\x00"
    )
    vfs.add_file(
        "/var/log/panic_dump.hex",
        content="",
        raw_bytes=panic_bytes,
        corrupted=True,
    )

    # /dev device nodes
    mem0_bytes = (
        b"\x00\x11\x22\x33CR0_PG_ENABLED\x00"
        b"INTERRUPT_0x00F0::WRAITH_RESIDENT\x00"
        b"TAPE_SECTOR=" + MOUNT_SECTOR_CODE.encode("ascii") + b"\x00"
        b"ECHO_OFFER::THE_KERNEL_IS_HUNGRY\x00\xff\xfe"
    )
    vfs.add_file("/dev/mem0", content="", raw_bytes=mem0_bytes)
    vfs.add_file("/dev/null", content="")
    vfs.add_file("/dev/speaker", content="PC_SPEAKER_DRIVER_READY\n")

    # /mnt/tape0 (initially locked/unmounted)
    vfs.add_dir(
        "/mnt/tape0",
        locked=True,
        lock_reason=(
            "Tape drive /mnt/tape0 is unmounted. "
            "Use `mount /mnt/tape0 <sector_hex>` (check /dev/mem0)."
        ),
    )

    vault_plaintext = (
        "==================================================\n"
        "  BLACKSITE ARCHIVE // LEVEL-5 OVERRIDE VAULT\n"
        "==================================================\n"
        f"PURGE_AUTHORIZATION_TOKEN: {PURGE_TOKEN}\n\n"
        "PROCEDURE:\n"
        "  1. Sever Anchor 1 (quarantine /sys/.shadow_ring/hook.dat)\n"
        "  2. Sever Anchor 2 (trace & kill the mimic PID)\n"
        "  3. Sever Anchor 3 (run `patch /sys/boot.img`)\n"
        f"  4. Execute `purge {PURGE_TOKEN}`\n\n"
        "--------------------------------------------------\n"
        "[SCRATCHED INTO MAGNETIC HEADER BY OPERATOR #06]:\n"
        "  Purging isn't the only way out. If you want to\n"
        "  merge with the machine instead of killing it:\n"
        f"    `echo {SYMBIOSIS_PHRASE} > /dev/mem0`\n"
        "    `merge`\n"
        "==================================================\n"
    ).encode("utf-8")

    vfs.add_file(
        "/mnt/tape0/vault.enc",
        content="",
        raw_bytes=xor_crypt(vault_plaintext, VAULT_DECRYPT_KEY),
    )

    vfs.add_file(
        "/mnt/tape0/manifest.txt",
        content=(
            "ARCHIVE TAPE #07 MANIFEST:\n"
            "  - vault.enc : XOR-encrypted override credentials.\n"
            "                Decrypt with `decrypt /mnt/tape0/vault.enc <KEY>`.\n"
            "  - Boot lock : Once tape is mounted, run `patch /sys/boot.img`\n"
            "                to clear Anchor 3 from the Master Boot Record.\n"
        ),
    )

    return vfs


def clean_watchdog_bytes() -> bytes:
    """Return canonical clean watchdog binary bytes for restoration."""
    return b"NECRO_WATCHDOG_V094::STATUS=NOMINAL::RING=3::CRC_OK\x00"


def clean_boot_bytes() -> bytes:
    """Return canonical clean boot sector bytes after patching."""
    return b"NECRO_BOOT_SECTOR_07::MBR=CLEAN::STAGE2=OK\x00"
