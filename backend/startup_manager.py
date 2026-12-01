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
import winreg

RUN_LOCATIONS = [
    ("HKCU", winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run", "Пользователь"),
    ("HKLM", winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run", "Система (ПК)"),
    ("HKLM32", winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run32", "Система (x86)"),
]


def _read_approved_map(root, approved_path: str) -> dict:
    res = {}
    try:
        with winreg.OpenKey(root, approved_path, 0, winreg.KEY_READ) as k:
            i = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(k, i)
                    if isinstance(val, (bytes, bytearray)) and len(val) >= 1:
                        # Первый байт: чётное = включено, нечётное = отключено
                        res[name] = (val[0] % 2 == 0)
                    i += 1
                except OSError:
                    break
    except Exception:
        pass
    return res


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


def list_startup_items() -> list:
    items = []
    for scope, root, run_path, approved_path, scope_label in RUN_LOCATIONS:
        approved = _read_approved_map(root, approved_path)
        try:
            with winreg.OpenKey(root, run_path, 0, winreg.KEY_READ) as k:
                i = 0
                while True:
                    try:
                        name, cmd, _ = winreg.EnumValue(k, i)
                        enabled = approved.get(name, True)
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
        approved_folder = _read_approved_map(root_hive, appr_path)
        if os.path.isdir(startup_dir):
            for fn in os.listdir(startup_dir):
                if fn.lower() == "desktop.ini":
                    continue
                full = os.path.join(startup_dir, fn)
                if not os.path.isfile(full):
                    continue
                enabled = approved_folder.get(fn, True)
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

    items.extend(_list_scheduled_startup_tasks())
    items.sort(key=lambda x: (not x["enabled"], x["name"].lower()))
    return items


def toggle_startup_item(item_id: str, enable: bool) -> dict:
    if ":" not in (item_id or ""):
        return {"ok": False, "error": "Неверный ID"}
    scope, name = item_id.split(":", 1)

    if scope == "TASK":
        if "|" not in name:
            return {"ok": False, "error": "Неверный ID задачи"}
        tpath, tname = name.split("|", 1)
        safe_path = tpath.replace("'", "''")
        safe_name = tname.replace("'", "''")
        cmdlet = "Enable-ScheduledTask" if enable else "Disable-ScheduledTask"
        ps = f"[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; {cmdlet} -TaskPath '{safe_path}' -TaskName '{safe_name}' -ErrorAction Stop | Out-Null"
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                capture_output=True,
                encoding="utf-8",
                errors="ignore",
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=8,
            )
            if res.returncode != 0:
                err = (res.stderr or res.stdout or "").lower()
                if "access" in err or "permission" in err or "отказано" in err:
                    return {"ok": False, "needsAdmin": True, "error": "Для управления задачей планировщика нужны права администратора"}
                return {"ok": False, "error": res.stderr or res.stdout or "Не удалось изменить задачу"}
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    if scope in ("FOLDER", "FOLDER_ALL"):
        base_dir = os.environ.get("APPDATA", "") if scope == "FOLDER" else os.environ.get("ALLUSERSPROFILE", r"C:\ProgramData")
        startup_dir = os.path.join(base_dir, r"Microsoft\Windows\Start Menu\Programs\Startup")
        target_fn = None
        if os.path.isdir(startup_dir):
            for fn in os.listdir(startup_dir):
                if fn == name or os.path.splitext(fn)[0] == name:
                    target_fn = fn
                    break
        if not target_fn:
            return {"ok": False, "error": "Файл не найден"}
        root = winreg.HKEY_CURRENT_USER if scope == "FOLDER" else winreg.HKEY_LOCAL_MACHINE
        approved_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder"
        val_name = target_fn
    else:
        match = next((loc for loc in RUN_LOCATIONS if loc[0] == scope), None)
        if not match:
            return {"ok": False, "error": "Неизвестная ветка"}
        _, root, _, approved_path, _ = match
        val_name = name

    blob = bytes([0x02 if enable else 0x03, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    try:
        with winreg.CreateKeyEx(root, approved_path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, val_name, 0, winreg.REG_BINARY, blob)
        return {"ok": True}
    except PermissionError:
        return {"ok": False, "needsAdmin": True, "error": "Нужны права администратора для системного элемента"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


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
