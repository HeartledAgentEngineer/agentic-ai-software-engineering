"""Desktop- und Fenstersteuerung für OrbitDesk (Multi-Monitor & Terminal-Kachelung)."""
from __future__ import annotations

import ctypes
import os
import subprocess
import threading
from pathlib import Path
from typing import Any

from . import chat_discovery, modi, paare, sprach_zentrale


def monitore_ermitteln() -> list[tuple[int, int, int, int]]:
    """Ermittelt alle Monitore als (left, top, right, bottom) über die Win32 API."""
    try:
        user32 = ctypes.windll.user32
        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]
        monitors: list[tuple[int, int, int, int]] = []
        def cb(hMonitor, hdcMonitor, lprcMonitor, dwData):
            r = lprcMonitor.contents
            monitors.append((int(r.left), int(r.top), int(r.right), int(r.bottom)))
            return True
        MONITORENUMPROC = ctypes.WINFUNCTYPE(
            ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(RECT), ctypes.c_void_p
        )
        user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(cb), 0)
        return monitors
    except Exception:
        # Fallback auf Standard-Auflösung
        return [(0, 0, 1920, 1080)]


def berechne_quadranten(monitor: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
    """Teilt einen Monitor (left, top, right, bottom) in 4 Quadranten (x, y, w, h) auf."""
    left, top, right, bottom = monitor
    width = right - left
    height = bottom - top
    half_w = width // 2
    half_h = height // 2

    return [
        (left, top, half_w, half_h),                    # Oben Links
        (left + half_w, top, half_w, half_h),           # Oben Rechts
        (left, top + half_h, half_w, half_h),           # Unten Links
        (left + half_w, top + half_h, half_w, half_h),  # Unten Rechts
    ]


def themen_session_details(thema: str) -> tuple[str, str, str] | None:
    """Ermittelt (harness, session_id, repo_ordner) für ein Thema."""
    norm = sprach_zentrale.normalisiere_themaname(thema)
    ordner = sprach_zentrale.THEMEN_ORDNER.get(norm, "02_Softwareentwicklung_IT")
    
    # Ermittle Master / Worker
    try:
        prof = modi.profil(norm)
        harness = prof.worker if prof.worker != "workflow" else prof.master
    except Exception:
        harness = "agy"

    if harness == "agy":
        harness = "agy"
    elif harness == "claude":
        harness = "claude"
    elif harness == "hermes":
        harness = "hermes"
    elif harness == "codex":
        harness = "codex"

    # Finde Session ID
    session_id = ""
    try:
        if harness == "agy":
            for c in chat_discovery.antigravity_chats_finden():
                if norm in c.thema or c.thema in norm:
                    session_id = c.sitzung_id
                    break
        elif harness == "hermes":
            for c in chat_discovery.hermes_chats_finden():
                if norm in c.thema or c.thema in norm:
                    session_id = c.sitzung_id
                    break
        elif harness == "claude":
            for c in chat_discovery.claude_chats_finden():
                if norm in c.thema or c.thema in norm:
                    session_id = c.sitzung_id
                    break
    except Exception:
        pass

    return (harness, session_id or "latest", ordner)


def vier_ecken_terminals_befehl(themen: list[str]) -> list[str]:
    """Erzeugt den `wt.exe`-Aufruf mit Split-Panes für bis zu 4 Themen."""
    if not themen:
        return ["wt.exe"]

    cmd = ["wt.exe"]
    for i, t in enumerate(themen[:4]):
        details = themen_session_details(t)
        if details:
            harness, sid, ordner = details
        else:
            harness, sid, ordner = ("agy", "latest", "02_Softwareentwicklung_IT")

        # Befehl je nach Harness
        if harness == "agy":
            cli_call = f"agy --conversation {sid}" if sid != "latest" else "agy -c"
        elif harness == "hermes":
            cli_call = f"hermes --resume {sid}" if sid != "latest" else "hermes -c"
        elif harness == "claude":
            cli_call = f"claude --resume {sid}" if sid != "latest" else "claude -c"
        elif harness == "codex":
            cli_call = f"codex resume {sid}" if sid != "latest" else "codex resume --last"
        else:
            cli_call = "pwsh"

        shell_befehl = f"cd '{ordner}'; {cli_call}"

        if i == 0:
            cmd.extend(["-d", ordner, "pwsh", "-NoExit", "-Command", shell_befehl])
        else:
            split_flag = "-V" if i % 2 == 1 else "-H"
            cmd.extend([";", "split-pane", split_flag, "-d", ordner, "pwsh", "-NoExit", "-Command", shell_befehl])

    return cmd


def vier_ecken_terminals_starten(themen: list[str], monitor: int = 2) -> bool:
    """Startet die 4-Ecken-Terminals über Windows Terminal und platziert das Fenster auf den Zielmonitor."""
    cmd = vier_ecken_terminals_befehl(themen)
    try:
        subprocess.Popen(
            cmd,
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
        )
        if monitor > 0:
            timer = threading.Timer(0.8, lambda: fenster_nach_vorne("terminal", monitor=monitor))
            timer.daemon = True
            timer.start()
        return True
    except Exception:
        return False


def fenster_nach_vorne(app_name: str, monitor: int = 2) -> bool:
    """Holt das Zielfenster nach vorne und platziert es optional auf Monitor 2."""
    suchbegriffe = {
        "antigravity": "antigravity",
        "hermes": "hermes",
        "chatgpt": "chatgpt",
        "codex": "chatgpt",
        "gemini": "gemini",
        "claude": "claude",
        "terminal": "terminal",
        "orbitdesk": "orbitdesk",
    }
    ziel = suchbegriffe.get(app_name.lower().strip(), app_name.lower().strip())

    try:
        user32 = ctypes.windll.user32
        h_desk = user32.OpenDesktopW("default", 0, False, 0x0100)
        if not h_desk:
            return False

        gefundene_hwnds: list[int] = []

        def enum_cb(hwnd, lparam):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    title = buf.value.lower()
                    if ziel in title:
                        gefundene_hwnds.append(hwnd)
            return True

        cb = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(enum_cb)
        user32.EnumDesktopWindows(h_desk, cb, 0)

        if not gefundene_hwnds:
            return False

        hwnd = gefundene_hwnds[0]
        # SW_RESTORE = 9
        user32.ShowWindow(hwnd, 9)
        user32.SetForegroundWindow(hwnd)

        # Verschiebe auf Monitor 2, falls vorhanden
        monitore = monitore_ermitteln()
        if monitor == 2 and len(monitore) >= 2:
            m2 = monitore[1]
            left, top, right, bottom = m2
            w = right - left
            h = bottom - top
            # HWND_TOP = 0, SWP_SHOWWINDOW = 0x0040
            user32.SetWindowPos(hwnd, 0, left, top, w, h, 0x0040)

        return True
    except Exception:
        return False
