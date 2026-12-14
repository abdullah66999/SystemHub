# -*- coding: utf-8 -*-
"""
Быстрый анализатор места на диске и безопасный чистильщик игровых и системных кэшей для SystemHub.
Никогда не удаляет сохранения игр, личные файлы, логины и настройки Steam/Discord/Telegram.
"""

from concurrent.futures import ThreadPoolExecutor
import ctypes
from ctypes import wintypes
import os
import shutil
import time
import winreg

CATEGORIES_META = [
    {
        "id": "gpu_shaders",
        "name": "Кэш шейдеров видеокарты",
        "desc": "Старые скомпилированные шейдеры DirectX, NVIDIA и AMD (пересоберутся заново для актуальных драйверов)",
        "safe": True,
    },
    {
        "id": "steam_cache",
        "name": "Кэш браузера и магазина Steam",
        "desc": "Временные картинки, страницы магазина Steam и httpcache (игры, конфиги и аккаунт не трогаются)",
        "safe": True,
    },
    {
        "id": "social_cache",
        "name": "Кэш Discord и Telegram",
        "desc": "Локальный кэш медиафайлов и старых превью в Discord и Telegram Desktop",
        "safe": True,
    },
    {
        "id": "browser_cache",
        "name": "Кэш браузеров",
        "desc": "Файловый кэш сайтов Chrome, Edge, Яндекс Браузера и Opera (пароли, история и вкладки сохраняются)",
        "safe": True,
    },
    {
        "id": "win_temp",
        "name": "Временные файлы Windows и краш-дампы",
        "desc": "Папки %TEMP%, Windows\\Temp, отчёты CrashDumps и старые файлы кэша обновлений Windows",
        "safe": True,
    },
]


def _get_steam_root() -> str:
    candidates = [
        r"C:\Program Files (x86)\Steam",
        r"C:\Program Files\Steam",
    ]
    for hive, sub in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"), (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
        try:
            with winreg.OpenKey(hive, sub, 0, winreg.KEY_READ) as k:
                val, _ = winreg.QueryValueEx(k, "SteamPath")
                if val:
                    candidates.insert(0, str(val).replace("/", "\\"))
        except Exception:
            pass
    for c in candidates:
        if c and os.path.isdir(c):
            return c
    return ""


def _category_paths(cat_id: str) -> list:
    local_app = os.environ.get("LOCALAPPDATA", "")
    app_data = os.environ.get("APPDATA", "")
    win_root = os.environ.get("SystemRoot", r"C:\Windows")

    if cat_id == "gpu_shaders":
        return [
            os.path.join(local_app, "D3DSCache"),
            os.path.join(local_app, "NVIDIA", "DXCache"),
            os.path.join(local_app, "NVIDIA", "GLCache"),
            os.path.join(local_app, "AMD", "DxCache"),
            os.path.join(local_app, "AMD", "GLCache"),
        ]

    if cat_id == "steam_cache":
        paths = [
            os.path.join(local_app, "Steam", "htmlcache"),
        ]
        steam_root = _get_steam_root()
        if steam_root:
            paths.extend([
                os.path.join(steam_root, "appcache", "httpcache"),
                os.path.join(steam_root, "depotcache"),
                os.path.join(steam_root, "logs"),
            ])
        return paths

    if cat_id == "social_cache":
        return [
            os.path.join(app_data, "discord", "Cache"),
            os.path.join(app_data, "discord", "Code Cache"),
            os.path.join(app_data, "discord", "GPUCache"),
            os.path.join(app_data, "Telegram Desktop", "tdata", "user_data", "cache"),
        ]

    if cat_id == "browser_cache":
        return [
            os.path.join(local_app, "Google", "Chrome", "User Data", "Default", "Cache"),
            os.path.join(local_app, "Google", "Chrome", "User Data", "Default", "Code Cache"),
            os.path.join(local_app, "Microsoft", "Edge", "User Data", "Default", "Cache"),
            os.path.join(local_app, "Microsoft", "Edge", "User Data", "Default", "Code Cache"),
            os.path.join(local_app, "Yandex", "YandexBrowser", "User Data", "Default", "Cache"),
            os.path.join(local_app, "Opera Software", "Opera Stable", "Cache"),
        ]

    if cat_id == "win_temp":
        return [
            os.environ.get("TEMP") or "",
            os.environ.get("TMP") or "",
            os.path.join(local_app, "CrashDumps"),
            os.path.join(win_root, "Temp"),
            os.path.join(win_root, "SoftwareDistribution", "Download"),
        ]
    return []


def _dir_size_fast(root_path: str, max_depth: int = 7, deadline: float = None, skip_names: set = None) -> tuple:
    """Возвращает (bytes, file_count) для папки с жёстким ограничением по времени, чтобы UI не зависал."""
    total_bytes = 0
    file_count = 0
    if not root_path or not os.path.isdir(root_path):
        return 0, 0
    stack = [(root_path, 0)]
    ops = 0
    while stack:
        cur, depth = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    ops += 1
                    if deadline and (ops & 255) == 0 and time.perf_counter() > deadline:
                        return total_bytes, file_count
                    try:
                        if entry.is_file(follow_symlinks=False):
                            total_bytes += entry.stat(follow_symlinks=False).st_size
                            file_count += 1
                        elif entry.is_dir(follow_symlinks=False) and depth < max_depth:
                            if skip_names and entry.name.lower() in skip_names:
                                continue
                            stack.append((entry.path, depth + 1))
                    except Exception:
                        continue
        except Exception:
            continue
    return total_bytes, file_count


def _unique_existing_dirs(raw_paths: list) -> list:
    seen = set()
    out = []
    for p in raw_paths:
        if not p or not os.path.isdir(p):
            continue
        norm = os.path.normcase(os.path.abspath(p))
        if norm not in seen:
            seen.add(norm)
            out.append(p)
    return out


def scan_junk_categories() -> list:
    results = []
    for meta in CATEGORIES_META:
        dirs = _unique_existing_dirs(_category_paths(meta["id"]))
        total_b = 0
        total_files = 0
        deadline = time.perf_counter() + 1.5
        for d in dirs:
            b, cnt = _dir_size_fast(d, max_depth=8, deadline=deadline)
            total_b += b
            total_files += cnt
        results.append({
            **meta,
            "sizeMb": round(total_b / (1024 * 1024), 1),
            "sizeBytes": total_b,
            "fileCount": total_files,
            "pathsCount": len(dirs),
        })
    return results


def clean_junk_categories(cat_ids: list) -> dict:
    freed_bytes = 0
    deleted_items = 0
    for cid in (cat_ids or []):
        dirs = _unique_existing_dirs(_category_paths(cid))
        for folder in dirs:
            try:
                for entry in os.scandir(folder):
                    try:
                        if entry.is_file(follow_symlinks=False):
                            sz = entry.stat(follow_symlinks=False).st_size
                            os.unlink(entry.path)
                            freed_bytes += sz
                            deleted_items += 1
                        elif entry.is_dir(follow_symlinks=False):
                            sz, _ = _dir_size_fast(entry.path, max_depth=8, deadline=time.perf_counter() + 1.0)
                            shutil.rmtree(entry.path, ignore_errors=False)
                            freed_bytes += sz
                            deleted_items += 1
                    except Exception:
                        continue
            except Exception:
                continue

    return {
        "ok": True,
        "freedMb": round(freed_bytes / (1024 * 1024), 1),
        "deletedCount": deleted_items,
    }


def analyze_disk_space(drive: str = "C:") -> dict:
    """Анализирует самые тяжёлые папки на диске (~1.5-2.5 сек за счёт параллельного обхода и лимитов)."""
    clean_drive = (drive or "C:").strip().rstrip("\\/")
    if len(clean_drive) == 1:
        clean_drive += ":"
    root_dir = clean_drive + "\\"
    if not os.path.isdir(root_dir):
        return {"ok": False, "drive": clean_drive, "items": [], "error": "Диск не найден"}

    targets = []
    steam_root = _get_steam_root()
    steam_apps_common = os.path.join(steam_root, "steamapps", "common") if steam_root and steam_root.upper().startswith(clean_drive.upper()) else ""
    if not steam_apps_common:
        for alt in (os.path.join(root_dir, "SteamLibrary", "steamapps", "common"), os.path.join(root_dir, "Games")):
            if os.path.isdir(alt):
                steam_apps_common = alt
                break

    if steam_apps_common and os.path.isdir(steam_apps_common):
        try:
            for e in os.scandir(steam_apps_common):
                if e.is_dir(follow_symlinks=False):
                    targets.append({"label": f"Игра · {e.name}", "path": e.path, "kind": "game", "budget": 0.9})
        except Exception:
            pass

    user_home = os.path.expanduser("~")
    if user_home.upper().startswith(clean_drive.upper()):
        for sub, label in (
            ("Downloads", "Загрузки (Downloads)"),
            ("Desktop", "Рабочий стол"),
            ("Documents", "Документы"),
            ("Videos", "Видео / Записи"),
        ):
            p = os.path.join(user_home, sub)
            if os.path.isdir(p):
                targets.append({"label": label, "path": p, "kind": "user", "budget": 0.7})

        # Дробим AppData\Local и Roaming по папкам программ — это в 10 раз быстрее и информативнее!
        for ap_sub, prefix in ((r"AppData\Local", "AppData\\Local"), (r"AppData\Roaming", "AppData\\Roaming")):
            ap_dir = os.path.join(user_home, ap_sub)
            if os.path.isdir(ap_dir):
                try:
                    for e in os.scandir(ap_dir):
                        if e.is_dir(follow_symlinks=False):
                            targets.append({"label": f"{prefix}\\{e.name}", "path": e.path, "kind": "user", "budget": 0.45})
                except Exception:
                    pass

    skip_top = {"$recycle.bin", "system volume information", "recovery", "perflogs", "users", "windows"}
    try:
        for e in os.scandir(root_dir):
            if not e.is_dir(follow_symlinks=False):
                continue
            low = e.name.lower()
            if low in skip_top:
                continue
            targets.append({"label": e.name, "path": e.path, "kind": "system" if "program" in low else "folder", "budget": 0.85})
    except Exception:
        pass

    # Убираем дубли путей
    unique_targets = []
    seen_paths = set()
    for t in targets:
        norm = os.path.normcase(os.path.abspath(t["path"]))
        if norm not in seen_paths:
            seen_paths.add(norm)
            unique_targets.append(t)

    def _measure_one(t: dict):
        b, _ = _dir_size_fast(t["path"], max_depth=6, deadline=time.perf_counter() + t.get("budget", 0.7))
        gb = round(b / (1024 ** 3), 2)
        if gb >= 0.1:
            return {"label": t["label"], "path": t["path"], "kind": t["kind"], "sizeGb": gb, "sizeBytes": b}
        return None

    measured = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for res in pool.map(_measure_one, unique_targets):
            if res:
                measured.append(res)

    measured.sort(key=lambda x: x["sizeBytes"], reverse=True)
    top = measured[:14]
    max_b = top[0]["sizeBytes"] if top else 1
    for item in top:
        item["sharePct"] = round((item["sizeBytes"] / max_b) * 100)
    return {"ok": True, "drive": clean_drive, "items": top}


def find_large_files(drive: str = "C:", min_mb: int = 300) -> dict:
    """Находит самые тяжёлые пользовательские/игровые файлы (>= min_mb МБ) для быстрой разгрузки SSD."""
    clean_drive = (drive or "C:").strip().rstrip("\\/")
    if len(clean_drive) == 1:
        clean_drive += ":"
    root_dir = clean_drive + "\\"
    if not os.path.isdir(root_dir):
        return {"ok": False, "drive": clean_drive, "files": [], "error": "Диск не найден"}

    min_bytes = max(50, int(min_mb)) * 1024 * 1024
    skip_dirs = {
        "windows", "winsxs", "$recycle.bin", "system volume information",
        "recovery", "perflogs", "program files", "program files (x86)",
        "programdata", "node_modules", ".git", "__pycache__",
    }
    scan_roots = []
    user_home = os.path.expanduser("~")
    if user_home.upper().startswith(clean_drive.upper()):
        for sub in ("Downloads", "Desktop", "Documents", "Videos", "Music", r"AppData\Local\Temp"):
            p = os.path.join(user_home, sub)
            if os.path.isdir(p):
                scan_roots.append(p)
    try:
        for e in os.scandir(root_dir):
            if e.is_dir(follow_symlinks=False) and e.name.lower() not in skip_dirs and e.name.lower() != "users":
                scan_roots.append(e.path)
            elif e.is_file(follow_symlinks=False):
                pass
    except Exception:
        pass

    results = []
    deadline = time.perf_counter() + 4.0

    def _scan_dir(path_str: str, depth: int):
        if time.perf_counter() > deadline or depth > 5:
            return
        try:
            with os.scandir(path_str) as it:
                for entry in it:
                    if time.perf_counter() > deadline:
                        return
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if entry.name.lower() not in skip_dirs:
                                _scan_dir(entry.path, depth + 1)
                        elif entry.is_file(follow_symlinks=False):
                            sz = entry.stat(follow_symlinks=False).st_size
                            if sz >= min_bytes:
                                results.append({
                                    "name": entry.name,
                                    "path": entry.path,
                                    "sizeMb": round(sz / (1024 * 1024), 1),
                                    "sizeGb": round(sz / (1024 ** 3), 2),
                                    "sizeBytes": sz,
                                })
                    except Exception:
                        continue
        except Exception:
            pass

    for sr in scan_roots:
        if time.perf_counter() > deadline:
            break
        _scan_dir(sr, 0)

    # Убираем дубли путей, сортируем по размеру
    seen = set()
    uniq = []
    for f in sorted(results, key=lambda x: x["sizeBytes"], reverse=True):
        norm = os.path.normcase(f["path"])
        if norm not in seen:
            seen.add(norm)
            uniq.append(f)
    return {"ok": True, "drive": clean_drive, "minMb": min_mb, "files": uniq[:25]}


def send_to_recycle_bin(target_path: str) -> dict:
    """Безопасно перемещает файл в Корзину Windows через нативный SHFileOperationW (можно восстановить)."""
    clean_p = os.path.abspath(str(target_path or "").strip())
    if not clean_p or not os.path.exists(clean_p):
        return {"ok": False, "error": "Файл не найден"}
    # Жёсткая защита системных путей от случайного удаления
    low = clean_p.lower()
    if "\\windows\\" in low or "\\program files" in low or len(clean_p) <= 4:
        return {"ok": False, "error": "Защищённый системный путь"}

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_uint16),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 3
    FOF_SILENT = 0x0004
    FOF_NOCONFIRMATION = 0x0010
    FOF_ALLOWUNDO = 0x0040
    op = SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    op.pFrom = clean_p + "\0\0"
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT
    try:
        rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if rc == 0 and not op.fAnyOperationsAborted:
            return {"ok": True, "path": clean_p}
        return {"ok": False, "error": f"Не удалось переместить в корзину (код {rc})"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
