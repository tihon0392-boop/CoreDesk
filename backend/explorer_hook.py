import os
import subprocess
import sys
import time
import winreg
from pathlib import Path
from PySide6.QtCore import QThread, Signal

THIS_PC_CLSID = "::{20D04FE0-3AEA-1069-A2D8-08002B30309D}"

def get_launch_command(with_arg: bool = False) -> str:
    if getattr(sys, "frozen", False):
        exe = f'"{sys.executable}"'
        return f'{exe} "%1"' if with_arg else exe

    py_dir = Path(sys.executable).parent
    pythonw = py_dir / "pythonw.exe"
    py_exe = str(pythonw if pythonw.exists() else sys.executable)
    main_py = str(Path(__file__).resolve().parent.parent / "main.py")
    base = f'"{py_exe}" "{main_py}"'
    return f'{base} "%1"' if with_arg else base

def set_default_explorer(enable: bool) -> tuple[bool, str]:
    reg_path = r"Software\Classes\Folder\shell\open\command"
    try:
        if enable:
            cmd = get_launch_command(with_arg=True)
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, cmd)
                winreg.SetValueEx(key, "DelegateExecute", 0, winreg.REG_SZ, "")
        else:
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, reg_path)
            except FileNotFoundError:
                pass
        return True, ""
    except OSError as err:
        return False, f"Ошибка изменения реестра: {err}"

def set_silent_autostart(enable: bool) -> tuple[bool, str]:
    task_name = "CoreDesk_SilentAdminStart"
    try:
        if enable:
            cmd = get_launch_command(with_arg=False)
            res = subprocess.run(
                ["schtasks", "/Create", "/TN", task_name, "/TR", cmd, "/SC", "ONLOGON", "/RL", "HIGHEST", "/F"],
                capture_output=True, text=True, encoding="cp866", errors="ignore"
            )
            if res.returncode != 0:
                return False, "Запустите CoreDesk от имени администратора один раз, чтобы включить автозапуск без UAC."
        else:
            subprocess.run(
                ["schtasks", "/Delete", "/TN", task_name, "/F"],
                capture_output=True, text=True
            )
        return True, ""
    except Exception as err:
        return False, str(err)

class ExplorerWindowInterceptor(QThread):
    folder_intercepted = Signal(str)

    def __init__(self, storage, parent=None):
        super().__init__(parent)
        self.storage = storage
        self._running = True
        self.known_hwnds: set[int] = set()

    def stop(self):
        self._running = False
        self.wait(1000)

    def run(self):
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
        except Exception:
            return

        shell = win32com.client.Dispatch("Shell.Application")
        try:
            for win in shell.Windows():
                if "explorer.exe" in str(win.FullName).lower():
                    self.known_hwnds.add(int(win.HWND))
        except Exception:
            pass

        while self._running:
            if self.storage.get_setting("replace_explorer", "0") != "1":
                time.sleep(0.8)
                continue

            try:
                current_hwnds = set()
                for win in shell.Windows():
                    if "explorer.exe" not in str(win.FullName).lower():
                        continue
                    hwnd = int(win.HWND)
                    current_hwnds.add(hwnd)
                    if hwnd in self.known_hwnds:
                        continue

                    self.known_hwnds.add(hwnd)
                    try:
                        folder_path = str(win.Document.Folder.Self.Path or "")
                        loc_name = str(getattr(win, "LocationName", "") or "").lower()
                        if folder_path.upper().startswith(THIS_PC_CLSID) or (
                            not folder_path and ("этот компьютер" in loc_name or "this pc" in loc_name)
                        ):
                            win.Quit()
                            self.folder_intercepted.emit("__THIS_PC__")
                        elif folder_path and os.path.isdir(folder_path):
                            win.Quit()
                            self.folder_intercepted.emit(folder_path)
                    except Exception:
                        continue

                self.known_hwnds.intersection_update(current_hwnds)
            except Exception:
                pass

            time.sleep(0.35)
