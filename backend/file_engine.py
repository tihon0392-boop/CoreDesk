import ctypes
import hashlib
import os
import shutil
import string
from datetime import datetime
from pathlib import Path
from send2trash import send2trash

from database.storage import Storage

CATEGORIES = {
    "Картинки": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".ico"},
    "Видео": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm"},
    "Музыка": {".mp3", ".wav", ".flac", ".ogg", ".aac", ".m4a"},
    "Документы": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".rtf", ".csv", ".md"},
    "Архивы": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Установщики": {".exe", ".msi", ".msix", ".bat", ".cmd"},
    "Код и проекты": {".py", ".js", ".ts", ".html", ".css", ".json", ".xml", ".sql", ".cpp", ".cs"},
}

def format_bytes(size: int) -> str:
    if size < 0:
        return ""
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "Б" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} ПБ"

def _get_volume_label(drive_root: str) -> str:
    buf = ctypes.create_unicode_buffer(261)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(
        drive_root, buf, len(buf), None, None, None, None, 0
    )
    return buf.value.strip() if ok and buf.value.strip() else "Локальный диск"

def get_available_drives() -> list[dict]:
    drives = []
    for letter in string.ascii_uppercase:
        drive = f"{letter}:\\"
        if os.path.exists(drive):
            try:
                usage = shutil.disk_usage(drive)
                percent = int(round((usage.used / usage.total) * 100)) if usage.total > 0 else 0
                drives.append({
                    "letter": f"{letter}:",
                    "mountpoint": drive,
                    "label": _get_volume_label(drive),
                    "total": usage.total,
                    "free": usage.free,
                    "percent": percent,
                })
            except OSError:
                continue
    return drives



def list_directory(folder_path: str, show_hidden: bool = False) -> list[dict]:
    items = []
    try:
        with os.scandir(folder_path) as it:
            for entry in it:
                name = entry.name
                if not show_hidden and name.startswith("."):
                    continue
                try:
                    stat = entry.stat(follow_symlinks=False)
                    # Пропускаем системные скрытые файлы Windows, если не включён показ скрытых
                    if not show_hidden and getattr(stat, "st_file_attributes", 0) & 2:
                        continue
                    is_dir = entry.is_dir(follow_symlinks=False)
                    size = -1 if is_dir else stat.st_size
                    mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%d.%m.%Y %H:%M")
                    ext = "Папка" if is_dir else (Path(name).suffix.upper().lstrip(".") or "Файл")
                    items.append({
                        "name": name,
                        "path": entry.path,
                        "is_dir": is_dir,
                        "size": size,
                        "size_str": "" if is_dir else format_bytes(size),
                        "mtime": mtime,
                        "mtime_ts": stat.st_mtime,
                        "type": ext,
                    })
                except OSError:
                    continue
    except OSError:
        return []

    # Папки всегда сверху, затем по алфавиту
    items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
    return items


def preview_chaos_sort(folder_path: str) -> list[dict]:
    """Шаг 1: формирует предварительный план сортировки, не трогая файлы на диске."""
    plan = []
    try:
        for entry in os.scandir(folder_path):
            if not entry.is_file(follow_symlinks=False):
                continue
            ext = Path(entry.name).suffix.lower()
            target_cat = None
            for category, extensions in CATEGORIES.items():
                if ext in extensions:
                    target_cat = category
                    break
            if target_cat:
                dest_dir = os.path.join(folder_path, target_cat)
                dest_path = os.path.join(dest_dir, entry.name)
                plan.append({
                    "filename": entry.name,
                    "src": entry.path,
                    "dst": dest_path,
                    "category": target_cat,
                })
    except OSError:
        pass
    return plan


def _unique_path(dest_path: str) -> str:
    if not os.path.exists(dest_path):
        return dest_path
    p = Path(dest_path)
    counter = 1
    while True:
        candidate = p.with_name(f"{p.stem} ({counter}){p.suffix}")
        if not candidate.exists():
            return str(candidate)
        counter += 1


def execute_chaos_sort(folder_path: str, approved_moves: list[dict], storage: Storage) -> int:
    """Шаг 2: физически раскладывает только подтверждённые файлы и сохраняет историю для отката."""
    completed = []
    for move in approved_moves:
        src = move["src"]
        dst = _unique_path(move["dst"])
        if not os.path.exists(src):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            shutil.move(src, dst)
            completed.append((src, dst))
        except OSError:
            continue

    if completed:
        storage.save_chaos_batch(folder_path, completed)
    return len(completed)


def undo_chaos_sort(folder_path: str, storage: Storage) -> int:
    """Возвращает файлы из последнего закреплённого разбора хаоса на исходные места."""
    batch = storage.pop_last_chaos_batch(folder_path)
    if not batch:
        return 0
    restored = 0
    for orig_src, current_dst in reversed(batch):
        if os.path.exists(current_dst):
            try:
                shutil.move(current_dst, _unique_path(orig_src))
                restored += 1
            except OSError:
                continue
    return restored


def find_folder_duplicates(folder_path: str) -> list[list[str]]:
    """Находит точные дубликаты файлов внутри выбранной папки по размеру и SHA-256."""
    by_size: dict[int, list[str]] = {}
    try:
        for entry in os.scandir(folder_path):
            if entry.is_file(follow_symlinks=False):
                size = entry.stat().st_size
                if size > 0:
                    by_size.setdefault(size, []).append(entry.path)
    except OSError:
        return []

    duplicates = []
    for paths in by_size.values():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[str]] = {}
        for p in paths:
            try:
                h = hashlib.sha256()
                with open(p, "rb") as f:
                    while chunk := f.read(65536):
                        h.update(chunk)
                by_hash.setdefault(h.hexdigest(), []).append(p)
            except OSError:
                continue
        for group in by_hash.values():
            if len(group) > 1:
                duplicates.append(group)
    return duplicates


def move_to_trash(paths: list[str]) -> int:
    count = 0
    for p in paths:
        if os.path.exists(p):
            try:
                send2trash(os.path.normpath(p))
                count += 1
            except Exception:
                continue
    return count


