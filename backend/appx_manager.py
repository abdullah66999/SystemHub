# -*- coding: utf-8 -*-
"""
Менеджер встроенных приложений Windows (Appx Debloat из winutil + Windows AI).
Показывает только безопасные к удалению встроенные пакеты Microsoft и ИИ-модули.
"""

import ctypes
import json
import os
import re
import shlex
import shutil
import subprocess
import winreg

BLOAT_CATALOG = [
    {"id": "Microsoft.Copilot", "name": "Copilot", "category": "ai", "desc": "Встроенный ИИ-помощник Microsoft в панели задач"},
    {"id": "MicrosoftWindows.Client.AIX", "name": "Компоненты Windows AI (AIX)", "category": "ai", "desc": "Фоновый модуль Windows AI / Click to Do"},
    {"id": "Microsoft.Windows.Ai.Copilot.Provider", "name": "ИИ-провайдер Copilot", "category": "ai", "desc": "Вспомогательный сервис подгрузки нейросетей Windows"},
    {"id": "Microsoft.BingNews", "name": "Новости Bing", "category": "ai", "desc": "Лента новостей и виджеты MSN"},
    {"id": "Microsoft.BingWeather", "name": "Погода Bing", "category": "ai", "desc": "Стандартный информер погоды Windows"},
    {"id": "Microsoft.BingSearch", "name": "Веб-поиск Bing", "category": "ai", "desc": "Модуль онлайн-поиска для меню Пуск"},
    {"id": "Microsoft.MicrosoftOfficeHub", "name": "Microsoft 365 (Office Hub)", "category": "ai", "desc": "Рекламный центр подписки Microsoft 365"},
    {"id": "Microsoft.StartExperiencesApp", "name": "Start Experiences", "category": "ai", "desc": "Дополнительные карточки и рекомендации меню Пуск"},
    {"id": "Microsoft.YourPhone", "name": "Связь с телефоном", "category": "ai", "desc": "Синхронизация уведомлений и звонков с Android/iOS"},
    {"id": "MicrosoftWindows.CrossDevice", "name": "Кросс-устройства", "category": "ai", "desc": "Фоновая служба обмена с мобильными устройствами"},

    {"id": "Microsoft.MicrosoftSolitaireCollection", "name": "Пасьянс Solitaire", "category": "xbox", "desc": "Встроенный сборник карточных игр с рекламой"},
    {"id": "Microsoft.GamingApp", "name": "Приложение Xbox", "category": "xbox", "desc": "Лаунчер Xbox / PC Game Pass (не удаляй, если пользуешься Game Pass)"},
    {"id": "Microsoft.XboxGamingOverlay", "name": "Xbox Game Bar", "category": "xbox", "desc": "Оверлей записи и чата Xbox по Win+G (часто ест FPS)"},
    {"id": "Microsoft.XboxSpeechToTextOverlay", "name": "Xbox Диктовка", "category": "xbox", "desc": "Оверлей преобразования речи Xbox"},

    {"id": "Clipchamp.Clipchamp", "name": "Clipchamp", "category": "apps", "desc": "Облачный видеоредактор Microsoft"},
    {"id": "MSTeams", "name": "Microsoft Teams", "category": "apps", "desc": "Корпоративный клиент звонков и чатов"},
    {"id": "Microsoft.OutlookForWindows", "name": "Новый Outlook", "category": "apps", "desc": "Почтовый клиент Windows (WebView)"},
    {"id": "Microsoft.WindowsFeedbackHub", "name": "Центр отзывов", "category": "apps", "desc": "Отправка телеметрии и отзывов в Microsoft"},
    {"id": "Microsoft.GetHelp", "name": "Техническая поддержка", "category": "apps", "desc": "Встроенный мастер справки Windows"},
    {"id": "MicrosoftCorporationII.QuickAssist", "name": "Быстрая помощь", "category": "apps", "desc": "Удалённый помощник Microsoft"},
    {"id": "Microsoft.Windows.DevHome", "name": "Dev Home", "category": "apps", "desc": "Панель разработчика от Microsoft"},
    {"id": "Microsoft.PowerAutomateDesktop", "name": "Power Automate", "category": "apps", "desc": "Фоновый планировщик сценариев Microsoft"},
    {"id": "Microsoft.Todos", "name": "Microsoft To Do", "category": "apps", "desc": "Облачный список дел Microsoft"},
    {"id": "Microsoft.ZuneMusic", "name": "Медиаплеер", "category": "apps", "desc": "Стандартный плеер музыки и видео"},
    {"id": "Microsoft.ZuneVideo", "name": "Кино и ТВ", "category": "apps", "desc": "Плеер фильмов из Microsoft Store"},
    {"id": "Microsoft.WindowsSoundRecorder", "name": "Звукозапись", "category": "apps", "desc": "Стандартный диктофон"},
    {"id": "Microsoft.MicrosoftStickyNotes", "name": "Записки", "category": "apps", "desc": "Стикеры на рабочий стол"},
    {"id": "Microsoft.WindowsMaps", "name": "Карты Windows", "category": "apps", "desc": "Оффлайн карты Microsoft"},
]


def _get_installed_appx_set() -> set:
    installed_names = set()
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Get-AppxPackage | Select-Object -ExpandProperty Name | ConvertTo-Json -Compress"],
            capture_output=True,
            encoding="utf-8",
            errors="ignore",
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=12,
        )
        raw = (res.stdout or "").strip()
        if raw:
            parsed = json.loads(raw)
            if isinstance(parsed, str):
                installed_names.add(parsed.lower())
            elif isinstance(parsed, list):
                for x in parsed:
                    if isinstance(x, str):
                        installed_names.add(x.lower())
    except Exception:
        pass
    return installed_names


def list_bloat_apps() -> list:
    installed_names = _get_installed_appx_set()
    result = []
    for item in BLOAT_CATALOG:
        result.append({
            **item,
            "installed": item["id"].lower() in installed_names,
        })
    result.sort(key=lambda x: (not x["installed"], x["name"].lower()))
    return result


def remove_appx_packages(package_ids: list) -> dict:
    clean_ids = [p.strip() for p in (package_ids or []) if p and all(c.isalnum() or c in "._-" for c in p)]
    if not clean_ids:
        return {"ok": False, "error": "Нет выбранных приложений"}

    before = _get_installed_appx_set()
    admin_flag = False
    try:
        admin_flag = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        pass

    failed = []
    for pid in clean_ids:
        all_users = " -AllUsers" if admin_flag else ""
        ps = (
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
            f"Get-AppxPackage -Name '{pid}'{all_users} | Remove-AppxPackage{all_users} -ErrorAction Stop"
        )
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                encoding="utf-8",
                errors="ignore",
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=25,
            )
            if r.returncode != 0:
                failed.append(pid)
        except Exception:
            failed.append(pid)

    after = _get_installed_appx_set()
    actually_removed = sum(1 for pid in clean_ids if pid.lower() in before and pid.lower() not in after)
    if actually_removed == 0 and failed:
        return {
            "ok": False,
            "removed": 0,
            "needsAdmin": not admin_flag,
            "error": "Windows защитила пакет от удаления — попробуйте в Режиме Админа" if not admin_flag else "Не удалось удалить защищённый системный пакет",
        }
    return {"ok": True, "removed": actually_removed, "failed": failed}


# Курируемый набор популярных и проверенных программ для быстрого старта через WinGet (в духе WinUtil)
WINGET_CATALOG = [
    {"id": "Valve.Steam", "name": "Steam", "category": "gaming", "desc": "Игровая платформа, мастерская и игры"},
    {"id": "Discord.Discord", "name": "Discord", "category": "social", "desc": "Голосовой чат и сообщества для игр"},
    {"id": "OBSProject.OBSStudio", "name": "OBS Studio", "category": "media", "desc": "Запись геймплея без просадок и стриминг"},
    {"id": "7zip.7zip", "name": "7-Zip", "category": "tools", "desc": "Лёгкий быстрый архиватор без рекламы"},
    {"id": "VideoLAN.VLC", "name": "VLC Media Player", "category": "media", "desc": "Всеядный видеоплеер без кодеков"},
    {"id": "Google.Chrome", "name": "Google Chrome", "category": "browser", "desc": "Популярный быстрый браузер"},
    {"id": "voidtools.Everything", "name": "Everything Search", "category": "tools", "desc": "Мгновенный поиск любого файла на ПК"},
    {"id": "ShareX.ShareX", "name": "ShareX", "category": "tools", "desc": "Продвинутые скриншоты и запись GIF"},
    {"id": "Microsoft.VisualStudioCode", "name": "VS Code", "category": "dev", "desc": "Редактор кода для разработчиков"},
    {"id": "qBittorrent.qBittorrent", "name": "qBittorrent", "category": "tools", "desc": "Чистый торрент-клиент без рекламы"},
]


def list_installed_programs() -> list:
    """Читает классические программы Windows из реестра Uninstall для чистого удаления."""
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    items = {}
    for hive, sub_path in roots:
        try:
            with winreg.OpenKey(hive, sub_path, 0, winreg.KEY_READ) as root:
                count = winreg.QueryInfoKey(root)[0]
                for i in range(count):
                    try:
                        key_name = winreg.EnumKey(root, i)
                        with winreg.OpenKey(root, key_name, 0, winreg.KEY_READ) as k:
                            def _q(val_name, default=""):
                                try:
                                    v, _ = winreg.QueryValueEx(k, val_name)
                                    return v
                                except Exception:
                                    return default

                            if int(_q("SystemComponent", 0) or 0) == 1:
                                continue
                            name = str(_q("DisplayName", "")).strip()
                            if not name or name.startswith("KB") and len(name) < 14:
                                continue
                            if _q("ParentKeyName"):
                                continue
                            uninst = str(_q("QuietUninstallString") or _q("UninstallString") or "").strip()
                            if not uninst:
                                continue
                            pub = str(_q("Publisher", "")).strip()
                            ver = str(_q("DisplayVersion", "")).strip()
                            sz_kb = int(_q("EstimatedSize", 0) or 0)
                            norm_key = name.lower()
                            if norm_key not in items:
                                items[norm_key] = {
                                    "id": key_name,
                                    "name": name,
                                    "publisher": pub or "Сторонний издатель",
                                    "version": ver,
                                    "sizeMb": round(sz_kb / 1024, 1) if sz_kb > 0 else None,
                                    "uninstallString": uninst,
                                    "installLocation": str(_q("InstallLocation", "")).strip(),
                                }
                    except Exception:
                        continue
        except Exception:
            continue
    res = list(items.values())
    res.sort(key=lambda x: x["name"].lower())
    return res


def uninstall_program_and_clean(program: dict) -> dict:
    """Запускает штатный деинсталлятор программы и затем находит/чистит остаточный кэш в AppData."""
    uninst = str((program or {}).get("uninstallString") or "").strip()
    name = str((program or {}).get("name") or "").strip()
    if not uninst:
        return {"ok": False, "error": "У программы не указана команда удаления"}

    try:
        # MsiExec-команды или прямые exe-деинсталляторы запускаем безопасно
        proc = subprocess.Popen(uninst, shell=False if uninst.startswith('"') else True)
        try:
            proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            pass
    except Exception:
        try:
            parts = shlex.split(uninst, posix=False)
            p = subprocess.Popen(parts)
            p.wait(timeout=180)
        except Exception as e:
            return {"ok": False, "error": f"Не удалось запустить деинсталлятор: {e}"}

    # Ищем безопасные остаточные папки кэша в AppData только по точному чистому имени (минимум 4 символа)
    cleaned_mb = 0.0
    clean_token = re.sub(r"[^a-zA-Z0-9а-яА-Я _-]", "", name).strip()
    if len(clean_token) >= 5 and clean_token.lower() not in ("microsoft", "windows", "python", "steam", "nvidia", "google", "systemhub", "devicehub"):
        for env_k in ("LOCALAPPDATA", "APPDATA"):
            base = os.environ.get(env_k, "")
            if not base:
                continue
            cand = os.path.join(base, clean_token)
            if os.path.isdir(cand):
                try:
                    b = sum(os.path.getsize(os.path.join(r, fn)) for r, _, fs in os.walk(cand) for fn in fs)
                    shutil.rmtree(cand, ignore_errors=True)
                    cleaned_mb += b / (1024 * 1024)
                except Exception:
                    pass
    return {"ok": True, "name": name, "leftoversMb": round(cleaned_mb, 1)}


def list_winget_catalog() -> dict:
    has_winget = shutil.which("winget") is not None
    return {"ok": True, "available": has_winget, "items": WINGET_CATALOG}


def install_winget_app(pkg_id: str) -> dict:
    clean_id = (pkg_id or "").strip()
    if not clean_id or not any(x["id"] == clean_id for x in WINGET_CATALOG):
        return {"ok": False, "error": "Неизвестный пакет каталога"}
    if shutil.which("winget") is None:
        return {"ok": False, "error": "WinGet не установлен в этой версии Windows (обновите App Installer в Microsoft Store)"}
    try:
        r = subprocess.run(
            [
                "winget", "install", "--id", clean_id, "-e", "--silent",
                "--accept-package-agreements", "--accept-source-agreements",
            ],
            capture_output=True,
            encoding="utf-8",
            errors="ignore",
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=240,
        )
        if r.returncode == 0 or "already installed" in (r.stdout or "").lower() or "уже установлен" in (r.stdout or "").lower():
            return {"ok": True, "id": clean_id}
        return {"ok": False, "error": (r.stderr or r.stdout or f"Код ошибки WinGet {r.returncode}")[:200]}
    except Exception as e:
        return {"ok": False, "error": str(e)}
