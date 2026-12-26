"""Lokales Windows-Terminal für die interaktive Codex-CLI (#277)."""
from __future__ import annotations

import os
import signal
import subprocess
import time

import pyte
from winpty import PTY


class Konsole:
    """Ein fester Zeichenbereich. Nur der Lesefaden verarbeitet Steuerzeichen."""

    def __init__(self, befehl: list[str], umgebung: dict[str, str], cwd: str | None):
        self.bildschirm = pyte.Screen(96, 26)
        self.strom = pyte.Stream(self.bildschirm)
        self.pty = PTY(96, 26)
        # Expliziter Umgebungsblock, auch bei leerer Positivliste nie vererben.
        env = dict(umgebung, TERM="xterm-256color")
        block = "\0".join(f"{k}={v}" for k, v in sorted(env.items())) + "\0"
        args = " " + subprocess.list2cmdline(befehl[1:]) if len(befehl) > 1 else None
        if not self.pty.spawn(befehl[0], cmdline=args, cwd=cwd or os.getcwd(), env=block):
            raise OSError("Codex konnte nicht gestartet werden.")

    def poll(self):
        if self.pty.isalive():
            return None
        code = self.pty.get_exitstatus()
        return code if code is not None else -1

    def ausgabe(self):
        while True:
            try:
                daten = self.pty.read(blocking=False)
            except Exception:
                if self.poll() is not None:
                    return
                raise
            if daten:
                self.strom.feed(daten)
                yield "\n".join(z.rstrip() for z in self.bildschirm.display).rstrip()
            elif self.poll() is not None:
                return
            else:
                time.sleep(0.05)

    def senden(self, text: str):
        self.pty.write(text)

    def terminate(self):
        if self.poll() is None:
            os.kill(self.pty.pid, signal.SIGTERM)

    def wait(self, timeout: float):
        bis = time.monotonic() + timeout
        while self.poll() is None:
            if time.monotonic() >= bis:
                raise subprocess.TimeoutExpired("Codex", timeout)
            time.sleep(0.03)

    kill = terminate
