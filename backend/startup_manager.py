# -*- coding: utf-8 -*-
r"""
Менеджер автозагрузки Windows:
  - Читает HKCU / HKLM ветки Run + RunOnce + Startup папку
  - Корректно читает и переключает статус через StartupApproved\Run (как Диспетчер задач Windows!)
"""

import os
import re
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
                        # Первый байт: чётное (0x02 / 0x00) = включено, нечётное (0x03 / 0x07) = отключено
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
                        })
                        i += 1
                    except OSError:
                        break
        except Exception:
            continue

    # Папка автозагрузки пользователя
    startup_dir = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
    approved_folder = _read_approved_map(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder",
    )
    if os.path.isdir(startup_dir):
        for fn in os.listdir(startup_dir):
            if fn.lower() == "desktop.ini":
                continue
            full = os.path.join(startup_dir, fn)
            if not os.path.isfile(full):
                continue
            enabled = approved_folder.get(fn, True)
            items.append({
                "id": f"FOLDER:{fn}",
                "scope": "FOLDER",
                "scopeLabel": "Папка автозагрузки",
                "name": os.path.splitext(fn)[0],
                "command": full,
                "exe": fn,
                "enabled": bool(enabled),
                "requiresAdmin": False,
                "canToggle": True,
            })

    items.sort(key=lambda x: (not x["enabled"], x["name"].lower()))
    return items


def toggle_startup_item(item_id: str, enable: bool) -> dict:
    if ":" not in (item_id or ""):
        return {"ok": False, "error": "Неверный ID"}
    scope, name = item_id.split(":", 1)

    if scope == "FOLDER":
        # Папка автозагрузки использует StartupApproved\StartupFolder по имени файла + расширение
        startup_dir = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
        target_fn = None
        if os.path.isdir(startup_dir):
            for fn in os.listdir(startup_dir):
                if fn == name or os.path.splitext(fn)[0] == name:
                    target_fn = fn
                    break
        if not target_fn:
            return {"ok": False, "error": "Файл не найден"}
        root = winreg.HKEY_CURRENT_USER
        approved_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder"
        val_name = target_fn
    else:
        match = next((loc for loc in RUN_LOCATIONS if loc[0] == scope), None)
        if not match:
            return {"ok": False, "error": "Неизвестная ветка"}
        _, root, _, approved_path, _ = match
        val_name = name

    # Официальный формат Windows 10/11 StartupApproved (12 байт)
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

    if scope == "FOLDER":
        startup_dir = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
        for fn in os.listdir(startup_dir):
            if fn == name:
                try:
                    os.unlink(os.path.join(startup_dir, fn))
                    return {"ok": True}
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
