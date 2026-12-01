# -*- coding: utf-8 -*-
r"""
Менеджер автозагрузки Windows:
  - Читает HKCU / HKLM ветки Run + папки автозагрузки (пользовательскую и общую)
  - Переключает статус реестра и папок через официальный ключ StartupApproved (как Диспетчер задач)
  - Сканирует скрытые сторонние задачи в Планировщике задач (Task Scheduler) и позволяет их отключать
"""

import json
import os
import re
import subprocess
import time
import winreg

RUN_LOCATIONS = [
    ("HKCU", winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run", "Пользователь"),
    ("HKLM", winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run", "Система (ПК)"),
    ("HKLM32", winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run32", "Система (x86)"),
]

_TASKS_CACHE = []
_TASKS_CACHE_TS = 0.0


def _read_approved_map(root, approved_path: str) -> tuple:
    """Читает StartupApproved без учёта регистра имён (Windows реестр регистронезависим)."""
    states = {}
    orig_names = {}
    try:
        with winreg.OpenKey(root, approved_path, 0, winreg.KEY_READ) as k:
            i = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(k, i)
                    if isinstance(val, (bytes, bytearray)) and len(val) >= 1:
                        # Первый байт: чётное = включено, нечётное = отключено
                        low = name.lower()
                        states[low] = (val[0] % 2 == 0)
                        orig_names[low] = name
                    i += 1
                except OSError:
                    break
    except Exception:
        pass
    return states, orig_names


def _clean_command_path(cmd: str) -> str:
    s = (cmd or "").strip()
    if s.startswith('"'):
        m = re.match(r'^"([^"]+)"', s)
        return m.group(1) if m else s
    return s.split(" ")[0]


def _list_scheduled_startup_tasks() -> list:
    """Читает сторонние автозадачи из Планировщика задач (без системных задач Windows)."""
    ps = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
        "Get-ScheduledTask -ErrorAction SilentlyContinue | "
        "Where-Object { $_.TaskPath -eq '\\' -or ($_.TaskPath -notlike '\\Microsoft\\*' -and $_.TaskPath -notlike '\\SoftLanding\\*') } | "
        "ForEach-Object { $act = ($_.Actions | Select-Object -First 1); "
        "[PSCustomObject]@{ name=$_.TaskName; path=$_.TaskPath; state=[string]$_.State; exe=[string]$act.Execute } } | "
        "ConvertTo-Json -Compress"
    )
    items = []
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
            capture_output=True,
            encoding="utf-8",
            errors="ignore",
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=6,
        )
        raw = (res.stdout or "").strip()
        if not raw:
            return items
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        for t in data:
            tname = (t.get("name") or "").strip()
            tpath = (t.get("path") or "\\").strip()
            exe_full = (t.get("exe") or "").strip()
            if not tname:
                continue
            state_low = (t.get("state") or "").lower()
            items.append({
                "id": f"TASK:{tpath}|{tname}",
                "scope": "TASK",
                "scopeLabel": "Планировщик",
                "name": tname,
                "command": exe_full or f"{tpath}{tname}",
                "exe": os.path.basename(_clean_command_path(exe_full)) or "task",
                "enabled": state_low != "disabled",
                "requiresAdmin": True,
                "canToggle": True,
                "canDelete": False,
            })
    except Exception:
        pass
    return items


def list_startup_items(refresh_tasks: bool = True) -> list:
    global _TASKS_CACHE, _TASKS_CACHE_TS
    items = []
    for scope, root, run_path, approved_path, scope_label in RUN_LOCATIONS:
        approved, _ = _read_approved_map(root, approved_path)
        try:
            with winreg.OpenKey(root, run_path, 0, winreg.KEY_READ) as k:
                i = 0
                while True:
                    try:
                        name, cmd, _ = winreg.EnumValue(k, i)
                        enabled = approved.get(name.lower(), True)
                        exe_path = _clean_command_path(str(cmd))
                        items.append({
                            "id": f"{scope}:{name}",
                            "scope": scope,
                            "scopeLabel": scope_label,
                            "name": name,
                            "command": str(cmd),
                            "exe": os.path.basename(exe_path) or name,
                            "enabled": bool(enabled),
                            "requiresAdmin": scope.startswith("HKLM"),
                            "canToggle": True,
                            "canDelete": True,
                        })
                        i += 1
                    except OSError:
                        break
        except Exception:
            continue

    # Папка автозагрузки текущего пользователя и общая для всех
    folders = [
        ("FOLDER", os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup"),
         winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder", "Папка автозагрузки", False),
        ("FOLDER_ALL", os.path.join(os.environ.get("ALLUSERSPROFILE", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs\Startup"),
         winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder", "Общая папка", True),
    ]
    for fscope, startup_dir, root_hive, appr_path, slabel, req_admin in folders:
        approved_folder, _ = _read_approved_map(root_hive, appr_path)
        if os.path.isdir(startup_dir):
            for fn in os.listdir(startup_dir):
                if fn.lower() == "desktop.ini":
                    continue
                full = os.path.join(startup_dir, fn)
                if not os.path.isfile(full):
                    continue
                enabled = approved_folder.get(fn.lower(), True)
                items.append({
                    "id": f"{fscope}:{fn}",
                    "scope": fscope,
                    "scopeLabel": slabel,
                    "name": os.path.splitext(fn)[0],
                    "command": full,
                    "exe": fn,
                    "enabled": bool(enabled),
                    "requiresAdmin": req_admin,
                    "canToggle": True,
                    "canDelete": True,
                })

    now = time.monotonic()
    if refresh_tasks or not _TASKS_CACHE or (now - _TASKS_CACHE_TS) > 15.0:
        _TASKS_CACHE = _list_scheduled_startup_tasks()
        _TASKS_CACHE_TS = now
    items.extend(_TASKS_CACHE)
    items.sort(key=lambda x: (not x["enabled"], x["name"].lower()))
    return items


def _decode_console(raw: bytes) -> str:
    if not raw:
        return ""
    for enc in ("utf-8", "cp866", "cp1251"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="ignore")


def toggle_startup_item(item_id: str, enable: bool) -> dict:
    global _TASKS_CACHE_TS
    if ":" not in (item_id or ""):
        return {"ok": False, "id": item_id, "error": "Неверный ID"}
    scope, name = item_id.split(":", 1)

    if scope == "TASK":
        if "|" not in name:
            return {"ok": False, "id": item_id, "error": "Неверный ID задачи"}
        tpath, tname = name.split("|", 1)
        full_tn = (tpath if tpath.endswith("\\") else tpath + "\\") + tname
        flag = "/ENABLE" if enable else "/DISABLE"
        # 1. Быстрый нативный schtasks (~60 мс вместо 1.8 с PowerShell)
        try:
            r_sch = subprocess.run(
                ["schtasks.exe", "/Change", "/TN", full_tn, flag],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=6,
            )
            if r_sch.returncode == 0:
                _TASKS_CACHE_TS = 0.0
                return {"ok": True, "id": item_id, "enabled": enable}
        except Exception:
            pass

        # 2. Фолбэк через PowerShell ScheduledTasks (если имя/путь нестандартные)
        safe_path = tpath.replace("'", "''")
        safe_name = tname.replace("'", "''")
        cmdlet = "Enable-ScheduledTask" if enable else "Disable-ScheduledTask"
        ps = f"[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; {cmdlet} -TaskPath '{safe_path}' -TaskName '{safe_name}' -ErrorAction Stop | Out-Null"
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=8,
            )
            if res.returncode != 0:
                err_txt = (_decode_console(res.stderr) + " " + _decode_console(res.stdout)).strip()
                low = err_txt.lower()
                if any(w in low for w in ("access", "permission", "denied", "отказано", "администратор")):
                    return {"ok": False, "id": item_id, "needsAdmin": True, "error": "Для управления этой задачей планировщика нужны права администратора"}
                return {"ok": False, "id": item_id, "error": err_txt[:180] or "Windows заблокировала изменение этой задачи"}
            _TASKS_CACHE_TS = 0.0
            return {"ok": True, "id": item_id, "enabled": enable}
        except Exception as e:
            return {"ok": False, "id": item_id, "error": str(e)}

    if scope in ("FOLDER", "FOLDER_ALL"):
        base_dir = os.environ.get("APPDATA", "") if scope == "FOLDER" else os.environ.get("ALLUSERSPROFILE", r"C:\ProgramData")
        startup_dir = os.path.join(base_dir, r"Microsoft\Windows\Start Menu\Programs\Startup")
        target_fn = None
        if os.path.isdir(startup_dir):
            for fn in os.listdir(startup_dir):
                if fn.lower() == name.lower() or os.path.splitext(fn)[0].lower() == name.lower():
                    target_fn = fn
                    break
        if not target_fn:
            return {"ok": False, "id": item_id, "error": "Файл не найден"}
        root = winreg.HKEY_CURRENT_USER if scope == "FOLDER" else winreg.HKEY_LOCAL_MACHINE
        approved_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder"
        val_name = target_fn
    else:
        match = next((loc for loc in RUN_LOCATIONS if loc[0] == scope), None)
        if not match:
            return {"ok": False, "id": item_id, "error": "Неизвестная ветка"}
        _, root, _, approved_path, _ = match
        val_name = name

    # Сохраняем точный регистр существующей записи в StartupApproved, если она уже была
    _, orig_names = _read_approved_map(root, approved_path)
    target_val_name = orig_names.get(val_name.lower(), val_name)
    blob = bytes([0x02 if enable else 0x03, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    try:
        with winreg.CreateKeyEx(root, approved_path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, target_val_name, 0, winreg.REG_BINARY, blob)
        return {"ok": True, "id": item_id, "enabled": enable}
    except PermissionError:
        return {"ok": False, "id": item_id, "needsAdmin": True, "error": "Нужны права администратора для системного элемента"}
    except Exception as e:
        return {"ok": False, "id": item_id, "error": str(e)}


def delete_startup_item(item_id: str) -> dict:
    if ":" not in (item_id or ""):
        return {"ok": False, "error": "Неверный ID"}
    scope, name = item_id.split(":", 1)

    if scope == "TASK":
        return {"ok": False, "error": "Задачи планировщика безопаснее отключать тумблером"}

    if scope in ("FOLDER", "FOLDER_ALL"):
        base_dir = os.environ.get("APPDATA", "") if scope == "FOLDER" else os.environ.get("ALLUSERSPROFILE", r"C:\ProgramData")
        startup_dir = os.path.join(base_dir, r"Microsoft\Windows\Start Menu\Programs\Startup")
        for fn in os.listdir(startup_dir):
            if fn == name:
                try:
                    os.unlink(os.path.join(startup_dir, fn))
                    return {"ok": True}
                except PermissionError:
                    return {"ok": False, "needsAdmin": True, "error": "Нужны права администратора"}
                except Exception as e:
                    return {"ok": False, "error": str(e)}
        return {"ok": False, "error": "Файл не найден"}

    match = next((loc for loc in RUN_LOCATIONS if loc[0] == scope), None)
    if not match:
        return {"ok": False, "error": "Неизвестная ветка"}
    _, root, run_path, _, _ = match
    try:
        with winreg.OpenKey(root, run_path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
        return {"ok": True}
    except PermissionError:
        return {"ok": False, "needsAdmin": True, "error": "Нужны права администратора"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
