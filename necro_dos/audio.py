"""Non-blocking retro PC-speaker audio cues for NECRO-DOS."""

from __future__ import annotations

import sys
import threading
from typing import List, Tuple


class RetroAudio:
    """Plays short async PC-speaker tones on Windows, no-op elsewhere or when muted."""

    def __init__(self, muted: bool = False) -> None:
        self.muted = muted
        self._has_winsound = False
        if not muted and sys.platform == "win32":
            try:
                import winsound  # noqa: F401
                self._has_winsound = True
            except ImportError:
                self._has_winsound = False

    def play(self, cue: str) -> None:
        """Fire a named sound cue asynchronously ('boot', 'alert', 'glitch', 'panic', 'purge')."""
        if self.muted or not self._has_winsound:
            return
        patterns: dict[str, List[Tuple[int, int]]] = {
            "boot": [(440, 60), (660, 60), (880, 90)],
            "alert": [(520, 45), (390, 65)],
            "glitch": [(180, 35), (740, 25), (140, 45)],
            "panic": [(220, 80), (165, 90), (130, 120)],
            "purge": [(523, 70), (659, 70), (784, 70), (1046, 140)],
        }
        seq = patterns.get(cue)
        if not seq:
            return

        def _worker() -> None:
            try:
                import winsound
                for freq, dur in seq:
                    winsound.Beep(freq, dur)
            except Exception:
                pass

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
