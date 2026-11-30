# -*- coding: utf-8 -*-
"""
Менеджер встроенных приложений Windows (Appx Debloat из winutil).
Показывает только безопасные к удалению встроенные пакеты Microsoft/рекламные утилиты
(критически важные системные компоненты Store / Terminal / Defender скрыты).
"""

import json
import subprocess

BLOAT_CATALOG = [
    {"id": "Microsoft.Copilot", "name": "Copilot", "category": "ai", "desc": "Встроенный ИИ-помощник Microsoft в панели задач"},
    {"id": "Microsoft.BingNews", "name": "Новости Bing", "category": "ai", "desc": "Лента новостей и виджеты MSN"},
    {"id": "Microsoft.BingWeather", "name": "Погода Bing", "category": "ai", "desc": "Стандартный информер погоды Windows"},
    {"id": "Microsoft.BingSearch", "name": "Веб-поиск Bing", "category": "ai", "desc": "Модуль онлайн-поиска для меню Пуск"},
    {"id": "Microsoft.MicrosoftOfficeHub", "name": "Microsoft 365 (Office Hub)", "category": "ai", "desc": "Рекламный центр подписки Microsoft 365"},
    {"id": "Microsoft.StartExperiencesApp", "name": "Start Experiences", "category": "ai", "desc": "Дополнительные карточки меню Пуск"},
    {"id": "Microsoft.YourPhone", "name": "Связь с телефоном", "category": "ai", "desc": "Синхронизация уведомлений и звонков с Android/iOS"},
    {"id": "MicrosoftWindows.CrossDevice", "name": "Кросс-устройства", "category": "ai", "desc": "Фоновая служба обмена с мобильными устройствами"},

    {"id": "Microsoft.MicrosoftSolitaireCollection", "name": "Пасьянс Solitaire", "category": "xbox", "desc": "Встроенный сборник карточных игр с рекламой"},
    {"id": "Microsoft.GamingApp", "name": "Приложение Xbox", "category": "xbox", "desc": "Лаунчер Xbox / PC Game Pass (не удаляй, если пользуешься Game Pass)"},
    {"id": "Microsoft.XboxGamingOverlay", "name": "Xbox Game Bar", "category": "xbox", "desc": "Оверлей записи и чата Xbox по Win+G"},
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


def list_bloat_apps() -> list:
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

    removed = 0
    for pid in clean_ids:
        ps = f"Get-AppxPackage -Name '{pid}' | Remove-AppxPackage -ErrorAction SilentlyContinue"
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                encoding="utf-8",
                errors="ignore",
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=20,
            )
            if r.returncode == 0:
                removed += 1
        except Exception:
            continue
    return {"ok": True, "removed": removed}
