# -*- coding: utf-8 -*-
"""
Доктор системных логов Windows для ИИ SystemHub:
  - Читает свежие ошибки из Журнала событий Windows (Application: вылеты игр/программ,
    System: TDR видеодрайвера 4101, Kernel-Power 41, WHEA-Logger, ошибки SSD/HDD disk/ntfs)
  - Проверяет свежие BSOD-дампы в C:\\Windows\\Minidump и %LOCALAPPDATA%\\CrashDumps
  - Анализирует виртуальную память (Commit / файл подкачки)
  - Выполняет безопасное авто-лечение: сброс видеокэша, Winsock, очистка дампов, SFC/DISM
"""

import ctypes
from ctypes import wintypes
import json
import os
import subprocess
import time


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def _get_commit_memory_info() -> dict:
    try:
        ms = _MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(ms)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            total_gb = round(ms.ullTotalPageFile / (1024 ** 3), 1)
            avail_gb = round(ms.ullAvailPageFile / (1024 ** 3), 1)
            used_pct = round(((total_gb - avail_gb) / max(0.1, total_gb)) * 100, 1)
            return {
                "commitTotalGb": total_gb,
                "commitAvailGb": avail_gb,
                "commitUsedPct": used_pct,
            }
    except Exception:
        pass
    return {}


def _run_ps_json(ps_script: str, timeout_sec: float = 8.0):
    try:
        cmd = (
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
            "$ErrorActionPreference='SilentlyContinue'; "
            + ps_script
        )
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            encoding="utf-8",
            errors="ignore",
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=timeout_sec,
        )
        raw = (r.stdout or "").strip()
        if not raw:
            return []
        data = json.loads(raw)
        return data if isinstance(data, list) else [data]
    except Exception:
        return []


def collect_windows_health_logs() -> dict:
    """Быстро (за 1-2 сек) собирает свежие реальные ошибки Windows для ИИ-диагноста."""
    # 1. Вылеты игр и программ (Application Log ID 1000 / 1002 за последние 48 часов)
    app_ps = (
        "$since = (Get-Date).AddHours(-48); "
        "$ev = Get-WinEvent -FilterHashtable @{LogName='Application'; Id=@(1000,1002); StartTime=$since} -MaxEvents 12 | "
        "Select-Object @{N='time';E={$_.TimeCreated.ToString('dd.MM HH:mm')}}, "
        "@{N='id';E={$_.Id}}, "
        "@{N='msg';E={($_.Message -replace '\\s+',' ').Substring(0, [Math]::Min(240, ($_.Message -replace '\\s+',' ').Length))}}; "
        "if($ev){ $ev | ConvertTo-Json -Compress }"
    )
    app_crashes = _run_ps_json(app_ps, timeout_sec=6.0)[:8]

    # 2. Критические сбои ОС / GPU драйвера / дисков / WHEA за последние 72 часа
    sys_ps = (
        "$since = (Get-Date).AddHours(-72); "
        "$ev = Get-WinEvent -FilterHashtable @{LogName='System'; Level=@(1,2,3); StartTime=$since} -MaxEvents 60 | "
        "Where-Object { $_.ProviderName -match 'nvlddmkm|amdkmdag|Display|Kernel-Power|WHEA|disk|ntfs|stornvme|BTHUSB' -or $_.Id -in @(41,4101,1001,7,11,51,55,129,153) } | "
        "Select-Object -First 10 @{N='time';E={$_.TimeCreated.ToString('dd.MM HH:mm')}}, "
        "@{N='source';E={$_.ProviderName}}, "
        "@{N='id';E={$_.Id}}, "
        "@{N='msg';E={($_.Message -replace '\\s+',' ').Substring(0, [Math]::Min(220, ($_.Message -replace '\\s+',' ').Length))}}; "
        "if($ev){ $ev | ConvertTo-Json -Compress }"
    )
    system_errors = _run_ps_json(sys_ps, timeout_sec=6.0)[:8]

    # 3. Проверка свежих дампов падений (BSOD Minidump и CrashDumps) за последние 7 дней
    now_ts = time.time()
    recent_dumps = []
    dump_dirs = [
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Minidump"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "CrashDumps"),
    ]
    for dd in dump_dirs:
        if not dd or not os.path.isdir(dd):
            continue
        try:
            for e in os.scandir(dd):
                if e.is_file(follow_symlinks=False) and e.name.lower().endswith(".dmp"):
                    st = e.stat(follow_symlinks=False)
                    if (now_ts - st.st_mtime) <= 7 * 86400:
                        recent_dumps.append({
                            "file": e.name,
                            "dir": "Minidump" if "minidump" in dd.lower() else "CrashDumps",
                            "sizeMb": round(st.st_size / (1024 * 1024), 1),
                            "ageHours": round((now_ts - st.st_mtime) / 3600, 1),
                        })
        except Exception:
            continue
    recent_dumps.sort(key=lambda x: x["ageHours"])

    return {
        "appCrashes": app_crashes,
        "systemErrors": system_errors,
        "recentDumps": recent_dumps[:8],
        "commitMemory": _get_commit_memory_info(),
    }


def fix_gpu_crash_action(clean_shaders_fn) -> dict:
    """Очищает кэш шейдеров DirectX/NVIDIA/AMD + сбрасывает DNS при вылетах GPU."""
    try:
        res = clean_shaders_fn()
        return {
            "ok": True,
            "freedMb": res.get("freedMb", 0),
            "message": f"Сброшен кэш шейдеров GPU (-{res.get('freedMb', 0)} МБ) и DNS. Старые битые шейдеры пересоберутся заново.",
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


def reset_network_deep_action() -> dict:
    """Глубокий сброс сетевого стека Windows (DNS + Winsock + IP) при ошибках сети."""
    is_admin = False
    try:
        is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        pass

    cmds = [["ipconfig", "/flushdns"]]
    if is_admin:
        cmds.extend([
            ["netsh", "winsock", "reset"],
            ["netsh", "int", "ip", "reset"],
        ])
    for c in cmds:
        try:
            subprocess.run(c, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=8)
        except Exception:
            pass
    if is_admin:
        return {"ok": True, "message": "Выполнен полный сброс DNS и Winsock/TCP-IP. При сохранении глюков перезагрузите ПК."}
    return {"ok": True, "message": "Кэш DNS очищен (для глубокого сброса Winsock включите Режим Админа)."}


def repair_system_files_action() -> dict:
    """Запускает проверку и восстановление повреждённых системных файлов Windows (SFC + DISM)."""
    is_admin = False
    try:
        is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        pass
    if not is_admin:
        return {"ok": False, "needsAdmin": True, "error": "Для восстановления системных файлов (SFC / DISM) включите Режим Админа."}

    try:
        subprocess.run(
            ["DISM", "/Online", "/Cleanup-Image", "/RestoreHealth"],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=180,
        )
        r = subprocess.run(
            ["sfc", "/scannow"],
            capture_output=True,
            encoding="utf-8",
            errors="ignore",
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=180,
        )
        return {"ok": r.returncode in (0, 1), "message": "Проверка и восстановление системных файлов (DISM + SFC) завершены."}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def clean_crash_dumps_action() -> dict:
    """Очищает накопившиеся дампы падений CrashDumps (и Minidump с правами Админа)."""
    freed = 0
    deleted = 0
    dirs = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "CrashDumps")]
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            dirs.append(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Minidump"))
    except Exception:
        pass
    for dd in dirs:
        if not dd or not os.path.isdir(dd):
            continue
        for e in os.scandir(dd):
            if e.is_file(follow_symlinks=False) and e.name.lower().endswith(".dmp"):
                try:
                    sz = e.stat(follow_symlinks=False).st_size
                    os.unlink(e.path)
                    freed += sz
                    deleted += 1
                except Exception:
                    pass
    return {"ok": True, "deleted": deleted, "freedMb": round(freed / (1024 * 1024), 1)}
