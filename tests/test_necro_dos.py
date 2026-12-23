"""Automated tests for NECRO-DOS v0.94 VFS, daemon AI, commands, TUI helpers, and endings."""

from __future__ import annotations

import unittest

from necro_dos.commands import ShellEngine
from necro_dos.daemon import WraithDaemon
from necro_dos.lore import MOUNT_SECTOR_CODE, PURGE_TOKEN, SYMBIOSIS_PHRASE, VAULT_DECRYPT_KEY, build_initial_vfs
from necro_dos.tui import ANSI_GREEN, ANSI_RESET, clip_ansi, pad_ansi, vis_len


def make_game(seed: int = 42):
    vfs = build_initial_vfs()
    daemon = WraithDaemon(vfs, seed=seed)
    shell = ShellEngine(vfs, daemon)
    return vfs, daemon, shell


class TestVFSAndForensics(unittest.TestCase):
    def test_path_normalization_and_completion(self):
        vfs, _, _ = make_game()
        self.assertEqual(vfs.normalize_path("C:\\sys\\..\\var\\log"), "/var/log")
        self.assertEqual(vfs.normalize_path("~/notes.txt"), "/home/operator/notes.txt")
        matches = vfs.complete_path("READ")
        self.assertEqual(matches, ["README.txt"])

    def test_hidden_files_and_forensics(self):
        _, _, shell = make_game()
        ls_normal = shell.execute("ls /sys").output
        self.assertNotIn(".shadow_ring", ls_normal)

        ls_all = shell.execute("ls -a /sys").output
        self.assertIn(".shadow_ring", ls_all)

        chk = shell.execute("checksum /sys/watchdog.bin").output
        self.assertIn("MISMATCH [TAMPERED]", chk)

        wd_strings = shell.execute("strings /sys/watchdog.bin").output
        self.assertIn("/sys/.shadow_ring/hook.dat", wd_strings)

        mem_strings = shell.execute("strings /dev/mem0").output
        self.assertIn(MOUNT_SECTOR_CODE, mem_strings)

        panic_hex = shell.execute("hex /var/log/panic_dump.hex").output
        self.assertIn(VAULT_DECRYPT_KEY, panic_hex)


class TestEndingsAndDaemonAI(unittest.TestCase):
    def test_clean_purge_ending_a(self):
        _, daemon, shell = make_game()

        # Premature purge is rejected
        res_early = shell.execute(f"purge {PURGE_TOKEN}")
        self.assertIn("PURGE ABORTED", res_early.output)
        self.assertIsNone(daemon.ending)

        # Anchor 1: watchdog pinned until hook.dat quarantined
        res_pin = shell.execute("quarantine /sys/watchdog.bin")
        self.assertIn("pinned in ring-0", res_pin.output)

        res_a1 = shell.execute("quarantine /sys/.shadow_ring/hook.dat")
        self.assertIn("restored to NOMINAL", res_a1.output)
        self.assertFalse(daemon.anchors["fs_hook"])
        self.assertIn("OK [VERIFIED]", shell.execute("checksum /sys/watchdog.bin").output)

        # Anchor 2: trace & kill the mimic PID (not innocent PID 1)
        wraith = daemon.get_wraith_process()
        self.assertIsNotNone(wraith)
        trace_out = shell.execute(f"trace {wraith.pid}").output
        self.assertIn("HOSTILE", trace_out)

        res_a2 = shell.execute(f"kill {wraith.pid}")
        self.assertIn("Ring-0 shadow thread collapsed", res_a2.output)
        self.assertFalse(daemon.anchors["ring0_proc"])

        # Anchor 3: mount tape, decrypt vault, patch boot.img
        self.assertIn("unmounted", shell.execute("ls /mnt/tape0").output)
        res_mount = shell.execute(f"mount /mnt/tape0 {MOUNT_SECTOR_CODE}")
        self.assertIn("Mounted", res_mount.output)

        res_dec = shell.execute(f"decrypt /mnt/tape0/vault.enc {VAULT_DECRYPT_KEY}")
        self.assertIn(PURGE_TOKEN, res_dec.output)

        res_a3 = shell.execute("patch /sys/boot.img")
        self.assertIn("Boot sector lock cleared", res_a3.output)
        self.assertFalse(daemon.anchors["boot_lock"])
        self.assertEqual(daemon.active_anchors, 0)

        # Final purge
        res_purge = shell.execute(f"purge {PURGE_TOKEN}")
        self.assertIn("ENDING A ACHIEVED", res_purge.output)
        self.assertEqual(daemon.ending, "PURGED")

    def test_assimilation_ending_b(self):
        _, daemon, shell = make_game()
        # Repeatedly killing critical service PID 1 shreds integrity to 0%
        for _ in range(5):
            shell.execute("kill 1")
        self.assertEqual(daemon.integrity, 0)
        self.assertEqual(daemon.ending, "ASSIMILATED")

    def test_symbiosis_secret_ending_c(self):
        _, daemon, shell = make_game()
        # Try merge before arming
        self.assertIn("not armed", shell.execute("merge").output)

        res_echo = shell.execute(f"echo {SYMBIOSIS_PHRASE} > /dev/mem0")
        self.assertIn("Run `merge`", res_echo.output)
        self.assertTrue(daemon.symbiosis_armed)

        res_merge = shell.execute("merge")
        self.assertIn("ENDING C ACHIEVED", res_merge.output)
        self.assertEqual(daemon.ending, "SYMBIOSIS")

    def test_haunting_mutations_and_fsck(self):
        _, daemon, shell = make_game()
        first_readme = shell.execute("cat /home/operator/README.txt").output
        self.assertIn("EMERGENCY INCIDENT BRIEF", first_readme)

        daemon.adjust_threat(25)  # push threat >= 35
        daemon.tick()
        second_readme = shell.execute("cat /home/operator/README.txt").output
        self.assertIn("PUT THE KEYBOARD DOWN", second_readme)
        self.assertIn("DO_NOT_OPEN.txt", shell.execute("ls /home/operator").output)

        # Damage and repair with fsck
        daemon.adjust_integrity(-30)
        before = daemon.integrity
        res_fsck = shell.execute("fsck")
        self.assertEqual(daemon.integrity, before + 15)
        self.assertIn("Remaining fsck charges: 2", res_fsck.output)

    def test_ansi_layout_helpers(self):
        colored = f"{ANSI_GREEN}HELLO{ANSI_RESET}"
        self.assertEqual(vis_len(colored), 5)
        padded = pad_ansi(colored, 10)
        self.assertEqual(vis_len(padded), 10)
        clipped = clip_ansi(colored, 3)
        self.assertEqual(vis_len(clipped), 3)


if __name__ == "__main__":
    unittest.main()
