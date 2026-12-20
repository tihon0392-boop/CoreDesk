import os
import time
import winreg
from pathlib import Path
import psutil
from PySide6.QtCore import QThread, Signal

from database.storage import Storage

TARGET_CONSOLES = {
    "cmd.exe",
    "powershell.exe",
    "pwsh.exe",
    "wscript.exe",
    "cscript.exe",
    "mshta.exe",
}

def read_startup_entries() -> list[dict]:
    """Считывает программы, которые запускаются автоматически при старте Windows."""
    entries = []
    reg_locations = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "Реестр (Текущий пользователь)"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", "Реестр (Система)"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "Реестр (32-bit)"),
    ]
    for hive, subkey, source_label in reg_locations:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                count = winreg.QueryInfoKey(key)[1]
                for i in range(count):
                    name, val, _ = winreg.EnumValue(key, i)
                    entries.append({
                        "name": name,
                        "command": str(val),
                        "source": source_label,
                    })
        except OSError:
            continue

    startup_dirs = [
        (Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup", "Папка автозагрузки"),
        (Path(os.environ.get("PROGRAMDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\StartUp", "Общая автозагрузка"),
    ]
    for folder, label in startup_dirs:
        if folder.is_dir():
            try:
                for item in folder.iterdir():
                    if item.name.lower() != "desktop.ini":
                        entries.append({
                            "name": item.stem,
                            "command": str(item),
                            "source": label,
                        })
            except OSError:
                continue
    return entries


class BlackWindowWatcher(QThread):
    """Фоновый наблюдатель: ловит всплывающие консольные окна и фиксирует их родителя."""
    window_caught = Signal(dict)

    def __init__(self, storage: Storage, parent=None):
        super().__init__(parent)
        self.storage = storage
        self._running = True
        self.seen_pids: set[int] = set()
        self.own_pid = os.getpid()

    def stop(self):
        self._running = False
        self.wait(1000)

    def run(self):
        # Запоминаем уже запущенные процессы на момент старта CoreDesk
        for proc in psutil.process_iter(["pid"]):
            self.seen_pids.add(proc.pid)

        while self._running:
            current_pids = set()
            for proc in psutil.process_iter(["pid", "name", "ppid", "cmdline"]):
                pid = proc.pid
                current_pids.add(pid)
                if pid in self.seen_pids or pid == self.own_pid:
                    continue

                self.seen_pids.add(pid)
                try:
                    pname = (proc.info.get("name") or "").lower()
                    if pname not in TARGET_CONSOLES:
                        continue

                    ppid = proc.info.get("ppid")
                    if ppid == self.own_pid:
                        continue

                    parent_name = "Неизвестно"
                    parent_path = ""
                    if ppid:
                        try:
                            parent_proc = psutil.Process(ppid)
                            parent_name = parent_proc.name()
                            parent_path = parent_proc.exe()
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass

                    # Игнорируем ручной запуск консоли самим пользователем из Проводника или PyCharm
                    if parent_name.lower() in {"explorer.exe", "pycharm64.exe", "windowsterminal.exe", "coredesk.exe"}:
                        continue

                    raw_cmd = proc.info.get("cmdline") or []
                    cmd_str = " ".join(raw_cmd) if isinstance(raw_cmd, list) else str(raw_cmd)

                    self.storage.log_black_window(pname, parent_name, parent_path, cmd_str)
                    self.window_caught.emit({
                        "process_name": pname,
                        "parent_name": parent_name,
                        "parent_path": parent_path,
                        "command_line": cmd_str,
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            # Очищаем завершённые PID, чтобы множество не росло бесконечно
            self.seen_pids.intersection_update(current_pids)
            time.sleep(0.35)
