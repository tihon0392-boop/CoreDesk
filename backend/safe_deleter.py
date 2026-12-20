import ctypes
import os
import re
import shlex
import shutil
import subprocess
import winreg
import psutil
from send2trash import send2trash

def find_revo_uninstaller() -> str | None:
    candidates = [
        r"C:\Program Files\VS Revo Group\Revo Uninstaller Pro\RevoUninPro.exe",
        r"C:\Program Files (x86)\VS Revo Group\Revo Uninstaller Pro\RevoUninPro.exe",
        r"C:\Program Files\VS Revo Group\Revo Uninstaller\RevoUnin.exe",
        r"C:\Program Files (x86)\VS Revo Group\Revo Uninstaller\RevoUnin.exe",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path

    reg_paths = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\RevoUninPro.exe"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\RevoUnin.exe"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\RevoUninPro.exe"),
    ]
    for hive, sub in reg_paths:
        try:
            with winreg.OpenKey(hive, sub) as k:
                val, _ = winreg.QueryValueEx(k, "")
                clean = str(val).strip('"')
                if clean and os.path.exists(clean):
                    return clean
        except OSError:
            continue
    return None

def _run_elevated(exe_path: str, params: str = "") -> tuple[bool, str]:
    try:
        res = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe_path, params, None, 1)
        if res > 32:
            return True, ""
        return False, f"Windows отклонила запуск (код {res} — возможно, отменён запрос прав администратора)."
    except Exception as err:
        return False, str(err)

def launch_revo_uninstaller(revo_path: str, app_name: str = "") -> tuple[bool, str]:
    if not revo_path or not os.path.exists(revo_path):
        return False, "Файл Revo Uninstaller не найден на диске."
    params = f'/u "{app_name}"' if (app_name and revo_path.lower().endswith("revouninpro.exe")) else ""
    return _run_elevated(revo_path, params)

def run_standard_uninstaller(uninstall_str: str) -> tuple[bool, str]:
    if not uninstall_str:
        return False, "В реестре Windows отсутствует команда удаления для этой программы."
    cmd = uninstall_str.strip()
    if "msiexec" in cmd.lower() and "/i" in cmd.lower():
        cmd = re.sub(r"(?i)/i", "/X", cmd, count=1)

    try:
        unquoted_exe = re.match(r'^([A-Za-z]:\\[^"]+?\.exe)(?:\s+(.*))?$', cmd, re.IGNORECASE)
        if unquoted_exe and os.path.exists(unquoted_exe.group(1)):
            exe = unquoted_exe.group(1)
            args = unquoted_exe.group(2) or ""
        else:
            parts = shlex.split(cmd, posix=False)
            exe = parts[0].strip('"')
            args = " ".join(parts[1:])
        ok, err = _run_elevated(exe, args)
        if ok:
            return True, ""
    except Exception:
        pass

    try:
        subprocess.Popen(cmd, shell=True)
        return True, ""
    except Exception as err:
        return False, f"Не удалось запустить деинсталлятор:\n{cmd}\n\nПричина: {err}"

def terminate_app_processes(pids: list[int]) -> int:
    killed = 0
    for pid in pids:
        try:
            proc = psutil.Process(pid)
            proc.terminate()
            killed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return killed

def clean_app_subcategories(main_folder: str, tails: list[str], pids: list[int] | None = None, to_trash: bool = True) -> tuple[int, list[str]]:
    if pids:
        terminate_app_processes(pids)

    targets = []
    if main_folder and os.path.exists(main_folder):
        targets.append(main_folder)
    for t in tails:
        if t and os.path.exists(t) and t not in targets:
            targets.append(t)

    removed = 0
    errors = []
    for path in targets:
        norm = os.path.normpath(path)
        try:
            if to_trash:
                send2trash(norm)
            else:
                if os.path.isdir(norm):
                    shutil.rmtree(norm, ignore_errors=False)
                else:
                    os.remove(norm)

            if os.path.exists(norm):
                errors.append(f"{norm} — папка осталась на диске (занята процессом или нужны права администратора).")
            else:
                removed += 1
        except Exception as err:
            errors.append(f"{norm} — {err}")
    return removed, errors
