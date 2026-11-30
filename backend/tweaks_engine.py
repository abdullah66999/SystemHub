# -*- coding: utf-8 -*-
"""
Безопасный движок системных твиков Windows 10/11 (лучшее из winutil, optimizerDuck и Winhance).
Ключевой принцип безопасности:
  - Читает реальное текущее состояние каждого твика из реестра/служб
  - Перед изменением сохраняет оригинальные значения в tweaks-backup.json
  - Позволяет в один клик откатить как отдельный твик, так и все сделанные изменения
"""

import json
import os
import subprocess
import winreg

HIVES = {
    "HKCU": winreg.HKEY_CURRENT_USER,
    "HKLM": winreg.HKEY_LOCAL_MACHINE,
}

# Каталог проверенных твиков (без деструктивных изменений ядра)
TWEAKS_CATALOG = [
    # === ИГРЫ И ПРОИЗВОДИТЕЛЬНОСТЬ ===
    {
        "id": "game_mode",
        "category": "gaming",
        "title": "Игровой режим Windows",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Приоритизирует ресурсы CPU и фоновых потоков под активную игру, отключает лишние обновления во время катки.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\GameBar", "name": "AllowAutoGameMode", "valType": "dword", "on": 1, "off": 0},
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\GameBar", "name": "AutoGameModeEnabled", "valType": "dword", "on": 1, "off": 0},
        ],
    },
    {
        "id": "disable_game_dvr",
        "category": "gaming",
        "title": "Отключить фоновую запись Game DVR",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Выключает скрытую запись повторов Xbox Game Bar, снижая задержку ввода и повышая стабильность FPS (1% Low).",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"System\GameConfigStore", "name": "GameDVR_Enabled", "valType": "dword", "on": 0, "off": 1},
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "name": "AppCaptureEnabled", "valType": "dword", "on": 0, "off": 1},
        ],
    },
    {
        "id": "disable_fse",
        "category": "gaming",
        "title": "Отключить полноэкранные оптимизации",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Заставляет игры работать в честном полноэкранном режиме без лишнего композитора DWM, уменьшая инпут-лаг.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"System\GameConfigStore", "name": "GameDVR_FSEBehaviorMode", "valType": "dword", "on": 2, "off": 0},
            {"type": "reg", "hive": "HKCU", "path": r"System\GameConfigStore", "name": "GameDVR_HonorUserFSEBehaviorMode", "valType": "dword", "on": 1, "off": 0},
        ],
    },
    {
        "id": "raw_mouse",
        "category": "gaming",
        "title": "Отключить акселерацию мыши Windows",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Фиксирует линейную передачу 1:1 (MouseSpeed=0), чтобы сенса в шутерах всегда оставалась одинаковой.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Control Panel\Mouse", "name": "MouseSpeed", "valType": "sz", "on": "0", "off": "1"},
            {"type": "reg", "hive": "HKCU", "path": r"Control Panel\Mouse", "name": "MouseThreshold1", "valType": "sz", "on": "0", "off": "6"},
            {"type": "reg", "hive": "HKCU", "path": r"Control Panel\Mouse", "name": "MouseThreshold2", "valType": "sz", "on": "0", "off": "10"},
        ],
    },
    {
        "id": "hags",
        "category": "gaming",
        "title": "Аппаратное планирование GPU (HAGS)",
        "risk": "moderate",
        "requiresAdmin": True,
        "tip": "Переносит управление видеопамятью и очередью кадров на саму видеокарту (полезно для RTX/RX серий и DLSS 3). Требуется перезагрузка.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "name": "HwSchMode", "valType": "dword", "on": 2, "off": 1},
        ],
    },
    {
        "id": "ultimate_power",
        "category": "gaming",
        "title": "Схема питания «Максимальная производительность»",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Активирует скрытый план электропитания Windows без агрессивного паркования ядер процессора (для ПК).",
        "steps": [
            {"type": "power", "guid_high": "e9a42b02-d5df-448d-aa00-03f14749eb61", "guid_balanced": "381b4222-f694-41f0-9685-ff5bb260df2e"},
        ],
    },
    {
        "id": "disable_audio_ducking",
        "category": "gaming",
        "title": "Не снижать громкость игр при микрофоне (-80% фикс)",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Выставляет в настройках «Связь» Windows режим «Действие не требуется», чтобы при включении микрофона в CS и других играх звук не падал на 80%.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Multimedia\Audio", "name": "UserDuckingPreference", "valType": "dword", "on": 3, "off": 1},
        ],
    },
    {
        "id": "mmcss_games",
        "category": "gaming",
        "title": "Макс. приоритет CPU и GPU для игр (MMCSS)",
        "risk": "moderate",
        "requiresAdmin": True,
        "tip": "Повышает приоритет видеокарты и планировщика потоков в задачах Games (GPU Priority=8, Priority=6, SystemResponsiveness=0).",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile", "name": "SystemResponsiveness", "valType": "dword", "on": 0, "off": 20},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games", "name": "GPU Priority", "valType": "dword", "on": 8, "off": 2},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games", "name": "Priority", "valType": "dword", "on": 6, "off": 2},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games", "name": "Scheduling Category", "valType": "sz", "on": "High", "off": "Medium"},
        ],
    },
    {
        "id": "disable_net_throttling",
        "category": "gaming",
        "title": "Отключить сетевой троттлинг Windows",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Убирает системное ограничение скорости обработки сетевых пакетов (NetworkThrottlingIndex = FFFFFFFF) для более стабильного пинга в онлайн-шутерах.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile", "name": "NetworkThrottlingIndex", "valType": "dword", "on": 0xFFFFFFFF, "off": 10},
        ],
    },
    {
        "id": "disable_power_throttling",
        "category": "gaming",
        "title": "Отключить троттлинг питания ядер (Power Throttling)",
        "risk": "moderate",
        "requiresAdmin": True,
        "tip": "Запрещает Windows переводить потоки активных программ в энергосберегающий режим (актуально для стабильного 1% Low FPS).",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling", "name": "PowerThrottlingOff", "valType": "dword", "on": 1, "off": 0},
        ],
    },
    # === ПРИВАТНОСТЬ И ТЕЛЕМЕТРИЯ (из winutil) ===
    {
        "id": "disable_telemetry",
        "category": "privacy",
        "title": "Отключить телеметрию и рекламу",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Выключает сбор диагностических отчётов Microsoft, рекламный ID и персонализированные советы (служба DiagTrack).",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "name": "Enabled", "valType": "dword", "on": 0, "off": 1},
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Windows\CurrentVersion\Privacy", "name": "TailoredExperiencesWithDiagnosticDataEnabled", "valType": "dword", "on": 0, "off": 1},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\DataCollection", "name": "AllowTelemetry", "valType": "dword", "on": 0, "off": 1},
            {"type": "service", "name": "DiagTrack", "on": "disabled", "off": "auto"},
        ],
    },
    {
        "id": "disable_consumer",
        "category": "privacy",
        "title": "Запретить скрытую установку рекламных приложений",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Отключает автоматическую подгрузку игр и рекламных плиток Microsoft из Store (Consumer Features).",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Windows\CloudContent", "name": "DisableWindowsConsumerFeatures", "valType": "dword", "on": 1, "off": None},
        ],
    },
    {
        "id": "disable_location",
        "category": "privacy",
        "title": "Отключить геолокацию системы",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Запрещает приложениям и службам Windows фоновое отслеживание местоположения (служба lfsvc).",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location", "name": "Value", "valType": "sz", "on": "Deny", "off": "Allow"},
            {"type": "service", "name": "lfsvc", "on": "disabled", "off": "demand"},
        ],
    },
    {
        "id": "disable_activity",
        "category": "privacy",
        "title": "Отключить журнал активности и отслеживание",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Не сохраняет историю запусков и открытых файлов для отправки в облако Microsoft.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Windows\System", "name": "PublishUserActivities", "valType": "dword", "on": 0, "off": 1},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Windows\System", "name": "UploadUserActivities", "valType": "dword", "on": 0, "off": 1},
        ],
    },
    # === ИНТЕРФЕЙС WINDOWS 11 (из winutil / optimizerDuck) ===
    {
        "id": "classic_context_menu",
        "category": "ui",
        "title": "Классическое меню ПКМ в Windows 11",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Возвращает полное удобное меню правой кнопки мыши без лишнего клика по «Показать дополнительные параметры».",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\InprocServer32", "name": "", "valType": "sz", "on": "", "off": None},
        ],
    },
    {
        "id": "end_task_taskbar",
        "category": "ui",
        "title": "Кнопка «Завершить задачу» на панели задач",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Добавляет пункт быстрого закрытия зависшего окна прямо в меню правого клика по его иконке на панели задач.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced\TaskbarDeveloperSettings", "name": "TaskbarEndTask", "valType": "dword", "on": 1, "off": 0},
        ],
    },
    {
        "id": "disable_bing_search",
        "category": "ui",
        "title": "Убрать веб-поиск Bing из меню «Пуск»",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Поиск в «Пуске» ищет только файлы и программы на ПК без тормозов и рекламы из интернета.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Windows\CurrentVersion\Search", "name": "BingSearchEnabled", "valType": "dword", "on": 0, "off": 1},
            {"type": "reg", "hive": "HKCU", "path": r"Software\Policies\Microsoft\Windows\Explorer", "name": "DisableSearchBoxSuggestions", "valType": "dword", "on": 1, "off": 0},
        ],
    },
    {
        "id": "show_extensions",
        "category": "ui",
        "title": "Показывать расширения файлов в Проводнике",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Всегда видно точный тип файла (.exe, .png, .bat) — удобно и защищает от маскировки.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "name": "HideFileExt", "valType": "dword", "on": 0, "off": 1},
        ],
    },
    {
        "id": "clipboard_history",
        "category": "ui",
        "title": "История буфера обмена (Win + V)",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Позволяет вставлять не только последнюю скопированную строку или картинку, но и предыдущие по Win + V.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Clipboard", "name": "EnableClipboardHistory", "valType": "dword", "on": 1, "off": 0},
        ],
    },
    {
        "id": "disable_widgets",
        "category": "ui",
        "title": "Скрыть виджеты панели задач",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Убирает левую кнопку погоды/новостей с панели задач и снижает фоновую загрузку WebView2.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "name": "TaskbarDa", "valType": "dword", "on": 0, "off": 1},
        ],
    },
    # === СИСТЕМА И ФОН ===
    {
        "id": "disable_bg_apps",
        "category": "system",
        "title": "Запретить фоновую работу Store-приложений",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Не даёт встроенным приложениям Microsoft просыпаться и тратить RAM/CPU в фоне, когда вы их закрыли.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications", "name": "GlobalUserDisabled", "valType": "dword", "on": 1, "off": 0},
        ],
    },
    {
        "id": "disable_delivery_opt",
        "category": "system",
        "title": "Отключить P2P-раздачу обновлений Windows",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Запрещает Windows использовать ваш интернет-канал для раздачи файлов обновлений на другие ПК.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Microsoft\Windows\CurrentVersion\DeliveryOptimization\Config", "name": "DODownloadMode", "valType": "dword", "on": 0, "off": 1},
        ],
    },
    {
        "id": "disable_search_index",
        "category": "system",
        "title": "Отключить индексирование дисков (WSearch)",
        "risk": "moderate",
        "requiresAdmin": True,
        "tip": "Снижает фоновые операции записи/чтения на SSD. Обычный поиск по имени файлов продолжает работать.",
        "steps": [
            {"type": "service", "name": "WSearch", "on": "disabled", "off": "auto"},
        ],
    },
]


class TweaksEngine:
    def __init__(self, data_dir: str):
        self._backup_path = os.path.join(data_dir, "tweaks-backup.json")
        self._backups = self._load_backups()

    def _load_backups(self) -> dict:
        if os.path.exists(self._backup_path):
            try:
                with open(self._backup_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {}

    def _save_backups(self):
        try:
            with open(self._backup_path, "w", encoding="utf-8") as f:
                json.dump(self._backups, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    @staticmethod
    def _read_reg(hive_name: str, path: str, name: str):
        root = HIVES.get(hive_name)
        try:
            with winreg.OpenKey(root, path, 0, winreg.KEY_READ) as k:
                val, rtype = winreg.QueryValueEx(k, name)
                return True, val, rtype
        except FileNotFoundError:
            return False, None, None
        except Exception:
            return False, None, None

    @staticmethod
    def _write_reg(hive_name: str, path: str, name: str, val_type: str, value):
        root = HIVES.get(hive_name)
        if value is None:
            # Удаляем ключ или значение, если так задано для отката
            if name == "":
                try:
                    winreg.DeleteKey(root, path)
                    parent = path.rsplit("\\", 1)[0]
                    if parent.endswith("InprocServer32") is False and "{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}" in path:
                        try:
                            winreg.DeleteKey(root, path.rsplit("\\", 1)[0])
                        except Exception:
                            pass
                except FileNotFoundError:
                    pass
                return
            try:
                with winreg.OpenKey(root, path, 0, winreg.KEY_SET_VALUE) as k:
                    winreg.DeleteValue(k, name)
            except FileNotFoundError:
                pass
            return

        rtype = winreg.REG_DWORD if val_type == "dword" else winreg.REG_SZ
        with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, name, 0, rtype, value)

    @staticmethod
    def _read_service_start(svc_name: str) -> str:
        # Start in HKLM\SYSTEM\CurrentControlSet\Services\<svc>: 2=auto, 3=demand, 4=disabled
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                rf"SYSTEM\CurrentControlSet\Services\{svc_name}",
                0,
                winreg.KEY_READ,
            ) as k:
                val, _ = winreg.QueryValueEx(k, "Start")
                return {2: "auto", 3: "demand", 4: "disabled"}.get(int(val), "demand")
        except Exception:
            return "demand"

    @staticmethod
    def _set_service_start(svc_name: str, mode: str):
        sc_mode = {"auto": "auto", "demand": "demand", "disabled": "disabled"}.get(mode, "demand")
        res = subprocess.run(
            ["sc", "config", svc_name, "start=", sc_mode],
            capture_output=True,
            encoding="cp866",
            errors="ignore",
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=6,
        )
        if res.returncode != 0:
            raise PermissionError(res.stderr or res.stdout or "sc failed")
        if sc_mode == "disabled":
            subprocess.run(["sc", "stop", svc_name], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=6)
        elif sc_mode == "auto":
            subprocess.run(["sc", "start", svc_name], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=6)

    @staticmethod
    def _get_active_power_guid() -> str:
        try:
            res = subprocess.run(
                ["powercfg", "/getactivescheme"],
                capture_output=True,
                encoding="cp866",
                errors="ignore",
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=4,
            )
            return (res.stdout or "").lower()
        except Exception:
            return ""

    def _is_tweak_active(self, tweak: dict) -> bool:
        steps = tweak.get("steps", [])
        if not steps:
            return False
        s0 = steps[0]
        if s0["type"] == "reg":
            exists, val, _ = self._read_reg(s0["hive"], s0["path"], s0["name"])
            target = s0["on"]
            if target == "" and s0["name"] == "":
                return exists
            return exists and str(val) == str(target)
        if s0["type"] == "service":
            return self._read_service_start(s0["name"]) == s0["on"]
        if s0["type"] == "power":
            return s0["guid_high"] in self._get_active_power_guid()
        return False

    def list_tweaks(self) -> list:
        out = []
        for t in TWEAKS_CATALOG:
            out.append({
                "id": t["id"],
                "category": t["category"],
                "title": t["title"],
                "risk": t["risk"],
                "requiresAdmin": t["requiresAdmin"],
                "tip": t["tip"],
                "enabled": self._is_tweak_active(t),
                "hasBackup": t["id"] in self._backups,
            })
        return out

    def apply_tweak(self, tweak_id: str, enable: bool) -> dict:
        tweak = next((t for t in TWEAKS_CATALOG if t["id"] == tweak_id), None)
        if not tweak:
            return {"ok": False, "error": "Твик не найден"}

        # Перед первым изменением сохраняем точный бэкап оригинальных значений
        if enable and tweak_id not in self._backups:
            snap = []
            for st in tweak["steps"]:
                if st["type"] == "reg":
                    ex, val, _ = self._read_reg(st["hive"], st["path"], st["name"])
                    snap.append({"type": "reg", "hive": st["hive"], "path": st["path"], "name": st["name"], "valType": st["valType"], "existed": ex, "value": val})
                elif st["type"] == "service":
                    snap.append({"type": "service", "name": st["name"], "mode": self._read_service_start(st["name"])})
                elif st["type"] == "power":
                    snap.append({"type": "power", "guid": st["guid_balanced"]})
            self._backups[tweak_id] = snap
            self._save_backups()

        try:
            if not enable and tweak_id in self._backups:
                # Откатываем точно к оригинальным сохранённым значениям
                for b in self._backups[tweak_id]:
                    if b["type"] == "reg":
                        self._write_reg(b["hive"], b["path"], b["name"], b["valType"], b["value"] if b["existed"] else None)
                    elif b["type"] == "service":
                        self._set_service_start(b["name"], b["mode"])
                    elif b["type"] == "power":
                        subprocess.run(["powercfg", "/setactive", b["guid"]], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
                del self._backups[tweak_id]
                self._save_backups()
                return {"ok": True, "reverted": True}

            for st in tweak["steps"]:
                if st["type"] == "reg":
                    val = st["on"] if enable else st["off"]
                    self._write_reg(st["hive"], st["path"], st["name"], st["valType"], val)
                elif st["type"] == "service":
                    self._set_service_start(st["name"], st["on"] if enable else st["off"])
                elif st["type"] == "power":
                    if enable:
                        subprocess.run(["powercfg", "-duplicatescheme", st["guid_high"]], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
                        subprocess.run(["powercfg", "/setactive", st["guid_high"]], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
                    else:
                        subprocess.run(["powercfg", "/setactive", st["guid_balanced"]], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)

            return {"ok": True}
        except PermissionError:
            return {"ok": False, "needsAdmin": True, "error": "Для системного твика нужны права администратора"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def revert_all(self) -> dict:
        reverted = 0
        errors = []
        for tid in list(self._backups.keys()):
            r = self.apply_tweak(tid, False)
            if r.get("ok"):
                reverted += 1
            else:
                errors.append(r.get("error"))
        return {"ok": len(errors) == 0, "reverted": reverted, "needsAdmin": any(e and "администратор" in e for e in errors)}

    @staticmethod
    def create_restore_point() -> dict:
        ps = (
            'Enable-ComputerRestore -Drive "$env:SystemDrive"; '
            'Checkpoint-Computer -Description "SystemHub Backup" -RestorePointType "MODIFY_SETTINGS"'
        )
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                capture_output=True,
                encoding="utf-8",
                errors="ignore",
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=35,
            )
            if res.returncode == 0:
                return {"ok": True}
            err = (res.stderr or res.stdout or "").strip()
            if "Access" in err or "privilege" in err.lower() or "администратор" in err.lower():
                return {"ok": False, "needsAdmin": True, "error": "Для создания точки восстановления нужны права администратора"}
            return {"ok": False, "error": err or "Не удалось создать точку восстановления"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
