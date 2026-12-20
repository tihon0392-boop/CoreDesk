import os
import re
import subprocess
import winreg
from datetime import datetime
from pathlib import Path
import psutil

from database.storage import Storage
from backend.file_engine import format_bytes

UNINSTALL_KEYS = [
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
]

def get_folder_size_fast(target_path: str, max_depth: int = 6) -> int:
    """Быстрый подсчёт размера папки или файла с защитой от бесконечных ссылок."""
    if not target_path or not os.path.exists(target_path):
        return 0
    if os.path.isfile(target_path):
        try:
            return os.path.getsize(target_path)
        except OSError:
            return 0

    total = 0
    base_depth = target_path.rstrip("\\/").count(os.sep)
    for root, dirs, files in os.walk(target_path, followlinks=False):
        if root.count(os.sep) - base_depth >= max_depth:
            dirs.clear()
            continue
        for fname in files:
            try:
                total += os.path.getsize(os.path.join(root, fname))
            except OSError:
                continue
    return total

def get_app_root_folder(exe_path: str) -> str:
    """Определяет корневую папку программы по пути к её .exe."""
    if not exe_path or not os.path.exists(exe_path):
        return ""
    norm = os.path.normpath(exe_path)
    lower = norm.lower()
    win_dir = os.environ.get("WINDIR", r"C:\Windows").lower()
    if lower.startswith(win_dir):
        return norm

    markers = (
        "\\program files\\",
        "\\program files (x86)\\",
        "\\appdata\\local\\programs\\",
        "\\appdata\\local\\",
        "\\appdata\\roaming\\",
    )
    for marker in markers:
        idx = lower.find(marker)
        if idx != -1:
            after = norm[idx + len(marker):]
            parts = after.split("\\")
            if len(parts) > 1:
                return norm[: idx + len(marker)] + parts[0]
    return os.path.dirname(norm)

def read_installed_programs() -> list[dict]:
    """Читает все установленные в Windows программы из реестра."""
    apps = {}
    for hive, subkey in UNINSTALL_KEYS:
        try:
            key = winreg.OpenKey(hive, subkey)
        except OSError:
            continue

        count = winreg.QueryInfoKey(key)[0]
        for i in range(count):
            try:
                sub_name = winreg.EnumKey(key, i)
                sk = winreg.OpenKey(key, sub_name)
                name = _reg_str(sk, "DisplayName")
                if not name:
                    continue
                sys_comp = _reg_int(sk, "SystemComponent")
                if sys_comp == 1:
                    continue

                install_loc = _reg_str(sk, "InstallLocation").strip('"')
                uninstall_str = _reg_str(sk, "UninstallString")
                quiet_uninstall = _reg_str(sk, "QuietUninstallString")
                version = _reg_str(sk, "DisplayVersion")
                install_date = _reg_str(sk, "InstallDate")
                est_size_kb = _reg_int(sk, "EstimatedSize")

                if not install_loc and uninstall_str:
                    m = re.search(r'([A-Za-z]:\\[^"]+?\.exe)', uninstall_str, re.IGNORECASE)
                    if m and os.path.exists(m.group(1)):
                        install_loc = get_app_root_folder(m.group(1))

                norm_key = name.lower().strip()
                if norm_key not in apps:
                    apps[norm_key] = {
                        "name": name.strip(),
                        "version": version,
                        "install_location": os.path.normpath(install_loc) if install_loc and os.path.exists(install_loc) else "",
                        "uninstall_string": uninstall_str,
                        "quiet_uninstall": quiet_uninstall,
                        "install_date": _parse_install_date(install_date, install_loc),
                        "estimated_bytes": est_size_kb * 1024 if est_size_kb > 0 else 0,
                    }
            except OSError:
                continue
    return list(apps.values())

def _reg_str(key, val_name: str) -> str:
    try:
        val, _ = winreg.QueryValueEx(key, val_name)
        return str(val).strip()
    except OSError:
        return ""

def _reg_int(key, val_name: str) -> int:
    try:
        val, _ = winreg.QueryValueEx(key, val_name)
        return int(val)
    except (OSError, ValueError, TypeError):
        return 0

def _parse_install_date(raw_date: str, folder: str) -> str:
    if raw_date and len(raw_date) == 8 and raw_date.isdigit():
        return f"{raw_date[6:8]}.{raw_date[4:6]}.{raw_date[0:4]}"
    if folder and os.path.exists(folder):
        try:
            ts = os.path.getctime(folder)
            return datetime.fromtimestamp(ts).strftime("%d.%m.%Y")
        except OSError:
            pass
    return "—"

def find_appdata_tails(app_name: str) -> list[str]:
    """Ищет папки-хвосты программы в AppData\Local и AppData\Roaming."""
    clean = re.sub(r"[^a-zA-Zа-яА-Я0-9]", "", app_name).lower()
    if len(clean) < 3:
        return []
    tails = []
    for env_var in ("LOCALAPPDATA", "APPDATA"):
        base = os.environ.get(env_var, "")
        if not base or not os.path.isdir(base):
            continue
        try:
            for entry in os.scandir(base):
                if entry.is_dir(follow_symlinks=False):
                    folder_clean = re.sub(r"[^a-zA-Zа-яА-Я0-9]", "", entry.name).lower()
                    if folder_clean == clean or (len(clean) >= 5 and clean in folder_clean):
                        tails.append(entry.path)
        except OSError:
            continue
    return tails

def check_winget_updates() -> set[str]:
    """Проверяет через winget, для каких программ вышли новые версии."""
    outdated = set()
    try:
        proc = subprocess.run(
            ["winget", "upgrade", "--include-unknown"],
            capture_output=True, text=True, timeout=15, encoding="utf-8", errors="ignore"
        )
        for line in proc.stdout.splitlines():
            parts = re.split(r"\s{2,}", line.strip())
            if len(parts) >= 4 and not parts[0].startswith("-"):
                outdated.add(parts[0].lower())
    except Exception:
        pass
    return outdated

class SystemMonitorEngine:
    """Гибридный анализатор: мгновенный сбор ОЗУ + фоновый подсчёт веса и кандидатов."""
    def __init__(self, storage: Storage):
        self.storage = storage
        self.folder_size_cache: dict[str, int] = {}
        self.tails_cache: dict[str, list[str]] = {}
        self.outdated_names: set[str] = set()
        self.installed_cache: list[dict] = []

    def get_snapshot(self, deep_scan: bool = False) -> tuple[list[dict], int]:
        if not self.installed_cache or deep_scan:
            self.installed_cache = read_installed_programs()

        if deep_scan and self.storage.get_setting("cand_check_updates", "1") == "1":
            self.outdated_names = check_winget_updates()

        # 1. Собираем активные процессы и их ОЗУ
        running_by_folder: dict[str, dict] = {}
        running_by_name: dict[str, dict] = {}
        total_ram = 0

        for proc in psutil.process_iter(["name", "exe", "memory_info"]):
            try:
                info = proc.info
                mem = info["memory_info"].rss if info["memory_info"] else 0
                total_ram += mem
                exe = info["exe"] or ""
                pname = (info["name"] or "Неизвестно").strip()
                root_dir = get_app_root_folder(exe) if exe else ""

                target_map = running_by_folder if root_dir else running_by_name
                key = root_dir.lower() if root_dir else pname.lower()

                if key not in target_map:
                    target_map[key] = {
                        "name": Path(pname).stem if pname.lower().endswith(".exe") else pname,
                        "exe": exe,
                        "folder": root_dir,
                        "ram": 0,
                        "pids": [],
                    }
                target_map[key]["ram"] += mem
                target_map[key]["pids"].append(proc.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        # 2. Объединяем установленные программы и запущенные процессы
        merged: list[dict] = []
        matched_folders = set()

        for app in self.installed_cache:
            loc = app["install_location"]
            loc_low = loc.lower()
            ram_bytes = 0
            pids = []
            if loc_low and loc_low in running_by_folder:
                ram_bytes = running_by_folder[loc_low]["ram"]
                pids = running_by_folder[loc_low]["pids"]
                matched_folders.add(loc_low)

            disk_bytes = self._resolve_disk_size(app["name"], loc, app["estimated_bytes"], deep_scan)
            tails = self.tails_cache.get(app["name"], [])
            last_used_days = self._estimate_unused_days(loc, ram_bytes > 0)

            merged.append({
                "name": app["name"],
                "ram": ram_bytes,
                "ram_str": format_bytes(ram_bytes) if ram_bytes > 0 else "0 МБ",
                "disk": disk_bytes,
                "disk_str": format_bytes(disk_bytes) if disk_bytes > 0 else "—",
                "folder": loc,
                "tails": tails,
                "install_date": app["install_date"],
                "unused_days": last_used_days,
                "uninstall_string": app["uninstall_string"],
                "pids": pids,
                "is_running": ram_bytes > 0,
            })

        # Добавляем запущенные программы, которых нет в реестре (портативные игры и лаунчеры)
        for loc_low, proc_data in running_by_folder.items():
            if loc_low in matched_folders:
                continue
            folder = proc_data["folder"]
            disk_bytes = self._resolve_disk_size(proc_data["name"], folder, 0, deep_scan)
            merged.append({
                "name": proc_data["name"],
                "ram": proc_data["ram"],
                "ram_str": format_bytes(proc_data["ram"]),
                "disk": disk_bytes,
                "disk_str": format_bytes(disk_bytes) if disk_bytes > 0 else "—",
                "folder": folder,
                "tails": self.tails_cache.get(proc_data["name"], []),
                "install_date": _parse_install_date("", folder),
                "unused_days": 0,
                "uninstall_string": "",
                "pids": proc_data["pids"],
                "is_running": True,
            })

        return merged, total_ram

    def _resolve_disk_size(self, name: str, folder: str, fallback: int, deep_scan: bool) -> int:
        if folder:
            if deep_scan or folder not in self.folder_size_cache:
                self.folder_size_cache[folder] = get_folder_size_fast(folder)
            base_size = self.folder_size_cache[folder] or fallback
        else:
            base_size = fallback

        if deep_scan:
            tails = find_appdata_tails(name)
            self.tails_cache[name] = tails
            tails_size = sum(get_folder_size_fast(t, max_depth=4) for t in tails)
            return base_size + tails_size
        return base_size

    def _estimate_unused_days(self, folder: str, is_running: bool) -> int:
        if is_running:
            return 0
        if not folder or not os.path.exists(folder):
            return 999
        try:
            atime = os.path.getatime(folder)
            return max(0, int((datetime.now().timestamp() - atime) / 86400))
        except OSError:
            return 0

    def scan_file_candidates(self, max_days: int, min_mb: int) -> list[dict]:
        """Ищет пустые папки, старые установщики и забытые архивы в Загрузках и на Рабочем столе."""
        results = []
        now_ts = datetime.now().timestamp()
        scan_roots = [
            Path.home() / "Downloads",
            Path.home() / "Desktop",
        ]
        installer_exts = {".exe", ".msi", ".msix"}

        for root_dir in scan_roots:
            if not root_dir.is_dir():
                continue
            try:
                for entry in os.scandir(root_dir):
                    full_path = os.path.normpath(entry.path)
                    if self.storage.is_excluded(full_path.lower()):
                        continue
                    try:
                        stat = entry.stat(follow_symlinks=False)
                        age_days = max(0, int((now_ts - stat.st_mtime) / 86400))

                        # 1. Пустые папки
                        if entry.is_dir(follow_symlinks=False):
                            if not any(os.scandir(full_path)):
                                results.append({
                                    "kind": "folder",
                                    "name": entry.name,
                                    "type_label": "Пустая папка",
                                    "reasons": f"Пустая папка в {root_dir.name} (0 Б)",
                                    "disk": 0,
                                    "disk_str": "0 Б",
                                    "folder": full_path,
                                    "tails": [],
                                    "uninstall_string": "",
                                    "pids": [],
                                })
                        # 2. Старые установщики и тяжёлые забытые файлы
                        elif entry.is_file(follow_symlinks=False):
                            ext = Path(entry.name).suffix.lower()
                            size = stat.st_size
                            reasons = []

                            if ext in installer_exts and age_days >= 14:
                                reasons.append(f"Установщик скачан {age_days} дн. назад")
                            elif age_days >= max_days and size >= min_mb * 1024 * 1024:
                                reasons.append(f"Не трогали {age_days} дн., весит {format_bytes(size)}")

                            if reasons:
                                results.append({
                                    "kind": "file",
                                    "name": entry.name,
                                    "type_label": "Установщик" if ext in installer_exts else "Старый файл",
                                    "reasons": " • ".join(reasons),
                                    "disk": size,
                                    "disk_str": format_bytes(size),
                                    "folder": full_path,
                                    "tails": [],
                                    "uninstall_string": "",
                                    "pids": [],
                                })
                    except OSError:
                        continue
            except OSError:
                continue
        return results

    def evaluate_candidates(self, apps: list[dict]) -> list[dict]:
        """Объединяет в один список ненужные программы, пустые папки и старые файлы."""
        max_days = int(self.storage.get_setting("cand_unused_days", "60"))
        min_mb = int(self.storage.get_setting("cand_min_size_mb", "500"))
        check_upd = self.storage.get_setting("cand_check_updates", "1") == "1"
        check_bw = self.storage.get_setting("cand_check_black_windows", "1") == "1"

        bw_parents = {
            (row["parent_name"] or "").lower()
            for row in self.storage.get_watcher_logs(100)
            if row.get("parent_name")
        }

        candidates = []
        for app in apps:
            ident = (app["folder"] or app["name"]).lower()
            if self.storage.is_excluded(ident) or self.storage.is_excluded(app["name"].lower()):
                continue

            reasons = []
            if not app["is_running"] and app["unused_days"] >= max_days and app["unused_days"] < 999:
                reasons.append(f"Не запускалась ~{app['unused_days']} дн.")
            if app["disk"] >= min_mb * 1024 * 1024:
                reasons.append(f"Занимает {app['disk_str']}")
            if check_upd and any(app["name"].lower() in out for out in self.outdated_names):
                reasons.append("Доступна новая версия")
            if check_bw and any(bw in app["name"].lower() for bw in bw_parents if len(bw) >= 4):
                reasons.append("Вызывала всплывающее чёрное окно")

            if reasons:
                item = dict(app)
                item["kind"] = "app"
                item["type_label"] = "Программа"
                item["reasons"] = " • ".join(reasons)
                candidates.append(item)

        # Добавляем пустые папки, старые установщики и тяжёлые файлы
        candidates.extend(self.scan_file_candidates(max_days, min_mb))
        candidates.sort(key=lambda x: x["disk"], reverse=True)
        return candidates

