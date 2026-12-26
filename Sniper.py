#!/usr/bin/env python3
"""
DISCORD CHECKER v1.3.1 — MADE BY PUBLICDEFENSES

Username intelligence toolkit for Termux + Windows.
One-pass batch · continuous monitor · optional proxy · Mullvad awareness
Live dashboard with working P/R/S controls.

  python Sniper.py
  python sniper.py
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import select
import signal
import sqlite3
import string
import sys
import time
import urllib.request
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

# ══════════════════════════════════════════════════════════════
# IDENTITY
# ══════════════════════════════════════════════════════════════
APP_NAME = "DISCORD CHECKER"
APP_TAGLINE = "DISCORD USERNAME INTELLIGENCE"
APP_DEV = "PublicDefenses"
APP_VERSION = "1.3.2"

LOGO = r"""
╔══════════════════════════════════════════════════════════╗
║                                                          ║
║   ██████╗ ██╗   ██╗██████╗ ██╗     ██╗ ██████╗           ║
║   ██╔══██╗██║   ██║██╔══██╗██║     ██║██╔════╝           ║
║   ██████╔╝██║   ██║██████╔╝██║     ██║██║                ║
║   ██╔═══╝ ██║   ██║██╔══██╗██║     ██║██║                ║
║   ██║     ╚██████╔╝██████╔╝███████╗██║╚██████╗           ║
║   ╚═╝      ╚═════╝ ╚═════╝ ╚══════╝╚═╝ ╚═════╝           ║
║                                                          ║
║              D E F E N S E S                             ║
║                                                          ║
╚══════════════════════════════════════════════════════════╝
"""

ENDPOINT = "https://discord.com/api/v9/unique-username/username-attempt-unauthed"
UA = (
    "Mozilla/5.0 (Linux; Android 13; SM-G780F) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Mobile Safari/537.36"
)
USER_RE = re.compile(r"^[a-z0-9._]{2,32}$")
WEBHOOK_RE = re.compile(
    r"^https://(discord\.com|discordapp\.com)/api/webhooks/\d+/[\w-]+$",
    re.I,
)

C_AVAILABLE = 0x57F287
C_TAKEN = 0xED4245
C_INFO = 0x5865F2
C_ALERT = 0xFEE75C

BASE = Path.cwd()
if (Path.home() / "sniper").exists() and not (Path.cwd() / "config.json").exists():
    BASE = Path.home() / "sniper"

CONFIG_PATH = BASE / "config.json"
USERNAMES_PATH = BASE / "usernames.txt"
DATA_DIR = BASE / "data"
DB_PATH = DATA_DIR / "sniper.db"
RESULTS_DIR = BASE / "results"
LOGS_DIR = BASE / "logs"
WORDLISTS_DIR = BASE / "wordlists"
AVAILABLE_FILE = RESULTS_DIR / "available.txt"
TAKEN_FILE = RESULTS_DIR / "taken.txt"
LOG_FILE = LOGS_DIR / "sniper.log"

DEFAULT_CONFIG: Dict[str, Any] = {
    "webhook_url": "",
    "webhook_enabled": True,
    "webhook_footer": "Discord Checker • PublicDefenses",
    "mention_everyone": False,
    "mention_role_id": "",
    "monitor_interval": 30.0,
    "concurrency": 2,
    "request_timeout": 12.0,
    "request_delay": 0.75,
    "dashboard_refresh": 0.35,
    "max_retries": 3,
    "session_name": "default",
    "log_level": "INFO",
    "notifications": {
        "available": True,
        "rate_limit": True,
        "recovery": True,
        "system": True,
    },
    "webhook_rate_limit_ms": 600,
    "proxy_enabled": False,
    "proxy_url": "",
    "proxy_tested": False,
    "proxy_last_ok": False,
    "proxy_user": "",
    "proxy_pass": "",
    "proxy_ack": False,
    "skip_startup_anim": False,
    "preferred_interface": "ask",
}

# ══════════════════════════════════════════════════════════════
# DEPENDENCY CHECK (no auto-install)
# ══════════════════════════════════════════════════════════════
def _boot(msg: str, kind: str = "info") -> None:
    tag = {"ok": "[+]", "warn": "[!]", "err": "[x]", "info": "[*]", "step": "[>]"}.get(kind, "[*]")
    print(f"{tag} {msg}", flush=True)


def check_deps() -> bool:
    major, minor = sys.version_info[:2]
    if major < 3 or (major == 3 and minor < 10):
        _boot(f"Python 3.10+ required (found {sys.version.split()[0]})", "err")
        return False
    missing = []
    for name in ("aiohttp", "rich"):
        try:
            __import__(name)
        except ImportError:
            missing.append(name)
    if missing:
        _boot(f"Missing: {', '.join(missing)}", "err")
        _boot("python -m pip install -r requirements.txt", "step")
        return False
    return True


if not check_deps():
    sys.exit(1)

import aiohttp
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.prompt import Prompt, Confirm
from rich import box
from rich.align import Align
from rich.rule import Rule

console = Console()

# ══════════════════════════════════════════════════════════════
# NONBLOCKING KEYBOARD (Termux / POSIX + Windows)
# ══════════════════════════════════════════════════════════════
class KeyboardListener:
    """
    Single-key nonblocking input while Rich Live is running.
    Termux/Linux: termios + tty + select
    Windows: msvcrt
    Always restores terminal settings on close.

    Arrow keys emit ESC+CSI sequences. Those are drained and ignored so
    the Android/Termux arrow keys never leave the dashboard by accident.
    Only explicit command letters (p/r/s/q/h/v) are returned.
    """

    def __init__(self) -> None:
        self._fd = None
        self._old = None
        self._win = os.name == "nt"
        self._active = False

    def __enter__(self) -> "KeyboardListener":
        self.open()
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def open(self) -> None:
        if self._active:
            return
        if self._win:
            self._active = True
            return
        try:
            import termios
            import tty

            self._fd = sys.stdin.fileno()
            self._old = termios.tcgetattr(self._fd)
            tty.setcbreak(self._fd)
            self._active = True
        except Exception as e:
            log.warning("keyboard listener unavailable: %s", e)
            self._active = False

    def close(self) -> None:
        if not self._active:
            return
        if not self._win and self._fd is not None and self._old is not None:
            try:
                import termios

                termios.tcsetattr(self._fd, termios.TCSADRAIN, self._old)
            except Exception:
                pass
        self._active = False
        self._fd = None
        self._old = None

    def _drain_escape_sequence(self) -> None:
        """Consume CSI / SS3 sequences after a leading ESC (arrows, Home, etc.)."""
        if self._fd is None:
            return
        end = time.time() + 0.05
        buf = bytearray()
        while time.time() < end:
            r, _, _ = select.select([self._fd], [], [], 0.01)
            if not r:
                if buf:
                    break
                continue
            chunk = os.read(self._fd, 16)
            if not chunk:
                break
            buf.extend(chunk)
            # CSI final byte is in @-~ range
            if buf and (0x40 <= buf[-1] <= 0x7E):
                break

    def poll(self) -> Optional[str]:
        """Return one command key if available, else None. Never blocks."""
        if not self._active:
            return None
        try:
            if self._win:
                import msvcrt

                if msvcrt.kbhit():
                    ch = msvcrt.getch()
                    if ch in (b"\x00", b"\xe0"):
                        if msvcrt.kbhit():
                            msvcrt.getch()
                        return None
                    try:
                        s = ch.decode("utf-8", errors="ignore").lower()
                    except Exception:
                        return None
                    if s in ("p", "r", "s", "q", "h", "v"):
                        return s
                    return None
                return None

            if self._fd is None:
                return None
            r, _, _ = select.select([self._fd], [], [], 0)
            if not r:
                return None
            ch = os.read(self._fd, 1)
            if not ch:
                return None

            # ESC → arrow/function sequence on Termux; never treat as "leave"
            if ch == b"\x1b":
                self._drain_escape_sequence()
                return None

            try:
                s = ch.decode("utf-8", errors="ignore").lower()
            except Exception:
                return None
            if s in ("p", "r", "s", "q", "h", "v"):
                return s
            return None
        except Exception:
            return None



def restore_terminal() -> None:
    """Ensure cooked mode before Rich Prompt / menus (Termux-safe)."""
    if os.name == "nt":
        return
    try:
        import termios
        import tty
        fd = sys.stdin.fileno()
        attrs = termios.tcgetattr(fd)
        # enable ECHO | ICANON
        attrs[3] = attrs[3] | termios.ECHO | termios.ICANON
        termios.tcsetattr(fd, termios.TCSADRAIN, attrs)
    except Exception:
        pass
    try:
        # flush stray escape bytes
        if select.select([sys.stdin], [], [], 0)[0]:
            try:
                os.read(sys.stdin.fileno(), 64)
            except Exception:
                pass
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════
# LOGGING / DIRS / CONFIG
# ══════════════════════════════════════════════════════════════
def setup_logging(level: str = "INFO") -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("sniper")
    logger.handlers.clear()
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger


log = setup_logging()


def ensure_dirs() -> None:
    for d in (BASE, DATA_DIR, RESULTS_DIR, LOGS_DIR, WORDLISTS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load_config() -> Dict[str, Any]:
    ensure_dirs()
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            cfg = {**DEFAULT_CONFIG, **data}
            cfg["notifications"] = {
                **DEFAULT_CONFIG["notifications"],
                **(data.get("notifications") or {}),
            }
            return cfg
        except Exception as e:
            log.warning("config load: %s", e)
    save_config(DEFAULT_CONFIG)
    return dict(DEFAULT_CONFIG)


def save_config(cfg: Dict[str, Any]) -> None:
    ensure_dirs()
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def ensure_usernames_file() -> None:
    if not USERNAMES_PATH.exists():
        USERNAMES_PATH.write_text(
            "# one username per line (a-z 0-9 . _ , 2-32 chars)\n"
            "# lines starting with # ignored\n\n"
            "example\ncoolname\nsniperx\n",
            encoding="utf-8",
        )


def mask_webhook(url: str) -> str:
    if not url or len(url) < 48:
        return "(not set)"
    return url[:36] + "…[redacted]"


def mask_proxy(url: str) -> str:
    if not url:
        return "(not set)"
    try:
        p = urlparse(url)
        host = p.hostname or "?"
        port = f":{p.port}" if p.port else ""
        user = f"{p.username}@" if p.username else ""
        scheme = p.scheme or "http"
        return f"{scheme}://{user}{host}{port}"
    except Exception:
        return "(invalid)"


def load_usernames(path: Path = USERNAMES_PATH) -> List[str]:
    if not path.exists():
        return []
    seen: Set[str] = set()
    out: List[str] = []
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        u = raw.strip().lower()
        if not u or u.startswith("#"):
            continue
        if u not in seen and USER_RE.match(u):
            seen.add(u)
            out.append(u)
    return out


def write_usernames(path: Path, names: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(names) + ("\n" if names else ""), encoding="utf-8")


def append_unique(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: Set[str] = set()
    if path.exists():
        existing = {l.strip().lower() for l in path.read_text(encoding="utf-8").splitlines() if l.strip()}
    if line.lower() not in existing:
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


def term_width() -> int:
    try:
        return max(40, console.size.width)
    except Exception:
        return 80


def is_narrow() -> bool:
    return term_width() < 70


# ══════════════════════════════════════════════════════════════
# SQLITE
# ══════════════════════════════════════════════════════════════
def init_db() -> None:
    ensure_dirs()
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    cur.execute(
        """CREATE TABLE IF NOT EXISTS checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            status TEXT NOT NULL,
            http_code INTEGER,
            response_ms REAL,
            previous_status TEXT,
            session_name TEXT,
            ts REAL NOT NULL
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS rate_limits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            retry_after REAL,
            ts REAL NOT NULL,
            recovered INTEGER DEFAULT 0
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS webhook_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT,
            success INTEGER,
            http_code INTEGER,
            detail TEXT,
            ts REAL NOT NULL
        )"""
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_checks_user ON checks(username)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_checks_ts ON checks(ts)")
    cur.execute(
        """CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            cursor_idx INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL DEFAULT 0,
            mode TEXT,
            gen_mode TEXT,
            session_name TEXT,
            created_ts REAL NOT NULL,
            updated_ts REAL NOT NULL
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS session_checked (
            session_id TEXT NOT NULL,
            username TEXT NOT NULL,
            status TEXT,
            ts REAL NOT NULL,
            PRIMARY KEY (session_id, username)
        )"""
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_session_checked ON session_checked(session_id)")
    conn.commit()
    conn.close()


def db_insert_check(
    username: str,
    status: str,
    http_code: Optional[int],
    response_ms: float,
    previous: Optional[str],
    session_name: str,
    ts: float,
) -> None:
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.execute(
            "INSERT INTO checks (username,status,http_code,response_ms,previous_status,session_name,ts) VALUES (?,?,?,?,?,?,?)",
            (username, status, http_code, response_ms, previous, session_name, ts),
        )
        conn.commit()
        conn.close()
    except Exception as e:
        log.warning("db check: %s", e)


def db_insert_rl(retry_after: float, ts: float) -> None:
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.execute("INSERT INTO rate_limits (retry_after, ts) VALUES (?,?)", (retry_after, ts))
        conn.commit()
        conn.close()
    except Exception as e:
        log.warning("db rl: %s", e)


def db_mark_recovery() -> None:
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.execute("UPDATE rate_limits SET recovered=1 WHERE id=(SELECT MAX(id) FROM rate_limits)")
        conn.commit()
        conn.close()
    except Exception:
        pass


def db_webhook_log(event_type: str, success: bool, http_code: Optional[int], detail: str) -> None:
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.execute(
            "INSERT INTO webhook_log (event_type,success,http_code,detail,ts) VALUES (?,?,?,?,?)",
            (event_type, 1 if success else 0, http_code, detail[:500], time.time()),
        )
        conn.commit()
        conn.close()
    except Exception as e:
        log.warning("db wh: %s", e)


def db_recent_checks(limit: int = 30) -> List[Tuple]:
    try:
        conn = sqlite3.connect(str(DB_PATH))
        rows = conn.execute(
            "SELECT username, status, response_ms, ts FROM checks ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        conn.close()
        return rows
    except Exception:
        return []


def db_stats_summary() -> Dict[str, int]:
    out: Dict[str, int] = {"available": 0, "taken": 0, "unknown": 0, "total": 0}
    try:
        conn = sqlite3.connect(str(DB_PATH))
        for status, cnt in conn.execute("SELECT status, COUNT(*) FROM checks GROUP BY status"):
            out[status] = cnt
            out["total"] += cnt
        conn.close()
    except Exception:
        pass
    return out


# ══════════════════════════════════════════════════════════════
# MODELS
# ══════════════════════════════════════════════════════════════
class Status(str, Enum):
    AVAILABLE = "available"
    TAKEN = "taken"
    UNKNOWN = "unknown"
    INVALID = "invalid"
    RATE_LIMITED = "rate_limited"
    ERROR = "error"


class RunMode(str, Enum):
    IDLE = "IDLE"
    BATCH = "BATCH"
    MONITOR = "MONITOR"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    STOPPED = "STOPPED"


@dataclass
class CheckResult:
    username: str
    status: Status
    http_code: Optional[int] = None
    error: Optional[str] = None
    response_ms: float = 0.0
    timestamp: float = field(default_factory=time.time)
    previous: Optional[Status] = None
    webhook_ok: Optional[bool] = None


@dataclass
class RateLimitStats:
    total_429: int = 0
    cooldown_events: int = 0
    current_cooldown: float = 0.0
    last_cooldown_duration: float = 0.0
    cumulative_wait: float = 0.0
    recoveries: int = 0
    last_429_ts: Optional[float] = None
    in_cooldown: bool = False


@dataclass
class WebhookStats:
    sent: int = 0
    failed: int = 0
    pending: int = 0
    last_ok_ts: Optional[float] = None
    last_error: str = "—"
    last_http: Optional[int] = None
    connected: bool = False


@dataclass
class VpnInfo:
    provider: str = "Unknown"
    connected: str = "Unknown"  # Connected / Disconnected / Unknown
    detail: str = ""


@dataclass
class AppStats:
    total_loaded: int = 0
    checks_performed: int = 0
    available: int = 0
    taken: int = 0
    unknown: int = 0
    failed: int = 0
    rate_limited: int = 0
    last_success_ts: Optional[float] = None
    last_response_ms: float = 0.0
    response_times: Deque[float] = field(default_factory=lambda: deque(maxlen=200))
    start_time: float = field(default_factory=time.time)
    last_username: str = "—"
    last_available: str = "—"
    last_error: str = "—"
    network_ok: bool = False
    endpoint_ok: bool = False
    mode: RunMode = RunMode.IDLE
    batch_index: int = 0
    batch_total: int = 0
    fastest_ms: float = 0.0
    slowest_ms: float = 0.0
    current_ms: float = 0.0
    recent: Deque[CheckResult] = field(default_factory=lambda: deque(maxlen=25))
    session_id: str = field(default_factory=lambda: datetime.now().strftime("%H%M%S"))
    control_hint: str = "P pause · R resume · S stop · Q quit view"

    def avg_ms(self) -> float:
        return sum(self.response_times) / len(self.response_times) if self.response_times else 0.0

    def cpm(self) -> float:
        return (self.checks_performed / max(time.time() - self.start_time, 1.0)) * 60.0

    def uptime(self) -> float:
        return time.time() - self.start_time

    def progress_pct(self) -> float:
        if self.batch_total <= 0:
            return 0.0
        return min(100.0, (self.batch_index / self.batch_total) * 100.0)

    def eta_seconds(self) -> float:
        if self.batch_index <= 0 or self.batch_total <= 0:
            return 0.0
        elapsed = time.time() - self.start_time
        rate = self.batch_index / max(elapsed, 0.01)
        remaining = self.batch_total - self.batch_index
        return remaining / max(rate, 0.01)


# ══════════════════════════════════════════════════════════════
# VPN / MULLVAD AWARENESS (detection only — no control / no bypass)
# ══════════════════════════════════════════════════════════════

def db_session_get_active() -> Optional[Dict[str, Any]]:
    ensure_dirs()
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    cur.execute(
        """SELECT id, status, cursor_idx, total, mode, gen_mode, session_name, created_ts, updated_ts
           FROM sessions
           WHERE status IN ('active', 'paused', 'stopped')
           ORDER BY updated_ts DESC LIMIT 1"""
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    return {
        "id": row[0], "status": row[1], "cursor_idx": int(row[2] or 0),
        "total": int(row[3] or 0), "mode": row[4] or "", "gen_mode": row[5] or "",
        "session_name": row[6] or "", "created_ts": row[7], "updated_ts": row[8],
    }


def db_session_create(session_id: str, total: int, mode: str = "batch", gen_mode: str = "", session_name: str = "default") -> None:
    now = time.time()
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    cur.execute(
        """INSERT OR REPLACE INTO sessions
           (id, status, cursor_idx, total, mode, gen_mode, session_name, created_ts, updated_ts)
           VALUES (?, 'active', 0, ?, ?, ?, ?, ?, ?)""",
        (session_id, total, mode, gen_mode, session_name, now, now),
    )
    conn.commit()
    conn.close()


def db_session_update(session_id: str, cursor_idx: int, status: str, total: Optional[int] = None) -> None:
    now = time.time()
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    if total is not None:
        cur.execute(
            "UPDATE sessions SET cursor_idx=?, status=?, total=?, updated_ts=? WHERE id=?",
            (cursor_idx, status, total, now, session_id),
        )
    else:
        cur.execute(
            "UPDATE sessions SET cursor_idx=?, status=?, updated_ts=? WHERE id=?",
            (cursor_idx, status, now, session_id),
        )
    conn.commit()
    conn.close()


def db_session_mark_checked(session_id: str, username: str, status: str) -> None:
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    cur.execute(
        """INSERT OR REPLACE INTO session_checked (session_id, username, status, ts)
           VALUES (?, ?, ?, ?)""",
        (session_id, username, status, time.time()),
    )
    conn.commit()
    conn.close()


def db_session_checked_set(session_id: str) -> Set[str]:
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    cur.execute("SELECT username FROM session_checked WHERE session_id=?", (session_id,))
    rows = {r[0] for r in cur.fetchall()}
    conn.close()
    return rows


def detect_vpn() -> VpnInfo:
    """
    Best-effort, non-root detection.
    Never invents Connected when unsure.
    Does not connect/disconnect anything.
    """
    info = VpnInfo()

    # --- Windows: Mullvad CLI if on PATH ---
    if os.name == "nt":
        for cmd in (
            ["mullvad", "status"],
            ["mullvad.exe", "status"],
        ):
            try:
                import subprocess

                r = subprocess.run(cmd, capture_output=True, text=True, timeout=4)
                out = (r.stdout or "") + (r.stderr or "")
                low = out.lower()
                if "mullvad" in low or r.returncode == 0:
                    info.provider = "Mullvad"
                    if "connected" in low and "disconnected" not in low:
                        info.connected = "Connected"
                    elif "disconnected" in low:
                        info.connected = "Disconnected"
                    else:
                        info.connected = "Unknown"
                    info.detail = out.strip().splitlines()[0][:80] if out.strip() else ""
                    return info
            except FileNotFoundError:
                continue
            except Exception as e:
                info.detail = str(e)[:80]

    # --- Linux / Termux: interface + process hints (no root) ---
    tun_like: List[str] = []
    try:
        net = Path("/sys/class/net")
        if net.exists():
            ifaces = [p.name for p in net.iterdir()]
            tun_like = [
                i for i in ifaces
                if i.startswith(("tun", "wg", "mullvad", "ppp", "tun0", "wgmullvad"))
                or "mullvad" in i.lower()
            ]
    except Exception:
        pass

    # package / binary presence
    try:
        import shutil

        if shutil.which("mullvad"):
            info.provider = "Mullvad"
            try:
                import subprocess

                r = subprocess.run(
                    ["mullvad", "status"], capture_output=True, text=True, timeout=4
                )
                out = (r.stdout or "").lower()
                if "connected" in out and "disconnected" not in out:
                    info.connected = "Connected"
                elif "disconnected" in out:
                    info.connected = "Disconnected"
                else:
                    info.connected = "Unknown"
                info.detail = (r.stdout or "").strip().splitlines()[0][:80] if r.stdout else ""
                return info
            except Exception:
                info.connected = "Unknown"
                info.detail = "mullvad binary present; status unavailable"
                return info
    except Exception:
        pass

    # Active tunnel interface ⇒ VPN likely up (provider still unknown on Termux)
    if tun_like:
        info.provider = "Unknown (tunnel up)"
        info.connected = "Connected"
        info.detail = f"tunnel ifaces: {', '.join(tun_like[:4])}"
        return info

    # Android / Termux without visible tunnel
    if "ANDROID_ROOT" in os.environ or "TERMUX_VERSION" in os.environ or Path("/data/data/com.termux").exists():
        info.provider = "Unknown"
        info.connected = "Unknown"
        info.detail = (
            "Termux cannot read the Mullvad Android app. "
            "If Mullvad is connected, a tun/wg interface usually appears — none found. "
            "Connect via the Mullvad app; optional proxy is separate."
        )
        return info

    return info


# ══════════════════════════════════════════════════════════════
# WEBHOOK MANAGER
# ══════════════════════════════════════════════════════════════
class WebhookManager:
    def __init__(self, cfg: Dict[str, Any], app_stats: AppStats, wh_stats: WebhookStats):
        self.cfg = cfg
        self.app_stats = app_stats
        self.wh = wh_stats
        self.url = (cfg.get("webhook_url") or "").strip()
        self.enabled = bool(cfg.get("webhook_enabled", True)) and bool(self.url)
        self.queue: asyncio.Queue = asyncio.Queue()
        self._worker: Optional[asyncio.Task] = None
        self._session: Optional[aiohttp.ClientSession] = None
        self._own_session = False
        self._stop = asyncio.Event()
        self.rate_ms = int(cfg.get("webhook_rate_limit_ms", 600))
        self._last_send = 0.0
        self._lock = asyncio.Lock()

    def reload(self, cfg: Dict[str, Any]) -> None:
        self.cfg = cfg
        self.url = (cfg.get("webhook_url") or "").strip()
        self.enabled = bool(cfg.get("webhook_enabled", True)) and bool(self.url)
        self.rate_ms = int(cfg.get("webhook_rate_limit_ms", 600))
        if self.enabled:
            self._ensure_worker()

    @staticmethod
    def validate_url(url: str) -> Tuple[bool, str]:
        url = (url or "").strip()
        if not url:
            return False, "URL is empty"
        if not WEBHOOK_RE.match(url):
            return False, "Invalid Discord webhook URL format"
        return True, "OK"

    def _pref(self, key: str) -> bool:
        return bool((self.cfg.get("notifications") or {}).get(key, True))

    def _ensure_worker(self) -> None:
        if self._worker and not self._worker.done():
            return
        if not self.enabled:
            return
        self._stop.clear()
        self._worker = asyncio.create_task(self._loop())

    async def start(self, session: Optional[aiohttp.ClientSession] = None) -> None:
        if session is not None:
            self._session = session
            self._own_session = False
        self._ensure_worker()

    async def stop(self) -> None:
        self._stop.set()
        if self._worker and not self._worker.done():
            self._worker.cancel()
            try:
                await self._worker
            except asyncio.CancelledError:
                pass
        if self._own_session and self._session:
            await self._session.close()
            self._session = None

    async def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                payload = await asyncio.wait_for(self.queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            try:
                ok = await self._deliver(payload)
                if ok:
                    self.wh.sent += 1
                    self.wh.last_ok_ts = time.time()
                    self.wh.connected = True
                    self.wh.last_error = "—"
                else:
                    self.wh.failed += 1
            except Exception as e:
                self.wh.failed += 1
                self.wh.last_error = str(e)[:120]
                log.warning("webhook worker: %s", e)
            finally:
                self.wh.pending = self.queue.qsize()
                self.queue.task_done()

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session and not self._session.closed:
            return self._session
        # DiscordBot UA — browser UA + Origin triggers error 50067 (Invalid request origin)
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=15),
            headers={
                "User-Agent": f"DiscordBot (PublicDefenses, {APP_VERSION})",
                "Accept": "application/json",
            },
        )
        self._own_session = True
        return self._session

    async def _deliver(self, payload: Dict[str, Any]) -> bool:
        """POST webhook payload. Never retries permanent 4xx (except one 429 Retry-After)."""
        url = (self.cfg.get("webhook_url") or self.url or "").strip()
        if not url or not bool(self.cfg.get("webhook_enabled", True)):
            self.wh.last_error = "webhook disabled or URL empty"
            return False

        # Sanitize payload — Discord rejects empty embeds / invalid types
        payload = dict(payload or {})
        if "embeds" in payload:
            embeds = payload["embeds"]
            if embeds is None:
                payload.pop("embeds", None)
            elif not isinstance(embeds, list):
                payload["embeds"] = [embeds]
            # drop empty field values
            clean_embeds = []
            for emb in payload.get("embeds") or []:
                if not isinstance(emb, dict):
                    continue
                e = dict(emb)
                if "color" in e:
                    try:
                        e["color"] = int(e["color"])
                    except Exception:
                        e.pop("color", None)
                fields = e.get("fields")
                if fields is not None:
                    e["fields"] = [
                        f for f in fields
                        if isinstance(f, dict) and str(f.get("name") or "").strip() and str(f.get("value") or "").strip()
                    ]
                    if not e["fields"]:
                        e.pop("fields", None)
                clean_embeds.append(e)
            if clean_embeds:
                payload["embeds"] = clean_embeds
            else:
                payload.pop("embeds", None)
        if not payload.get("content") and not payload.get("embeds"):
            payload["content"] = f"{APP_NAME} notification"

        async with self._lock:
            elapsed = (time.time() - self._last_send) * 1000
            if elapsed < self.rate_ms:
                await asyncio.sleep((self.rate_ms - elapsed) / 1000.0)

            session = await self._get_session()
            http_code = None
            detail = ""
            ok = False
            try:
                # json= sets Content-Type; do not inject Origin/Referer
                async with session.post(url, json=payload) as resp:
                    http_code = resp.status
                    body = await resp.text()
                    self.wh.last_http = http_code
                    if resp.status in (200, 204):
                        ok = True
                        detail = "delivered"
                        self.wh.last_error = "—"
                    elif resp.status == 429:
                        try:
                            data = json.loads(body) if body else {}
                            ra = float(data.get("retry_after", resp.headers.get("Retry-After", 2)))
                        except Exception:
                            ra = float(resp.headers.get("Retry-After", 2) or 2)
                        ra = max(0.5, ra)
                        detail = f"rate limited, retry_after={ra}s"
                        self.wh.last_error = detail
                        await asyncio.sleep(ra)
                        async with session.post(url, json=payload) as r2:
                            http_code = r2.status
                            body2 = await r2.text()
                            self.wh.last_http = http_code
                            ok = r2.status in (200, 204)
                            if ok:
                                detail = "delivered after Retry-After"
                                self.wh.last_error = "—"
                            else:
                                detail = self._format_discord_error(r2.status, body2)
                                self.wh.last_error = detail
                    elif resp.status in (400, 401, 403, 404):
                        # Permanent — do not retry
                        detail = self._format_discord_error(resp.status, body)
                        self.wh.last_error = detail
                        ok = False
                    else:
                        detail = self._format_discord_error(resp.status, body)
                        self.wh.last_error = detail
                        ok = False
            except asyncio.TimeoutError:
                detail = "timeout contacting Discord"
                self.wh.last_error = detail
            except Exception as e:
                detail = str(e)[:160]
                self.wh.last_error = detail

            self._last_send = time.time()
            if ok:
                self.wh.connected = True
                self.wh.last_ok_ts = time.time()
            log.info("webhook %s http=%s detail=%s", "OK" if ok else "FAIL", http_code, detail[:80])
            return ok

    @staticmethod
    def _format_discord_error(status: int, body: str) -> str:
        code = None
        msg = ""
        try:
            data = json.loads(body) if body else {}
            code = data.get("code")
            msg = str(data.get("message") or "")
            # nested field errors
            errs = data.get("errors")
            if isinstance(errs, dict):
                # flatten first path
                def _walk(d, path=""):
                    if isinstance(d, dict):
                        if "_errors" in d:
                            parts = [e.get("message", e.get("code", "")) for e in d["_errors"]]
                            return f"{path}: " + "; ".join(parts)
                        for k, v in d.items():
                            r = _walk(v, f"{path}.{k}" if path else str(k))
                            if r:
                                return r
                    return ""
                nested = _walk(errs)
                if nested:
                    msg = f"{msg} ({nested})".strip()
        except Exception:
            msg = (body or "")[:120]

        if code == 50067:
            return (
                "HTTP 400 / code 50067 Invalid request origin — "
                "Discord blocked the request (browser-like origin). "
                "Server-side delivery uses DiscordBot UA; re-test after update."
            )
        if code == 50035:
            return f"HTTP 400 / code 50035 Invalid Form Body — {msg or 'check embed fields'}"
        if code == 50006:
            return "HTTP 400 / code 50006 empty message — payload had no content or embeds"
        if code == 10015:
            return "HTTP 404 / code 10015 Unknown webhook — URL deleted or wrong"
        if code == 50027:
            return "HTTP 401 / code 50027 Invalid webhook token"
        if status in (401, 403):
            return f"HTTP {status} — invalid webhook token or forbidden"
        if status == 404:
            return f"HTTP 404 — webhook not found"
        if code:
            return f"HTTP {status} / code {code}: {msg or body[:80]}"
        return f"HTTP {status}: {(msg or body)[:120]}"

    def _base_embed(self, title: str, colour: int, description: str = "") -> Dict[str, Any]:
        return {
            "title": title,
            "description": description,
            "color": colour,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "footer": {"text": self.cfg.get("webhook_footer") or f"{APP_NAME} • {APP_DEV}"},
        }

    def _wrap_payload(self, emb: Dict[str, Any]) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"embeds": [emb]}
        content_parts = []
        if self.cfg.get("mention_everyone"):
            content_parts.append("@everyone")
        role = (self.cfg.get("mention_role_id") or "").strip()
        if role:
            content_parts.append(f"<@&{role}>")
        if content_parts:
            payload["content"] = " ".join(content_parts)
        return payload

    async def _enqueue(self, emb: Dict[str, Any]) -> None:
        if not self.enabled:
            return
        self._ensure_worker()
        await self.queue.put(self._wrap_payload(emb))
        self.wh.pending = self.queue.qsize()

    async def notify_available(
        self,
        username: str,
        previous: Optional[Status],
        response_ms: float,
        checks: int,
        session_name: str,
        ts: float,
    ) -> None:
        if not self._pref("available"):
            return
        emb = self._base_embed(
            "Username Available",
            C_AVAILABLE,
            f"**`{username}`** is available",
        )
        emb["fields"] = [
            {"name": "Username", "value": f"`{username}`", "inline": True},
            {"name": "Response", "value": f"{response_ms:.0f} ms", "inline": True},
            {"name": "Session", "value": session_name, "inline": True},
            {
                "name": "Previous",
                "value": previous.value if previous else "first check",
                "inline": True,
            },
            {"name": "Checks", "value": str(checks), "inline": True},
            {
                "name": "Detected",
                "value": datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                "inline": True,
            },
        ]
        await self._enqueue(emb)

    async def notify_rate_limit(self, retry_after: float, event_num: int) -> None:
        if not self._pref("rate_limit"):
            return
        emb = self._base_embed(
            "Rate Limited",
            C_ALERT,
            f"Discord HTTP 429 — pausing **{retry_after:.1f}s** (event #{event_num}).",
        )
        await self._enqueue(emb)

    async def notify_recovery(self, waited: float) -> None:
        if not self._pref("recovery"):
            return
        emb = self._base_embed(
            "Rate Limit Recovered",
            C_INFO,
            f"Resumed after waiting **{waited:.1f}s**.",
        )
        await self._enqueue(emb)

    async def notify_system(self, title: str, message: str) -> None:
        if not self._pref("system"):
            return
        emb = self._base_embed(title, C_INFO, message)
        await self._enqueue(emb)

    async def test_connection(self) -> Tuple[bool, str]:
        ok, msg = self.validate_url(self.url or self.cfg.get("webhook_url", ""))
        if not ok:
            return False, msg
        # Ensure URL is loaded into instance
        self.url = (self.cfg.get("webhook_url") or self.url or "").strip()
        prev = self.enabled
        self.enabled = True
        try:
            # 1) Minimal plain-text probe (easiest for Discord to accept)
            plain = {"content": f"{APP_NAME} v{APP_VERSION} webhook test (plain)."}
            success = await self._deliver(plain)
            if success:
                self.wh.connected = True
                # 2) Optional embed follow-up (non-fatal if plain worked)
                emb = self._base_embed(
                    "Webhook Test",
                    C_INFO,
                    f"**{APP_NAME}** v{APP_VERSION} connectivity test.",
                )
                await self._deliver(self._wrap_payload(emb))
                return True, "Test delivered (HTTP 200/204)"
            return False, self.wh.last_error or "Delivery failed"
        finally:
            self.enabled = prev


# ══════════════════════════════════════════════════════════════
# CHECKER ENGINE
# ══════════════════════════════════════════════════════════════
class CheckerEngine:
    def __init__(
        self,
        cfg: Dict[str, Any],
        stats: AppStats,
        rl: RateLimitStats,
        webhook: WebhookManager,
    ):
        self.cfg = cfg
        self.stats = stats
        self.rl = rl
        self.webhook = webhook
        self._sem: Optional[asyncio.Semaphore] = None
        self._session: Optional[aiohttp.ClientSession] = None
        self.last_status: Dict[str, Status] = {}
        self.queue: List[str] = []
        self._stop = asyncio.Event()
        self._pause = asyncio.Event()
        self._pause.set()
        self.session_id: Optional[str] = None
        self._mon: Optional[asyncio.Task] = None
        self._busy = False  # True while a request is in flight

    def reload_cfg(self, cfg: Dict[str, Any]) -> None:
        self.cfg = cfg
        self.webhook.reload(cfg)

    def _proxy_dict(self) -> Optional[str]:
        """Return proxy URL for aiohttp, or None. Never logs credentials."""
        if not self.cfg.get("proxy_enabled"):
            return None
        if not self.cfg.get("proxy_ack"):
            return None
        url = (self.cfg.get("proxy_url") or "").strip()
        if not url:
            return None
        user = (self.cfg.get("proxy_user") or "").strip()
        pw = (self.cfg.get("proxy_pass") or "").strip()
        if user and "://" in url and "@" not in url.split("://", 1)[-1]:
            # inject user:pass without storing mutated URL back to config
            scheme, rest = url.split("://", 1)
            from urllib.parse import quote
            url = f"{scheme}://{quote(user, safe='')}:{quote(pw, safe='')}@{rest}"
        return url

    async def open(self) -> None:
        conc = max(1, int(self.cfg.get("concurrency", 2)))
        self._sem = asyncio.Semaphore(conc)
        timeout = aiohttp.ClientTimeout(total=float(self.cfg.get("request_timeout", 12.0)))
        connector = aiohttp.TCPConnector(
            limit=conc + 4, ttl_dns_cache=300, enable_cleanup_closed=True
        )
        self._session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={
                "User-Agent": UA,
                "Content-Type": "application/json",
                "Accept": "*/*",
                "Origin": "https://discord.com",
                "Referer": "https://discord.com/register",
            },
        )
        await self.webhook.start(self._session)

    async def close(self) -> None:
        self._stop.set()
        self._pause.set()
        if self._mon and not self._mon.done():
            self._mon.cancel()
            try:
                await self._mon
            except asyncio.CancelledError:
                pass
        await self.webhook.stop()
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def check_one(self, username: str) -> CheckResult:
        username = username.strip().lower()
        prev = self.last_status.get(username)
        t0 = time.perf_counter()
        self.stats.last_username = username
        self.stats.current_ms = 0.0

        if not USER_RE.match(username):
            r = CheckResult(username, Status.INVALID, error="invalid format", previous=prev)
            await self._record(r)
            return r

        # Honor full Retry-After — never rotate proxy/VPN to skip
        while self.rl.in_cooldown and self.rl.current_cooldown > 0 and not self._stop.is_set():
            await self._pause.wait()
            if self._stop.is_set():
                break
            wait = min(self.rl.current_cooldown, 0.25)
            await asyncio.sleep(wait)
            self.rl.current_cooldown = max(0.0, self.rl.current_cooldown - wait)
            if self.rl.current_cooldown <= 0 and self.rl.in_cooldown:
                self.rl.in_cooldown = False
                self.rl.recoveries += 1
                db_mark_recovery()
                await self.webhook.notify_recovery(self.rl.last_cooldown_duration)

        assert self._sem is not None and self._session is not None
        payload = {"username": username}
        retries = 0
        max_r = int(self.cfg.get("max_retries", 3))
        proxy = self._proxy_dict()

        while retries <= max_r and not self._stop.is_set():
            await self._pause.wait()
            if self._stop.is_set():
                break

            try:
                async with self._sem:
                    self._busy = True
                    t_req = time.perf_counter()
                    try:
                        async with self._session.post(
                            ENDPOINT, json=payload, proxy=proxy
                        ) as resp:
                            ms = (time.perf_counter() - t_req) * 1000.0
                            self.stats.current_ms = ms
                            body = await resp.text()
                            code = resp.status

                            if code == 429:
                                self.stats.rate_limited += 1
                                self.rl.total_429 += 1
                                self.rl.cooldown_events += 1
                                self.rl.last_429_ts = time.time()
                                try:
                                    data = json.loads(body) if body else {}
                                    ra = float(
                                        data.get(
                                            "retry_after",
                                            resp.headers.get("Retry-After", 5),
                                        )
                                    )
                                except Exception:
                                    ra = float(resp.headers.get("Retry-After", 5) or 5)
                                ra = max(ra, 1.0)
                                self.rl.in_cooldown = True
                                self.rl.current_cooldown = ra
                                self.rl.last_cooldown_duration = ra
                                self.rl.cumulative_wait += ra
                                db_insert_rl(ra, time.time())
                                await self.webhook.notify_rate_limit(ra, self.rl.cooldown_events)
                                end = time.time() + ra
                                while time.time() < end and not self._stop.is_set():
                                    await self._pause.wait()
                                    if self._stop.is_set():
                                        break
                                    self.rl.current_cooldown = max(0.0, end - time.time())
                                    await asyncio.sleep(0.2)
                                self.rl.in_cooldown = False
                                self.rl.current_cooldown = 0.0
                                self.rl.recoveries += 1
                                db_mark_recovery()
                                await self.webhook.notify_recovery(ra)
                                retries += 1
                                continue

                            if code == 200:
                                try:
                                    data = json.loads(body) if body else {}
                                except Exception:
                                    data = {}
                                taken = bool(data.get("taken"))
                                if "errors" in data:
                                    taken = True
                                status = Status.TAKEN if taken else Status.AVAILABLE
                                r = CheckResult(
                                    username, status, http_code=code, response_ms=ms, previous=prev
                                )
                                await self._record(r)
                                return r

                            r = CheckResult(
                                username,
                                Status.ERROR if code >= 500 else Status.UNKNOWN,
                                http_code=code,
                                error=f"HTTP {code}",
                                response_ms=ms,
                                previous=prev,
                            )
                            await self._record(r)
                            return r
                    finally:
                        self._busy = False

            except asyncio.CancelledError:
                self._busy = False
                raise
            except Exception as e:
                self._busy = False
                retries += 1
                if retries > max_r:
                    ms = (time.perf_counter() - t0) * 1000.0
                    r = CheckResult(
                        username,
                        Status.ERROR,
                        error=str(e)[:160],
                        response_ms=ms,
                        previous=prev,
                    )
                    await self._record(r)
                    return r
                await asyncio.sleep(0.5 * retries)

        ms = (time.perf_counter() - t0) * 1000.0
        r = CheckResult(
            username,
            Status.ERROR,
            error="stopped or retries exhausted",
            response_ms=ms,
            previous=prev,
        )
        await self._record(r)
        return r

    async def _record(self, result: CheckResult) -> None:
        self.stats.checks_performed += 1
        self.stats.last_response_ms = result.response_ms
        self.stats.response_times.append(result.response_ms)
        if result.response_ms > 0:
            if self.stats.fastest_ms <= 0 or result.response_ms < self.stats.fastest_ms:
                self.stats.fastest_ms = result.response_ms
            if result.response_ms > self.stats.slowest_ms:
                self.stats.slowest_ms = result.response_ms

        if result.status == Status.AVAILABLE:
            self.stats.available += 1
            self.stats.last_available = result.username
            self.stats.last_success_ts = result.timestamp
            append_unique(AVAILABLE_FILE, result.username)
        elif result.status == Status.TAKEN:
            self.stats.taken += 1
            append_unique(TAKEN_FILE, result.username)
        elif result.status in (Status.ERROR, Status.INVALID):
            self.stats.failed += 1
            self.stats.last_error = (result.error or result.status.value)[:80]
        else:
            self.stats.unknown += 1

        self.last_status[result.username] = result.status
        self.stats.recent.appendleft(result)

        if result.status == Status.AVAILABLE and (
            result.previous is None or result.previous != Status.AVAILABLE
        ):
            await self.webhook.notify_available(
                result.username,
                result.previous,
                result.response_ms,
                self.stats.checks_performed,
                self.cfg.get("session_name", "default"),
                result.timestamp,
            )
            result.webhook_ok = True

        db_insert_check(
            result.username,
            result.status.value,
            result.http_code,
            result.response_ms,
            result.previous.value if result.previous else None,
            self.cfg.get("session_name", "default"),
            result.timestamp,
        )
        delay = float(self.cfg.get("request_delay", 0.75))
        if delay > 0 and not self._stop.is_set():
            # pause-aware delay so P/R reacts mid-delay
            end = time.time() + delay
            while time.time() < end and not self._stop.is_set():
                await self._pause.wait()
                if self._stop.is_set():
                    break
                await asyncio.sleep(min(0.1, end - time.time()))

    async def check_many_once(
        self,
        names: List[str],
        *,
        session_id: Optional[str] = None,
        start_index: int = 0,
        skip_checked: Optional[Set[str]] = None,
        gen_mode: str = "",
    ) -> List[CheckResult]:
        """One-pass batch with durable cursor + checked-set resume."""
        results: List[CheckResult] = []
        names = list(names)
        skip_checked = skip_checked or set()
        if session_id is None:
            session_id = f"batch-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        self.session_id = session_id

        work: List[Tuple[int, str]] = []
        for i, name in enumerate(names):
            if i < start_index:
                continue
            if name in skip_checked:
                continue
            work.append((i, name))

        self.stats.batch_total = len(names)
        self.stats.batch_index = start_index
        self.stats.mode = RunMode.BATCH
        self.stats.start_time = time.time()
        self._stop.clear()
        self._pause.set()

        if not work:
            self.stats.mode = RunMode.COMPLETED
            db_session_update(session_id, cursor_idx=len(names), status="completed", total=len(names))
            return results

        active = db_session_get_active()
        if not active or active.get("id") != session_id:
            db_session_create(
                session_id,
                total=len(names),
                mode="batch",
                gen_mode=gen_mode,
                session_name=self.cfg.get("session_name", "default"),
            )
        else:
            db_session_update(session_id, cursor_idx=start_index, status="active", total=len(names))

        for orig_i, name in work:
            if self._stop.is_set():
                self.stats.mode = RunMode.STOPPED
                db_session_update(session_id, cursor_idx=orig_i, status="stopped", total=len(names))
                break
            await self._pause.wait()
            if self._stop.is_set():
                self.stats.mode = RunMode.STOPPED
                db_session_update(session_id, cursor_idx=orig_i, status="stopped", total=len(names))
                break

            self.stats.batch_index = orig_i
            r = await self.check_one(name)
            results.append(r)
            st = r.status.value if hasattr(r.status, "value") else str(r.status)
            db_session_mark_checked(session_id, name, st)
            next_idx = orig_i + 1
            self.stats.batch_index = next_idx
            # status may be PAUSED mid-flight
            st_sess = "paused" if self.stats.mode == RunMode.PAUSED else "active"
            if self._stop.is_set():
                st_sess = "stopped"
            db_session_update(session_id, cursor_idx=next_idx, status=st_sess, total=len(names))

        if not self._stop.is_set() and self.stats.mode != RunMode.PAUSED:
            self.stats.mode = RunMode.COMPLETED
            db_session_update(session_id, cursor_idx=len(names), status="completed", total=len(names))
        return results


    async def monitor_loop(self, names: List[str]) -> None:
        interval = float(self.cfg.get("monitor_interval", 30.0))
        self.queue = list(names)
        self.stats.total_loaded = len(names)
        self.stats.mode = RunMode.MONITOR
        while not self._stop.is_set():
            await self._pause.wait()
            if self._stop.is_set():
                break
            if self.queue:
                for name in list(self.queue):
                    if self._stop.is_set():
                        break
                    await self._pause.wait()
                    if self._stop.is_set():
                        break
                    await self.check_one(name)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass
        self.stats.mode = RunMode.STOPPED

    def start_monitor(self, names: List[str]) -> None:
        self._stop.clear()
        self._pause.set()
        if self._mon and not self._mon.done():
            return  # do not create duplicate tasks
        self._mon = asyncio.create_task(self.monitor_loop(names))

    def stop_monitor(self) -> None:
        self._stop.set()
        self._pause.set()

    def pause(self) -> None:
        self._pause.clear()
        if self.stats.mode in (RunMode.BATCH, RunMode.MONITOR):
            self.stats.mode = RunMode.PAUSED
            self.stats.control_hint = "PAUSED — press R to resume · S to stop"
            if getattr(self, "session_id", None):
                try:
                    db_session_update(self.session_id, int(self.stats.batch_index or 0), "paused", int(self.stats.batch_total or 0))
                except Exception:
                    pass

    def resume(self) -> None:
        self._pause.set()
        if self.stats.mode == RunMode.PAUSED:
            self.stats.mode = RunMode.BATCH if self.stats.batch_total else RunMode.MONITOR
            self.stats.control_hint = "P pause · R resume · S stop · Q quit view"

    def request_stop(self) -> None:
        self._stop.set()
        self._pause.set()
        self.stats.control_hint = "STOPPING — finishing current request…"
        if getattr(self, "session_id", None):
            try:
                db_session_update(self.session_id, int(self.stats.batch_index or 0), "stopped", int(self.stats.batch_total or 0))
            except Exception:
                pass


# ══════════════════════════════════════════════════════════════
# NETWORK HELPERS
# ══════════════════════════════════════════════════════════════
async def check_internet() -> bool:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get("https://1.1.1.1", timeout=aiohttp.ClientTimeout(total=5)) as r:
                return r.status < 500
    except Exception:
        try:
            urllib.request.urlopen("https://discord.com", timeout=5)
            return True
        except Exception:
            return False


async def check_endpoint(proxy: Optional[str] = None) -> Tuple[bool, str]:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(
                ENDPOINT,
                json={"username": "discord"},
                proxy=proxy,
                timeout=aiohttp.ClientTimeout(total=10),
                headers={"User-Agent": UA, "Content-Type": "application/json"},
            ) as r:
                if r.status in (200, 400, 429):
                    return True, f"endpoint reachable (HTTP {r.status})"
                return False, f"unexpected HTTP {r.status}"
    except Exception as e:
        return False, str(e)[:120]


async def test_proxy(proxy_url: str) -> Tuple[bool, str]:
    if not proxy_url.strip():
        return False, "empty proxy URL"
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(
                "https://discord.com",
                proxy=proxy_url.strip(),
                timeout=aiohttp.ClientTimeout(total=12),
            ) as r:
                if r.status < 500:
                    return True, f"proxy OK (HTTP {r.status})"
                return False, f"proxy returned HTTP {r.status}"
    except Exception as e:
        return False, f"proxy failed: {e}"[:160]


# ══════════════════════════════════════════════════════════════
# WORDLIST
# ══════════════════════════════════════════════════════════════
def estimate_combinations(charset_len: int, length: int) -> int:
    return charset_len ** length


def generate_wordlist(
    path: Path,
    length: int,
    charset: str,
    limit: int = 0,
    progress_cb=None,
) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    chars = list(charset)

    def rec(prefix: str) -> None:
        nonlocal written
        if limit and written >= limit:
            return
        if len(prefix) == length:
            with path.open("a", encoding="utf-8") as f:
                f.write(prefix + "\n")
            written += 1
            if progress_cb and written % 500 == 0:
                progress_cb(written, limit or estimate_combinations(len(chars), length))
            return
        for c in chars:
            if limit and written >= limit:
                return
            rec(prefix + c)

    if path.exists():
        path.unlink()
    path.write_text("", encoding="utf-8")
    rec("")
    if progress_cb:
        progress_cb(written, written)
    return written


# ══════════════════════════════════════════════════════════════
# UI HELPERS
# ══════════════════════════════════════════════════════════════
def clear() -> None:
    restore_terminal()
    try:
        console.clear()
    except Exception:
        pass
    try:
        os.system("cls" if os.name == "nt" else "clear")
    except Exception:
        pass
    try:
        console.clear()
    except Exception:
        pass


def pause(msg: str = "Press Enter…") -> None:
    restore_terminal()
    try:
        Prompt.ask(f"[dim]{msg}[/]", default="")
    except Exception:
        try:
            input(msg)
        except Exception:
            pass


def _fmt_dur(seconds: float) -> str:
    s = int(max(0, seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{sec:02d}"
    return f"{m:02d}:{sec:02d}"


def _status_style(st: Status) -> str:
    return {
        Status.AVAILABLE: "bold green",
        Status.TAKEN: "red",
        Status.RATE_LIMITED: "yellow",
        Status.ERROR: "dark_orange",
        Status.INVALID: "dark_orange",
        Status.UNKNOWN: "blue",
    }.get(st, "white")


def section_title(text: str) -> None:
    console.print()
    console.print(Rule(f"[bold cyan]{text}[/]", style="cyan"))
    console.print()


# ══════════════════════════════════════════════════════════════
# DASHBOARD RENDER
# ══════════════════════════════════════════════════════════════
def render_dashboard(
    stats: AppStats,
    rl: RateLimitStats,
    wh: WebhookStats,
    cfg: Dict[str, Any],
    vpn: VpnInfo,
) -> Group:
    narrow = is_narrow()
    mode = stats.mode.value
    mode_style = {
        "BATCH": "bold cyan",
        "MONITOR": "bold cyan",
        "PAUSED": "bold yellow",
        "COMPLETED": "bold green",
        "STOPPED": "bold red",
        "IDLE": "dim",
    }.get(mode, "white")

    # Header
    head = Table.grid(expand=True)
    head.add_column(ratio=2)
    head.add_column(justify="right")
    head.add_row(
        Text(APP_DEV, style="bold magenta"),
        Text(f"v{APP_VERSION}", style="dim"),
    )
    head.add_row(
        Text(APP_NAME, style="bold white"),
        Text(f"Session {stats.session_id}", style="dim"),
    )
    head.add_row(
        Text(f"Mode: {mode}", style=mode_style),
        Text(stats.control_hint, style="dim cyan"),
    )

    # Stats
    st = Table(box=box.SIMPLE, expand=True, show_header=False, padding=(0, 1))
    if narrow:
        st.add_column("k", style="dim", width=12)
        st.add_column("v", style="bold")
        st.add_row("Total", str(stats.batch_total or stats.total_loaded))
        st.add_row("Checked", str(stats.checks_performed))
        st.add_row("Available", f"[green]{stats.available}[/]")
        st.add_row("Taken", f"[red]{stats.taken}[/]")
        st.add_row("Errors", f"[dark_orange]{stats.failed}[/]")
        st.add_row("Rate limit", f"[yellow]{stats.rate_limited}[/]")
        st.add_row("WH ok/fail", f"[green]{wh.sent}[/]/[red]{wh.failed}[/]")
    else:
        st.add_column("k", style="dim", width=14)
        st.add_column("v", style="bold")
        st.add_column("k2", style="dim", width=14)
        st.add_column("v2", style="bold")
        st.add_row("Total", str(stats.batch_total or stats.total_loaded), "Checked", str(stats.checks_performed))
        st.add_row("Available", f"[green]{stats.available}[/]", "Taken", f"[red]{stats.taken}[/]")
        st.add_row("Errors", f"[dark_orange]{stats.failed}[/]", "Rate limited", f"[yellow]{stats.rate_limited}[/]")
        st.add_row("Webhooks OK", f"[green]{wh.sent}[/]", "WH failed", f"[red]{wh.failed}[/]")

    # Progress
    pct = stats.progress_pct()
    bar_w = 22 if narrow else 34
    filled = int(bar_w * pct / 100)
    bar = "█" * filled + "░" * (bar_w - filled)
    prog_lines = [
        Text(f"[{bar}] {pct:5.1f}%", style="cyan"),
        Text(
            f"{stats.last_username}  ·  {_fmt_dur(stats.uptime())}  ·  ETA {_fmt_dur(stats.eta_seconds())}",
            style="dim",
        ),
    ]
    prog = Group(*prog_lines)

    # Performance
    perf = Table(box=box.SIMPLE, expand=True, show_header=False, padding=(0, 1))
    if narrow:
        perf.add_column("k", style="dim", width=12)
        perf.add_column("v")
        perf.add_row("Avg", f"{stats.avg_ms():.0f} ms")
        perf.add_row("Now", f"{stats.current_ms:.0f} ms")
        perf.add_row("Fast/Slow", f"{stats.fastest_ms:.0f}/{stats.slowest_ms:.0f}")
        perf.add_row("CPM", f"{stats.cpm():.1f}")
    else:
        perf.add_column("k", style="dim", width=16)
        perf.add_column("v")
        perf.add_column("k2", style="dim", width=16)
        perf.add_column("v2")
        perf.add_row("Avg response", f"{stats.avg_ms():.0f} ms", "Current", f"{stats.current_ms:.0f} ms")
        perf.add_row(
            "Fastest",
            f"{stats.fastest_ms:.0f} ms" if stats.fastest_ms else "—",
            "Slowest",
            f"{stats.slowest_ms:.0f} ms" if stats.slowest_ms else "—",
        )
        perf.add_row("Checks / min", f"{stats.cpm():.1f}", "Delay", f"{cfg.get('request_delay', 0.75)}s")

    # Rate limit
    if rl.in_cooldown:
        rl_text = f"[bold yellow]COOLDOWN {rl.current_cooldown:.1f}s[/]  429s={rl.total_429}"
    else:
        rl_text = f"[green]OK[/]  429s={rl.total_429}  waited={rl.cumulative_wait:.0f}s  recoveries={rl.recoveries}"

    # Network
    proxy_on = bool(cfg.get("proxy_enabled"))
    proxy_line = f"Proxy [green]ON[/] {mask_proxy(cfg.get('proxy_url', ''))}" if proxy_on else "Proxy [dim]OFF[/]"
    vpn_line = f"VPN {vpn.provider}: {vpn.connected}"
    net = (
        f"Net {'[green]OK[/]' if stats.network_ok else '[yellow]?[/]'}  ·  "
        f"{proxy_line}  ·  {vpn_line}"
    )
    if stats.last_error and stats.last_error != "—":
        net += f"\n[dark_orange]{stats.last_error}[/]"

    # Recent
    rt = Table(box=box.SIMPLE_HEAD, expand=True, show_header=True, padding=(0, 1))
    rt.add_column("User", style="bold", no_wrap=True, max_width=14 if narrow else 18)
    rt.add_column("Result", width=11)
    rt.add_column("ms", justify="right", width=6)
    if not narrow:
        rt.add_column("Time", width=8)
    for r in list(stats.recent)[: (8 if narrow else 12)]:
        row = [
            r.username,
            Text(r.status.value, style=_status_style(r.status)),
            f"{r.response_ms:.0f}",
        ]
        if not narrow:
            row.append(datetime.fromtimestamp(r.timestamp).strftime("%H:%M:%S"))
        rt.add_row(*row)

    panels = [
        Panel(head, border_style="magenta", box=box.ROUNDED, title="PUBLICDEFENSES"),
        Panel(st, border_style="cyan", box=box.ROUNDED, title="Statistics"),
        Panel(prog, border_style="blue", box=box.ROUNDED, title="Progress"),
        Panel(perf, border_style="blue", box=box.ROUNDED, title="Performance"),
        Panel(Text.from_markup(rl_text), border_style="yellow", box=box.ROUNDED, title="Rate Limit"),
        Panel(Text.from_markup(net), border_style="dim", box=box.ROUNDED, title="Network"),
        Panel(rt, border_style="green", box=box.ROUNDED, title="Recent"),
    ]
    return Group(*panels)


# ══════════════════════════════════════════════════════════════
# STARTUP SCREEN
# ══════════════════════════════════════════════════════════════
async def show_startup(cfg: Dict[str, Any], stats: AppStats, vpn: VpnInfo) -> None:
    clear()
    console.print(Align.center(Text(LOGO, style="bold magenta")))
    console.print(Align.center(Text(APP_DEV, style="bold white")))
    console.print(Align.center(Text(APP_NAME + "  ·  " + APP_TAGLINE, style="cyan")))
    console.print(Align.center(Text(f"v{APP_VERSION}", style="dim")))
    console.print()

    skip = bool(cfg.get("skip_startup_anim"))
    if not skip:
        for i in range(4):
            console.print(Align.center(Text("▌" * (i + 1) + "▖" * (3 - i), style="magenta")))
            await asyncio.sleep(0.08)
            console.print("\033[1A\033[2K", end="")

    rows = Table(box=box.SIMPLE, show_header=False, expand=False, padding=(0, 2))
    rows.add_column("k", style="dim", width=14)
    rows.add_column("v")

    def mark(ok: bool) -> str:
        return "[green]ready[/]" if ok else "[yellow]n/a[/]"

    rows.add_row("Python", sys.version.split()[0])
    rows.add_row("Packages", mark(True))
    rows.add_row("Database", mark(DB_PATH.exists()))
    rows.add_row("Network", mark(stats.network_ok))
    rows.add_row("Endpoint", mark(stats.endpoint_ok))
    rows.add_row("Webhook", mark(bool(cfg.get("webhook_url"))))
    rows.add_row("Proxy", "[green]on[/]" if cfg.get("proxy_enabled") else "[dim]off[/]")
    rows.add_row("VPN", f"{vpn.provider} · {vpn.connected}")

    console.print(Align.center(Panel(rows, title="initialization", border_style="cyan", box=box.ROUNDED)))
    console.print()
    console.print(Align.center(Text("enter to continue · startup is informational only", style="dim")))
    await asyncio.sleep(0.25 if not skip else 0.05)
    clear()



# ══════════════════════════════════════════════════════════════
# APPLICATION
# ══════════════════════════════════════════════════════════════

def render_home_dashboard(
    stats: AppStats,
    rl: RateLimitStats,
    wh: WebhookStats,
    cfg: Dict[str, Any],
    vpn: VpnInfo,
    queue_len: int,
) -> Group:
    """Static home screen — real numbers only, zeros when empty."""
    narrow = is_narrow()
    summary = db_stats_summary()

    head = Table.grid(expand=True)
    head.add_column(ratio=1)
    head.add_column(justify="right")
    head.add_row(Text(APP_DEV, style="bold magenta"), Text(f"v{APP_VERSION}", style="dim"))
    head.add_row(Text(APP_NAME, style="bold white"), Text(f"session {stats.session_id}", style="dim"))
    head.add_row(
        Text(f"status  {stats.mode.value}", style="cyan"),
        Text(f"queue {queue_len}", style="dim"),
    )

    st = Table(box=box.SIMPLE, expand=True, show_header=False, padding=(0, 1))
    st.add_column("k", style="dim", width=16)
    st.add_column("v", style="bold")
    if not narrow:
        st.add_column("k2", style="dim", width=16)
        st.add_column("v2", style="bold")
        st.add_row("checked (db)", str(summary.get("total", 0)), "available (db)", str(summary.get("available", 0)))
        st.add_row("taken (db)", str(summary.get("taken", 0)), "session checks", str(stats.checks_performed))
        st.add_row("session avail", f"[green]{stats.available}[/]", "session taken", f"[red]{stats.taken}[/]")
        st.add_row("rate limits", f"[yellow]{rl.total_429}[/]", "webhooks ok", f"[green]{wh.sent}[/]")
    else:
        st.add_row("db checks", str(summary.get("total", 0)))
        st.add_row("available", f"[green]{summary.get('available', 0)}[/]")
        st.add_row("taken", f"[red]{summary.get('taken', 0)}[/]")
        st.add_row("session", str(stats.checks_performed))
        st.add_row("webhooks", f"{wh.sent} ok / {wh.failed} fail")

    recent = Table(box=box.SIMPLE_HEAD, expand=True, show_header=True, padding=(0, 1))
    recent.add_column("user", style="bold", max_width=14)
    recent.add_column("result", width=11)
    recent.add_column("ms", justify="right", width=6)
    rows = db_recent_checks(6)
    if not rows:
        recent.add_row("—", "no data", "—")
    else:
        for u, stv, ms, ts in rows:
            recent.add_row(u, stv, f"{ms:.0f}")

    sys_t = Table(box=box.SIMPLE, expand=True, show_header=False, padding=(0, 1))
    sys_t.add_column("k", style="dim", width=12)
    sys_t.add_column("v")
    env = "Termux" if ("TERMUX_VERSION" in os.environ or Path("/data/data/com.termux").exists()) else ("Windows" if os.name == "nt" else "Linux")
    sys_t.add_row("env", env)
    sys_t.add_row("python", sys.version.split()[0])
    sys_t.add_row("network", "ok" if stats.network_ok else "n/a")
    sys_t.add_row("proxy", "on" if cfg.get("proxy_enabled") else "off")
    sys_t.add_row("vpn", f"{vpn.provider} · {vpn.connected}")
    sys_t.add_row("webhook", "set" if cfg.get("webhook_url") else "not set")
    sys_t.add_row("database", "ok" if DB_PATH.exists() else "missing")

    nav = Text(
        "  [1] single   [2] batch   [3] monitor   [4] live\n"
        "  [5] results  [6] history [7] webhook   [8] proxy\n"
        "  [9] vpn      [10] settings [11] wordlist [12] queue\n"
        "  [13] diagnostics  [14] about  [0] exit",
        style="cyan",
    )

    return Group(
        Panel(head, border_style="magenta", box=box.ROUNDED, title="PUBLICDEFENSES"),
        Panel(st, border_style="cyan", box=box.ROUNDED, title="statistics"),
        Panel(recent, border_style="green", box=box.ROUNDED, title="recent activity"),
        Panel(sys_t, border_style="dim", box=box.ROUNDED, title="system"),
        Panel(nav, border_style="blue", box=box.ROUNDED, title="navigation"),
    )


class Application:
    def __init__(self) -> None:
        ensure_dirs()
        ensure_usernames_file()
        init_db()
        self.cfg = load_config()
        setup_logging(self.cfg.get("log_level", "INFO"))
        self.stats = AppStats()
        self.rl = RateLimitStats()
        self.wh_stats = WebhookStats()
        self.webhook = WebhookManager(self.cfg, self.stats, self.wh_stats)
        self.engine = CheckerEngine(self.cfg, self.stats, self.rl, self.webhook)
        self.usernames: List[str] = load_usernames()
        self.stats.total_loaded = len(self.usernames)
        self.monitoring = False
        self.vpn = VpnInfo()
        self.gen_mode: str = ""

    async def startup(self) -> None:
        self.stats.network_ok = await check_internet()
        proxy = self.engine._proxy_dict()
        ok, _ = await check_endpoint(proxy)
        self.stats.endpoint_ok = ok
        self.vpn = detect_vpn()
        await show_startup(self.cfg, self.stats, self.vpn)

    async def open_engine(self) -> None:
        await self.engine.open()

    async def close_engine(self) -> None:
        await self.engine.close()

    def main_menu(self) -> str:
        clear()
        self.vpn = detect_vpn()
        console.print(
            render_home_dashboard(
                self.stats, self.rl, self.wh_stats, self.cfg, self.vpn, len(self.usernames)
            )
        )
        console.print()
        restore_terminal()
        choices = [str(i) for i in range(0, 15)]
        return Prompt.ask("Select", choices=choices, default="0")


    async def live_control_loop(self, worker: asyncio.Task) -> None:
        """
        Render dashboard + poll keyboard every refresh tick.
        P/R/S take effect immediately (pause gate / stop flag),
        without waiting for the current HTTP call to finish for P,
        and preventing further checks on S after the in-flight one.
        """
        refresh = float(self.cfg.get("dashboard_refresh", 0.35))
        leave = False

        with KeyboardListener() as keys:
            with Live(
                render_dashboard(self.stats, self.rl, self.wh_stats, self.cfg, self.vpn),
                console=console,
                refresh_per_second=max(2, int(1 / max(refresh, 0.2))),
                screen=True,
            ) as live:
                while not worker.done() and not leave:
                    # drain all pending keys this frame
                    while True:
                        ch = keys.poll()
                        if ch is None:
                            break
                        if ch == "p":
                            self.engine.pause()
                        elif ch == "r":
                            self.engine.resume()
                        elif ch == "s":
                            self.engine.request_stop()
                        elif ch == "q":  # only Q leaves the live view (arrows must NOT)
                            leave = True
                            break
                        elif ch == "h":
                            self.stats.control_hint = "P pause · R resume · S stop · Q leave view"
                        elif ch == "v":
                            self.stats.control_hint = (
                                f"Avail {self.stats.available} · Taken {self.stats.taken} · "
                                f"Err {self.stats.failed} · 429 {self.stats.rate_limited}"
                            )

                    live.update(
                        render_dashboard(self.stats, self.rl, self.wh_stats, self.cfg, self.vpn)
                    )
                    await asyncio.sleep(refresh)

                # final frame
                live.update(
                    render_dashboard(self.stats, self.rl, self.wh_stats, self.cfg, self.vpn)
                )

        # If user only left the view (Q), wait for worker unless stop was requested
        if not worker.done():
            if self.engine._stop.is_set():
                try:
                    await asyncio.wait_for(worker, timeout=30)
                except Exception:
                    worker.cancel()
            # else: monitor may still run in background; batch should usually be finished

        restore_terminal()
        if not worker.done() and self.stats.mode == RunMode.BATCH:
            # still running batch after leaving view — wait
            await worker

    def _prompt_session_resume(self) -> Tuple[Optional[str], int, Set[str], str]:
        """Offer resume. Returns (session_id, start_index, skip_set, gen_mode). start_index=-1 cancels."""
        active = db_session_get_active()
        if not active:
            return None, 0, set(), getattr(self, "gen_mode", "") or ""
        cursor = int(active.get("cursor_idx") or 0)
        total = int(active.get("total") or 0)
        sid = active["id"]
        status = active.get("status") or ""
        gen_mode = active.get("gen_mode") or getattr(self, "gen_mode", "") or ""
        checked = db_session_checked_set(sid)
        remaining = max(0, (total or len(self.usernames)) - cursor)

        clear()
        console.print(Panel(
            Text(
                f"PREVIOUS SESSION FOUND\nid {sid}\n"
                f"status {status} · cursor {cursor}/{total or len(self.usernames)}\n"
                f"checked {len(checked)} · remaining ~{remaining}\n"
                f"gen mode: {gen_mode or 'n/a'}",
                justify="center",
            ),
            border_style="yellow",
            box=box.ROUNDED,
            title="RESUME",
        ))
        console.print("  [1] Resume from next unchecked username")
        console.print("  [2] Start new session (from beginning)")
        console.print("  [0] Cancel")
        restore_terminal()
        choice = Prompt.ask("Select", choices=["0", "1", "2"], default="1")
        if choice == "0":
            return None, -1, set(), ""
        if choice == "1":
            return sid, cursor, checked, gen_mode
        try:
            db_session_update(sid, cursor_idx=cursor, status="completed")
        except Exception:
            pass
        return None, 0, set(), gen_mode

    async def run_batch_once(self) -> None:
        if not self.usernames:
            console.print("[yellow]Queue empty — load or generate a wordlist first[/]")
            pause()
            return

        sid, start_index, skip_set, gen_mode = self._prompt_session_resume()
        if start_index < 0:
            return

        clear()
        resume_note = (
            f"RESUME at index {start_index} · skip {len(skip_set)} checked"
            if sid else "NEW SESSION · exactly one cycle"
        )
        console.print(Panel(
            Text(
                f"ONE-PASS BATCH\n{len(self.usernames)} usernames\n{resume_note}\n"
                "HTTP 429 fully respected · no automatic restart",
                justify="center",
            ),
            border_style="cyan",
            box=box.ROUNDED,
            title="BATCH",
        ))
        if not Confirm.ask("Start?", default=True):
            return

        if not sid:
            self.stats.checks_performed = 0
            self.stats.available = 0
            self.stats.taken = 0
            self.stats.failed = 0
            self.stats.unknown = 0
            self.stats.rate_limited = 0
            self.stats.recent.clear()
            self.stats.response_times.clear()
            self.stats.fastest_ms = 0.0
            self.stats.slowest_ms = 0.0

        self.stats.start_time = time.time()
        self.stats.mode = RunMode.BATCH
        self.stats.session_id = datetime.now().strftime("%H%M%S")
        self.stats.control_hint = "P pause · R resume · S stop · Q leave view"
        if gen_mode:
            self.gen_mode = gen_mode

        await self.open_engine()
        worker = asyncio.create_task(
            self.engine.check_many_once(
                list(self.usernames),
                session_id=sid,
                start_index=start_index,
                skip_checked=skip_set,
                gen_mode=gen_mode or getattr(self, "gen_mode", ""),
            )
        )
        try:
            await self.live_control_loop(worker)
            if not worker.done():
                await worker
        finally:
            await self.close_engine()

        clear()
        title = "BATCH COMPLETE" if self.stats.mode == RunMode.COMPLETED else "BATCH STOPPED"
        style = "green" if self.stats.mode == RunMode.COMPLETED else "yellow"
        console.print(Panel(
            Text(
                f"{title}\n\n"
                f"Checked {self.stats.checks_performed}  ·  Available {self.stats.available}  ·  Taken {self.stats.taken}\n"
                f"Errors {self.stats.failed}  ·  Rate limited {self.stats.rate_limited}\n"
                f"Webhooks {self.wh_stats.sent} ok / {self.wh_stats.failed} fail\n"
                f"Elapsed {_fmt_dur(self.stats.uptime())}\n"
                "Progress saved — resume next launch if stopped early.",
                justify="center",
            ),
            border_style=style,
            box=box.ROUNDED,
        ))
        pause("Press Enter to return…")


    async def menu_single(self) -> None:
        clear()
        section_title("Single username check")
        name = Prompt.ask("Username").strip().lower()
        if not name:
            return
        await self.open_engine()
        try:
            r = await self.engine.check_one(name)
            console.print(
                Panel(
                    Text(
                        f"{r.username}\n{r.status.value.upper()}\n{r.response_ms:.0f} ms",
                        justify="center",
                        style=_status_style(r.status),
                    ),
                    border_style="cyan",
                    box=box.ROUNDED,
                )
            )
            if r.error:
                console.print(f"[dark_orange]{r.error}[/]")
        finally:
            await self.close_engine()
        pause()

    async def menu_monitor_start(self) -> None:
        if not self.usernames:
            console.print("[yellow]Queue empty[/]")
            pause()
            return
        if self.monitoring and self.engine._mon and not self.engine._mon.done():
            console.print("[yellow]Monitoring already running[/]")
            pause()
            return
        await self.open_engine()
        self.engine.start_monitor(self.usernames)
        self.monitoring = True
        self.stats.mode = RunMode.MONITOR
        console.print("[green]Continuous monitoring started[/] — open Live Dashboard [4]")
        pause()

    async def menu_dashboard(self) -> None:
        if not self.monitoring:
            if self.usernames and Confirm.ask("Start continuous monitoring?", default=True):
                await self.open_engine()
                self.engine.start_monitor(self.usernames)
                self.monitoring = True
            else:
                console.print("[yellow]Nothing to display[/]")
                pause()
                return

        # attach live view to existing monitor task
        mon = self.engine._mon
        if mon is None or mon.done():
            console.print("[yellow]Monitor task not running[/]")
            pause()
            return

        self.stats.control_hint = "P pause · R resume · S stop · Q leave view"
        await self.live_control_loop(mon)
        if self.engine._stop.is_set():
            self.monitoring = False
            await self.close_engine()

    def menu_results(self) -> None:
        clear()
        section_title("Results and statistics")
        summary = db_stats_summary()
        t = Table(box=box.SIMPLE, show_header=False)
        t.add_column("k", style="dim")
        t.add_column("v", style="bold")
        t.add_row("DB total", str(summary.get("total", 0)))
        t.add_row("Available", str(summary.get("available", 0)))
        t.add_row("Taken", str(summary.get("taken", 0)))
        t.add_row("Unknown", str(summary.get("unknown", 0)))
        t.add_row("Session available", str(self.stats.available))
        t.add_row("Session taken", str(self.stats.taken))
        console.print(t)
        console.print(f"\n  Files: {AVAILABLE_FILE.name} / {TAKEN_FILE.name}")
        pause()

    def menu_history(self) -> None:
        clear()
        section_title("Checking history")
        for u, st, ms, ts in db_recent_checks(25):
            t = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
            console.print(f"  {t}  {st:12}  {u}  ({ms:.0f}ms)")
        pause()

    async def menu_webhook(self) -> None:
        clear()
        section_title("Webhook settings")
        console.print(f"  URL:     {mask_webhook(self.cfg.get('webhook_url', ''))}")
        console.print(f"  Enabled: {self.cfg.get('webhook_enabled')}")
        console.print(f"  Sent:    {self.wh_stats.sent}  Failed: {self.wh_stats.failed}  Pending: {self.wh_stats.pending}")
        console.print(f"  Last:    {self.wh_stats.last_error}")
        if self.wh_stats.last_ok_ts:
            console.print(
                f"  Last OK: {datetime.fromtimestamp(self.wh_stats.last_ok_ts).strftime('%Y-%m-%d %H:%M:%S')}"
            )
        console.print()
        console.print("  [1] Configure URL")
        console.print("  [2] Test delivery")
        console.print("  [3] Toggle enabled")
        console.print("  [4] Clear URL")
        console.print("  [0] Back")
        choice = Prompt.ask("Select", choices=["0", "1", "2", "3", "4"], default="0")
        if choice == "1":
            url = Prompt.ask("Webhook URL").strip()
            ok, msg = WebhookManager.validate_url(url)
            if not ok:
                console.print(f"[red]{msg}[/]")
                pause()
                return
            self.cfg["webhook_url"] = url
            self.cfg["webhook_enabled"] = True
            save_config(self.cfg)
            self.webhook.reload(self.cfg)
            console.print("[green]Saved — testing…[/]")
            await self.open_engine()
            try:
                ok2, msg2 = await self.webhook.test_connection()
                console.print(f"{'[green]OK[/]' if ok2 else '[red]FAIL[/]'}: {msg2}")
            finally:
                await self.close_engine()
            pause()
        elif choice == "2":
            await self.open_engine()
            try:
                ok, msg = await self.webhook.test_connection()
                console.print(f"{'[green]OK[/]' if ok else '[red]FAIL[/]'}: {msg}")
            finally:
                await self.close_engine()
            pause()
        elif choice == "3":
            self.cfg["webhook_enabled"] = not bool(self.cfg.get("webhook_enabled"))
            save_config(self.cfg)
            self.webhook.reload(self.cfg)
            console.print(f"Enabled = {self.cfg['webhook_enabled']}")
            pause()
        elif choice == "4":
            self.cfg["webhook_url"] = ""
            self.cfg["webhook_enabled"] = False
            save_config(self.cfg)
            self.webhook.reload(self.cfg)
            console.print("[green]Cleared[/]")
            pause()

    async def menu_proxy(self) -> None:
        clear()
        section_title("Proxy settings (optional)")
        console.print("[dim]Optional only. Never used to bypass Discord rate limits.[/]\n")
        console.print(f"  Enabled: {self.cfg.get('proxy_enabled')}")
        console.print(f"  URL:     {mask_proxy(self.cfg.get('proxy_url', ''))}")
        console.print(f"  Last test OK: {self.cfg.get('proxy_last_ok')}")
        console.print()
        console.print("  [1] Set proxy URL")
        console.print("  [2] Test proxy")
        console.print("  [3] Enable")
        console.print("  [4] Disable")
        console.print("  [5] Clear")
        console.print("  [0] Back")
        choice = Prompt.ask("Select", choices=["0", "1", "2", "3", "4", "5"], default="0")
        if choice == "1":
            url = Prompt.ask("Proxy URL (http://user:pass@host:port)").strip()
            if url and "://" not in url:
                url = "http://" + url
            self.cfg["proxy_url"] = url
            self.cfg["proxy_tested"] = False
            self.cfg["proxy_last_ok"] = False
            save_config(self.cfg)
            console.print(f"[green]Saved[/] {mask_proxy(url)}")
            if Confirm.ask("Test now?", default=True):
                ok, msg = await test_proxy(url)
                self.cfg["proxy_tested"] = True
                self.cfg["proxy_last_ok"] = ok
                save_config(self.cfg)
                console.print(f"{'[green]OK[/]' if ok else '[red]FAIL[/]'}: {msg}")
            pause()
        elif choice == "2":
            url = (self.cfg.get("proxy_url") or "").strip()
            if not url:
                console.print("[yellow]No proxy configured[/]")
            else:
                ok, msg = await test_proxy(url)
                self.cfg["proxy_tested"] = True
                self.cfg["proxy_last_ok"] = ok
                save_config(self.cfg)
                console.print(f"{'[green]OK[/]' if ok else '[red]FAIL[/]'}: {msg}")
            pause()
        elif choice == "3":
            if not (self.cfg.get("proxy_url") or "").strip():
                console.print("[yellow]Set a proxy URL first[/]")
            else:
                self.cfg["proxy_enabled"] = True
                save_config(self.cfg)
                console.print("[green]Proxy enabled[/]")
            pause()
        elif choice == "4":
            self.cfg["proxy_enabled"] = False
            save_config(self.cfg)
            console.print("[green]Proxy disabled[/]")
            pause()
        elif choice == "5":
            self.cfg["proxy_url"] = ""
            self.cfg["proxy_enabled"] = False
            self.cfg["proxy_tested"] = False
            self.cfg["proxy_last_ok"] = False
            save_config(self.cfg)
            console.print("[green]Cleared[/]")
            pause()

    def menu_vpn(self) -> None:
        clear()
        section_title("VPN status")
        self.vpn = detect_vpn()
        t = Table(box=box.SIMPLE, show_header=False)
        t.add_column("k", style="dim")
        t.add_column("v")
        t.add_row("Provider", self.vpn.provider)
        t.add_row("Connection", self.vpn.connected)
        t.add_row("Detail", self.vpn.detail or "—")
        console.print(t)
        console.print()
        console.print(
            Panel(
                "VPN is optional and external.\n"
                "• Connect/disconnect via the official Mullvad app (Android) or Mullvad CLI (desktop).\n"
                "• This tool only reports status when it can detect it reliably.\n"
                "• Termux cannot read the Mullvad Android app state without privileged APIs.\n"
                "• Proxy ≠ VPN. Rate limits are always respected.",
                border_style="dim",
                box=box.ROUNDED,
                title="Notes",
            )
        )
        if Confirm.ask("Refresh detection?", default=True):
            self.vpn = detect_vpn()
            console.print(f"  {self.vpn.provider} · {self.vpn.connected}")
        pause()

    def menu_settings(self) -> None:
        clear()
        section_title("Application settings")
        fields = [
            ("concurrency", "Concurrency (1–5)", int),
            ("request_delay", "Delay between requests (s)", float),
            ("request_timeout", "Timeout (s)", float),
            ("monitor_interval", "Monitor interval (s)", float),
            ("dashboard_refresh", "Dashboard refresh (s)", float),
            ("max_retries", "Max retries", int),
            ("session_name", "Session name", str),
        ]
        for key, label, typ in fields:
            cur = self.cfg.get(key)
            console.print(f"  {label}: [cyan]{cur}[/]")
            raw = Prompt.ask("  New (Enter=keep)", default=str(cur))
            try:
                self.cfg[key] = typ(raw)
            except Exception:
                pass
        self.cfg["concurrency"] = max(1, min(8, int(self.cfg.get("concurrency", 2))))
        if Confirm.ask("Skip startup animation next launch?", default=bool(self.cfg.get("skip_startup_anim"))):
            self.cfg["skip_startup_anim"] = True
        else:
            self.cfg["skip_startup_anim"] = False
        save_config(self.cfg)
        self.engine.reload_cfg(self.cfg)
        console.print("[green]Saved[/]")
        pause()

    def menu_generate(self) -> None:
        clear()
        section_title("Wordlist generator")
        console.print("  [1] 3-char letters")
        console.print("  [2] 3-char alphanumeric")
        console.print("  [3] 4-char letters")
        console.print("  [4] 4-char alphanumeric")
        console.print("  [0] Back")
        choice = Prompt.ask("Select", choices=["0", "1", "2", "3", "4"], default="1")
        if choice == "0":
            return
        specs = {
            "1": (3, string.ascii_lowercase, "3char_letters.txt"),
            "2": (3, string.ascii_lowercase + string.digits, "3char_alnum.txt"),
            "3": (4, string.ascii_lowercase, "4char_letters.txt"),
            "4": (4, string.ascii_lowercase + string.digits, "4char_alnum.txt"),
        }
        length, charset, fname = specs[choice]
        total = estimate_combinations(len(charset), length)
        console.print(f"Combinations: [cyan]{total:,}[/]")
        try:
            limit = int(Prompt.ask("Limit (0=all)", default="0"))
        except ValueError:
            limit = 0
        out = WORDLISTS_DIR / fname

        def cb(written: int, lim: int) -> None:
            if written % 2000 == 0:
                console.print(f"  … {written:,}", highlight=False)

        n = generate_wordlist(out, length, charset, limit=limit, progress_cb=cb)
        console.print(f"[green]Wrote {n:,} → {out}[/]")
        mode_label = {"1": "3c-letters", "2": "3c-alnum", "3": "4c-letters", "4": "4c-alnum"}.get(choice, "")
        self.gen_mode = mode_label
        if Confirm.ask("Load into queue?", default=True):
            self.usernames = load_usernames(out)
            self.stats.total_loaded = len(self.usernames)
            write_usernames(USERNAMES_PATH, self.usernames)
            console.print(f"[green]Queue: {len(self.usernames)} · mode {mode_label}[/]")
        pause()

    def menu_queue(self) -> None:
        clear()
        section_title(f"Queue — {len(self.usernames)}")
        console.print("  [1] View first 50")
        console.print("  [2] Add")
        console.print("  [3] Remove")
        console.print("  [4] Clear")
        console.print("  [5] Reload usernames.txt")
        console.print("  [6] Load custom file")
        console.print("  [0] Back")
        choice = Prompt.ask("Select", choices=["0", "1", "2", "3", "4", "5", "6"], default="0")
        if choice == "1":
            for u in self.usernames[:50]:
                console.print(f"  {u}")
            if len(self.usernames) > 50:
                console.print(f"  … +{len(self.usernames) - 50}")
            pause()
        elif choice == "2":
            u = Prompt.ask("Username").strip().lower()
            if USER_RE.match(u) and u not in self.usernames:
                self.usernames.append(u)
                write_usernames(USERNAMES_PATH, self.usernames)
                self.stats.total_loaded = len(self.usernames)
                console.print("[green]Added[/]")
            else:
                console.print("[yellow]Invalid or duplicate[/]")
            pause()
        elif choice == "3":
            u = Prompt.ask("Remove").strip().lower()
            self.usernames = [x for x in self.usernames if x != u]
            write_usernames(USERNAMES_PATH, self.usernames)
            self.stats.total_loaded = len(self.usernames)
            console.print("[green]Done[/]")
            pause()
        elif choice == "4":
            if Confirm.ask("Clear queue?", default=False):
                self.usernames = []
                write_usernames(USERNAMES_PATH, [])
                self.stats.total_loaded = 0
            pause()
        elif choice == "5":
            self.usernames = load_usernames()
            self.stats.total_loaded = len(self.usernames)
            console.print(f"[green]{len(self.usernames)}[/]")
            pause()
        elif choice == "6":
            path = Path(Prompt.ask("Path").strip()).expanduser()
            if path.exists():
                self.usernames = load_usernames(path)
                self.stats.total_loaded = len(self.usernames)
                write_usernames(USERNAMES_PATH, self.usernames)
                console.print(f"[green]Loaded {len(self.usernames)}[/]")
            else:
                console.print("[red]Not found[/]")
            pause()

    async def menu_diagnostics(self) -> None:
        clear()
        section_title("System diagnostics")
        self.vpn = detect_vpn()

        def row(name: str, ok: bool, detail: str = "") -> None:
            console.print(f"  {name:22} {'[green]OK[/]' if ok else '[red]FAIL[/]'}  {detail}")

        row("Python", sys.version_info >= (3, 10), sys.version.split()[0])
        row("aiohttp", True, aiohttp.__version__)
        try:
            import rich as rm
            row("rich", True, rm.__version__)
        except Exception:
            row("rich", False)
        net = await check_internet()
        row("Internet", net)
        ok, detail = await check_endpoint(self.engine._proxy_dict())
        row("Endpoint", ok, detail)
        row("Webhook", bool(self.cfg.get("webhook_url")), mask_webhook(self.cfg.get("webhook_url", "")))
        row("Proxy enabled", bool(self.cfg.get("proxy_enabled")), mask_proxy(self.cfg.get("proxy_url", "")))
        console.print(f"  {'VPN':22} {self.vpn.provider} · {self.vpn.connected}")
        row("Config", CONFIG_PATH.exists(), str(CONFIG_PATH))
        row("Database", DB_PATH.exists(), str(DB_PATH))
        row("Queue", len(self.usernames) > 0, str(len(self.usernames)))
        # keyboard probe
        console.print("\n  Keyboard listener probe (press any key within 2s, or wait)…")
        with KeyboardListener() as keys:
            got = None
            end = time.time() + 2
            while time.time() < end:
                got = keys.poll()
                if got:
                    break
                time.sleep(0.05)
        console.print(f"  Keyboard: {'[green]OK[/] got ' + repr(got) if got else '[yellow]no key (still OK if non-interactive)'}")
        pause()

    def menu_about(self) -> None:
        clear()
        console.print(Panel(
            Text(
                f"{APP_DEV}\n{APP_NAME}\n{APP_TAGLINE}\n\n"
                f"Version {APP_VERSION}\n\n"
                "Open username availability toolkit.\n"
                "Optional proxy · optional external VPN awareness.\n"
                "Discord rate limits are always respected.\n"
                "No claiming, no token auth, no rotation bypasses.",
                justify="center",
            ),
            border_style="magenta",
            box=box.ROUNDED,
            title="About",
        ))
        pause()


    async def startup_quiet(self) -> None:
        """Init without interactive pause — for web mode."""
        self.stats.network_ok = await check_internet()
        proxy = self.engine._proxy_dict()
        ok, _ = await check_endpoint(proxy)
        self.stats.endpoint_ok = ok
        self.vpn = detect_vpn()

    async def run_terminal(self) -> None:
        await self.startup()
        try:
            while True:
                choice = self.main_menu()
                if choice == "0":
                    break
                elif choice == "1":
                    await self.menu_single()
                elif choice == "2":
                    await self.run_batch_once()
                elif choice == "3":
                    await self.menu_monitor_start()
                elif choice == "4":
                    await self.menu_dashboard()
                elif choice == "5":
                    self.menu_results()
                elif choice == "6":
                    self.menu_history()
                elif choice == "7":
                    await self.menu_webhook()
                elif choice == "8":
                    await self.menu_proxy()
                elif choice == "9":
                    self.menu_vpn()
                elif choice == "10":
                    self.menu_settings()
                elif choice == "11":
                    self.menu_generate()
                elif choice == "12":
                    self.menu_queue()
                elif choice == "13":
                    await self.menu_diagnostics()
                elif choice == "14":
                    self.menu_about()
        finally:
            await self.close_engine()
            try:
                await self.webhook.stop()
            except Exception:
                pass

    async def run_web(self) -> None:
        await self.startup_quiet()
        await self.open_engine()
        try:
            from web_dashboard import WebDashboard
        except ImportError:
            # same directory fallback
            import importlib.util
            p = Path(__file__).resolve().parent / "web_dashboard.py"
            spec = importlib.util.spec_from_file_location("web_dashboard", p)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            WebDashboard = mod.WebDashboard
        self.version = APP_VERSION
        dash = WebDashboard(self)
        try:
            await dash.run_until_shutdown()
        finally:
            await self.close_engine()
            try:
                await self.webhook.stop()
            except Exception:
                pass

    async def run(self) -> None:
        # default path = terminal (selector is in main())
        await self.run_terminal()



def main() -> None:
    # Shared init ALWAYS runs first (fixes Termux UnboundLocalError on cfg)
    ensure_dirs()
    ensure_usernames_file()
    init_db()
    cfg = load_config()

    if len(sys.argv) > 1:
        import argparse

        p = argparse.ArgumentParser(prog="sniper")
        p.add_argument("-u", "--username")
        p.add_argument("-f", "--file", type=Path)
        p.add_argument("--test-webhook", action="store_true")
        p.add_argument("--status", action="store_true")
        args, _ = p.parse_known_args()

        if args.status:
            print(f"{APP_NAME} v{APP_VERSION} by {APP_DEV}")
            print(f"  base: {BASE}")
            print(f"  names: {len(load_usernames())}")
            print(f"  webhook: {mask_webhook(cfg.get('webhook_url', ''))}")
            print(f"  proxy: {mask_proxy(cfg.get('proxy_url', ''))} enabled={cfg.get('proxy_enabled')}")
            vpn = detect_vpn()
            print(f"  vpn: {vpn.provider} {vpn.connected}")
            return

        if args.test_webhook:
            stats = AppStats()
            whs = WebhookStats()
            wh = WebhookManager(cfg, stats, whs)

            async def _t():
                ok, msg = await wh.test_connection()
                print("OK:" if ok else "FAIL:", msg)

            asyncio.run(_t())
            return

        names: List[str] = []
        if args.username:
            names = [args.username.strip().lower()]
        elif args.file:
            names = load_usernames(args.file)
        if names:
            stats = AppStats()
            rl = RateLimitStats()
            whs = WebhookStats()
            wh = WebhookManager(cfg, stats, whs)
            eng = CheckerEngine(cfg, stats, rl, wh)

            async def _run():
                await eng.open()
                try:
                    for r in await eng.check_many_once(names):
                        print(f"{r.status.value:12}  {r.username}")
                finally:
                    await eng.close()

            asyncio.run(_run())
            return

    # Interface selection
    preferred = (cfg.get("preferred_interface") or "ask").lower()
    iface = preferred
    if preferred not in ("terminal", "web"):
        print()
        print("  PUBLICDEFENSES — DISCORD USERNAME CHECKER")
        print("  ─────────────────────────────────────────")
        print("  Select your interface:")
        print()
        print("    1. Classic Terminal UI")
        print("    2. New Web Dashboard")
        print()
        try:
            pick = input("  Choice [1/2] (default 1): ").strip() or "1"
        except EOFError:
            pick = "1"
        iface = "web" if pick.strip() == "2" else "terminal"

    app = Application()
    try:
        if iface == "web":
            asyncio.run(app.run_web())
        else:
            asyncio.run(app.run_terminal())
    except KeyboardInterrupt:
        print("\nshutdown")


if __name__ == "__main__":
    main()
