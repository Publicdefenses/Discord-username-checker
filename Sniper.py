#!/usr/bin/env python3
"""
DISCORD CHECKER — MADE BY PUBLICDEFENSES
Version 1.0.0

One-command startup (Termux / Linux):
  cd ~/sniper && python sniper.py

Auto-installs deps, creates dirs/config/DB, launches interactive dashboard.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import signal
import sqlite3
import subprocess
import sys
import time
import urllib.request
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

# ══════════════════════════════════════════════════════════════
# IDENTITY
# ══════════════════════════════════════════════════════════════
APP_NAME = "DISCORD CHECKER"
APP_DEV = "PublicDefenses"
APP_VERSION = "1.0.0"
APP_BANNER = f"""
╔══════════════════════════════════════════════════════════╗
║                                                          ║
║              {APP_NAME:<30}              ║
║              MADE BY {APP_DEV:<24}              ║
║              v{APP_VERSION:<28}              ║
║                                                          ║
╚══════════════════════════════════════════════════════════╝
"""

REQUIRED_PACKAGES = {
    "aiohttp": "aiohttp>=3.9.0",
    "rich": "rich>=13.0.0",
}

# ══════════════════════════════════════════════════════════════
# PATHS
# ══════════════════════════════════════════════════════════════
BASE_DIR = Path.home() / "sniper"
CONFIG_PATH = BASE_DIR / "config.json"
USERNAMES_PATH = BASE_DIR / "usernames.txt"
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "sniper.db"
RESULTS_DIR = BASE_DIR / "results"
LOGS_DIR = BASE_DIR / "logs"
AVAILABLE_FILE = RESULTS_DIR / "available.txt"
TAKEN_FILE = RESULTS_DIR / "taken.txt"
LOG_FILE = LOGS_DIR / "sniper.log"

DISCORD_ENDPOINT = "https://discord.com/api/v9/unique-username/username-attempt-unauthed"
USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 13; SM-G780F) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Mobile Safari/537.36"
)
USERNAME_RE = re.compile(r"^[a-z0-9._]{2,32}$")

C_AVAILABLE = 0x57F287
C_TAKEN = 0xED4245
C_INFO = 0x5865F2
C_ALERT = 0xFEE75C

DEFAULT_CONFIG: Dict[str, Any] = {
    "webhook_url": "",
    "webhook_enabled": True,
    "webhook_footer": "Discord Checker • PublicDefenses",
    "mention_everyone": False,
    "mention_role_id": "",
    "monitor_interval": 30.0,
    "concurrency": 3,
    "request_timeout": 12.0,
    "request_delay": 0.50,
    "dashboard_refresh": 1.0,
    "max_retries": 3,
    "session_name": "default",
    "log_level": "INFO",
    "notifications": {
        "available": True,
        "rate_limit": True,
        "recovery": True,
        "system": True,
    },
    "webhook_rate_limit_ms": 700,
}

# ══════════════════════════════════════════════════════════════
# BOOTSTRAP (before third-party imports)
# ══════════════════════════════════════════════════════════════
def _boot(msg: str, kind: str = "info") -> None:
    tag = {"ok": "[+]", "warn": "[!]", "err": "[x]", "info": "[*]", "step": "[>]"}.get(kind, "[*]")
    print(f"{tag} {msg}", flush=True)


def bootstrap_dependencies() -> bool:
    print(APP_BANNER)
    _boot("Environment bootstrap…", "info")
    major, minor = sys.version_info[:2]
    if major < 3 or (major == 3 and minor < 10):
        _boot(f"Python 3.10+ required (found {sys.version.split()[0]})", "err")
        return False
    _boot(f"Python {sys.version.split()[0]}", "ok")

    try:
        import pip  # noqa: F401
    except ImportError:
        _boot("pip missing — running ensurepip", "warn")
        try:
            subprocess.check_call(
                [sys.executable, "-m", "ensurepip", "--upgrade"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except Exception as e:
            _boot(f"ensurepip failed: {e}", "err")
            return False

    missing = []
    for name in REQUIRED_PACKAGES:
        try:
            __import__(name)
        except ImportError:
            missing.append(name)

    if not missing:
        _boot("All required packages present", "ok")
        return True

    _boot(f"Missing: {', '.join(missing)}", "warn")
    for name in missing:
        spec = REQUIRED_PACKAGES[name]
        _boot(f"Installing {spec} …", "step")
        try:
            r = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--upgrade", spec],
                capture_output=True, text=True, timeout=180,
            )
            if r.returncode != 0:
                _boot(f"pip failed: {r.stderr[-250:]}", "err")
                return False
        except Exception as e:
            _boot(f"install error: {e}", "err")
            return False
        try:
            __import__(name)
            _boot(f"{name} ready", "ok")
        except ImportError:
            _boot(f"{name} installed but not importable", "err")
            return False
    _boot("Bootstrap complete", "ok")
    return True


if not bootstrap_dependencies():
    sys.exit(1)

import aiohttp
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.align import Align
from rich.prompt import Prompt, Confirm
from rich import box

console = Console()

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
    for d in (BASE_DIR, DATA_DIR, RESULTS_DIR, LOGS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load_config() -> Dict[str, Any]:
    ensure_dirs()
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            cfg = {**DEFAULT_CONFIG, **data}
            cfg["notifications"] = {**DEFAULT_CONFIG["notifications"], **(data.get("notifications") or {})}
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


def load_usernames(path: Path = USERNAMES_PATH) -> List[str]:
    if not path.exists():
        return []
    seen: Set[str] = set()
    out: List[str] = []
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        u = raw.strip().lower()
        if not u or u.startswith("#"):
            continue
        if u not in seen and USERNAME_RE.match(u):
            seen.add(u)
            out.append(u)
    return out


def append_unique_line(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: Set[str] = set()
    if path.exists():
        existing = {l.strip().lower() for l in path.read_text(encoding="utf-8").splitlines() if l.strip()}
    if line.lower() not in existing:
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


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
    cur.execute("CREATE INDEX IF NOT EXISTS idx_checks_user ON checks(username)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_checks_ts ON checks(ts)")
    conn.commit()
    conn.close()


def db_insert_check(username: str, status: str, http_code: Optional[int],
                    response_ms: float, previous: Optional[str],
                    session_name: str, ts: float) -> None:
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


def db_insert_rate_limit(retry_after: float, ts: float) -> None:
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


def db_recent_checks(limit: int = 20) -> List[Tuple]:
    try:
        conn = sqlite3.connect(str(DB_PATH))
        rows = conn.execute(
            "SELECT username, status, response_ms, ts FROM checks ORDER BY id DESC LIMIT ?", (limit,)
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


@dataclass
class CheckResult:
    username: str
    status: Status
    http_code: Optional[int] = None
    error: Optional[str] = None
    response_ms: float = 0.0
    timestamp: float = field(default_factory=time.time)
    previous: Optional[Status] = None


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
class AppStats:
    total_loaded: int = 0
    checks_performed: int = 0
    available: int = 0
    taken: int = 0
    unknown: int = 0
    failed: int = 0
    last_success_ts: Optional[float] = None
    last_response_ms: float = 0.0
    response_times: Deque[float] = field(default_factory=lambda: deque(maxlen=100))
    start_time: float = field(default_factory=time.time)
    last_username: str = "—"
    last_available: str = "—"
    last_error: str = "—"
    last_webhook: str = "—"
    network_ok: bool = False
    endpoint_ok: bool = False
    webhook_ok: bool = False

    def avg_response_ms(self) -> float:
        return sum(self.response_times) / len(self.response_times) if self.response_times else 0.0

    def checks_per_minute(self) -> float:
        elapsed = max(time.time() - self.start_time, 1.0)
        return (self.checks_performed / elapsed) * 60.0

    def uptime(self) -> float:
        return time.time() - self.start_time


# ══════════════════════════════════════════════════════════════
# WEBHOOK
# ══════════════════════════════════════════════════════════════
class WebhookManager:
    def __init__(self, cfg: Dict[str, Any], stats: AppStats):
        self.cfg = cfg
        self.stats = stats
        self.url = (cfg.get("webhook_url") or "").strip()
        self.enabled = bool(cfg.get("webhook_enabled", True)) and bool(self.url)
        self.prefs = cfg.get("notifications", {})
        self.rate_ms = int(cfg.get("webhook_rate_limit_ms", 700))
        self._queue: asyncio.Queue = asyncio.Queue()
        self._last_sent = 0.0
        self._session: Optional[aiohttp.ClientSession] = None
        self._worker: Optional[asyncio.Task] = None
        self._seen_available: Set[str] = set()

    def reload(self, cfg: Dict[str, Any]) -> None:
        self.cfg = cfg
        self.url = (cfg.get("webhook_url") or "").strip()
        self.enabled = bool(cfg.get("webhook_enabled", True)) and bool(self.url)
        self.prefs = cfg.get("notifications", {})
        self.rate_ms = int(cfg.get("webhook_rate_limit_ms", 700))

    async def start(self, session: aiohttp.ClientSession) -> None:
        self._session = session
        if self.enabled:
            self._worker = asyncio.create_task(self._worker_loop())

    async def stop(self) -> None:
        if self._worker:
            self._worker.cancel()
            try:
                await self._worker
            except asyncio.CancelledError:
                pass

    def _pref(self, key: str) -> bool:
        return bool(self.prefs.get(key, True))

    async def _worker_loop(self) -> None:
        while True:
            emb = await self._queue.get()
            try:
                await self._deliver(emb)
            except Exception as e:
                log.warning("webhook worker: %s", e)
            finally:
                self._queue.task_done()

    async def _deliver(self, embed: Dict[str, Any]) -> None:
        if not self.enabled or not self._session or not self.url:
            return
        now = time.time()
        wait = (self.rate_ms / 1000.0) - (now - self._last_sent)
        if wait > 0:
            await asyncio.sleep(wait)

        content = None
        if self.cfg.get("mention_everyone"):
            content = "@everyone"
        role = (self.cfg.get("mention_role_id") or "").strip()
        if role:
            content = ((content or "") + f" <@&{role}>").strip()

        payload: Dict[str, Any] = {"embeds": [embed]}
        if content:
            payload["content"] = content

        try:
            async with self._session.post(
                self.url, json=payload, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                self._last_sent = time.time()
                if resp.status in (200, 204):
                    self.stats.webhook_ok = True
                    self.stats.last_webhook = datetime.now().strftime("%H:%M:%S")
                elif resp.status == 429:
                    self.stats.webhook_ok = False
                    ra = float(resp.headers.get("Retry-After", "2"))
                    await asyncio.sleep(min(ra, 15))
                else:
                    self.stats.webhook_ok = False
        except Exception as e:
            self.stats.webhook_ok = False
            log.warning("webhook send: %s", e)

    def _base(self, title: str, colour: int, desc: str = "") -> Dict[str, Any]:
        emb: Dict[str, Any] = {
            "title": title,
            "color": colour,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "footer": {"text": self.cfg.get("webhook_footer") or "Discord Checker • PublicDefenses"},
        }
        if desc:
            emb["description"] = desc
        return emb

    async def notify_available(
        self, username: str, previous: Optional[Status], response_ms: float,
        total_checks: int, session_name: str, ts: float,
    ) -> None:
        if not self._pref("available") or username in self._seen_available:
            return
        self._seen_available.add(username)
        emb = self._base(
            f"✅ Username Available — {username}",
            C_AVAILABLE,
            f"**`{username}`** is currently available according to Discord.",
        )
        emb["fields"] = [
            {"name": "Username", "value": f"`{username}`", "inline": True},
            {"name": "Status", "value": "AVAILABLE", "inline": True},
            {"name": "Previous", "value": previous.value if previous else "—", "inline": True},
            {"name": "Response", "value": f"{response_ms:.0f} ms", "inline": True},
            {"name": "Total checks", "value": str(total_checks), "inline": True},
            {"name": "Session", "value": session_name, "inline": True},
            {
                "name": "Detected",
                "value": datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                "inline": False,
            },
        ]
        await self._queue.put(emb)

    async def notify_rate_limit(self, retry_after: float) -> None:
        if not self._pref("rate_limit"):
            return
        emb = self._base("⚠ Rate Limit (HTTP 429)", C_ALERT, f"Cooling down **{retry_after:.1f}s**.")
        emb["fields"] = [{"name": "Retry-After", "value": f"{retry_after:.1f}s", "inline": True}]
        await self._queue.put(emb)

    async def notify_recovery(self, waited: float) -> None:
        if not self._pref("recovery"):
            return
        emb = self._base("🔄 Rate Limit Recovered", C_INFO, f"Resumed after **{waited:.1f}s**.")
        await self._queue.put(emb)

    async def notify_system(self, title: str, message: str) -> None:
        if not self._pref("system"):
            return
        await self._queue.put(self._base(title, C_INFO, message))

    async def test(self) -> bool:
        if not self.url:
            return False
        emb = self._base("🔗 Webhook Test", C_INFO, f"**{APP_NAME}** by {APP_DEV} — webhook OK.")
        try:
            async with aiohttp.ClientSession() as s:
                async with s.post(
                    self.url, json={"embeds": [emb]}, timeout=aiohttp.ClientTimeout(total=10)
                ) as resp:
                    ok = resp.status in (200, 204)
                    self.stats.webhook_ok = ok
                    if ok:
                        self.stats.last_webhook = datetime.now().strftime("%H:%M:%S")
                    return ok
        except Exception as e:
            log.warning("webhook test: %s", e)
            return False


# ══════════════════════════════════════════════════════════════
# CHECKER ENGINE
# ══════════════════════════════════════════════════════════════
class CheckerEngine:
    def __init__(self, cfg: Dict[str, Any], stats: AppStats, rl: RateLimitStats, webhook: WebhookManager):
        self.cfg = cfg
        self.stats = stats
        self.rl = rl
        self.webhook = webhook
        self._sem: Optional[asyncio.Semaphore] = None
        self._session: Optional[aiohttp.ClientSession] = None
        self.last_status: Dict[str, Status] = {}
        self.queue: List[str] = []
        self._lock = asyncio.Lock()
        self._stop = asyncio.Event()
        self._monitor_task: Optional[asyncio.Task] = None

    def reload_cfg(self, cfg: Dict[str, Any]) -> None:
        self.cfg = cfg
        self.webhook.reload(cfg)

    async def open(self) -> None:
        conc = max(1, int(self.cfg.get("concurrency", 3)))
        self._sem = asyncio.Semaphore(conc)
        timeout = aiohttp.ClientTimeout(total=float(self.cfg.get("request_timeout", 12.0)))
        connector = aiohttp.TCPConnector(limit=conc + 4, ttl_dns_cache=300, enable_cleanup_closed=True)
        self._session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/json",
                "Accept": "*/*",
                "Origin": "https://discord.com",
                "Referer": "https://discord.com/register",
            },
        )
        await self.webhook.start(self._session)

    async def close(self) -> None:
        self._stop.set()
        if self._monitor_task and not self._monitor_task.done():
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
        await self.webhook.stop()
        if self._session:
            await self._session.close()
            self._session = None

    async def check_one(self, username: str) -> CheckResult:
        username = username.strip().lower()
        prev = self.last_status.get(username)
        t0 = time.perf_counter()

        if not USERNAME_RE.match(username):
            result = CheckResult(username=username, status=Status.INVALID, error="invalid format", previous=prev)
            await self._record(result, 0.0)
            return result

        if self.rl.in_cooldown and self.rl.current_cooldown > 0:
            await asyncio.sleep(min(self.rl.current_cooldown, 5))

        payload = {"username": username}
        retries = 0
        max_retries = int(self.cfg.get("max_retries", 3))

        assert self._sem is not None and self._session is not None
        async with self._sem:
            while retries <= max_retries:
                try:
                    async with self._session.post(DISCORD_ENDPOINT, json=payload) as resp:
                        code = resp.status
                        body = await resp.text()
                        ms = (time.perf_counter() - t0) * 1000.0

                        if code == 429:
                            retries += 1
                            self.rl.total_429 += 1
                            self.rl.cooldown_events += 1
                            wait = 1.5 ** retries
                            ra = resp.headers.get("Retry-After")
                            if ra:
                                try:
                                    wait = max(wait, float(ra))
                                except ValueError:
                                    pass
                            wait = min(wait, 60.0)
                            self.rl.last_cooldown_duration = wait
                            self.rl.cumulative_wait += wait
                            self.rl.last_429_ts = time.time()
                            self.rl.in_cooldown = True
                            self.rl.current_cooldown = wait
                            db_insert_rate_limit(wait, time.time())
                            await self.webhook.notify_rate_limit(wait)
                            await asyncio.sleep(wait)
                            self.rl.in_cooldown = False
                            self.rl.current_cooldown = 0.0
                            self.rl.recoveries += 1
                            db_mark_recovery()
                            await self.webhook.notify_recovery(wait)
                            continue

                        if code == 200:
                            try:
                                data = json.loads(body) if body else {}
                            except json.JSONDecodeError:
                                result = CheckResult(
                                    username=username, status=Status.UNKNOWN, http_code=200,
                                    error="non-json", response_ms=ms, previous=prev,
                                )
                                await self._record(result, ms)
                                return result
                            taken = data.get("taken")
                            st = Status.TAKEN if taken is True else (Status.AVAILABLE if taken is False else Status.UNKNOWN)
                            result = CheckResult(
                                username=username, status=st, http_code=200,
                                response_ms=ms, previous=prev,
                            )
                            await self._record(result, ms)
                            return result

                        if code == 400:
                            result = CheckResult(
                                username=username, status=Status.TAKEN, http_code=400,
                                error="400/reserved", response_ms=ms, previous=prev,
                            )
                            await self._record(result, ms)
                            return result

                        result = CheckResult(
                            username=username, status=Status.UNKNOWN, http_code=code,
                            error=f"HTTP {code}", response_ms=ms, previous=prev,
                        )
                        await self._record(result, ms)
                        return result

                except asyncio.TimeoutError:
                    retries += 1
                    await asyncio.sleep(1.2 ** retries)
                except aiohttp.ClientError as e:
                    retries += 1
                    if retries > max_retries:
                        ms = (time.perf_counter() - t0) * 1000.0
                        result = CheckResult(
                            username=username, status=Status.UNKNOWN, error=str(e)[:100],
                            response_ms=ms, previous=prev,
                        )
                        await self._record(result, ms)
                        return result
                    await asyncio.sleep(1.2 ** retries)
                except Exception as e:
                    ms = (time.perf_counter() - t0) * 1000.0
                    result = CheckResult(
                        username=username, status=Status.UNKNOWN, error=str(e)[:100],
                        response_ms=ms, previous=prev,
                    )
                    await self._record(result, ms)
                    return result

            ms = (time.perf_counter() - t0) * 1000.0
            result = CheckResult(
                username=username, status=Status.UNKNOWN, error="retries exhausted",
                response_ms=ms, previous=prev,
            )
            await self._record(result, ms)
            return result

    async def _record(self, result: CheckResult, ms: float) -> None:
        async with self._lock:
            self.stats.checks_performed += 1
            self.stats.last_username = result.username
            self.stats.last_response_ms = ms
            self.stats.response_times.append(ms)
            self.last_status[result.username] = result.status

            if result.status == Status.AVAILABLE:
                self.stats.available += 1
                self.stats.last_success_ts = time.time()
                self.stats.last_available = result.username
                append_unique_line(AVAILABLE_FILE, result.username)
            elif result.status == Status.TAKEN:
                self.stats.taken += 1
                self.stats.last_success_ts = time.time()
                append_unique_line(TAKEN_FILE, result.username)
            else:
                self.stats.unknown += 1
                self.stats.failed += 1
                if result.error:
                    self.stats.last_error = result.error[:80]

            if result.status == Status.AVAILABLE and (
                result.previous is None or result.previous != Status.AVAILABLE
            ):
                await self.webhook.notify_available(
                    result.username, result.previous, result.response_ms,
                    self.stats.checks_performed, self.cfg.get("session_name", "default"),
                    result.timestamp,
                )

        db_insert_check(
            result.username, result.status.value, result.http_code, result.response_ms,
            result.previous.value if result.previous else None,
            self.cfg.get("session_name", "default"), result.timestamp,
        )
        await asyncio.sleep(float(self.cfg.get("request_delay", 0.5)))

    async def check_many(self, names: List[str]) -> List[CheckResult]:
        if not names:
            return []
        return list(await asyncio.gather(*[self.check_one(u) for u in names]))

    async def monitor_loop(self, names: List[str]) -> None:
        interval = float(self.cfg.get("monitor_interval", 30.0))
        self.queue = list(names)
        self.stats.total_loaded = len(names)
        while not self._stop.is_set():
            if not self.queue:
                await asyncio.sleep(1)
                continue
            await self.check_many(list(self.queue))
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    def start_monitor(self, names: List[str]) -> None:
        self._stop.clear()
        if self._monitor_task and not self._monitor_task.done():
            self._monitor_task.cancel()
        self._monitor_task = asyncio.create_task(self.monitor_loop(names))

    def stop_monitor(self) -> None:
        self._stop.set()


# ══════════════════════════════════════════════════════════════
# NETWORK / DIAGNOSTICS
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


async def check_endpoint() -> Tuple[bool, str]:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(
                DISCORD_ENDPOINT,
                json={"username": "discord"},
                headers={
                    "User-Agent": USER_AGENT,
                    "Content-Type": "application/json",
                    "Origin": "https://discord.com",
                    "Referer": "https://discord.com/register",
                },
                timeout=aiohttp.ClientTimeout(total=10),
            ) as r:
                body = await r.text()
                if r.status in (200, 400, 429):
                    return True, f"HTTP {r.status}"
                return False, f"HTTP {r.status}: {body[:80]}"
    except Exception as e:
        return False, str(e)[:100]


def _package_installed(name: str) -> bool:
    try:
        __import__(name)
        return True
    except ImportError:
        return False


# ══════════════════════════════════════════════════════════════
# DASHBOARD
# ══════════════════════════════════════════════════════════════
def render_dashboard(stats: AppStats, rl: RateLimitStats, cfg: Dict[str, Any], monitoring: bool) -> Panel:
    uptime = stats.uptime()
    h, rem = divmod(int(uptime), 3600)
    m, s = divmod(rem, 60)
    up_s = f"{h:02d}:{m:02d}:{s:02d}"

    def simple_table(rows: List[Tuple[str, str]]) -> Table:
        t = Table(box=box.SIMPLE, show_header=False, expand=True, padding=(0, 1))
        t.add_column("k", style="dim", width=18)
        t.add_column("v")
        for k, v in rows:
            t.add_row(k, v)
        return t

    sys_t = simple_table([
        ("Version", f"[cyan]{APP_VERSION}[/]"),
        ("Runtime", "[green]MONITORING[/]" if monitoring else "[blue]IDLE[/]"),
        ("Network", "[green]OK[/]" if stats.network_ok else "[red]DOWN[/]"),
        ("Endpoint", "[green]OK[/]" if stats.endpoint_ok else "[yellow]?[/]"),
        ("Webhook", "[green]OK[/]" if stats.webhook_ok else ("[dim]off[/]" if not cfg.get("webhook_url") else "[red]fail[/]")),
        ("Session", str(cfg.get("session_name", "default"))),
        ("Uptime", up_s),
    ])
    u_t = simple_table([
        ("Loaded", str(stats.total_loaded)),
        ("Checks", str(stats.checks_performed)),
        ("Available", f"[green]{stats.available}[/]"),
        ("Taken", f"[red]{stats.taken}[/]"),
        ("Unknown", f"[yellow]{stats.unknown}[/]"),
        ("Failed", str(stats.failed)),
    ])
    r_t = simple_table([
        ("HTTP 429s", f"[yellow]{rl.total_429}[/]"),
        ("Cooldowns", str(rl.cooldown_events)),
        ("Current CD", f"[yellow]{rl.current_cooldown:.1f}s[/]" if rl.in_cooldown else "—"),
        ("Last CD", f"{rl.last_cooldown_duration:.1f}s"),
        ("Total wait", f"{rl.cumulative_wait:.0f}s"),
        ("Recoveries", str(rl.recoveries)),
    ])
    p_t = simple_table([
        ("Interval", f"{cfg.get('monitor_interval')}s"),
        ("Concurrency", str(cfg.get("concurrency"))),
        ("Avg response", f"{stats.avg_response_ms():.0f} ms"),
        ("Last response", f"{stats.last_response_ms:.0f} ms"),
        ("Checks/min", f"{stats.checks_per_minute():.1f}"),
        ("Queue size", str(stats.total_loaded)),
    ])
    last_ok = "—"
    if stats.last_success_ts:
        last_ok = datetime.fromtimestamp(stats.last_success_ts).strftime("%H:%M:%S")
    a_t = simple_table([
        ("Last checked", stats.last_username),
        ("Last available", f"[green]{stats.last_available}[/]"),
        ("Last error", f"[red]{stats.last_error}[/]"),
        ("Last webhook", stats.last_webhook),
        ("Last success", last_ok),
    ])

    grid = Table.grid(expand=True)
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)
    grid.add_row(
        Panel(sys_t, title="[bold cyan]SYSTEM[/]", border_style="cyan"),
        Panel(u_t, title="[bold green]USERNAMES[/]", border_style="green"),
        Panel(r_t, title="[bold yellow]RATE LIMITS[/]", border_style="yellow"),
    )
    grid.add_row(
        Panel(p_t, title="[bold blue]PERFORMANCE[/]", border_style="blue"),
        Panel(a_t, title="[bold magenta]ACTIVITY[/]", border_style="magenta"),
        Panel(
            Text(f"{APP_NAME}\n{APP_DEV}\nv{APP_VERSION}\n\nCTRL+C return", justify="center"),
            title="[bold]INFO[/]", border_style="white",
        ),
    )

    header = Text()
    header.append(f" {APP_NAME} ", style="bold white on dark_blue")
    header.append(f"  by {APP_DEV}", style="magenta")
    header.append(f"  v{APP_VERSION}", style="dim")
    header.append(f"  uptime {up_s}", style="cyan")

    return Panel(
        Group(Align.center(header), grid),
        title=f"[bold cyan]{APP_NAME}[/]",
        subtitle="PublicDefenses • CTRL+C to return to menu",
        border_style="cyan",
        box=box.DOUBLE,
    )


# ══════════════════════════════════════════════════════════════
# UI HELPERS
# ══════════════════════════════════════════════════════════════
def clear() -> None:
    console.clear()


def pause(msg: str = "Press Enter to continue…") -> None:
    try:
        Prompt.ask(f"[dim]{msg}[/]")
    except (KeyboardInterrupt, EOFError):
        pass


def show_banner() -> None:
    clear()
    console.print(APP_BANNER, style="bold cyan")
    console.print(f"[magenta]  MADE BY {APP_DEV}[/]  [dim]v{APP_VERSION}[/]\n")


# ══════════════════════════════════════════════════════════════
# APPLICATION
# ══════════════════════════════════════════════════════════════
class Application:
    def __init__(self) -> None:
        ensure_dirs()
        ensure_usernames_file()
        init_db()
        self.cfg = load_config()
        global log
        log = setup_logging(self.cfg.get("log_level", "INFO"))
        self.stats = AppStats()
        self.rl = RateLimitStats()
        self.webhook = WebhookManager(self.cfg, self.stats)
        self.engine = CheckerEngine(self.cfg, self.stats, self.rl, self.webhook)
        self.usernames: List[str] = load_usernames()
        self.stats.total_loaded = len(self.usernames)
        self.monitoring = False
        self._running = True

    async def startup_checks(self) -> None:
        console.print("[cyan]Running startup diagnostics…[/]")
        self.stats.network_ok = await check_internet()
        console.print(f"  Network: {'[green]PASS[/]' if self.stats.network_ok else '[red]FAIL[/]'}")
        ok, detail = await check_endpoint()
        self.stats.endpoint_ok = ok
        console.print(f"  Endpoint: {'[green]PASS[/]' if ok else '[yellow]WARN[/]'} ({detail})")
        if self.cfg.get("webhook_url"):
            console.print(f"  Webhook: configured ({mask_webhook(self.cfg['webhook_url'])})")
        else:
            console.print("  Webhook: [dim]not configured[/]")
        console.print(f"  Usernames: [cyan]{len(self.usernames)}[/]")
        console.print(f"  Database: [green]OK[/]")
        await asyncio.sleep(0.5)

    async def open_engine(self) -> None:
        await self.engine.open()

    async def close_engine(self) -> None:
        await self.engine.close()

    def main_menu(self) -> str:
        show_banner()
        console.print("[bold cyan]MAIN MENU[/]\n")
        options = [
            ("1", "Start Username Checking"),
            ("2", "Load Username Wordlist"),
            ("3", "Manage Monitoring Queue"),
            ("4", "Monitoring Dashboard"),
            ("5", "Speed & Performance Settings"),
            ("6", "Discord Webhook Settings"),
            ("7", "Notification Settings"),
            ("8", "Results & History"),
            ("9", "System Diagnostics"),
            ("10", "Application Configuration"),
            ("0", "Exit"),
        ]
        for key, label in options:
            console.print(f"  [cyan]\\[{key}][/]  {label}")
        console.print()
        try:
            return Prompt.ask("Select", choices=[k for k, _ in options], default="4")
        except (KeyboardInterrupt, EOFError):
            return "0"

    async def menu_start_checking(self) -> None:
        clear()
        console.print("[bold cyan]START USERNAME CHECKING[/]\n")
        console.print("  [1] Check single username")
        console.print("  [2] Check current queue (one cycle)")
        console.print("  [3] Start continuous monitoring")
        console.print("  [0] Back")
        choice = Prompt.ask("Select", choices=["0", "1", "2", "3"], default="2")
        if choice == "0":
            return
        if choice == "1":
            name = Prompt.ask("Username").strip().lower()
            if not name:
                return
            console.print(f"[*] Checking [cyan]{name}[/]…")
            result = await self.engine.check_one(name)
            colour = {Status.AVAILABLE: "green", Status.TAKEN: "red", Status.UNKNOWN: "yellow"}.get(result.status, "white")
            console.print(f"  Result: [{colour}]{result.status.value.upper()}[/]  ({result.response_ms:.0f} ms)")
            pause()
            return
        if not self.usernames:
            console.print("[yellow]Queue empty — load a wordlist first[/]")
            pause()
            return
        if choice == "2":
            console.print(f"[*] One-cycle check of {len(self.usernames)} names…")
            results = await self.engine.check_many(self.usernames)
            avail = sum(1 for r in results if r.status == Status.AVAILABLE)
            console.print(f"[green]Done[/] — available this cycle: {avail}")
            pause()
            return
        if choice == "3":
            self.engine.start_monitor(self.usernames)
            self.monitoring = True
            await self.webhook.notify_system(
                "▶ Monitoring Started",
                f"Session **{self.cfg.get('session_name')}** — {len(self.usernames)} usernames",
            )
            console.print("[green]Continuous monitoring started[/] — open Dashboard [4]")
            pause()

    def menu_load_wordlist(self) -> None:
        clear()
        console.print("[bold cyan]LOAD USERNAME WORDLIST[/]\n")
        console.print(f"  Current: {USERNAMES_PATH}  ({len(self.usernames)} loaded)\n")
        console.print("  [1] Reload usernames.txt")
        console.print("  [2] Load another .txt path")
        console.print("  [3] Paste usernames (empty line ends)")
        console.print("  [0] Back")
        choice = Prompt.ask("Select", choices=["0", "1", "2", "3"], default="1")
        if choice == "0":
            return
        if choice == "1":
            self.usernames = load_usernames()
            self.stats.total_loaded = len(self.usernames)
            console.print(f"[green]Loaded {len(self.usernames)}[/]")
        elif choice == "2":
            path = Path(Prompt.ask("Path").strip()).expanduser()
            if not path.exists():
                console.print("[red]Not found[/]")
            else:
                self.usernames = load_usernames(path)
                self.stats.total_loaded = len(self.usernames)
                USERNAMES_PATH.write_text("\n".join(self.usernames) + "\n", encoding="utf-8")
                console.print(f"[green]Loaded {len(self.usernames)}[/]")
        elif choice == "3":
            console.print("Enter names (empty line to finish):")
            lines: List[str] = []
            while True:
                try:
                    line = input()
                except EOFError:
                    break
                if not line.strip():
                    break
                lines.append(line.strip().lower())
            seen = set(self.usernames)
            for u in lines:
                if USERNAME_RE.match(u) and u not in seen:
                    seen.add(u)
                    self.usernames.append(u)
            self.stats.total_loaded = len(self.usernames)
            USERNAMES_PATH.write_text("\n".join(self.usernames) + "\n", encoding="utf-8")
            console.print(f"[green]Queue: {len(self.usernames)}[/]")
        pause()

    def menu_manage_queue(self) -> None:
        clear()
        console.print("[bold cyan]MANAGE MONITORING QUEUE[/]\n")
        console.print(f"  Size: {len(self.usernames)}\n")
        console.print("  [1] List  [2] Add  [3] Remove  [4] Clear  [5] Deduplicate  [0] Back")
        choice = Prompt.ask("Select", choices=["0", "1", "2", "3", "4", "5"], default="0")
        if choice == "0":
            return
        if choice == "1":
            for i, u in enumerate(self.usernames, 1):
                console.print(f"  {i:3}. {u}")
            if not self.usernames:
                console.print("[dim](empty)[/]")
            pause()
        elif choice == "2":
            name = Prompt.ask("Username").strip().lower()
            if USERNAME_RE.match(name) and name not in self.usernames:
                self.usernames.append(name)
                self.stats.total_loaded = len(self.usernames)
                append_unique_line(USERNAMES_PATH, name)
                console.print(f"[green]Added {name}[/]")
            else:
                console.print("[yellow]Invalid or duplicate[/]")
            pause()
        elif choice == "3":
            name = Prompt.ask("Remove").strip().lower()
            if name in self.usernames:
                self.usernames = [u for u in self.usernames if u != name]
                self.stats.total_loaded = len(self.usernames)
                USERNAMES_PATH.write_text("\n".join(self.usernames) + "\n", encoding="utf-8")
                console.print(f"[green]Removed[/]")
            else:
                console.print("[yellow]Not found[/]")
            pause()
        elif choice == "4":
            if Confirm.ask("Clear queue?"):
                self.usernames = []
                self.stats.total_loaded = 0
                USERNAMES_PATH.write_text("# cleared\n", encoding="utf-8")
                console.print("[green]Cleared[/]")
            pause()
        elif choice == "5":
            before = len(self.usernames)
            self.usernames = list(dict.fromkeys(self.usernames))
            self.stats.total_loaded = len(self.usernames)
            USERNAMES_PATH.write_text("\n".join(self.usernames) + "\n", encoding="utf-8")
            console.print(f"[green]{before} → {len(self.usernames)}[/]")
            pause()

    async def menu_dashboard(self) -> None:
        if not self.usernames and not self.monitoring:
            console.print("[yellow]No usernames loaded[/]")
            pause()
            return
        if not self.monitoring and self.usernames:
            if Confirm.ask("Start continuous monitoring?", default=True):
                self.engine.start_monitor(self.usernames)
                self.monitoring = True
                await self.webhook.notify_system(
                    "▶ Monitoring Started",
                    f"Session **{self.cfg.get('session_name')}** — {len(self.usernames)} usernames",
                )

        stop = asyncio.Event()

        def _on_sig(*_):
            stop.set()

        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _on_sig)
            except NotImplementedError:
                signal.signal(sig, lambda s, f: _on_sig())

        refresh = float(self.cfg.get("dashboard_refresh", 1.0))
        try:
            with Live(
                render_dashboard(self.stats, self.rl, self.cfg, self.monitoring),
                console=console,
                refresh_per_second=max(1, int(1 / max(refresh, 0.3))),
                screen=True,
            ) as live:
                while not stop.is_set():
                    live.update(render_dashboard(self.stats, self.rl, self.cfg, self.monitoring))
                    await asyncio.sleep(refresh)
        except KeyboardInterrupt:
            pass
        finally:
            console.print("\n[dim]Back to menu (monitoring may still run)[/]")
            await asyncio.sleep(0.2)

    def menu_speed(self) -> None:
        clear()
        console.print("[bold cyan]SPEED & PERFORMANCE[/]\n")
        console.print("[yellow]Warning:[/] High rates can trigger Discord restrictions. Respect Retry-After.\n")
        keys = [
            ("monitor_interval", "Monitoring interval (s)", float),
            ("concurrency", "Concurrency", int),
            ("request_timeout", "Timeout (s)", float),
            ("request_delay", "Delay between checks (s)", float),
            ("dashboard_refresh", "Dashboard refresh (s)", float),
            ("max_retries", "Max retries", int),
        ]
        for i, (key, label, _) in enumerate(keys, 1):
            console.print(f"  [{i}] {label}: [cyan]{self.cfg.get(key)}[/]")
        console.print("  [0] Back")
        choice = Prompt.ask("Edit?", choices=["0"] + [str(i) for i in range(1, 7)], default="0")
        if choice == "0":
            return
        idx = int(choice) - 1
        key, label, typ = keys[idx]
        raw = Prompt.ask(f"New {label}", default=str(self.cfg.get(key)))
        try:
            self.cfg[key] = typ(raw)
            save_config(self.cfg)
            self.engine.reload_cfg(self.cfg)
            console.print("[green]Saved[/]")
        except ValueError:
            console.print("[red]Invalid[/]")
        pause()

    async def menu_webhook(self) -> None:
        while True:
            clear()
            console.print("[bold cyan]DISCORD WEBHOOK SETTINGS[/]\n")
            console.print(f"  URL: {mask_webhook(self.cfg.get('webhook_url', ''))}")
            console.print(f"  Enabled: {'[green]yes[/]' if self.cfg.get('webhook_enabled') else '[red]no[/]'}\n")
            console.print("  [1] Configure URL  [2] Test  [3] Enable  [4] Disable")
            console.print("  [5] Available alerts  [6] Rate-limit  [7] Recovery  [8] System")
            console.print("  [9] Mentions  [10] Return")
            choice = Prompt.ask("Select", choices=[str(i) for i in range(0, 11)], default="10")
            if choice in ("10", "0"):
                return
            if choice == "1":
                url = Prompt.ask("Webhook URL (empty clears)").strip()
                self.cfg["webhook_url"] = url
                save_config(self.cfg)
                self.webhook.reload(self.cfg)
                console.print("[green]Saved[/]")
                pause()
            elif choice == "2":
                console.print("[*] Testing…")
                ok = await self.webhook.test()
                console.print("[green]OK[/]" if ok else "[red]Failed[/]")
                pause()
            elif choice == "3":
                self.cfg["webhook_enabled"] = True
                save_config(self.cfg)
                self.webhook.reload(self.cfg)
                console.print("[green]Enabled[/]")
                pause()
            elif choice == "4":
                self.cfg["webhook_enabled"] = False
                save_config(self.cfg)
                self.webhook.reload(self.cfg)
                console.print("[yellow]Disabled[/]")
                pause()
            elif choice in ("5", "6", "7", "8"):
                key_map = {"5": "available", "6": "rate_limit", "7": "recovery", "8": "system"}
                k = key_map[choice]
                self.cfg["notifications"][k] = not self.cfg["notifications"].get(k, True)
                save_config(self.cfg)
                self.webhook.reload(self.cfg)
                console.print(f"[green]{k} → {'ON' if self.cfg['notifications'][k] else 'OFF'}[/]")
                pause()
            elif choice == "9":
                if Confirm.ask("Toggle @everyone?"):
                    self.cfg["mention_everyone"] = not self.cfg.get("mention_everyone")
                role = Prompt.ask("Role ID (empty clears)", default=str(self.cfg.get("mention_role_id") or ""))
                self.cfg["mention_role_id"] = role.strip()
                save_config(self.cfg)
                self.webhook.reload(self.cfg)
                console.print("[green]Saved[/]")
                pause()

    def menu_notifications(self) -> None:
        clear()
        console.print("[bold cyan]NOTIFICATION SETTINGS[/]\n")
        for k, v in self.cfg.get("notifications", {}).items():
            console.print(f"  {k:12}  {'[green]ON[/]' if v else '[red]OFF[/]'}")
        console.print("\n[dim]Toggle under Webhook Settings [6][/]")
        pause()

    def menu_results(self) -> None:
        clear()
        console.print("[bold cyan]RESULTS & HISTORY[/]\n")
        db = db_stats_summary()
        console.print(f"  DB total: {db.get('total', 0)}  avail: [green]{db.get('available', 0)}[/]  "
                      f"taken: [red]{db.get('taken', 0)}[/]  unknown: [yellow]{db.get('unknown', 0)}[/]\n")
        console.print("  Recent:")
        for username, status, ms, ts in db_recent_checks(15):
            t = datetime.fromtimestamp(ts).strftime("%H:%M:%S")
            col = {"available": "green", "taken": "red"}.get(status, "yellow")
            console.print(f"    {t}  [{col}]{status:10}[/]  {username}  ({ms:.0f}ms)")
        console.print(f"\n  Files: {AVAILABLE_FILE.name}, {TAKEN_FILE.name}, {DB_PATH.name}")
        pause()

    async def menu_diagnostics(self) -> None:
        clear()
        console.print("[bold cyan]SYSTEM DIAGNOSTICS[/]\n")

        def row(name: str, ok: bool, detail: str = "") -> None:
            console.print(f"  {name:<28} {'[green]PASS[/]' if ok else '[red]FAIL[/]'}  {detail}")

        major, minor = sys.version_info[:2]
        row("Python version", major > 3 or (major == 3 and minor >= 10), sys.version.split()[0])
        row("aiohttp", _package_installed("aiohttp"))
        row("rich", _package_installed("rich"))
        net = await check_internet()
        self.stats.network_ok = net
        row("Network", net)
        ok, detail = await check_endpoint()
        self.stats.endpoint_ok = ok
        row("Discord endpoint", ok, detail)
        row("Webhook configured", bool(self.cfg.get("webhook_url")), mask_webhook(self.cfg.get("webhook_url", "")))
        row("Database file", DB_PATH.exists())
        try:
            conn = sqlite3.connect(str(DB_PATH))
            conn.execute("SELECT 1")
            conn.close()
            db_ok = True
        except Exception:
            db_ok = False
        row("Database health", db_ok)
        row("Config file", CONFIG_PATH.exists())
        row("Usernames file", USERNAMES_PATH.exists(), f"{len(self.usernames)} names")
        for d in (BASE_DIR, DATA_DIR, RESULTS_DIR, LOGS_DIR):
            row(f"Dir {d.name}/", d.exists() and os.access(d, os.W_OK))
        pause()

    def menu_config(self) -> None:
        clear()
        console.print("[bold cyan]APPLICATION CONFIGURATION[/]\n")
        console.print(f"  Path: {CONFIG_PATH}")
        console.print(f"  Session: {self.cfg.get('session_name')}\n")
        console.print("  [1] Change session name  [2] Show config  [0] Back")
        choice = Prompt.ask("Select", choices=["0", "1", "2"], default="0")
        if choice == "1":
            name = Prompt.ask("Session name", default=str(self.cfg.get("session_name")))
            self.cfg["session_name"] = name.strip() or "default"
            save_config(self.cfg)
            console.print("[green]Saved[/]")
        elif choice == "2":
            safe = dict(self.cfg)
            if safe.get("webhook_url"):
                safe["webhook_url"] = mask_webhook(safe["webhook_url"])
            console.print_json(json.dumps(safe, indent=2))
        pause()

    async def run(self) -> None:
        await self.startup_checks()
        await self.open_engine()
        try:
            while self._running:
                choice = self.main_menu()
                if choice == "0":
                    if self.monitoring:
                        if Confirm.ask("Stop monitoring and exit?", default=True):
                            self.engine.stop_monitor()
                            self.monitoring = False
                            await self.webhook.notify_system(
                                "⏹ Monitoring Stopped",
                                f"Session **{self.cfg.get('session_name')}** ended.",
                            )
                            self._running = False
                    else:
                        self._running = False
                elif choice == "1":
                    await self.menu_start_checking()
                elif choice == "2":
                    self.menu_load_wordlist()
                elif choice == "3":
                    self.menu_manage_queue()
                elif choice == "4":
                    await self.menu_dashboard()
                elif choice == "5":
                    self.menu_speed()
                elif choice == "6":
                    await self.menu_webhook()
                elif choice == "7":
                    self.menu_notifications()
                elif choice == "8":
                    self.menu_results()
                elif choice == "9":
                    await self.menu_diagnostics()
                elif choice == "10":
                    self.menu_config()
        except KeyboardInterrupt:
            console.print("\n[yellow]Interrupted[/]")
        finally:
            self.engine.stop_monitor()
            await self.close_engine()
            console.print(f"\n[cyan]{APP_NAME}[/] [dim]by {APP_DEV} — shutdown clean[/]\n")


def main() -> None:
    if len(sys.argv) > 1:
        import argparse
        p = argparse.ArgumentParser(prog="sniper")
        p.add_argument("-u", "--username")
        p.add_argument("-f", "--file", type=Path)
        p.add_argument("--test-webhook", action="store_true")
        p.add_argument("--status", action="store_true")
        args, _ = p.parse_known_args()

        ensure_dirs()
        ensure_usernames_file()
        init_db()
        cfg = load_config()

        if args.status:
            print(f"{APP_NAME} v{APP_VERSION} by {APP_DEV}")
            print(f"  base: {BASE_DIR}")
            print(f"  names: {len(load_usernames())}")
            print(f"  webhook: {mask_webhook(cfg.get('webhook_url', ''))}")
            return

        if args.test_webhook:
            stats = AppStats()
            wh = WebhookManager(cfg, stats)

            async def _t():
                print("OK" if await wh.test() else "FAILED")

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
            wh = WebhookManager(cfg, stats)
            engine = CheckerEngine(cfg, stats, rl, wh)

            async def _run():
                await engine.open()
                try:
                    for r in await engine.check_many(names):
                        print(f"{r.status.value:10}  {r.username}")
                finally:
                    await engine.close()

            asyncio.run(_run())
            return

    app = Application()
    try:
        asyncio.run(app.run())
    except KeyboardInterrupt:
        print("\nshutdown")


if __name__ == "__main__":
    main()
