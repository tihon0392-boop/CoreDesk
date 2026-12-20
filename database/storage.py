import hashlib
import json
import os
import shutil
import sqlite3
import sys
import threading
from datetime import datetime
from pathlib import Path


def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


class Storage:
    def __init__(self):
        self.lock = threading.RLock()
        self.base_dir = get_base_dir()
        self.data_dir = self.base_dir / "Data"
        self.icons_dir = self.data_dir / "icons"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.icons_dir.mkdir(parents=True, exist_ok=True)

        self.db_path = self.data_dir / "app_state.db"
        self.conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self._init_tables()
            self._init_defaults()

    def _init_tables(self):
        cur = self.conn.cursor()
        cur.execute(
            "CREATE TABLE IF NOT EXISTS pinned_items ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "title TEXT NOT NULL, path TEXT NOT NULL UNIQUE, "
            "custom_icon TEXT, sort_order INTEGER DEFAULT 0)"
        )
        cur.execute(
            "CREATE TABLE IF NOT EXISTS custom_icons ("
            "target_path TEXT PRIMARY KEY, icon_path TEXT NOT NULL)"
        )
        cur.execute(
            "CREATE TABLE IF NOT EXISTS folder_styles ("
            "folder_path TEXT PRIMARY KEY, icon_only INTEGER DEFAULT 0, "
            "font_family TEXT DEFAULT '', font_size INTEGER DEFAULT 0, font_color TEXT DEFAULT '')"
        )
        cur.execute(
            "CREATE TABLE IF NOT EXISTS exclusions ("
            "identifier TEXT PRIMARY KEY, display_name TEXT, added_at TEXT)"
        )
        cur.execute(
            "CREATE TABLE IF NOT EXISTS watcher_logs ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL, "
            "process_name TEXT NOT NULL, parent_name TEXT, parent_path TEXT, command_line TEXT)"
        )
        cur.execute(
            "CREATE TABLE IF NOT EXISTS chaos_history ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL, "
            "folder_path TEXT NOT NULL, moves_json TEXT NOT NULL)"
        )
        cur.execute(
            "CREATE TABLE IF NOT EXISTS settings ("
            "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        self.conn.commit()

    def _init_defaults(self):
        defaults = {
            "theme": "dark",
            "accent_color": "#3b82f6",
            "global_font_family": "Segoe UI",
            "global_font_size": "10",
            "global_font_color": "#e4e4e7",
            "pin_code": "1234",
            "pin_enabled": "1",
            "cand_unused_days": "60",
            "cand_min_size_mb": "500",
            "cand_check_updates": "1",
            "cand_check_black_windows": "1",
            "replace_explorer": "0",
            "silent_autostart": "0",
            "close_to_tray": "1",
        }
        cur = self.conn.cursor()
        for key, val in defaults.items():
            cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, val))
        self.conn.commit()

    def get_setting(self, key: str, default: str = "") -> str:
        with self.lock:
            row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str):
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
            self.conn.commit()

    def get_pinned_items(self) -> list[dict]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM pinned_items ORDER BY sort_order ASC, id ASC").fetchall()
            return [dict(r) for r in rows]

    def add_pinned_item(self, title: str, path: str, custom_icon: str = ""):
        norm_path = os.path.normpath(path)
        with self.lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO pinned_items (title, path, custom_icon) VALUES (?, ?, ?)",
                (title, norm_path, custom_icon),
            )
            self.conn.commit()

    def remove_pinned_item(self, path: str):
        norm_path = os.path.normpath(path)
        with self.lock:
            self.conn.execute("DELETE FROM pinned_items WHERE path = ?", (norm_path,))
            self.conn.commit()

    def set_custom_icon(self, target_path: str, source_image_path: str) -> str:
        norm_target = os.path.normpath(target_path)
        src = Path(source_image_path)
        digest = hashlib.md5(norm_target.lower().encode("utf-8")).hexdigest()[:12]
        dest_path = self.icons_dir / f"{digest}_{src.name}"
        shutil.copy2(src, dest_path)
        with self.lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO custom_icons (target_path, icon_path) VALUES (?, ?)",
                (norm_target, str(dest_path)),
            )
            self.conn.commit()
        return str(dest_path)

    def get_custom_icon(self, target_path: str) -> str | None:
        norm_target = os.path.normpath(target_path)
        with self.lock:
            row = self.conn.execute("SELECT icon_path FROM custom_icons WHERE target_path = ?", (norm_target,)).fetchone()
        if row and os.path.exists(row["icon_path"]):
            return row["icon_path"]
        return None

    def get_folder_style(self, folder_path: str) -> dict:
        norm = os.path.normpath(folder_path)
        with self.lock:
            row = self.conn.execute("SELECT * FROM folder_styles WHERE folder_path = ?", (norm,)).fetchone()
        if row:
            return dict(row)
        return {"folder_path": norm, "icon_only": 0, "font_family": "", "font_size": 0, "font_color": ""}

    def set_folder_style(self, folder_path: str, icon_only: int = 0, font_family: str = "", font_size: int = 0, font_color: str = ""):
        norm = os.path.normpath(folder_path)
        with self.lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO folder_styles (folder_path, icon_only, font_family, font_size, font_color) VALUES (?, ?, ?, ?, ?)",
                (norm, icon_only, font_family, font_size, font_color),
            )
            self.conn.commit()

    def add_exclusion(self, identifier: str, display_name: str):
        with self.lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO exclusions (identifier, display_name, added_at) VALUES (?, ?, ?)",
                (identifier.lower(), display_name, datetime.now().strftime("%Y-%m-%d %H:%M")),
            )
            self.conn.commit()

    def remove_exclusion(self, identifier: str):
        with self.lock:
            self.conn.execute("DELETE FROM exclusions WHERE identifier = ?", (identifier.lower(),))
            self.conn.commit()

    def is_excluded(self, identifier: str) -> bool:
        with self.lock:
            row = self.conn.execute("SELECT 1 FROM exclusions WHERE identifier = ?", (identifier.lower(),)).fetchone()
            return row is not None

    def get_exclusions(self) -> list[dict]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM exclusions ORDER BY added_at DESC").fetchall()
            return [dict(r) for r in rows]

    def log_black_window(self, process_name: str, parent_name: str, parent_path: str, command_line: str):
        with self.lock:
            self.conn.execute(
                "INSERT INTO watcher_logs (timestamp, process_name, parent_name, parent_path, command_line) VALUES (?, ?, ?, ?, ?)",
                (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), process_name, parent_name, parent_path, command_line),
            )
            self.conn.commit()

    def get_watcher_logs(self, limit: int = 200) -> list[dict]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM watcher_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def clear_watcher_logs(self):
        with self.lock:
            self.conn.execute("DELETE FROM watcher_logs")
            self.conn.commit()

    def save_chaos_batch(self, folder_path: str, moves: list[tuple[str, str]]) -> int:
        with self.lock:
            cur = self.conn.cursor()
            cur.execute(
                "INSERT INTO chaos_history (timestamp, folder_path, moves_json) VALUES (?, ?, ?)",
                (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), folder_path, json.dumps(moves, ensure_ascii=False)),
            )
            self.conn.commit()
            return cur.lastrowid

    def pop_last_chaos_batch(self, folder_path: str) -> list[list[str]] | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT * FROM chaos_history WHERE folder_path = ? ORDER BY id DESC LIMIT 1",
                (folder_path,),
            ).fetchone()
            if not row:
                return None
            moves = json.loads(row["moves_json"])
            self.conn.execute("DELETE FROM chaos_history WHERE id = ?", (row["id"],))
            self.conn.commit()
            return moves

    def close(self):
        with self.lock:
            self.conn.close()
