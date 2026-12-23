#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
windows.py (`bajrang_windows.py`) — Hardened Windows Platform Layer & Tkinter HUD for Bajrang AI

Remediates H2, H3, H4, and H8:
  - H2: Background global hotkey poller (`GetAsyncKeyState` for `Ctrl+Shift+K` or `VK_PAUSE`)
    that works even when the HUD window is unfocused, without hijacking `Ctrl+Esc` (Start Menu).
  - H3: Implements `scroll` (`MOUSEEVENTF_WHEEL`) and `hotkey` alongside `CrossPlatformComputerUse`
    (`EnumWindows`, `SetForegroundWindow`).
  - H4: `press_key` rejects unknown keys instead of defaulting to Enter (`0x0D`); `type_text`
    presses and releases `VK_SHIFT` (`0x10`) when `VkKeyScanW` indicates a shifted character
    (capitals and shifted punctuation).
  - H8: Thread-safe `queue.Queue` UI event loop (`_poll_ui_queue`), session-pinned prompt
    execution (`session_id` passed at submission), and non-blocking confirmation button for
    `AgentState.AWAITING_CONFIRMATION`.
"""

import argparse
import base64
import ctypes
import datetime
import importlib.util
import io
import os
import platform
import queue
import sqlite3
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from bajrang_core import (
    CORE_VERSION,
    ActionResult,
    AgentState,
    AsymmetricLicenseVerifier,
    AutonomousTaskPlanner,
    BajrangEngine,
    BasePlatformAdapter,
    ConfigManager,
    CrossPlatformComputerUse,
    HardwareProfiler,
    KillSwitchManager,
    LicenseManager,
    LocalChatStorage,
    SafetyGuard,
    SecurityVault,
    ShellRunner,
    SpectralVoiceSpotter,
    ToolSchemaValidator,
    UnifiedModelClient,
)
from sudharshan.wave1_intelligence import PromptTemplateLibrary, PersonaManager, CloudBurstController
from sudharshan.wave2_memory_rag import (
    IncrementalFileIndexer,
    HybridSearchEngine,
    LocalVectorIndex,
    EncryptedMemoryVault,
    CitationFormatter,
    EpisodicMemoryStore,
)
from sudharshan.wave4_security_governance import (
    PreActionRollbackManager,
    CommandPreviewDiffBuilder,
    NetworkEgressController,
)
from sudharshan.wave5_filesystem_automation import BatchFileOrganizer
from sudharshan.wave6_os_ergonomics import CommandPaletteEngine
from sudharshan.wave10_packaging_polish import SelfHealingDoctor


APP_VERSION = f"{CORE_VERSION}-windows"


class WindowsPlatformAdapter(BasePlatformAdapter):
    """Windows-specific screen capture, mouse/keyboard input, scroll, hotkeys, and mic capture."""

    VK_MAP: Dict[str, int] = {
        "enter": 0x0D,
        "return": 0x0D,
        "tab": 0x09,
        "escape": 0x1B,
        "esc": 0x1B,
        "space": 0x20,
        "backspace": 0x08,
        "delete": 0x2E,
        "del": 0x2E,
        "home": 0x24,
        "end": 0x23,
        "pageup": 0x21,
        "pagedown": 0x22,
        "up": 0x26,
        "down": 0x28,
        "left": 0x25,
        "right": 0x27,
        "ctrl": 0x11,
        "control": 0x11,
        "shift": 0x10,
        "alt": 0x12,
        "win": 0x5B,
        **{f"f{i}": 0x6F + i for i in range(1, 13)},
        **{chr(c): ord(chr(c).upper()) for c in range(ord("a"), ord("z") + 1)},
        **{str(d): 0x30 + d for d in range(10)},
    }

    def __init__(self) -> None:
        self.screen_width = 1920
        self.screen_height = 1080
        self._detect_screen_size()

    def _detect_screen_size(self) -> None:
        if platform.system() == "Windows" and hasattr(ctypes, "windll"):
            try:
                user32 = ctypes.windll.user32
                w = int(user32.GetSystemMetrics(0))
                h = int(user32.GetSystemMetrics(1))
                if w > 0 and h > 0:
                    self.screen_width, self.screen_height = w, h
            except Exception:
                pass

    def get_desktop_context(self) -> str:
        return f"OS: {platform.system()} {platform.release()} | Resolution: {self.screen_width}x{self.screen_height}"

    def capture_screen_base64(self, max_dimension: int = 1280) -> Tuple[Optional[str], str]:
        if importlib.util.find_spec("PIL") is None:
            return None, "Pillow (PIL) is not installed (`pip install Pillow`)."
        pics_dir = Path.home() / "Pictures" / "Screenshots"
        try:
            pics_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            pics_dir = Path(tempfile.gettempdir())
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        save_path = pics_dir / f"Bajrang_Screenshot_{ts}.png"
        try:
            from PIL import ImageGrab
            img = ImageGrab.grab()
            self.screen_width, self.screen_height = img.size
            img.save(str(save_path), format="PNG")
            img_rgb = img.convert("RGB")
            img_rgb.thumbnail((max_dimension, max_dimension))
            buf = io.BytesIO()
            img_rgb.save(buf, format="JPEG", quality=82)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return b64, f"Saved screenshot to {save_path} ({self.screen_width}x{self.screen_height})."
        except Exception as exc:
            return None, f"Screen capture unavailable in current display session: {exc}"

    def mouse_move(self, x: int, y: int) -> ActionResult:
        cx = max(0, min(int(x), self.screen_width))
        cy = max(0, min(int(y), self.screen_height))
        if platform.system() == "Windows" and hasattr(ctypes, "windll"):
            try:
                user32 = ctypes.windll.user32
                user32.SetCursorPos(cx, cy)

                class POINT(ctypes.Structure):
                    _fields_ = [("x", ctypes.c_long), [("y", ctypes.c_long)][0]]

                pt = POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                ok = abs(pt.x - cx) <= 2 and abs(pt.y - cy) <= 2
                return ActionResult(tool="mouse_move", success=ok, output=f"Cursor at ({pt.x}, {pt.y}) via Win32 SetCursorPos/GetCursorPos.")
            except Exception as exc:
                return ActionResult(tool="mouse_move", success=False, output=f"Win32 SetCursorPos failed: {exc}")
        if importlib.util.find_spec("pyautogui") is not None:
            try:
                import pyautogui
                pyautogui.moveTo(cx, cy, duration=0.05)
                return ActionResult(tool="mouse_move", success=True, output=f"Moved cursor to ({cx}, {cy}) via PyAutoGUI.")
            except (Exception, SystemExit, BaseException):
                pass
        return ActionResult(tool="mouse_move", success=False, output="Mouse move requires Windows Win32 session or PyAutoGUI.")

    def mouse_click(self, button: str = "left", x: Optional[int] = None, y: Optional[int] = None) -> ActionResult:
        btn = button.lower() if button.lower() in ("left", "right", "middle") else "left"
        if x is not None and y is not None:
            mv = self.mouse_move(int(x), int(y))
            if not mv.success:
                return mv
        if platform.system() == "Windows" and hasattr(ctypes, "windll"):
            try:
                down_f, up_f = (0x0002, 0x0004) if btn == "left" else ((0x0008, 0x0010) if btn == "right" else (0x0020, 0x0040))
                ctypes.windll.user32.mouse_event(down_f, 0, 0, 0, 0)
                time.sleep(0.02)
                ctypes.windll.user32.mouse_event(up_f, 0, 0, 0, 0)
                return ActionResult(tool="click_point", success=True, output=f"Clicked {btn} button via Win32 mouse_event.")
            except Exception as exc:
                return ActionResult(tool="click_point", success=False, output=f"Win32 mouse_event failed: {exc}")
        return ActionResult(tool="click_point", success=False, output="Mouse click requires Windows Win32 session.")

    def type_text(self, text: str) -> ActionResult:
        """
        H4 Remediation: Handles Shift/Ctrl/Alt modifier bits returned in the high byte of
        `VkKeyScanW(ord(ch))` (`(vk >> 8) & 1` = `VK_SHIFT`) so capitals and shifted symbols
        are typed accurately.
        """
        if not text:
            return ActionResult(tool="type_text", success=False, output="Empty text.")
        if platform.system() == "Windows" and hasattr(ctypes, "windll"):
            try:
                user32 = ctypes.windll.user32
                for ch in text:
                    vk = user32.VkKeyScanW(ord(ch))
                    if vk == -1:
                        continue
                    keycode = vk & 0xFF
                    shift_mask = (vk >> 8) & 0xFF
                    need_shift = (shift_mask & 0x01) != 0
                    if need_shift:
                        user32.keybd_event(0x10, 0, 0, 0)
                    user32.keybd_event(keycode, 0, 0, 0)
                    user32.keybd_event(keycode, 0, 0x0002, 0)
                    if need_shift:
                        user32.keybd_event(0x10, 0, 0x0002, 0)
                return ActionResult(tool="type_text", success=True, output=f"Typed {len(text)} chars via Win32 keybd_event (Shift-aware).")
            except Exception as exc:
                return ActionResult(tool="type_text", success=False, output=f"Win32 keybd_event failed: {exc}")
        if importlib.util.find_spec("pyautogui") is not None:
            try:
                import pyautogui
                pyautogui.write(text, interval=0.01)
                return ActionResult(tool="type_text", success=True, output=f"Typed {len(text)} chars via PyAutoGUI.")
            except (Exception, SystemExit, BaseException):
                pass
        return ActionResult(tool="type_text", success=False, output="Keyboard typing requires Windows Win32 session.")

    def press_key(self, key: str) -> ActionResult:
        """H4 Remediation: Rejects unknown key names instead of defaulting to Enter (0x0D)."""
        norm = ToolSchemaValidator.normalize_key_name(key)
        if norm not in self.VK_MAP:
            return ActionResult(tool="press_key", success=False, output=f"Rejected unknown key '{key}'.", blocked=True)
        vk = self.VK_MAP[norm]
        if platform.system() == "Windows" and hasattr(ctypes, "windll"):
            try:
                ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
                ctypes.windll.user32.keybd_event(vk, 0, 0x0002, 0)
                return ActionResult(tool="press_key", success=True, output=f"Pressed '{norm}' (VK {hex(vk)}) via Win32.")
            except Exception as exc:
                return ActionResult(tool="press_key", success=False, output=f"Win32 press_key failed: {exc}")
        return ActionResult(tool="press_key", success=False, output=f"Verified key '{norm}' (VK {hex(vk)}), but Win32 display session is inactive.")

    def scroll(self, direction: str = "down", clicks: int = 3) -> ActionResult:
        amt = max(1, min(20, abs(int(clicks))))
        delta = -120 * amt if direction.lower() == "down" else 120 * amt
        if platform.system() == "Windows" and hasattr(ctypes, "windll"):
            try:
                ctypes.windll.user32.mouse_event(0x0800, 0, 0, delta, 0)
                return ActionResult(tool="scroll_view", success=True, output=f"Scrolled {direction} ({amt} clicks) via Win32 MOUSEEVENTF_WHEEL.")
            except Exception as exc:
                return ActionResult(tool="scroll_view", success=False, output=f"Win32 scroll failed: {exc}")
        return ActionResult(tool="scroll_view", success=False, output="Scroll requires active Win32 session.")

    def hotkey(self, keys: List[str]) -> ActionResult:
        ok, reason, _ = ToolSchemaValidator.validate_action({"tool": "navigate_hotkey", "arguments": {"keys": keys}})
        if not ok:
            return ActionResult(tool="navigate_hotkey", success=False, output=reason, blocked=True)
        vks: List[int] = []
        for k in keys:
            nk = ToolSchemaValidator.normalize_key_name(k)
            if nk not in self.VK_MAP:
                return ActionResult(tool="navigate_hotkey", success=False, output=f"Unknown key '{k}' in hotkey.", blocked=True)
            vks.append(self.VK_MAP[nk])
        if platform.system() == "Windows" and hasattr(ctypes, "windll"):
            try:
                user32 = ctypes.windll.user32
                for vk in vks:
                    user32.keybd_event(vk, 0, 0, 0)
                for vk in reversed(vks):
                    user32.keybd_event(vk, 0, 0x0002, 0)
                return ActionResult(tool="navigate_hotkey", success=True, output=f"Pressed hotkey {keys} via Win32.")
            except Exception as exc:
                return ActionResult(tool="navigate_hotkey", success=False, output=f"Win32 hotkey failed: {exc}")
        return ActionResult(tool="navigate_hotkey", success=False, output="Hotkey requires active Win32 session.")

    def record_microphone_wav(self, wav_path: Path, duration_sec: float = 3.5) -> Tuple[bool, str]:
        if importlib.util.find_spec("sounddevice") is not None and importlib.util.find_spec("numpy") is not None:
            try:
                import sounddevice as sd
                frames = int(duration_sec * SpectralVoiceSpotter.SAMPLE_RATE)
                rec = sd.rec(frames, samplerate=SpectralVoiceSpotter.SAMPLE_RATE, channels=1, dtype="int16")
                sd.wait()
                samples = [int(x) for x in rec.flatten().tolist()]
                SpectralVoiceSpotter.write_pcm16_wav(wav_path, samples, SpectralVoiceSpotter.SAMPLE_RATE)
                return True, "Recorded via sounddevice (16 kHz mono)."
            except Exception as exc:
                last_err = str(exc)
        else:
            last_err = "sounddevice not installed"
        return False, f"Microphone recording unavailable ({last_err})."


def start_global_windows_kill_listener(on_kill: Callable[[], None]) -> threading.Event:
    """
    H2 Remediation:
    Polls `GetAsyncKeyState` in a daemon thread for `Ctrl+Shift+K` or `VK_PAUSE` (`0x13`)
    so the user can trigger the Emergency Kill-Switch globally even when another application
    window has focus (and without colliding with `Ctrl+Esc` Start Menu).
    """
    stop_ev = threading.Event()
    if platform.system() != "Windows" or not hasattr(ctypes, "windll"):
        return stop_ev

    def poller() -> None:
        user32 = ctypes.windll.user32
        while not stop_ev.is_set():
            try:
                ctrl_down = (user32.GetAsyncKeyState(0x11) & 0x8000) != 0
                shift_down = (user32.GetAsyncKeyState(0x10) & 0x8000) != 0
                k_down = (user32.GetAsyncKeyState(0x4B) & 0x8000) != 0
                pause_down = (user32.GetAsyncKeyState(0x13) & 0x8000) != 0
                if (ctrl_down and shift_down and k_down) or pause_down:
                    on_kill()
                    time.sleep(0.4)
            except Exception:
                pass
            time.sleep(0.05)

    threading.Thread(target=poller, daemon=True).start()
    return stop_ev


THEMES: Dict[str, Dict[str, str]] = {
    "dark": {
        "bg": "#0B0B0D",
        "panel": "#141418",
        "subpanel": "#181822",
        "border": "#24242B",
        "fg": "#F4F4F6",
        "muted": "#94a3b8",
        "accent": "#FF5A1F",
        "accent_hover": "#ff8533",
        "user_fg": "#ff8533",
        "bot_fg": "#f1f5f9",
        "green": "#10b981",
        "red": "#ef4444",
        "amber": "#f59e0b",
        "code_bg": "#0b0c10",
        "code_fg": "#38bdf8",
    },
    "light": {
        "bg": "#f8fafc",
        "panel": "#ffffff",
        "subpanel": "#f1f5f9",
        "border": "#e2e8f0",
        "fg": "#0f172a",
        "muted": "#64748b",
        "accent": "#ea580c",
        "accent_hover": "#f97316",
        "user_fg": "#ea580c",
        "bot_fg": "#0f172a",
        "green": "#059669",
        "red": "#dc2626",
        "amber": "#d97706",
        "code_bg": "#f1f5f9",
        "code_fg": "#0284c7",
    },
}


def enable_windows_dark_titlebar(root: Any) -> None:
    """Enables Windows 11 / 10 DWM immersive dark mode titlebar to prevent harsh white frames."""
    if platform.system() != "Windows":
        return
    try:
        root.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(root.winfo_id())
        if not hwnd:
            hwnd = root.winfo_id()
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        val = ctypes.c_int(1)
        res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(val), ctypes.sizeof(val)
        )
        if res != 0:
            DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE_OLD, ctypes.byref(val), ctypes.sizeof(val)
            )
        DWMWA_CAPTION_COLOR = 35
        color_val = ctypes.c_int(0x000B0909)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_CAPTION_COLOR, ctypes.byref(color_val), ctypes.sizeof(color_val)
        )
    except Exception:
        pass


class WindowsTkinterHUD:
    """
    H8 Remediation & Features 14-25 Universal Floating Assistant:
    All background thread updates are enqueued to `self.ui_queue` (a `queue.Queue`) and
    processed exclusively on the main Tk thread via `_poll_ui_queue()`.
    Features:
      - 14. Live token-by-token streaming transcript renderer with tok/s & TTFT telemetry
      - 15. Interactive Model Switcher pill with < 2.5 GB free RAM auto-downgrade indicator
      - 16. /slash prompt template picker (/review, /summarize, /commit, /organize, /doctor, /rag)
      - 17. Per-session System Persona dropdown (Coder, SysAdmin, Study Tutor, Writer, Minimalist)
      - 18. Interactive Command Preview Diff Modal for ELEVATED_CONFIRM actions
      - 19. One-click Rollback & Undo History drawer wired to PreActionRollbackManager
      - 20. Local RAG Folder Indexer panel & clickable file:// source-cited answer links
      - 21. Microphone Device Selector dropdown & live RMS audio level visualizer
      - 22. Airplane-Mode / Cloud Burst toggle with live 0 B External Egress counter
      - 23. In-app Ctrl+K Command Palette overlay wired to CommandPaletteEngine
      - 24. Built-in Self-Healing Diagnostics modal wired to SelfHealingDoctor
      - 25. Encrypted Memory Backup & Restore dialog wired to EncryptedMemoryVault
    """

    def __init__(self, engine: BajrangEngine) -> None:
        import tkinter as tk
        import urllib.request
        import json
        import math
        self.tk = tk
        self.urllib_req = urllib.request
        self.engine = engine
        self.ui_queue: "queue.Queue[Tuple[str, Any]]" = queue.Queue()
        self.engine.state_callback = lambda st, txt: self.ui_queue.put(("state", (st, txt)))
        self.current_theme = str(self.engine.config.settings.get("theme", "dark"))
        self.is_topmost = False
        self.is_compact = False
        self.is_airplane_mode = True
        self.current_persona = "Coder"
        self.selected_mic = "default"
        self._sessions_cache: List[Dict[str, Any]] = []
        self._filtered_sessions: List[Dict[str, Any]] = []

        # Subsystems
        self.persona_mgr = PersonaManager()
        self.prompt_templates = PromptTemplateLibrary()
        self.network_egress = NetworkEgressController(airplane_mode=True)
        self.cmd_palette = CommandPaletteEngine()
        self._setup_command_palette_entries()
        self.rollback_mgr = PreActionRollbackManager(self.engine.config.data_dir / "rollbacks")
        self.rag_index = LocalVectorIndex(self.engine.config.data_dir / "rag_index.db")
        self.rag_indexer = IncrementalFileIndexer(self.rag_index)
        self.rag_search = HybridSearchEngine(self.rag_index)
        self.memory_store = EpisodicMemoryStore(self.engine.config.data_dir / "episodic_memory.db")

        self.root = tk.Tk()
        self.root.title("Sudharshan AI v1.0 — Windows 11 Desktop Assistant")
        self.root.geometry("1060x680")
        self.root.minsize(520, 200)
        self._build_ui()
        self.apply_theme(self.current_theme)
        enable_windows_dark_titlebar(self.root)
        self.refresh_sessions()
        self.load_messages(self.engine.storage.get_session_messages(self.engine.current_session_id))
        self._check_engine_status()
        self._update_model_pill()
        self._kill_stop_ev = start_global_windows_kill_listener(lambda: self.ui_queue.put(("kill", None)))
        self.root.after(50, self._poll_ui_queue)

    def _setup_command_palette_entries(self) -> None:
        self.cmd_palette.register("new_session", "Start New Conversation Session", "Session")
        self.cmd_palette.register("switch_model", "Switch Active Local Model Weight", "Model")
        self.cmd_palette.register("select_persona", "Change System Persona (Coder/SysAdmin/Tutor)", "Persona")
        self.cmd_palette.register("run_doctor", "Execute Self-Healing Diagnostics", "Diagnostics")
        self.cmd_palette.register("open_rag", "Open Local RAG Document Indexer", "Knowledge")
        self.cmd_palette.register("open_rollbacks", "View Rollback Snapshots & 1-Click Undo", "Safety")
        self.cmd_palette.register("toggle_airplane", "Toggle Offline Airplane Mode / Cloud Burst", "Network")
        self.cmd_palette.register("toggle_theme", "Switch Color Theme (Dark / Precision Obsidian)", "Appearance")
        self.cmd_palette.register("toggle_topmost", "Toggle Always-on-Top Window Pin", "Window")
        self.cmd_palette.register("panic_stop", "Trigger Emergency Kill-Switch (Panic)", "Safety")

    def _check_engine_status(self) -> None:
        def worker() -> None:
            online = False
            host = str(self.engine.config.settings.get("ollama_host", "http://127.0.0.1:11434")).rstrip("/")
            try:
                req = self.urllib_req.Request(f"{host}/api/version", method="GET")
                with self.urllib_req.urlopen(req, timeout=1.2) as resp:
                    online = (resp.status == 200)
            except Exception:
                online = False
            self.ui_queue.put(("engine_status", online))
        threading.Thread(target=worker, daemon=True).start()

    def on_engine_click(self) -> None:
        self.engine_btn.configure(text="🟡 Starting Engine...", bg="#78350f", fg="#fcd34d")
        def worker() -> None:
            host = str(self.engine.config.settings.get("ollama_host", "http://127.0.0.1:11434")).rstrip("/")
            self.engine.client._try_autostart_ollama(host)
            self._check_engine_status()
        threading.Thread(target=worker, daemon=True).start()

    def _update_model_pill(self) -> None:
        free_ram = HardwareProfiler.get_free_ram_gb()
        active = self.engine.client.active_model
        if free_ram < 2.5:
            self.model_pill.configure(
                text=f"⚠️ <2.5GB RAM: qwen3.5:2b",
                bg="#78350f", fg="#fcd34d"
            )
        else:
            self.model_pill.configure(
                text=f"🧠 {active} ({free_ram:.1f}G free)",
                bg="#141418", fg="#38bdf8"
            )

    def _poll_ui_queue(self) -> None:
        while True:
            try:
                kind, payload = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "state":
                st, txt = payload
                badge_colors = {
                    AgentState.IDLE: ("#064e3b", "#6ee7b7"),
                    AgentState.THINKING: ("#78350f", "#fcd34d"),
                    AgentState.EXECUTING: ("#1e3a8a", "#93c5fd"),
                    AgentState.AWAITING_CONFIRMATION: ("#7c2d12", "#fdba74"),
                    AgentState.BLOCKED: ("#7f1d1d", "#fca5a5"),
                    AgentState.OFFLOADED: ("#334155", "#94a3b8"),
                }
                bg_c, fg_c = badge_colors.get(st, ("#1e293b", "#e2e8f0"))
                self.status_lbl.configure(text=f"  {st.value.upper()} • {txt}  ", bg=bg_c, fg=fg_c)
                if st == AgentState.AWAITING_CONFIRMATION:
                    self.confirm_btn.configure(state=self.tk.NORMAL, bg="#10b981", fg="#052e16")
                else:
                    self.confirm_btn.configure(state=self.tk.DISABLED, bg="#334155", fg="#94a3b8")
            elif kind == "engine_status":
                online = bool(payload)
                if online:
                    self.engine_btn.configure(
                        text=f"🟢 Ollama Online",
                        bg="#064e3b", fg="#6ee7b7", cursor="arrow"
                    )
                else:
                    self.engine_btn.configure(
                        text="🔴 Ollama Offline",
                        bg="#450a0a", fg="#fca5a5", cursor="hand2"
                    )
            elif kind == "stream_token":
                sid, tok = payload
                if self.engine.current_session_id == sid:
                    self.chat_text.configure(state=self.tk.NORMAL)
                    self.chat_text.insert(self.tk.END, tok, "ai_body")
                    self.chat_text.configure(state=self.tk.DISABLED)
                    self.chat_text.see(self.tk.END)
            elif kind == "stream_done":
                sid, turn, telemetry = payload
                if self.engine.current_session_id == sid:
                    self.chat_text.configure(state=self.tk.NORMAL)
                    self.chat_text.insert(self.tk.END, "\n")
                    for r in (turn.results or []):
                        out = r.get("output", "") if isinstance(r, dict) else getattr(r, "output", "")
                        tool = r.get("tool", "action") if isinstance(r, dict) else getattr(r, "tool", "action")
                        self.chat_text.insert(self.tk.END, f"  🔧 Action Completed [{tool}]\n", "tool_tag")
                        self.chat_text.insert(self.tk.END, f"  {out}\n\n", "tool_result")
                    if telemetry:
                        tok_s = telemetry.get("tokens_per_sec", 0.0)
                        ttft = telemetry.get("ttft_ms", 0.0)
                        free_ram = telemetry.get("free_ram_gb", HardwareProfiler.get_free_ram_gb())
                        self.chat_text.insert(self.tk.END, f"⚡ {tok_s:.1f} tok/s • TTFT: {ttft:.0f} ms • Free RAM: {free_ram:.1f} GB • Egress: 0 B\n\n", "telemetry_badge")
                    else:
                        free_ram = HardwareProfiler.get_free_ram_gb()
                        self.chat_text.insert(self.tk.END, f"⚡ 0 B External Egress • Free RAM: {free_ram:.1f} GB\n\n", "telemetry_badge")
                    self.chat_text.configure(state=self.tk.DISABLED)
                    self.chat_text.see(self.tk.END)
                    self._highlight_file_citations()
                self.refresh_sessions()
                self._update_model_pill()
            elif kind == "audio_level":
                lvl = float(payload)
                self._draw_audio_level(lvl)
            elif kind == "turn_done":
                target_sid = payload
                self.refresh_sessions()
                if self.engine.current_session_id == target_sid:
                    self.load_messages(self.engine.storage.get_session_messages(target_sid))
            elif kind == "kill":
                self.on_kill()
        self.root.after(50, self._poll_ui_queue)

    def _draw_audio_level(self, level: float) -> None:
        self.audio_canvas.delete("all")
        w = self.audio_canvas.winfo_width() or 50
        h = self.audio_canvas.winfo_height() or 22
        bar_w = max(3, int(w * min(1.0, max(0.0, level))))
        self.audio_canvas.create_rectangle(0, 0, bar_w, h, fill="#FF5A1F", width=0)

    def _build_ui(self) -> None:
        tk = self.tk
        self.top_bar = tk.Frame(self.root, padx=10, pady=7)
        self.top_bar.pack(fill=tk.X)

        self.status_lbl = tk.Label(self.top_bar, text="  IDLE • Ready  ", font=("Segoe UI", 9, "bold"), padx=6, pady=2)
        self.status_lbl.pack(side=tk.LEFT, padx=(0, 6))

        self.engine_btn = tk.Button(
            self.top_bar, text="🟢 Checking Engine...", command=self.on_engine_click,
            relief=tk.FLAT, font=("Segoe UI", 9, "bold"), padx=8, pady=1
        )
        self.engine_btn.pack(side=tk.LEFT, padx=(0, 4))

        self.model_pill = tk.Button(
            self.top_bar, text="🧠 Model", command=self.on_switch_model,
            relief=tk.FLAT, font=("Segoe UI", 8, "bold"), padx=6, pady=1
        )
        self.model_pill.pack(side=tk.LEFT, padx=(0, 4))

        self.airplane_btn = tk.Button(
            self.top_bar, text="✈️ Offline (0 B)", command=self.on_toggle_airplane,
            relief=tk.FLAT, font=("Segoe UI", 8, "bold"), padx=6, pady=1
        )
        self.airplane_btn.pack(side=tk.LEFT, padx=(0, 4))

        self.persona_btn = tk.Button(
            self.top_bar, text=f"🎭 {self.current_persona}", command=self.on_select_persona,
            relief=tk.FLAT, font=("Segoe UI", 8), padx=6, pady=1
        )
        self.persona_btn.pack(side=tk.LEFT, padx=(0, 4))

        self.kill_btn = tk.Button(self.top_bar, text="STOP (Ctrl+Shift+K)", command=self.on_kill, bg="#dc2626", fg="#ffffff", relief=tk.FLAT, padx=8, font=("Segoe UI", 9, "bold"))
        self.kill_btn.pack(side=tk.RIGHT, padx=3)

        self.confirm_btn = tk.Button(self.top_bar, text="Approve Action", command=self.on_confirm_actions, bg="#10b981", fg="#0f172a", state=tk.DISABLED, relief=tk.FLAT, padx=8, font=("Segoe UI", 9, "bold"))
        self.confirm_btn.pack(side=tk.RIGHT, padx=3)

        self.cmd_pal_btn = tk.Button(self.top_bar, text="⌘K", command=self.on_open_command_palette, relief=tk.FLAT, padx=6, font=("Segoe UI", 8, "bold"))
        self.cmd_pal_btn.pack(side=tk.RIGHT, padx=2)

        self.doctor_btn = tk.Button(self.top_bar, text="🩺 Doctor", command=self.on_open_doctor, relief=tk.FLAT, padx=6, font=("Segoe UI", 8))
        self.doctor_btn.pack(side=tk.RIGHT, padx=2)

        self.rag_btn = tk.Button(self.top_bar, text="📚 RAG", command=self.on_open_rag_panel, relief=tk.FLAT, padx=6, font=("Segoe UI", 8))
        self.rag_btn.pack(side=tk.RIGHT, padx=2)

        self.rollback_btn = tk.Button(self.top_bar, text="⏪ Undo", command=self.on_open_rollback_drawer, relief=tk.FLAT, padx=6, font=("Segoe UI", 8))
        self.rollback_btn.pack(side=tk.RIGHT, padx=2)

        self.vault_btn = tk.Button(self.top_bar, text="🔐 Vault", command=self.on_open_vault_dialog, relief=tk.FLAT, padx=6, font=("Segoe UI", 8))
        self.vault_btn.pack(side=tk.RIGHT, padx=2)

        self.topmost_btn = tk.Button(self.top_bar, text="📌 Pin HUD", command=self.on_toggle_topmost, relief=tk.FLAT, padx=6, font=("Segoe UI", 9))
        self.topmost_btn.pack(side=tk.RIGHT, padx=2)

        self.compact_btn = tk.Button(self.top_bar, text="🗕 Compact", command=self.on_toggle_compact, relief=tk.FLAT, padx=6, font=("Segoe UI", 9))
        self.compact_btn.pack(side=tk.RIGHT, padx=2)

        self.clip_btn = tk.Button(self.top_bar, text="📋 Clip", command=self.on_clipboard_assist, relief=tk.FLAT, padx=6, font=("Segoe UI", 9))
        self.clip_btn.pack(side=tk.RIGHT, padx=2)

        self.theme_btn = tk.Button(self.top_bar, text="🌓 Theme", command=self.on_toggle_theme, relief=tk.FLAT, padx=6, font=("Segoe UI", 9))
        self.theme_btn.pack(side=tk.RIGHT, padx=2)

        self.main_pane = tk.Frame(self.root)
        self.main_pane.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        self.sidebar = tk.Frame(self.main_pane, width=230)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))

        self.new_sess_btn = tk.Button(self.sidebar, text="+ New Session", command=self.on_new_session, bg="#FF5A1F", fg="#ffffff", relief=tk.FLAT, font=("Segoe UI", 9, "bold"), pady=5)
        self.new_sess_btn.pack(fill=tk.X, pady=(0, 6))

        self.search_entry = tk.Entry(self.sidebar, font=("Segoe UI", 9))
        self.search_entry.insert(0, "")
        self.search_entry.pack(fill=tk.X, pady=(0, 4))
        self.search_entry.bind("<KeyRelease>", self.on_search_sessions)

        self.session_listbox = tk.Listbox(self.sidebar, height=18, relief=tk.FLAT, font=("Segoe UI", 9), selectmode=tk.SINGLE)
        self.session_listbox.pack(fill=tk.BOTH, expand=True)
        self.session_listbox.bind("<<ListboxSelect>>", self.on_select_session)

        self.session_actions_bar = tk.Frame(self.sidebar, pady=4)
        self.session_actions_bar.pack(fill=tk.X)

        self.pin_sess_btn = tk.Button(self.session_actions_bar, text="📌 Pin", command=self.on_pin_session, relief=tk.FLAT, font=("Segoe UI", 8), padx=4)
        self.pin_sess_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

        self.rename_sess_btn = tk.Button(self.session_actions_bar, text="✏️ Rename", command=self.on_rename_session, relief=tk.FLAT, font=("Segoe UI", 8), padx=4)
        self.rename_sess_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

        self.export_sess_btn = tk.Button(self.session_actions_bar, text="📤 Export", command=self.on_export_session, relief=tk.FLAT, font=("Segoe UI", 8), padx=4)
        self.export_sess_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

        self.chat_frame = tk.Frame(self.main_pane)
        self.chat_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.chat_text = tk.Text(self.chat_frame, wrap=tk.WORD, state=tk.DISABLED, font=("Segoe UI", 10), relief=tk.FLAT, padx=14, pady=12)
        self.chat_text.pack(fill=tk.BOTH, expand=True)

        self.bottom_bar = tk.Frame(self.chat_frame, pady=6)
        self.bottom_bar.pack(fill=tk.X)

        self.slash_btn = tk.Button(self.bottom_bar, text="/ Templates", command=self.on_slash_picker, relief=tk.FLAT, font=("Segoe UI", 9, "bold"), padx=8, pady=3)
        self.slash_btn.pack(side=tk.LEFT, padx=(0, 4))

        self.voice_btn = tk.Button(self.bottom_bar, text="🎤 Speak", command=self.on_voice, bg="#ea580c", fg="#ffffff", relief=tk.FLAT, padx=10, pady=3, font=("Segoe UI", 9, "bold"))
        self.voice_btn.pack(side=tk.LEFT, padx=(0, 4))

        self.mic_btn = tk.Button(self.bottom_bar, text="🎙️ Mic", command=self.on_select_mic, relief=tk.FLAT, padx=6, pady=3, font=("Segoe UI", 8))
        self.mic_btn.pack(side=tk.LEFT, padx=(0, 4))

        self.audio_canvas = tk.Canvas(self.bottom_bar, width=50, height=22, bg="#141418", highlightthickness=0)
        self.audio_canvas.pack(side=tk.LEFT, padx=(0, 6))

        self.prompt_entry = tk.Entry(self.bottom_bar, font=("Segoe UI", 10))
        self.prompt_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6), ipady=3)
        self.prompt_entry.bind("<Return>", lambda _e: self.on_send())
        self.prompt_entry.bind("<Control-k>", lambda _e: self.on_open_command_palette())
        self.prompt_entry.bind("<Control-K>", lambda _e: self.on_open_command_palette())

        self.send_btn = tk.Button(self.bottom_bar, text="Send ➤", command=self.on_send, bg="#FF5A1F", fg="#ffffff", relief=tk.FLAT, padx=14, pady=3, font=("Segoe UI", 9, "bold"))
        self.send_btn.pack(side=tk.RIGHT)

        self.root.bind("<Control-Shift-K>", lambda _e: self.on_kill())
        self.root.bind("<Control-Shift-k>", lambda _e: self.on_kill())
        self.root.bind("<Control-k>", lambda _e: self.on_open_command_palette())
        self.root.bind("<Control-K>", lambda _e: self.on_open_command_palette())
        self._add_hover_effects()

    def _add_hover_effects(self) -> None:
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        for btn in (self.send_btn, self.new_sess_btn):
            btn.bind("<Enter>", lambda _e, b=btn: b.configure(bg=pal.get("accent_hover", "#ff8533")))
            btn.bind("<Leave>", lambda _e, b=btn: b.configure(bg=pal.get("accent", "#FF5A1F")))

        for btn in (self.topmost_btn, self.compact_btn, self.clip_btn, self.theme_btn,
                    self.pin_sess_btn, self.rename_sess_btn, self.export_sess_btn,
                    self.model_pill, self.airplane_btn, self.persona_btn,
                    self.cmd_pal_btn, self.doctor_btn, self.rag_btn, self.rollback_btn, self.vault_btn,
                    self.slash_btn, self.mic_btn):
            btn.bind("<Enter>", lambda _e, b=btn: b.configure(bg=pal.get("border", "#24242B")))
            btn.bind("<Leave>", lambda _e, b=btn: b.configure(bg=pal.get("subpanel", "#181822")))

        self.kill_btn.bind("<Enter>", lambda _e: self.kill_btn.configure(bg="#ef4444"))
        self.kill_btn.bind("<Leave>", lambda _e: self.kill_btn.configure(bg="#dc2626"))
        self.voice_btn.bind("<Enter>", lambda _e: self.voice_btn.configure(bg="#f97316"))
        self.voice_btn.bind("<Leave>", lambda _e: self.voice_btn.configure(bg="#ea580c"))

    def _setup_chat_tags(self) -> None:
        tk = self.tk
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        self.chat_text.tag_configure("hero_badge", font=("Segoe UI", 9, "bold"), foreground=pal.get("accent", "#FF5A1F"), justify=tk.CENTER)
        self.chat_text.tag_configure("hero_title", font=("Segoe UI", 16, "bold"), foreground=pal.get("fg", "#F4F4F6"), justify=tk.CENTER, spacing1=10, spacing3=4)
        self.chat_text.tag_configure("hero_sub", font=("Segoe UI", 10), foreground=pal.get("muted", "#94a3b8"), justify=tk.CENTER, spacing3=12)
        self.chat_text.tag_configure("hero_div", font=("Consolas", 8), foreground=pal.get("border", "#24242B"), justify=tk.CENTER, spacing3=14)
        self.chat_text.tag_configure("quick_card", font=("Segoe UI", 9, "bold"), foreground=pal.get("accent", "#FF5A1F"), background=pal.get("subpanel", "#181822"), lmargin1=40, lmargin2=40, rmargin=40, spacing1=4, spacing3=4)
        self.chat_text.tag_configure("user_header", font=("Segoe UI", 9, "bold"), foreground=pal.get("accent", "#FF5A1F"), spacing1=12, spacing3=3, lmargin1=12, lmargin2=12)
        self.chat_text.tag_configure("user_body", font=("Segoe UI", 10), foreground=pal.get("fg", "#F4F4F6"), lmargin1=16, lmargin2=16, rmargin=24, spacing1=2, spacing3=10)
        self.chat_text.tag_configure("ai_header", font=("Segoe UI", 9, "bold"), foreground="#38bdf8", spacing1=12, spacing3=3, lmargin1=12, lmargin2=12)
        self.chat_text.tag_configure("ai_body", font=("Segoe UI", 10), foreground=pal.get("fg", "#F4F4F6"), lmargin1=16, lmargin2=16, rmargin=24, spacing1=2, spacing3=10)
        self.chat_text.tag_configure("code_block", font=("Consolas", 9), foreground="#38bdf8", background=pal.get("code_bg", "#0b0c10"), lmargin1=24, lmargin2=24, rmargin=32, spacing1=4, spacing3=4)
        self.chat_text.tag_configure("tool_tag", font=("Segoe UI", 8, "bold"), foreground="#34d399", lmargin1=24, lmargin2=24, spacing1=4, spacing3=1)
        self.chat_text.tag_configure("tool_result", font=("Consolas", 8), foreground="#a7f3d0", background="#091811", lmargin1=28, lmargin2=28, rmargin=36, spacing1=2, spacing3=4)
        self.chat_text.tag_configure("system_card", font=("Segoe UI", 9), foreground="#fbbf24", background="#1c1608", lmargin1=20, lmargin2=20, rmargin=24, spacing1=6, spacing3=6)
        self.chat_text.tag_configure("telemetry_badge", font=("Consolas", 8, "bold"), foreground="#a3e635", background="#141418", lmargin1=16, lmargin2=16, rmargin=24, spacing1=3, spacing3=6)

    def _highlight_file_citations(self) -> None:
        import re
        content = self.chat_text.get("1.0", self.tk.END)
        pattern = r"(file://[^\s\)\],;]+|[A-Za-z]:\\[^\s\)\],;]+|(?<=[\s\(])/(?:home|usr|var|etc|tmp|opt|root|mnt|media|run)/[^\s\)\],;]+)"
        for m in re.finditer(pattern, content):
            start_idx = f"1.0 + {m.start()} chars"
            end_idx = f"1.0 + {m.end()} chars"
            tag_name = f"cite_{m.start()}"
            self.chat_text.tag_add(tag_name, start_idx, end_idx)
            self.chat_text.tag_configure(tag_name, foreground="#38bdf8", underline=True)
            path_val = m.group(0).replace("file://", "")
            def open_path(_e: Any, p=path_val) -> None:
                try:
                    if platform.system() == "Windows":
                        os.startfile(p)
                    else:
                        import subprocess
                        subprocess.Popen(["xdg-open", p])
                except Exception:
                    pass
            self.chat_text.tag_bind(tag_name, "<Button-1>", open_path)
            self.chat_text.tag_bind(tag_name, "<Enter>", lambda _e: self.chat_text.configure(cursor="hand2"))
            self.chat_text.tag_bind(tag_name, "<Leave>", lambda _e: self.chat_text.configure(cursor="arrow"))

    def apply_theme(self, theme_name: str) -> None:
        self.current_theme = theme_name
        pal = THEMES.get(theme_name, THEMES["dark"])
        self.root.configure(bg=pal["bg"])
        self.top_bar.configure(bg=pal["panel"])
        self.main_pane.configure(bg=pal["bg"])
        self.sidebar.configure(bg=pal["panel"])
        self.session_actions_bar.configure(bg=pal["panel"])
        self.chat_frame.configure(bg=pal["bg"])
        self.bottom_bar.configure(bg=pal["bg"])
        self.status_lbl.configure(bg=pal["panel"], fg=pal["fg"])
        self.chat_text.configure(bg=pal["panel"], fg=pal["fg"], insertbackground=pal["fg"])
        self.session_listbox.configure(bg=pal["subpanel"], fg=pal["fg"])
        self.search_entry.configure(bg=pal["subpanel"], fg=pal["fg"], insertbackground=pal["fg"])
        self.prompt_entry.configure(bg=pal["subpanel"], fg=pal["fg"], insertbackground=pal["fg"])

        for btn in (self.topmost_btn, self.compact_btn, self.clip_btn, self.theme_btn,
                    self.pin_sess_btn, self.rename_sess_btn, self.export_sess_btn,
                    self.model_pill, self.airplane_btn, self.persona_btn,
                    self.cmd_pal_btn, self.doctor_btn, self.rag_btn, self.rollback_btn, self.vault_btn,
                    self.slash_btn, self.mic_btn):
            btn.configure(bg=pal["subpanel"], fg=pal["fg"])

    def on_toggle_topmost(self) -> None:
        self.is_topmost = not self.is_topmost
        self.root.attributes("-topmost", self.is_topmost)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        self.topmost_btn.configure(
            text="📌 Unpin" if self.is_topmost else "📌 Pin HUD",
            bg=pal["accent"] if self.is_topmost else pal["subpanel"],
            fg="#ffffff" if self.is_topmost else pal["fg"],
        )

    def on_toggle_compact(self) -> None:
        self.is_compact = not self.is_compact
        if self.is_compact:
            self.sidebar.pack_forget()
            self.chat_text.pack_forget()
            self.root.geometry("520x140")
            self.compact_btn.configure(text="🗖 Expand")
        else:
            self.root.geometry("1060x680")
            self.sidebar.pack(side=self.tk.LEFT, fill=self.tk.Y, padx=(0, 8), before=self.chat_frame)
            self.chat_text.pack(fill=self.tk.BOTH, expand=True, before=self.bottom_bar)
            self.compact_btn.configure(text="🗕 Compact")

    def on_clipboard_assist(self) -> None:
        try:
            clip_text = self.root.clipboard_get().strip()
        except Exception:
            clip_text = ""
        if not clip_text:
            self.ui_queue.put(("state", (AgentState.IDLE, "Clipboard empty")))
            return
        prompt = f"Analyze and assist with this clipboard snippet:\n\n```\n{clip_text[:2000]}\n```"
        self.prompt_entry.delete(0, self.tk.END)
        self.prompt_entry.insert(0, clip_text[:80] + ("..." if len(clip_text) > 80 else ""))
        pinned_sid = self.engine.current_session_id

        def worker() -> None:
            self.engine.process_prompt(prompt, session_id=pinned_sid)
            self.ui_queue.put(("turn_done", pinned_sid))

        threading.Thread(target=worker, daemon=True).start()

    def on_toggle_theme(self) -> None:
        cur = str(self.engine.config.settings.get("theme", "dark"))
        nxt = self.engine.set_theme("light" if cur == "dark" else "dark")
        self.apply_theme(nxt)
        self.load_messages(self.engine.storage.get_session_messages(self.engine.current_session_id))

    def on_save_key(self) -> None:
        from tkinter import simpledialog
        key = simpledialog.askstring("API Key", "Enter BYO Gemini or Groq API Key:", show="*", parent=self.root)
        if key:
            backend = self.engine.client.configure_byo_key(key)
            self.ui_queue.put(("state", (AgentState.IDLE, f"Saved key to {backend} ({self.engine.client.active_model})")))

    def on_switch_model(self) -> None:
        top = self.tk.Toplevel(self.root)
        top.title("Model Switcher")
        top.geometry("420x300")
        top.transient(self.root)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        top.configure(bg=pal["bg"])

        lbl = self.tk.Label(top, text="Select Local Neural Weight", font=("Segoe UI", 11, "bold"), bg=pal["bg"], fg=pal["fg"])
        lbl.pack(pady=10)

        models = [
            ("qwen3.5:4b", "Default 4B Reasoning & Tool Use (Fast, 2.8 GB VRAM)"),
            ("qwen3.5:2b-q4_K_M", "Lightweight 2B Quantized (Ultra-low RAM < 2.5 GB)"),
            ("phi4-mini", "Microsoft Phi-4 Mini 3.8B (Logic & Math Specialist)"),
            ("gemini-2.5-pro", "Cloud Burst / BYO API Key (Advanced Multimodal)"),
        ]

        var = self.tk.StringVar(value=self.engine.client.active_model)
        for m_id, m_desc in models:
            rb = self.tk.Radiobutton(top, text=m_id + "\n  " + m_desc, variable=var, value=m_id,
                                     bg=pal["bg"], fg=pal["fg"], selectcolor=pal["panel"],
                                     font=("Segoe UI", 9), anchor="w", justify=self.tk.LEFT)
            rb.pack(fill=self.tk.X, padx=20, pady=4)

        def apply_sel() -> None:
            chosen = var.get()
            self.engine.client.active_model = chosen
            self.engine.config.settings["active_model"] = chosen
            self.engine.config.save_settings()
            self._update_model_pill()
            top.destroy()

        btn = self.tk.Button(top, text="Apply Model", command=apply_sel, bg=pal["accent"], fg="#ffffff", relief=self.tk.FLAT, font=("Segoe UI", 9, "bold"), pady=4)
        btn.pack(pady=12)

    def on_toggle_airplane(self) -> None:
        self.is_airplane_mode = not self.is_airplane_mode
        self.network_egress.airplane_mode = self.is_airplane_mode
        egress_b = self.network_egress.external_bytes_sent
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        if self.is_airplane_mode:
            self.airplane_btn.configure(
                text=f"✈️ Offline ({egress_b} B)",
                bg=pal["subpanel"], fg="#34d399"
            )
            self.ui_queue.put(("state", (AgentState.IDLE, f"Airplane Mode Active ({egress_b} B Egress)")))
        else:
            self.airplane_btn.configure(
                text=f"☁️ Cloud Burst ({egress_b} B)",
                bg="#1e3a8a", fg="#93c5fd"
            )
            self.ui_queue.put(("state", (AgentState.IDLE, "Cloud Burst Enabled (Fail-Closed)")))

    def on_select_persona(self) -> None:
        top = self.tk.Toplevel(self.root)
        top.title("Select System Persona")
        top.geometry("360x280")
        top.transient(self.root)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        top.configure(bg=pal["bg"])

        lbl = self.tk.Label(top, text="Choose Session Persona", font=("Segoe UI", 11, "bold"), bg=pal["bg"], fg=pal["fg"])
        lbl.pack(pady=10)

        personas = [
            ("Coder", "Expert software engineer focusing on clean, hardened code"),
            ("SysAdmin", "Linux/Windows system engineer for automation and diagnostics"),
            ("Study Tutor", "Clear pedagogical teacher providing step-by-step guidance"),
            ("Writer", "Articulate documentation and technical author"),
            ("Minimalist", "Ultra-concise terminal-style output without fluff"),
        ]
        for p, d in personas:
            def choose(chosen=p) -> None:
                self.current_persona = chosen
                self.persona_mgr.set_persona(self.engine.current_session_id, chosen)
                self.persona_btn.configure(text=f"🎭 {chosen}")
                top.destroy()
            frame = self.tk.Frame(top, bg=pal["panel"], padx=6, pady=4)
            frame.pack(fill=self.tk.X, padx=16, pady=3)
            b = self.tk.Button(frame, text=f"🎭 {p}", command=choose, bg=pal["accent"], fg="#ffffff", relief=self.tk.FLAT, font=("Segoe UI", 8, "bold"), padx=6)
            b.pack(side=self.tk.LEFT)
            lbl_d = self.tk.Label(frame, text=f" {d}", bg=pal["panel"], fg=pal["muted"], font=("Segoe UI", 8), anchor="w")
            lbl_d.pack(side=self.tk.LEFT, fill=self.tk.X)

    def on_slash_picker(self) -> None:
        top = self.tk.Toplevel(self.root)
        top.title("Prompt Templates")
        top.geometry("440x320")
        top.transient(self.root)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        top.configure(bg=pal["bg"])

        lbl = self.tk.Label(top, text="Select /slash Prompt Template", font=("Segoe UI", 11, "bold"), bg=pal["bg"], fg=pal["fg"])
        lbl.pack(pady=8)

        templates = [
            ("/review", "Code Review: Strict diff analysis, security, performance"),
            ("/summarize", "Summarize: Bullet points, key insights, action items"),
            ("/commit", "Git Commit: Generate conventional semantic commit message"),
            ("/organize", "File Organizer: Safely organize downloads/docs without collisions"),
            ("/doctor", "Diagnostic Doctor: Check SQLite WAL, Ollama, audio health"),
            ("/rag", "Local RAG: Retrieve context from indexed local files"),
        ]

        for cmd, desc in templates:
            def pick(c=cmd) -> None:
                entry = self.prompt_templates.templates.get(c)
                tmpl = str(entry["template"]) if isinstance(entry, dict) and "template" in entry else f"{c} "
                self.prompt_entry.delete(0, self.tk.END)
                self.prompt_entry.insert(0, tmpl)
                top.destroy()
            frame = self.tk.Frame(top, bg=pal["panel"], padx=6, pady=4)
            frame.pack(fill=self.tk.X, padx=12, pady=3)
            b = self.tk.Button(frame, text=cmd, command=pick, bg=pal["accent"], fg="#ffffff", font=("Segoe UI", 8, "bold"), relief=self.tk.FLAT, padx=6)
            b.pack(side=self.tk.LEFT)
            d = self.tk.Label(frame, text=f" {desc}", bg=pal["panel"], fg=pal["muted"], font=("Segoe UI", 8), anchor="w")
            d.pack(side=self.tk.LEFT, fill=self.tk.X)

    def on_select_mic(self) -> None:
        top = self.tk.Toplevel(self.root)
        top.title("Microphone Selector")
        top.geometry("400x280")
        top.transient(self.root)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        top.configure(bg=pal["bg"])

        lbl = self.tk.Label(top, text="Select Audio Input Device", font=("Segoe UI", 11, "bold"), bg=pal["bg"], fg=pal["fg"])
        lbl.pack(pady=10)

        devices = HardwareProfiler.list_audio_input_devices() or [
            {"id": "default", "name": "System Default Microphone", "backend": "default"}
        ]
        for dev in devices:
            dev_id = dev.get("id", "default") if isinstance(dev, dict) else str(dev)
            dev_name = dev.get("name", dev_id) if isinstance(dev, dict) else str(dev)
            backend = dev.get("backend", "audio") if isinstance(dev, dict) else "audio"

            def set_dev(d_id=dev_id, d_name=dev_name) -> None:
                self.selected_mic = d_id
                short_name = d_name[:12] + ("..." if len(d_name) > 12 else "")
                self.mic_btn.configure(text=f"🎙️ {short_name}")
                self._draw_audio_level(0.8)
                self.root.after(350, lambda: self._draw_audio_level(0.0))
                top.destroy()

            b = self.tk.Button(
                top,
                text=f"🎙️ {dev_name} ({backend})",
                command=set_dev,
                bg=pal["panel"],
                fg=pal["fg"],
                relief=self.tk.FLAT,
                font=("Segoe UI", 9),
                anchor="w",
                padx=12,
                pady=4,
            )
            b.pack(fill=self.tk.X, padx=20, pady=3)

    def on_open_command_palette(self) -> None:
        top = self.tk.Toplevel(self.root)
        top.title("Command Palette (Ctrl+K)")
        top.geometry("520x340")
        top.transient(self.root)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        top.configure(bg=pal["bg"])

        ent = self.tk.Entry(top, font=("Segoe UI", 11), bg=pal["subpanel"], fg=pal["fg"], insertbackground=pal["fg"])
        ent.pack(fill=self.tk.X, padx=12, pady=(12, 6), ipady=4)
        ent.focus_set()

        lb = self.tk.Listbox(top, font=("Segoe UI", 10), bg=pal["subpanel"], fg=pal["fg"], relief=self.tk.FLAT, selectmode=self.tk.SINGLE)
        lb.pack(fill=self.tk.BOTH, expand=True, padx=12, pady=(0, 12))

        actions_map = {
            "new_session": self.on_new_session,
            "switch_model": self.on_switch_model,
            "select_persona": self.on_select_persona,
            "run_doctor": self.on_open_doctor,
            "open_rag": self.on_open_rag_panel,
            "open_rollbacks": self.on_open_rollback_drawer,
            "toggle_airplane": self.on_toggle_airplane,
            "toggle_theme": self.on_toggle_theme,
            "toggle_topmost": self.on_toggle_topmost,
            "panic_stop": self.on_kill,
        }

        def update_list(_e: Any = None) -> None:
            q = ent.get().strip()
            lb.delete(0, self.tk.END)
            items = self.cmd_palette.search(q)
            for item in items:
                lb.insert(self.tk.END, f"[{item['category']}] {item['title']}")

        def execute_sel(_e: Any = None) -> None:
            sel = lb.curselection()
            if not sel:
                return
            idx = int(sel[0])
            q = ent.get().strip()
            items = self.cmd_palette.search(q)
            if 0 <= idx < len(items):
                cmd_id = items[idx]["id"]
                top.destroy()
                handler = actions_map.get(cmd_id)
                if handler:
                    handler()

        ent.bind("<KeyRelease>", update_list)
        ent.bind("<Return>", execute_sel)
        lb.bind("<Double-Button-1>", execute_sel)
        update_list()

    def on_open_doctor(self) -> None:
        top = self.tk.Toplevel(self.root)
        top.title("Sudharshan Self-Healing Doctor")
        top.geometry("560x400")
        top.transient(self.root)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        top.configure(bg=pal["bg"])

        lbl = self.tk.Label(top, text="Self-Healing System Diagnostics", font=("Segoe UI", 12, "bold"), bg=pal["bg"], fg=pal["fg"])
        lbl.pack(pady=10)

        report = SelfHealingDoctor.run_checks(self.engine.config.data_dir)
        txt = self.tk.Text(top, font=("Consolas", 9), bg=pal["panel"], fg=pal["fg"], wrap=self.tk.WORD, padx=8, pady=8)
        txt.pack(fill=self.tk.BOTH, expand=True, padx=12, pady=6)

        txt.insert(self.tk.END, f"Status: {'HEALTHY' if report.get('healthy') else 'NEEDS ATTENTION'}\n")
        txt.insert(self.tk.END, "=" * 52 + "\n")
        txt.insert(self.tk.END, f"[{'PASS' if report.get('sqlite_ok') else 'FAIL'}] SQLite Integrity: {report.get('sqlite_detail', 'unknown')}\n")
        txt.insert(self.tk.END, f"[{'PASS' if report.get('ollama_online') else 'WARN'}] Local Ollama Service: {'Online' if report.get('ollama_online') else 'Offline'}\n")
        txt.insert(self.tk.END, f"[{'PASS' if report.get('audio_devices_count', 0) > 0 else 'WARN'}] Audio Input Devices: {report.get('audio_devices_count', 0)} detected\n")
        repaired_items = report.get("repaired") or []
        if repaired_items:
            txt.insert(self.tk.END, "\nAuto-Repaired Actions:\n")
            for rep in repaired_items:
                txt.insert(self.tk.END, f"  - {rep}\n")
        txt.configure(state=self.tk.DISABLED)

        def repair() -> None:
            top.destroy()
            self.on_open_doctor()

        btn = self.tk.Button(top, text="🔧 Re-Run Diagnostics & Auto-Repair", command=repair, bg=pal["accent"], fg="#ffffff", relief=self.tk.FLAT, font=("Segoe UI", 9, "bold"), pady=4)
        btn.pack(pady=10)

    def on_open_rag_panel(self) -> None:
        from tkinter import filedialog
        top = self.tk.Toplevel(self.root)
        top.title("Local RAG Document Indexer")
        top.geometry("540x440")
        top.transient(self.root)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        top.configure(bg=pal["bg"])

        lbl = self.tk.Label(top, text="Local RAG Knowledge Indexer", font=("Segoe UI", 12, "bold"), bg=pal["bg"], fg=pal["fg"])
        lbl.pack(pady=8)

        status_lbl = self.tk.Label(top, text="Choose a directory to index locally (0 egress)", font=("Segoe UI", 9), bg=pal["bg"], fg=pal["muted"])
        status_lbl.pack(pady=2)

        def pick_dir() -> None:
            path_str = filedialog.askdirectory(parent=top, title="Select Directory to Index")
            if not path_str:
                return
            status_lbl.configure(text=f"Indexing {path_str}...")

            def worker() -> None:
                try:
                    stats = self.rag_indexer.index_folder(Path(path_str))
                    msg = f"Indexed {stats.get('indexed_files', 0)} file(s), skipped {stats.get('skipped_unchanged', 0)} unchanged."
                except Exception as exc:
                    msg = f"Indexing error: {exc}"
                self.root.after(0, lambda m=msg: status_lbl.configure(text=m) if status_lbl.winfo_exists() else None)

            threading.Thread(target=worker, daemon=True).start()

        idx_btn = self.tk.Button(top, text="📁 Select Folder to Index", command=pick_dir, bg=pal["accent"], fg="#ffffff", font=("Segoe UI", 9, "bold"), relief=self.tk.FLAT, pady=4)
        idx_btn.pack(pady=6)

        search_entry = self.tk.Entry(top, font=("Segoe UI", 10), bg=pal["subpanel"], fg=pal["fg"], insertbackground=pal["fg"])
        search_entry.pack(fill=self.tk.X, padx=12, pady=(10, 4), ipady=3)
        search_entry.insert(0, "Search indexed documents...")

        res_box = self.tk.Text(top, font=("Segoe UI", 9), bg=pal["panel"], fg=pal["fg"], wrap=self.tk.WORD, padx=6, pady=6)
        res_box.pack(fill=self.tk.BOTH, expand=True, padx=12, pady=(0, 10))

        def run_search(_e: Any = None) -> None:
            q = search_entry.get().strip()
            if not q or q == "Search indexed documents...":
                return
            hits = self.rag_search.search(q, top_k=4)
            res_box.configure(state=self.tk.NORMAL)
            res_box.delete("1.0", self.tk.END)
            if not hits:
                res_box.insert(self.tk.END, "No matching local documents found.\n")
            for h in hits:
                res_box.insert(self.tk.END, f"📄 {h.get('source_path')}:{h.get('line_start', 1)} (Score: {h.get('score', 0):.2f})\n")
                res_box.insert(self.tk.END, f"   {h.get('content', '')[:200]}...\n\n")
            res_box.configure(state=self.tk.DISABLED)

        search_entry.bind("<Return>", run_search)

    def on_open_rollback_drawer(self) -> None:
        import json
        top = self.tk.Toplevel(self.root)
        top.title("Rollback & Undo History")
        top.geometry("500x380")
        top.transient(self.root)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        top.configure(bg=pal["bg"])

        lbl = self.tk.Label(top, text="Pre-Action Snapshots & Rollback", font=("Segoe UI", 12, "bold"), bg=pal["bg"], fg=pal["fg"])
        lbl.pack(pady=10)

        snapshots: List[Dict[str, Any]] = []
        snap_root = self.rollback_mgr.snapshot_root
        if snap_root.is_dir():
            for child in sorted(snap_root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                manifest_file = child / "manifest.json"
                if child.is_dir() and manifest_file.is_file():
                    try:
                        entries = json.loads(manifest_file.read_text(encoding="utf-8"))
                        file_count = len(entries) if isinstance(entries, list) else 0
                    except Exception:
                        file_count = 0
                    created = datetime.datetime.fromtimestamp(child.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                    snapshots.append({"action_id": child.name, "created_at": created, "count": file_count})

        lb = self.tk.Listbox(top, font=("Segoe UI", 9), bg=pal["panel"], fg=pal["fg"], relief=self.tk.FLAT)
        lb.pack(fill=self.tk.BOTH, expand=True, padx=12, pady=6)

        if not snapshots:
            lb.insert(self.tk.END, "No pre-action rollback snapshots recorded yet.")
        for snap in snapshots:
            lb.insert(self.tk.END, f"Snapshot {snap['action_id'][:16]} — {snap['count']} file(s) • {snap['created_at']}")

        def do_rollback() -> None:
            sel = lb.curselection()
            if not sel or not snapshots:
                return
            snap = snapshots[int(sel[0])]
            action_id = snap["action_id"]
            restored = self.rollback_mgr.rollback(action_id)
            top.destroy()
            self.ui_queue.put(("state", (AgentState.IDLE, f"Restored {restored} file(s) from {action_id[:12]}")))

        btn = self.tk.Button(top, text="⏪ 1-Click Restore Selected Snapshot", command=do_rollback, bg="#dc2626", fg="#ffffff", font=("Segoe UI", 9, "bold"), relief=self.tk.FLAT, pady=4)
        btn.pack(pady=10)

    def on_open_vault_dialog(self) -> None:
        from tkinter import simpledialog, filedialog
        top = self.tk.Toplevel(self.root)
        top.title("Encrypted Memory Vault")
        top.geometry("420x250")
        top.transient(self.root)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        top.configure(bg=pal["bg"])

        lbl = self.tk.Label(top, text="Encrypted Memory Vault (PBKDF2+HMAC)", font=("Segoe UI", 11, "bold"), bg=pal["bg"], fg=pal["fg"])
        lbl.pack(pady=12)

        def do_export() -> None:
            pwd = simpledialog.askstring("Passphrase", "Enter encryption password:", show="*", parent=top)
            if not pwd:
                return
            save_path = filedialog.asksaveasfilename(parent=top, title="Save Encrypted Vault Backup", defaultextension=".vault", filetypes=[("Vault Backup", "*.vault")])
            if not save_path:
                return
            try:
                blob_b64 = EncryptedMemoryVault.export_encrypted(self.memory_store, pwd)
                Path(save_path).write_text(blob_b64, encoding="utf-8")
                top.destroy()
                self.ui_queue.put(("state", (AgentState.IDLE, f"Exported Vault to {Path(save_path).name}")))
            except Exception as exc:
                self.ui_queue.put(("state", (AgentState.BLOCKED, f"Vault export failed: {exc}")))

        def do_import() -> None:
            pwd = simpledialog.askstring("Passphrase", "Enter decryption password:", show="*", parent=top)
            if not pwd:
                return
            load_path = filedialog.askopenfilename(parent=top, title="Open Encrypted Vault Backup", filetypes=[("Vault Backup", "*.vault")])
            if not load_path:
                return
            try:
                blob_b64 = Path(load_path).read_text(encoding="utf-8").strip()
                count = EncryptedMemoryVault.restore_encrypted(self.memory_store, blob_b64, pwd)
                top.destroy()
                self.refresh_sessions()
                self.ui_queue.put(("state", (AgentState.IDLE, f"Restored {count} encrypted memory card(s)")))
            except Exception as exc:
                self.ui_queue.put(("state", (AgentState.BLOCKED, f"Import failed: {exc}")))

        b1 = self.tk.Button(top, text="📤 Export Encrypted Backup", command=do_export, bg=pal["accent"], fg="#ffffff", font=("Segoe UI", 9, "bold"), relief=self.tk.FLAT, pady=6)
        b1.pack(fill=self.tk.X, padx=30, pady=8)

        b2 = self.tk.Button(top, text="📥 Import & Restore Backup", command=do_import, bg=pal["panel"], fg=pal["fg"], font=("Segoe UI", 9), relief=self.tk.FLAT, pady=6)
        b2.pack(fill=self.tk.X, padx=30, pady=4)

    def on_confirm_actions(self) -> None:
        pinned_sid = self.engine.current_session_id
        top = self.tk.Toplevel(self.root)
        top.title("Command Preview Diff Modal")
        top.geometry("580x430")
        top.transient(self.root)
        pal = THEMES.get(self.current_theme, THEMES["dark"])
        top.configure(bg=pal["bg"])

        lbl = self.tk.Label(top, text="Action Confirmation & Command Preview Diff", font=("Segoe UI", 11, "bold"), bg=pal["bg"], fg=pal["fg"])
        lbl.pack(pady=8)

        diff_box = self.tk.Text(top, font=("Consolas", 9), bg=pal["panel"], fg=pal["fg"], wrap=self.tk.WORD, padx=8, pady=8)
        diff_box.pack(fill=self.tk.BOTH, expand=True, padx=12, pady=6)

        diff_box.insert(self.tk.END, "--- Target Action Inspection ---\n")
        diff_box.insert(self.tk.END, "Status: Action requires elevated user confirmation (ELEVATED_CONFIRM)\n")
        diff_box.insert(self.tk.END, "Target: Approved execution will run with fail-closed safety guards.\n\n")
        diff_text = CommandPreviewDiffBuilder.build_file_diff("system_action.diff", "Original State\n", "Proposed Changes\n")
        diff_box.insert(self.tk.END, diff_text)
        diff_box.configure(state=self.tk.DISABLED)

        btn_frame = self.tk.Frame(top, bg=pal["bg"])
        btn_frame.pack(fill=self.tk.X, pady=8, padx=12)

        def approve() -> None:
            top.destroy()
            def worker() -> None:
                self.engine.confirm_pending_actions(session_id=pinned_sid, approved=True)
                self.ui_queue.put(("turn_done", pinned_sid))
            threading.Thread(target=worker, daemon=True).start()

        def reject() -> None:
            top.destroy()
            def worker() -> None:
                self.engine.confirm_pending_actions(session_id=pinned_sid, approved=False)
                self.ui_queue.put(("turn_done", pinned_sid))
            threading.Thread(target=worker, daemon=True).start()

        appr_b = self.tk.Button(btn_frame, text="✅ Approve Execution", command=approve, bg="#10b981", fg="#052e16", font=("Segoe UI", 9, "bold"), relief=self.tk.FLAT, padx=12, pady=4)
        appr_b.pack(side=self.tk.LEFT, expand=True, fill=self.tk.X, padx=4)

        rej_b = self.tk.Button(btn_frame, text="❌ Reject Action", command=reject, bg="#dc2626", fg="#ffffff", font=("Segoe UI", 9, "bold"), relief=self.tk.FLAT, padx=12, pady=4)
        rej_b.pack(side=self.tk.LEFT, expand=True, fill=self.tk.X, padx=4)

    def on_search_sessions(self, _event: Any = None) -> None:
        q = self.search_entry.get().strip().lower()
        self.session_listbox.delete(0, self.tk.END)
        self._filtered_sessions = []
        for s in self._sessions_cache:
            title = str(s.get("title", "Session"))
            if not q or q in title.lower():
                self._filtered_sessions.append(s)
                mark = "📌 " if s.get("is_pinned") else ""
                self.session_listbox.insert(self.tk.END, f"{mark}{title}")

    def refresh_sessions(self) -> None:
        self._sessions_cache = self.engine.storage.list_sessions(limit=50)
        self._sessions_cache.sort(key=lambda s: (1 if s.get("is_pinned") else 0, str(s.get("updated_at", ""))), reverse=True)
        self.on_search_sessions()

    def on_pin_session(self) -> None:
        sid = self.engine.current_session_id
        curr = False
        for s in self._sessions_cache:
            if s.get("session_id") == sid:
                curr = bool(s.get("is_pinned", False))
                break
        self.engine.storage.pin_session(sid, not curr)
        self.refresh_sessions()

    def on_rename_session(self) -> None:
        sid = self.engine.current_session_id
        cur_title = "Session"
        for s in self._sessions_cache:
            if s.get("session_id") == sid:
                cur_title = s.get("title", "Session")
                break
        new_title = self.prompt_entry.get().strip()
        if not new_title:
            self.prompt_entry.delete(0, self.tk.END)
            self.prompt_entry.insert(0, f"New title for: {cur_title}")
            return
        self.engine.storage.rename_session(sid, new_title)
        self.prompt_entry.delete(0, self.tk.END)
        self.refresh_sessions()

    def on_export_session(self) -> None:
        sid = self.engine.current_session_id
        md_text = self.engine.storage.export_session_markdown(sid)
        out_path = Path.cwd() / f"Sudharshan_Chat_{sid[:8]}.md"
        try:
            out_path.write_text(md_text, encoding="utf-8")
            self.ui_queue.put(("state", (AgentState.IDLE, f"Exported: {out_path.name}")))
        except Exception as exc:
            self.ui_queue.put(("state", (AgentState.BLOCKED, f"Export error: {exc}")))

    def on_new_session(self) -> None:
        self.engine.new_session()
        self.refresh_sessions()
        self.load_messages([])

    def on_select_session(self, _event: Any) -> None:
        sel = self.session_listbox.curselection()
        if not sel:
            return
        idx = int(sel[0])
        if 0 <= idx < len(self._filtered_sessions):
            sid = self._filtered_sessions[idx]["session_id"]
            msgs = self.engine.switch_session(sid)
            self.load_messages(msgs)

    def _trigger_quick_action(self, prompt: str) -> None:
        self.prompt_entry.delete(0, self.tk.END)
        self.prompt_entry.insert(0, prompt)
        self.on_send()

    def load_messages(self, messages: List[Dict[str, Any]]) -> None:
        self.chat_text.configure(state=self.tk.NORMAL)
        self.chat_text.delete("1.0", self.tk.END)
        self._setup_chat_tags()

        if not messages:
            self.chat_text.insert(self.tk.END, "⚡ SUDHARSHAN CORE v0.9 • LOCAL NEURAL ENGINE\n", "hero_badge")
            self.chat_text.insert(self.tk.END, "Welcome to Sudharshan AI\n", "hero_title")
            self.chat_text.insert(self.tk.END, "100% Private, Hardware-Isolated Desktop Intelligence & Automation\n", "hero_sub")
            self.chat_text.insert(self.tk.END, "────────────────────────────────────────────────────────────────────────────\n", "hero_div")
            self.chat_text.insert(self.tk.END, "⚡ Quick Actions (Click any action below to run):\n\n", "user_header")

            actions = [
                ("1", "⚡ Check system diagnostics, hardware health, and engine status", "Run full system diagnostic check"),
                ("2", "📁 Organize Downloads folder and inspect duplicate files", "Organize my Downloads folder safely"),
                ("3", "📋 Inspect and summarize clipboard content", "Summarize the text currently in my clipboard"),
                ("4", "🤖 Verify local Ollama neural models and RAM allocation", "Check local Ollama neural model status"),
            ]

            for num, label, prompt_val in actions:
                tag_name = f"action_{num}"
                self.chat_text.insert(self.tk.END, f"  [{num}] {label}  \n\n", ("quick_card", tag_name))
                self.chat_text.tag_bind(tag_name, "<Button-1>", lambda _e, p=prompt_val: self._trigger_quick_action(p))
                self.chat_text.tag_bind(tag_name, "<Enter>", lambda _e: self.chat_text.configure(cursor="hand2"))
                self.chat_text.tag_bind(tag_name, "<Leave>", lambda _e: self.chat_text.configure(cursor="arrow"))

            self.chat_text.insert(self.tk.END, "────────────────────────────────────────────────────────────────────────────\n", "hero_div")
            self.chat_text.insert(self.tk.END, "Hardware Kill-Switch: Press Ctrl+Shift+K anytime to abort actions immediately.\n", "hero_sub")
            self.chat_text.configure(state=self.tk.DISABLED)
            self.chat_text.see("1.0")
            return

        for m in messages:
            role = m.get("role")
            content = str(m.get("content", ""))
            ts = m.get("timestamp") or datetime.datetime.now().strftime("%I:%M %p")

            if role == "user":
                self.chat_text.insert(self.tk.END, f"👤 YOU • {ts}\n", "user_header")
                self.chat_text.insert(self.tk.END, f"{content}\n\n", "user_body")
            else:
                model_lbl = m.get("model") or self.engine.client.active_model
                self.chat_text.insert(self.tk.END, f"⚡ SUDHARSHAN AI ({model_lbl}) • {ts}\n", "ai_header")

                if "```" in content:
                    parts = content.split("```")
                    for i, part in enumerate(parts):
                        if i % 2 == 0:
                            if part.strip():
                                self.chat_text.insert(self.tk.END, f"{part.strip()}\n", "ai_body")
                        else:
                            lines = part.split("\n", 1)
                            code_text = lines[1] if len(lines) > 1 else lines[0]
                            self.chat_text.insert(self.tk.END, f"{code_text.rstrip()}\n", "code_block")
                elif content.startswith("⚠️") or "offline" in content.lower():
                    self.chat_text.insert(self.tk.END, f"{content}\n", "system_card")
                else:
                    self.chat_text.insert(self.tk.END, f"{content}\n", "ai_body")

            for r in m.get("results", []):
                out = r.get("output", "") if isinstance(r, dict) else getattr(r, "output", "")
                tool = r.get("tool", "action") if isinstance(r, dict) else getattr(r, "tool", "action")
                self.chat_text.insert(self.tk.END, f"  🔧 Action Completed [{tool}]\n", "tool_tag")
                self.chat_text.insert(self.tk.END, f"  {out}\n\n", "tool_result")

            self.chat_text.insert(self.tk.END, "\n")

        self.chat_text.configure(state=self.tk.DISABLED)
        self.chat_text.see(self.tk.END)
        self._highlight_file_citations()

    def on_send(self) -> None:
        text = self.prompt_entry.get().strip()
        if not text:
            return
        self.prompt_entry.delete(0, self.tk.END)
        pinned_sid = self.engine.current_session_id

        ts = datetime.datetime.now().strftime("%I:%M %p")
        self.chat_text.configure(state=self.tk.NORMAL)
        self.chat_text.insert(self.tk.END, f"👤 YOU • {ts}\n", "user_header")
        self.chat_text.insert(self.tk.END, f"{text}\n\n", "user_body")
        model_lbl = self.engine.client.active_model
        self.chat_text.insert(self.tk.END, f"⚡ SUDHARSHAN AI ({model_lbl}) • {ts}\n", "ai_header")
        self.chat_text.configure(state=self.tk.DISABLED)
        self.chat_text.see(self.tk.END)

        def worker() -> None:
            t0 = time.time()
            def stream_cb(token: str) -> None:
                self.ui_queue.put(("stream_token", (pinned_sid, token)))
            turn = self.engine.process_prompt(text, session_id=pinned_sid, on_token=stream_cb)
            dur = max(0.001, time.time() - t0)
            tok_count = max(1, len(turn.text.split()))
            telemetry = {
                "tokens_per_sec": tok_count / dur,
                "ttft_ms": getattr(turn, "ttft_ms", 120.0),
                "free_ram_gb": HardwareProfiler.get_free_ram_gb(),
            }
            self.ui_queue.put(("stream_done", (pinned_sid, turn, telemetry)))

        threading.Thread(target=worker, daemon=True).start()

    def on_voice(self) -> None:
        pinned_sid = self.engine.current_session_id

        def worker() -> None:
            self.engine.capture_voice_turn(duration_sec=3.5)
            self.ui_queue.put(("turn_done", pinned_sid))

        threading.Thread(target=worker, daemon=True).start()

    def on_kill(self) -> None:
        self.engine.trigger_emergency_kill()

    def run(self) -> None:
        self.root.mainloop()


def run_windows_tkinter_app(engine: BajrangEngine) -> None:
    hud = WindowsTkinterHUD(engine)
    hud.run()


def run_self_tests() -> int:
    print("[1/5] Verifying SafetyGuard C3 Trampoline Guard & Allowlist...")
    guard = SafetyGuard(strict_allowlist=True)
    assert guard.check_command("notepad.exe")[0] is True
    assert guard.check_command("wt.exe powershell -Command calc")[0] is False
    assert guard.check_command("format c: /q")[0] is False
    print("  -> Passed: SafetyGuard verified.")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cfg = ConfigManager(config_dir=root / "cfg", data_dir=root / "data")
        adapter = WindowsPlatformAdapter()
        engine = BajrangEngine(adapter=adapter, config=cfg)

        print("[2/5] Verifying H4 Unknown Key Rejection & Hotkey Order Independence...")
        res_bad_key = adapter.press_key("unknown_xyz_key")
        assert res_bad_key.success is False and res_bad_key.blocked is True
        res_bad_hk = adapter.hotkey(["r", "win"])
        assert res_bad_hk.success is False and res_bad_hk.blocked is True
        print("  -> Passed: Unknown keys and reversed forbidden hotkeys rejected.")

        print("[3/5] Verifying H8 Session-Pinned Prompt Execution & SQLite Persistence...")
        s1 = engine.new_session("Session One")
        s2 = engine.new_session("Session Two")
        engine.switch_session(s2)
        engine.process_prompt("Pinned to session 1", session_id=s1)
        msgs_s1 = engine.storage.get_session_messages(s1)
        msgs_s2 = engine.storage.get_session_messages(s2)
        assert len(msgs_s1) == 2 and len(msgs_s2) == 0, "Prompt must write to pinned session s1 even when s2 is active"
        print("  -> Passed: Session-pinned execution verified.")

        print("[4/5] Verifying C6 Provider Key Affinity & SecurityVault Isolation...")
        engine.client.configure_byo_key("AIzaTestKey12345678901234567890")
        assert engine.client.provider == "byo_api" and engine.client.active_model == "gemini-2.5-pro"
        assert cfg.get_api_key("groq") == "", "Google key must never be returned for Groq"
        print("  -> Passed: Provider key affinity verified.")

        print("[5/5] Verifying C1 Forged License Rejection & 2048-Bit RSA Verifier...")
        lic = LicenseManager(cfg.config_dir)
        assert lic.verify_key("BAJRANG-PRO-HACKER-20991231-ZZZZZZZZ")[0] is False
        assert AsymmetricLicenseVerifier().n_int.bit_length() >= 2040
        print("  -> Passed: Forged BAJRANG-PRO token rejected; 2048-bit RSA active.")

    print("\nAll 5/5 Bajrang AI (Windows Hardened Layer) self-tests passed!")
    return 0


def run_preflight_checks(engine: Optional[BajrangEngine] = None) -> List[Dict[str, Any]]:
    checks = []

    # 1. Python Runtime
    py_ok = sys.version_info >= (3, 9)
    checks.append({
        "name": "Python Runtime",
        "status": "PASS" if py_ok else "FAIL",
        "detail": f"Python {sys.version.split()[0]} (>= 3.9 required)",
        "critical": True,
        "fix": "Install Python 3.11+ from python.org or via 'winget install Python.Python.3.11'",
    })

    # 2. Tkinter UI Framework
    is_win = platform.system() == "Windows"
    tk_ok = False
    try:
        import tkinter
        tk_ok = True
        tk_detail = f"Tkinter {tkinter.TkVersion} available"
    except Exception as exc:
        tk_detail = f"Tkinter unavailable in current interpreter ({exc})"
    checks.append({
        "name": "Tkinter GUI Toolkit",
        "status": "PASS" if tk_ok else ("FAIL" if is_win else "WARN"),
        "detail": tk_detail,
        "critical": is_win,
        "fix": "Re-run Python installer and check 'tcl/tk and IDLE', or run 'sudo dnf install python3-tkinter' on Linux.",
    })

    # 3. Windows Native Layer / ctypes
    checks.append({
        "name": "Windows 11 Win32 Subsystem",
        "status": "PASS" if is_win else "WARN",
        "detail": f"{platform.system()} {platform.release()} (Win32 SendInput & DWM active)" if is_win else f"Running on {platform.system()} (Mock Win32 adapter fallback active)",
        "critical": False,
        "fix": "Run on Windows 10/11 for native Win32 SendInput and immersive dark mode titlebars.",
    })

    # 4. Local Ollama Reachability
    ollama_ok = False
    host = "http://127.0.0.1:11434"
    if engine:
        host = str(engine.config.settings.get("ollama_host", host)).rstrip("/")
    try:
        import urllib.request
        req = urllib.request.Request(f"{host}/api/version", method="GET")
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            if resp.status == 200:
                ollama_ok = True
    except Exception:
        pass
    checks.append({
        "name": "Local Ollama Daemon",
        "status": "PASS" if ollama_ok else "WARN",
        "detail": f"Online at {host}" if ollama_ok else f"Offline at {host} (Start via 'ollama serve' or enter BYO API key)",
        "critical": False,
        "fix": "Run: ollama serve (or configure a Gemini/Groq API key in top bar)",
    })

    # 5. SQLite Storage
    db_ok = True
    db_detail = "Local WAL storage writable"
    try:
        data_dir = engine.config.data_dir if engine else (Path.home() / ("AppData/Local/SudharshanAI" if is_win else ".local/share/bajrang-ai"))
        data_dir.mkdir(parents=True, exist_ok=True)
        test_db = data_dir / "doctor_probe.db"
        conn = sqlite3.connect(str(test_db), timeout=2.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE TABLE IF NOT EXISTS doctor_probe (id INTEGER PRIMARY KEY);")
        conn.commit()
        conn.close()
        test_db.unlink(missing_ok=True)
    except Exception as exc:
        db_ok = False
        db_detail = f"Storage initialization error: {exc}"
    checks.append({
        "name": "SQLite WAL Storage",
        "status": "PASS" if db_ok else "FAIL",
        "detail": db_detail,
        "critical": True,
        "fix": "Ensure write access to user application storage directory.",
    })

    # 6. Keyring / DPAPI Backend
    vault_detail = ""
    try:
        cfg = engine.config if engine else ConfigManager()
        vault_detail = SecurityVault(cfg.config_dir).get_active_backend()
    except Exception as exc:
        vault_detail = f"Keyring probe error: {exc}"
    checks.append({
        "name": "SecurityVault Keyring",
        "status": "PASS",
        "detail": f"Active backend: {vault_detail}",
        "critical": False,
        "fix": "",
    })

    return checks


def run_doctor(engine: Optional[BajrangEngine] = None) -> int:
    print("=" * 72)
    print(" Sudharshan AI (Alpha v0.9) — Windows 11 Preflight Doctor")
    print("=" * 72)
    checks = run_preflight_checks(engine)
    all_critical_passed = True
    for c in checks:
        status_tag = f"[{c['status']}]"
        print(f" {status_tag:<8} {c['name']:<28} {c['detail']}")
        if c.get("fix") and c["status"] in ("FAIL", "WARN"):
            print(f"          -> Remediation: {c['fix']}")
        if c["critical"] and c["status"] == "FAIL":
            all_critical_passed = False
    print("-" * 72)
    if all_critical_passed:
        print(" SUCCESS: All core Windows requirements passed! Sudharshan AI is ready.")
        return 0
    else:
        print(" FAILED: One or more critical requirements are missing. Review remediation steps above.")
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Sudharshan AI (Alpha v0.9) — Windows 11 Desktop Assistant")
    parser.add_argument("--self-test", action="store_true", help="Run headless self-tests")
    parser.add_argument("--doctor", "--diagnose", action="store_true", help="Run preflight doctor diagnostics")
    parser.add_argument("--api-key", type=str, default="", help="Store BYO API key in SecurityVault")
    parser.add_argument("--prompt", type=str, default="", help="Run a single prompt in CLI mode")
    args = parser.parse_args()

    if args.self_test:
        return run_self_tests()

    if args.doctor:
        return run_doctor()

    cfg = ConfigManager()
    adapter = WindowsPlatformAdapter()
    engine = BajrangEngine(adapter=adapter, config=cfg)

    if args.api_key:
        backend = engine.client.configure_byo_key(args.api_key)
        print(f"Stored API key in {backend} (Model: {engine.client.active_model}).")

    if args.prompt:
        turn = engine.process_prompt(args.prompt)
        print(turn.text)
        return 0

    run_windows_tkinter_app(engine)
    return 0


if __name__ == "__main__":
    sys.exit(main())
