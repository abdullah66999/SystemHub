# -*- coding: utf-8 -*-
"""
Безопасный движок системных твиков Windows 10/11 (winutil + optimizerDuck + Winhance + Anti-AI).
Ключевые особенности:
  - Читает реальное текущее состояние каждого твика из реестра / служб / PowerShell / WinAPI
  - Перед изменением сохраняет оригинальные значения в tweaks-backup.json
  - Поддерживает как классические схемы питания (S3), так и Windows 11 Modern Standby (S0 Overlay)
  - Применяет настройки мыши (raw_mouse) мгновенно без перезагрузки через SystemParametersInfoW
"""

import ctypes
import json
import os
import re
import subprocess
import threading
import time
import uuid
import winreg

HIVES = {
    "HKCU": winreg.HKEY_CURRENT_USER,
    "HKLM": winreg.HKEY_LOCAL_MACHINE,
}

# Стандартные GUID планов питания и Windows 11 S0 Power Overlay
GUID_BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
GUID_ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
GUID_HIGH_PERF = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
GUID_OVERLAY_BEST_PERF = "ded574b5-45a0-4f42-8737-46345c09c238"
GUID_OVERLAY_ZERO = "00000000-0000-0000-0000-000000000000"

GUID_SUB_USB = "2a737441-1930-4402-8d77-b2bebba308a3"
GUID_USB_SUSPEND = "48e6b7a6-50f5-4782-a5d4-53bb8f07e226"
GUID_SUB_PROC = "54533251-82be-4824-96c1-47b60b740d00"
GUID_PROC_MIN = "893dee8e-2bef-41e0-89c6-b55d0929964c"
GUID_CORE_PARKING_MIN = "0cc5b647-c1df-4637-891a-dec35c318583"


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _to_win_guid(u_str: str) -> _GUID:
    return _GUID.from_buffer_copy(uuid.UUID(u_str).bytes_le)


def _init_powrprof():
    lib = getattr(ctypes, "windll", None) and getattr(ctypes.windll, "powrprof", None)
    if not lib:
        return None
    try:
        lib.PowerGetActualOverlayScheme.argtypes = [ctypes.POINTER(_GUID)]
        lib.PowerGetActualOverlayScheme.restype = ctypes.c_uint32
        lib.PowerSetActiveOverlayScheme.argtypes = [ctypes.POINTER(_GUID)]
        lib.PowerSetActiveOverlayScheme.restype = ctypes.c_uint32
        return lib
    except Exception:
        return None


_POWRPROF = _init_powrprof()


def _decode_out(raw: bytes) -> str:
    if not raw:
        return ""
    for enc in ("utf-8", "cp866", "cp1251"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="ignore")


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
        "tip": "Фиксирует линейную передачу 1:1 (MouseSpeed=0) и применяет настройку мгновенно без перезагрузки ПК.",
        "steps": [
            {"type": "reg", "hive": "HKCU", "path": r"Control Panel\Mouse", "name": "MouseSpeed", "valType": "sz", "on": "0", "off": "1"},
            {"type": "reg", "hive": "HKCU", "path": r"Control Panel\Mouse", "name": "MouseThreshold1", "valType": "sz", "on": "0", "off": "6"},
            {"type": "reg", "hive": "HKCU", "path": r"Control Panel\Mouse", "name": "MouseThreshold2", "valType": "sz", "on": "0", "off": "10"},
            {"type": "mouse_spi"},
        ],
    },
    {
        "id": "ultimate_power",
        "category": "gaming",
        "title": "Режим питания «Максимальная производительность»",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Активирует схему Ultimate Performance (или штатный режим максимальной производительности Windows 11 на ноутбуках/Modern Standby S0).",
        "steps": [
            {"type": "power"},
        ],
    },
    {
        "id": "cpu_min_100",
        "category": "gaming",
        "title": "Не снижать минимальную частоту CPU от сети (100%)",
        "risk": "moderate",
        "requiresAdmin": False,
        "tip": "Выставляет минимальное состояние процессора (PROCTHROTTLEMIN) на 100% от розетки, убирая микрофризы при резких перестрелках.",
        "steps": [
            {"type": "power_param", "sub": GUID_SUB_PROC, "setting": GUID_PROC_MIN, "on": 100, "off": 80, "dc": False},
        ],
    },
    {
        "id": "disable_usb_suspend",
        "category": "gaming",
        "title": "Анти-сон USB (мышь, гарнитура, USB Wi-Fi)",
        "risk": "safe",
        "requiresAdmin": False,
        "tip": "Отключает выборочное отключение USB-портов (USB Selective Suspend), чтобы беспроводная мышь, наушники и адаптеры никогда не засыпали на миллисекунды.",
        "steps": [
            {"type": "power_param", "sub": GUID_SUB_USB, "setting": GUID_USB_SUSPEND, "on": 0, "off": 1, "dc": True},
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
    {
        "id": "global_timer_win11",
        "category": "gaming",
        "title": "Глобальный таймер 0.5 мс для CS2 (Win 11 фикс)",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Включает GlobalTimerResolutionRequests=1 в ядре Windows 11, чтобы таймер 0.5 мс реально действовал на cs2.exe и снижал фреймтайм-джиттер (нужна перезагрузка).",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SYSTEM\CurrentControlSet\Control\Session Manager\kernel", "name": "GlobalTimerResolutionRequests", "valType": "dword", "on": 1, "off": None},
        ],
    },
    {
        "id": "disable_mpo",
        "category": "gaming",
        "title": "Отключить Windows MPO (фикс фризов GPU и Alt+Tab)",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Из проекта MPO-GPU-FIX (OverlayTestMode=5): убирает статтеры композитора DWM, лаги после Alt+Tab и рывки 1% Low на NVIDIA GTX 16/RTX 20-50 и AMD RX 5000-9000. Нужна перезагрузка.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Microsoft\Windows\Dwm", "name": "OverlayTestMode", "valType": "dword", "on": 5, "off": None},
        ],
    },
    {
        "id": "disable_core_parking",
        "category": "gaming",
        "title": "Отключить парковку ядер CPU (Core Parking = 100%)",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Не даёт Windows усыплять ядра процессора во время катки при питании от сети — убирает микролаги при резких перестрелках и смоках.",
        "steps": [
            {"type": "power_param", "sub": GUID_SUB_PROC, "setting": GUID_CORE_PARKING_MIN, "on": 100, "off": 5, "dc": False},
        ],
    },
    {
        "id": "gpu_cs2_perf",
        "category": "gaming",
        "title": "Профиль GPU: Макс. производительность + TDR фикс",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Для NVIDIA включает режим PowerMizer Max Performance от сети, для AMD (до RX 7000) отключает энергосбережение ULPS, а также задаёт TdrDelay=8 от вылетов драйвера при компиляции шейдеров.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "name": "TdrDelay", "valType": "dword", "on": 8, "off": None},
            {"type": "gpu_perf"},
        ],
    },
    {
        "id": "msi_mode_gpu_nic",
        "category": "gaming",
        "title": "MSI Mode для видеокарты и сетевой карты",
        "risk": "moderate",
        "requiresAdmin": True,
        "tip": "Включает Message Signaled Interrupts (MSISupported=1) на PCI-контроллерах GPU и сети — снижает задержку прерываний DPC и улучшает 1% Low. Нужна перезагрузка.",
        "steps": [
            {"type": "msi_mode"},
        ],
    },
    {
        "id": "disable_vbs_hvci",
        "category": "gaming",
        "title": "Отключить Изоляцию ядра (VBS / HVCI) для +5–15% FPS",
        "risk": "moderate",
        "requiresAdmin": True,
        "tip": "Выключает виртуализационную изоляцию ядра Windows 11, которая отбирает 5–15% CPU FPS в CS2. Требуется перезагрузка (снижает защиту ядра, откатывается в 1 клик).",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SYSTEM\CurrentControlSet\Control\DeviceGuard", "name": "EnableVirtualizationBasedSecurity", "valType": "dword", "on": 0, "off": 1},
            {"type": "reg", "hive": "HKLM", "path": r"SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity", "name": "Enabled", "valType": "dword", "on": 0, "off": 1},
        ],
    },
    # === АНТИ-ИИ («НЕЙРОСЛОП» WINDOWS AI) ===
    {
        "id": "disable_copilot",
        "category": "ai",
        "title": "Вырезать Microsoft Copilot из Windows",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Полностью блокирует политиками встроенный Copilot, скрывает его кнопку с панели задач и не даёт ему висеть в фоне.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Windows\WindowsCopilot", "name": "TurnOffWindowsCopilot", "valType": "dword", "on": 1, "off": None},
            {"type": "reg", "hive": "HKCU", "path": r"Software\Policies\Microsoft\Windows\WindowsCopilot", "name": "TurnOffWindowsCopilot", "valType": "dword", "on": 1, "off": None},
            {"type": "reg", "hive": "HKCU", "path": r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "name": "ShowCopilotButton", "valType": "dword", "on": 0, "off": 1},
        ],
    },
    {
        "id": "disable_windows_recall",
        "category": "ai",
        "title": "Запретить Windows Recall (слежка скриншотами)",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Отключает анализ экрана ИИ и фоновое сохранение снимков (Snapshots / Recall), чтобы Windows не нагружала SSD и ОЗУ.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Windows\WindowsAI", "name": "DisableAIDataAnalysis", "valType": "dword", "on": 1, "off": None},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Windows\WindowsAI", "name": "TurnOffSavingSnapshots", "valType": "dword", "on": 1, "off": None},
            {"type": "reg", "hive": "HKCU", "path": r"Software\Policies\Microsoft\Windows\WindowsAI", "name": "DisableAIDataAnalysis", "valType": "dword", "on": 1, "off": None},
            {"type": "reg", "hive": "HKCU", "path": r"Software\Policies\Microsoft\Windows\WindowsAI", "name": "TurnOffSavingSnapshots", "valType": "dword", "on": 1, "off": None},
        ],
    },
    {
        "id": "disable_edge_ai",
        "category": "ai",
        "title": "Убрать ИИ-панель и Copilot из Microsoft Edge",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Выключает боковую панель Copilot, контекст страниц и встроенные рекомендации в Edge (политики применяются к WebView и браузеру).",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Edge", "name": "HubsSidebarEnabled", "valType": "dword", "on": 0, "off": None},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Edge", "name": "CopilotPageContext", "valType": "dword", "on": 0, "off": None},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Edge", "name": "ShowRecommendationsEnabled", "valType": "dword", "on": 0, "off": None},
        ],
    },
    {
        "id": "disable_win11_app_ai",
        "category": "ai",
        "title": "Отключить ИИ-кнопки в Paint и Блокноте",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Убирает встроенный нейросетевой «нейрослоп» из стандартных программ Windows 11 (Paint Cocreator, генерация картинок и ИИ-редактор Блокнота).",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Paint", "name": "DisableCocreator", "valType": "dword", "on": 1, "off": None},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Paint", "name": "DisableImageCreator", "valType": "dword", "on": 1, "off": None},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Paint", "name": "DisableGenerativeFill", "valType": "dword", "on": 1, "off": None},
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\WindowsNotepad", "name": "DisableAIFeatures", "valType": "dword", "on": 1, "off": None},
        ],
    },
    # === СЕТЬ И ПИНГ ===
    {
        "id": "cs2_udp_qos",
        "category": "network",
        "title": "Приоритет игровых UDP-пакетов (QoS DSCP 46)",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Ставит высший приоритет (DSCP 46 / WMM) UDP-трафику CS2, Valorant, Dota 2, Apex, PUBG, Deadlock и Discord поверх браузера и загрузок.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SYSTEM\CurrentControlSet\Services\Tcpip\QoS", "name": "Do not use NLA", "valType": "sz", "on": "1", "off": None},
            {"type": "qos_gaming", "apps": ["cs2.exe", "valorant-win64-shipping.exe", "dota2.exe", "r5apex.exe", "tslgame.exe", "deadlock.exe", "discord.exe"]},
        ],
    },
    {
        "id": "tcp_nodelay_nagle",
        "category": "network",
        "title": "Отключить алгоритм Нейгла (TCPNoDelay + AckFrequency = 1)",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Запрещает Windows копить мелкие сетевые пакеты перед отправкой и ускоряет подтверждения ACK на активных сетевых интерфейсах.",
        "steps": [
            {"type": "nic_nagle"},
        ],
    },
    {
        "id": "nic_low_latency",
        "category": "network",
        "title": "Анти-сон и низкая задержка адаптера (Wi-Fi / LAN)",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Отключает перевод сетевой карты / USB Wi-Fi в режим энергосбережения (PnPCapabilities = 24), Green Ethernet, EEE и пробуждение по шаблонам.",
        "steps": [
            {"type": "nic_power"},
        ],
    },
    {
        "id": "disable_nic_rsc",
        "category": "network",
        "title": "Отключить склейку пакетов RSC на адаптере",
        "risk": "moderate",
        "requiresAdmin": True,
        "tip": "Убирает программную склейку входящих пакетов (Receive Segment Coalescing) на активном Wi-Fi/LAN адаптере — снижает микро-скачки джиттера.",
        "steps": [
            {"type": "nic_rsc"},
        ],
    },
    {
        "id": "disable_net_throttling",
        "category": "network",
        "title": "Отключить сетевой троттлинг Windows",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Убирает системное ограничение скорости обработки сетевых пакетов (NetworkThrottlingIndex = FFFFFFFF) для более стабильного пинга в играх.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile", "name": "NetworkThrottlingIndex", "valType": "dword", "on": 0xFFFFFFFF, "off": 10},
        ],
    },
    {
        "id": "tcp_no_heuristics",
        "category": "network",
        "title": "Оптимизация TCP-стека (Timestamps OFF, ECN OFF, RSS ON)",
        "risk": "safe",
        "requiresAdmin": True,
        "tip": "Отключает лишние заголовки RFC 1323 Timestamps (12 байт на каждый пакет) и ECN, фиксируя RSS для более ровного пинга без потери скорости.",
        "steps": [
            {"type": "netsh_tcp"},
        ],
    },
    # === ПРИВАТНОСТЬ И ТЕЛЕМЕТРИЯ ===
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
    # === ИНТЕРФЕЙС WINDOWS 11 ===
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
        "requiresAdmin": True,
        "tip": "Поиск в «Пуске» ищет только файлы и программы на ПК без тормозов и рекламы из интернета (политика проводника требует прав администратора).",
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
        "requiresAdmin": True,
        "tip": "Отключает панель виджетов погоды/новостей официальной политикой Windows (AllowNewsAndInterests = 0, работает даже с защитой UCPD в Win11 24H2) и снижает загрузку WebView2.",
        "steps": [
            {"type": "reg", "hive": "HKLM", "path": r"SOFTWARE\Policies\Microsoft\Dsh", "name": "AllowNewsAndInterests", "valType": "dword", "on": 0, "off": None},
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
    TCP_IFACES_PATH = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
    NIC_CLASS_PATH = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e972-e325-11ce-bfc1-08002be10318}"
    QOS_POLICY_PATH = r"SOFTWARE\Policies\Microsoft\Windows\QoS"
    NIC_ADV_DISABLE_KEYS = (
        "*EEE",
        "GreenEthernet",
        "EEE",
        "*InterruptModeration",
        "*FlowControl",
        "PowerSavingMode",
        "PingPatternEnable",
        "*WakeOnPattern",
        "*WakeOnMagicPacket",
    )

    def __init__(self, data_dir: str):
        self._lock = threading.Lock()
        self._backup_path = os.path.join(data_dir, "tweaks-backup.json")
        self._backups = self._load_backups()
        self._net_flags_cache = {"rscDisabled": False, "tcpTuned": False, "qosOk": False}
        self._net_flags_ts = 0.0
        self._power_param_cache = {}
        self._power_param_ts = 0.0
        self._is_s0_cached = None

    @staticmethod
    def _run_ps(script: str, timeout: int = 10):
        full = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; " + script
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", full],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=timeout,
        )
        out = _decode_out(res.stdout).strip()
        err = _decode_out(res.stderr).strip()
        if res.returncode != 0:
            low = (err + " " + out).lower()
            if any(w in low for w in ("access", "permission", "denied", "privilege", "отказано", "администратор", "administrator")):
                raise PermissionError(err or out or "Требуются права администратора")
            raise RuntimeError(err or out or f"PowerShell error ({res.returncode})")
        return out

    def _is_s0_standby(self) -> bool:
        if self._is_s0_cached is not None:
            return self._is_s0_cached
        try:
            r = subprocess.run(["powercfg", "/a"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
            txt = _decode_out(r.stdout).lower()
            # В русской Windows S0 описан как «(Простой S0», в английской «Standby (S0 Low Power Idle)»
            s0 = ("s0" in txt) and ("недоступ" not in txt.split("s0")[0].splitlines()[-1] if "s0" in txt else False)
            if not s0:
                plans = subprocess.run(["powercfg", "/list"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
                ptxt = _decode_out(plans.stdout).lower()
                s0 = GUID_BALANCED in ptxt and GUID_HIGH_PERF not in ptxt and GUID_ULTIMATE not in ptxt
            self._is_s0_cached = bool(s0)
        except Exception:
            self._is_s0_cached = False
        return self._is_s0_cached

    @staticmethod
    def _get_overlay_uuid() -> str:
        if not _POWRPROF:
            return GUID_OVERLAY_ZERO
        try:
            g = _GUID()
            if _POWRPROF.PowerGetActualOverlayScheme(ctypes.byref(g)) == 0:
                return str(uuid.UUID(bytes_le=bytes(g))).lower()
        except Exception:
            pass
        return GUID_OVERLAY_ZERO

    @staticmethod
    def _set_overlay_uuid(u_str: str) -> bool:
        if not _POWRPROF:
            return False
        try:
            g = _to_win_guid(u_str)
            return _POWRPROF.PowerSetActiveOverlayScheme(ctypes.byref(g)) == 0
        except Exception:
            return False

    @staticmethod
    def _read_power_param(sub_guid: str, setting_guid: str) -> tuple:
        """Возвращает (ac_val, dc_val) для параметра текущей схемы питания через powercfg /q."""
        try:
            r = subprocess.run(
                ["powercfg", "/q", "SCHEME_CURRENT", sub_guid, setting_guid],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=4,
            )
            txt = _decode_out(r.stdout)
            vals = re.findall(r":\s*0x([0-9a-fA-F]+)\s*$", txt, re.M)
            if len(vals) >= 2:
                return int(vals[-2], 16), int(vals[-1], 16)
            if len(vals) == 1:
                return int(vals[0], 16), None
        except Exception:
            pass
        return None, None

    @staticmethod
    def _apply_power_param(sub_guid: str, setting_guid: str, ac_val: int, dc_val: int = None):
        cmds = [["powercfg", "/setacvalueindex", "SCHEME_CURRENT", sub_guid, setting_guid, str(int(ac_val))]]
        if dc_val is not None:
            cmds.append(["powercfg", "/setdcvalueindex", "SCHEME_CURRENT", sub_guid, setting_guid, str(int(dc_val))])
        cmds.append(["powercfg", "/setactive", "SCHEME_CURRENT"])
        for c in cmds:
            r = subprocess.run(c, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
            if r.returncode != 0:
                err_txt = (_decode_out(r.stderr) + " " + _decode_out(r.stdout)).strip()
                low = err_txt.lower()
                if any(w in low for w in ("access", "permission", "отказано", "администратор", "0x5")):
                    raise PermissionError("Нужны права администратора для изменения параметра питания")
                raise RuntimeError(err_txt or f"Не удалось изменить параметр питания (код {r.returncode})")

    @staticmethod
    def _apply_mouse_spi(raw_on: bool, thresh1: int = 6, thresh2: int = 10, speed: int = 1):
        try:
            arr = (ctypes.c_int * 3)(0, 0, 0) if raw_on else (ctypes.c_int * 3)(int(thresh1), int(thresh2), int(speed))
            ctypes.windll.user32.SystemParametersInfoW(0x0004, 0, arr, 3)  # SPI_SETMOUSE + SPIF_SENDCHANGE
        except Exception:
            pass

    def _list_active_tcp_guids(self) -> list:
        guids = []
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.TCP_IFACES_PATH, 0, winreg.KEY_READ) as k:
                i = 0
                while True:
                    try:
                        sub = winreg.EnumKey(k, i)
                        i += 1
                    except OSError:
                        break
                    with winreg.OpenKey(k, sub, 0, winreg.KEY_READ) as sk:
                        active_ip = False
                        for val_name in ("DhcpIPAddress", "IPAddress"):
                            try:
                                v, _ = winreg.QueryValueEx(sk, val_name)
                                if isinstance(v, list):
                                    if any(x and x != "0.0.0.0" for x in v):
                                        active_ip = True
                                elif v and str(v).strip() not in ("", "0.0.0.0"):
                                    active_ip = True
                            except Exception:
                                pass
                        if active_ip:
                            guids.append(sub)
        except Exception:
            pass
        return guids

    def _find_active_nic_subkeys(self) -> list:
        active_set = {g.upper() for g in self._list_active_tcp_guids()}
        matches = []
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.NIC_CLASS_PATH, 0, winreg.KEY_READ) as k:
                i = 0
                while True:
                    try:
                        sub = winreg.EnumKey(k, i)
                        i += 1
                    except OSError:
                        break
                    if not sub.isdigit():
                        continue
                    try:
                        with winreg.OpenKey(k, sub, 0, winreg.KEY_READ) as sk:
                            cid, _ = winreg.QueryValueEx(sk, "NetCfgInstanceId")
                            if cid and cid.upper() in active_set:
                                matches.append({"subkey": f"{self.NIC_CLASS_PATH}\\{sub}", "guid": cid})
                    except Exception:
                        continue
        except Exception:
            pass
        return matches

    def _refresh_net_flags_cache(self, force: bool = False):
        now = time.monotonic()
        if not force and (now - self._net_flags_ts) < 25.0:
            return
        rsc_disabled = False
        tcp_tuned = False
        qos_ok = False
        try:
            # Один быстрый вызов netsh (~25 мс) вместо тяжёлого PowerShell: работает и при VPN, и при переподключении Wi-Fi
            g_res = subprocess.run(["netsh", "int", "tcp", "show", "global"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
            g_txt = _decode_out(g_res.stdout).lower()

            m_rsc = re.search(r"receive segment coalescing state\s*:\s*([^\r\n]+)", g_txt)
            m_rsc_ru = re.search(r"состояние объедин\S*\s+сегментов при[её]ма\s*:\s*([^\r\n]+)", g_txt)
            rsc_val = ((m_rsc or m_rsc_ru).group(1) if (m_rsc or m_rsc_ru) else "").strip()
            rsc_disabled = ("disabled" in rsc_val) or ("отключ" in rsc_val)

            m_ts = re.search(r"rfc 1323 timestamps\s*:\s*([^\r\n]+)", g_txt)
            m_ts_ru = re.search(r"метки времени rfc 1323\s*:\s*([^\r\n]+)", g_txt)
            ts_val = ((m_ts or m_ts_ru).group(1) if (m_ts or m_ts_ru) else "").strip()

            m_ecn = re.search(r"ecn capability\s*:\s*([^\r\n]+)", g_txt)
            m_ecn_ru = re.search(r"(?:возможность|мощность)\s+ecn\s*:\s*([^\r\n]+)", g_txt)
            ecn_val = ((m_ecn or m_ecn_ru).group(1) if (m_ecn or m_ecn_ru) else "").strip()

            m_rss = re.search(r"receive-side scaling state\s*:\s*([^\r\n]+)", g_txt)
            m_rss_ru = re.search(r"состояние масштабирования на стороне при[её]ма\s*:\s*([^\r\n]+)", g_txt)
            rss_val = ((m_rss or m_rss_ru).group(1) if (m_rss or m_rss_ru) else "").strip()

            ts_off = ("disabled" in ts_val) or ("отключ" in ts_val)
            ecn_off = ("disabled" in ecn_val) or ("отключ" in ecn_val)
            rss_on = ("enabled" in rss_val) or ("включ" in rss_val)
            tcp_tuned = bool(ts_off and ecn_off and rss_on)
        except Exception:
            pass
        try:
            ex_q, _, _ = self._read_reg("HKLM", rf"{self.QOS_POLICY_PATH}\SystemHub-UDP-cs2.exe", "DSCP Value")
            qos_ok = ex_q
        except Exception:
            pass
        self._net_flags_cache = {"rscDisabled": rsc_disabled, "tcpTuned": tcp_tuned, "qosOk": qos_ok}
        self._net_flags_ts = now

    def _refresh_power_params_cache(self, force: bool = False):
        now = time.monotonic()
        if not force and (now - self._power_param_ts) < 25.0:
            return
        self._power_param_cache = {
            f"{GUID_SUB_USB}:{GUID_USB_SUSPEND}": self._read_power_param(GUID_SUB_USB, GUID_USB_SUSPEND),
            f"{GUID_SUB_PROC}:{GUID_PROC_MIN}": self._read_power_param(GUID_SUB_PROC, GUID_PROC_MIN),
            f"{GUID_SUB_PROC}:{GUID_CORE_PARKING_MIN}": self._read_power_param(GUID_SUB_PROC, GUID_CORE_PARKING_MIN),
        }
        self._power_param_ts = now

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
            if name == "":
                try:
                    winreg.DeleteKey(root, path)
                    parent = path.rsplit("\\", 1)[0]
                    if not parent.endswith("InprocServer32") and "{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}" in path:
                        try:
                            winreg.DeleteKey(root, parent)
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
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=6,
        )
        if res.returncode != 0:
            err_txt = (_decode_out(res.stderr) + " " + _decode_out(res.stdout)).strip()
            low = err_txt.lower()
            if res.returncode == 1060 or "1060" in low:
                # Служба отсутствует в данной редакции Windows
                return
            if res.returncode == 5 or any(w in low for w in ("access", "отказано", "администратор", "5:")):
                raise PermissionError(err_txt or "Требуются права администратора")
            raise RuntimeError(err_txt or f"Не удалось изменить службу {svc_name} (код {res.returncode})")
        if sc_mode == "disabled":
            subprocess.run(["sc", "stop", svc_name], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=6)
        elif sc_mode == "auto":
            subprocess.run(["sc", "start", svc_name], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=6)

    @staticmethod
    def _get_active_power_guid() -> str:
        try:
            res = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
            m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", _decode_out(res.stdout))
            return m.group(1).lower() if m else ""
        except Exception:
            return ""

    def _is_step_active(self, st: dict) -> bool:
        t = st["type"]
        if t == "reg":
            exists, val, _ = self._read_reg(st["hive"], st["path"], st["name"])
            target = st["on"]
            if target == "" and st["name"] == "":
                return exists
            return exists and str(val) == str(target)
        if t == "mouse_spi":
            return True
        if t == "service":
            # Если службы нет на ПК (редкие сборки Win11), не считаем её блокирующей
            ex, _, _ = self._read_reg("HKLM", rf"SYSTEM\CurrentControlSet\Services\{st['name']}", "Start")
            if not ex:
                return True
            return self._read_service_start(st["name"]) == st["on"]
        if t == "qos_gaming":
            ex_q, val_q, _ = self._read_reg("HKLM", rf"{self.QOS_POLICY_PATH}\SystemHub-UDP-cs2.exe", "DSCP Value")
            return bool(ex_q and str(val_q) == "46")
        if t == "power":
            active = self._get_active_power_guid()
            overlay = self._get_overlay_uuid()
            return (GUID_ULTIMATE in active) or (GUID_HIGH_PERF in active) or (overlay == GUID_OVERLAY_BEST_PERF)
        if t == "power_param":
            self._refresh_power_params_cache()
            ac, _ = self._power_param_cache.get(f"{st['sub']}:{st['setting']}", (None, None))
            return ac is not None and int(ac) == int(st["on"])
        if t == "nic_nagle":
            guids = self._list_active_tcp_guids()
            if not guids:
                return False
            for g in guids:
                ex1, v1, _ = self._read_reg("HKLM", rf"{self.TCP_IFACES_PATH}\{g}", "TCPNoDelay")
                ex2, v2, _ = self._read_reg("HKLM", rf"{self.TCP_IFACES_PATH}\{g}", "TcpAckFrequency")
                if not (ex1 and int(v1) == 1 and ex2 and int(v2) == 1):
                    return False
            return True
        if t == "nic_power":
            subs = self._find_active_nic_subkeys()
            if not subs:
                return False
            for s in subs:
                ex, val, _ = self._read_reg("HKLM", s["subkey"], "PnPCapabilities")
                if not (ex and int(val) == 24):
                    return False
            return True
        if t == "nic_rsc":
            self._refresh_net_flags_cache()
            return self._net_flags_cache.get("rscDisabled", False)
        if t == "netsh_tcp":
            self._refresh_net_flags_cache()
            return self._net_flags_cache.get("tcpTuned", False)
        if t == "gpu_perf":
            adapters = self._find_gpu_class_subkeys()
            if not adapters:
                return True
            matched_any = False
            for ad in adapters:
                if ad["vendor"] == "nvidia":
                    matched_any = True
                    ex1, v1, _ = self._read_reg("HKLM", ad["subkey"], "PowerMizerEnable")
                    ex2, v2, _ = self._read_reg("HKLM", ad["subkey"], "PowerMizerLevelAC")
                    if not (ex1 and int(v1) == 1 and ex2 and int(v2) == 1):
                        return False
                elif ad["vendor"] == "amd" and not ad.get("isRx9000"):
                    matched_any = True
                    ex, v, _ = self._read_reg("HKLM", ad["subkey"], "EnableUlps")
                    if not (ex and int(v) == 0):
                        return False
            return matched_any or True
        if t == "msi_mode":
            targets = self._find_pci_msi_subkeys()
            if not targets:
                return False
            for path in targets:
                ex, val, _ = self._read_reg("HKLM", path, "MSISupported")
                if not (ex and int(val) == 1):
                    return False
            return True
        return False

    def _is_tweak_active(self, tweak: dict) -> bool:
        steps = tweak.get("steps", [])
        if not steps:
            return False
        # Проверяем ВСЕ ключевые шаги, чтобы полуприменённый твик не врал «Включено»
        return all(self._is_step_active(st) for st in steps)

    def _snapshot_step(self, st: dict) -> dict:
        t = st["type"]
        if t == "reg":
            ex, val, _ = self._read_reg(st["hive"], st["path"], st["name"])
            return {"type": "reg", "hive": st["hive"], "path": st["path"], "name": st["name"], "valType": st["valType"], "existed": ex, "value": val}
        if t == "mouse_spi":
            _, s, _ = self._read_reg("HKCU", r"Control Panel\Mouse", "MouseSpeed")
            _, t1, _ = self._read_reg("HKCU", r"Control Panel\Mouse", "MouseThreshold1")
            _, t2, _ = self._read_reg("HKCU", r"Control Panel\Mouse", "MouseThreshold2")
            return {"type": "mouse_spi", "speed": int(s or 1), "t1": int(t1 or 6), "t2": int(t2 or 10)}
        if t == "service":
            return {"type": "service", "name": st["name"], "mode": self._read_service_start(st["name"])}
        if t == "power":
            return {
                "type": "power",
                "guid": self._get_active_power_guid() or GUID_BALANCED,
                "overlay": self._get_overlay_uuid(),
            }
        if t == "power_param":
            ac, dc = self._read_power_param(st["sub"], st["setting"])
            return {"type": "power_param", "sub": st["sub"], "setting": st["setting"], "ac": ac if ac is not None else st["off"], "dc": dc}
        if t == "nic_nagle":
            ifaces = []
            for g in self._list_active_tcp_guids():
                path = rf"{self.TCP_IFACES_PATH}\{g}"
                ex1, v1, _ = self._read_reg("HKLM", path, "TCPNoDelay")
                ex2, v2, _ = self._read_reg("HKLM", path, "TcpAckFrequency")
                ifaces.append({"guid": g, "ndExisted": ex1, "ndVal": v1, "ackExisted": ex2, "ackVal": v2})
            return {"type": "nic_nagle", "ifaces": ifaces}
        if t == "qos_gaming":
            return {"type": "qos_gaming", "apps": st["apps"]}
        if t == "nic_power":
            subs = []
            for s in self._find_active_nic_subkeys():
                ex, val, _ = self._read_reg("HKLM", s["subkey"], "PnPCapabilities")
                subs.append({"subkey": s["subkey"], "existed": ex, "value": val})
            return {"type": "nic_power", "subs": subs}
        if t == "nic_rsc":
            return {"type": "nic_rsc"}
        if t == "netsh_tcp":
            self._refresh_net_flags_cache(force=True)
            return {"type": "netsh_tcp", "wasTuned": self._net_flags_cache.get("tcpTuned", False)}
        if t == "gpu_perf":
            saved = []
            for ad in self._find_gpu_class_subkeys():
                if ad["vendor"] == "nvidia":
                    for kname in ("PowerMizerEnable", "PowerMizerLevel", "PowerMizerLevelAC"):
                        ex, val, _ = self._read_reg("HKLM", ad["subkey"], kname)
                        saved.append({"subkey": ad["subkey"], "name": kname, "existed": ex, "value": val})
                elif ad["vendor"] == "amd" and not ad.get("isRx9000"):
                    ex, val, _ = self._read_reg("HKLM", ad["subkey"], "EnableUlps")
                    saved.append({"subkey": ad["subkey"], "name": "EnableUlps", "existed": ex, "value": val})
            return {"type": "gpu_perf", "entries": saved}
        if t == "msi_mode":
            saved = []
            for path in self._find_pci_msi_subkeys():
                ex, val, _ = self._read_reg("HKLM", path, "MSISupported")
                saved.append({"path": path, "existed": ex, "value": val})
            return {"type": "msi_mode", "entries": saved}
        return {"type": t}

    def _find_gpu_class_subkeys(self) -> list:
        """Находит подключи видеоадаптеров NVIDIA / AMD в Control\\Class\\{4d36e968-...}."""
        out = []
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base, 0, winreg.KEY_READ) as root:
                i = 0
                while True:
                    try:
                        name = winreg.EnumKey(root, i)
                        i += 1
                    except OSError:
                        break
                    if not name.isdigit():
                        continue
                    sub = rf"{base}\{name}"
                    _, prov, _ = self._read_reg("HKLM", sub, "ProviderName")
                    _, desc, _ = self._read_reg("HKLM", sub, "DriverDesc")
                    combo = f"{prov or ''} {desc or ''}".lower()
                    if "nvidia" in combo:
                        out.append({"subkey": sub, "vendor": "nvidia", "desc": str(desc or "")})
                    elif "amd" in combo or "advanced micro devices" in combo or "radeon" in combo:
                        is_rx9000 = bool(re.search(r"rx\s*9\d{3}", combo))
                        out.append({"subkey": sub, "vendor": "amd", "desc": str(desc or ""), "isRx9000": is_rx9000})
        except Exception:
            pass
        return out

    def _find_pci_msi_subkeys(self) -> list:
        """Находит PCI-контроллеры GPU и сети, поддерживающие Message Signaled Interrupts (MSI)."""
        cached = getattr(self, "_pci_msi_cache", None)
        if cached is not None:
            return cached
        wanted_classes = {
            "{4d36e968-e325-11ce-bfc1-08002be10318}",  # Display (GPU)
            "{4d36e972-e325-11ce-bfc1-08002be10318}",  # Net (LAN / Wi-Fi)
        }
        out = []
        pci_root = r"SYSTEM\CurrentControlSet\Enum\PCI"
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, pci_root, 0, winreg.KEY_READ) as root:
                i = 0
                while True:
                    try:
                        dev_key = winreg.EnumKey(root, i)
                        i += 1
                    except OSError:
                        break
                    dev_path = rf"{pci_root}\{dev_key}"
                    try:
                        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, dev_path, 0, winreg.KEY_READ) as dk:
                            j = 0
                            while True:
                                try:
                                    inst = winreg.EnumKey(dk, j)
                                    j += 1
                                except OSError:
                                    break
                                inst_path = rf"{dev_path}\{inst}"
                                _, cls_guid, _ = self._read_reg("HKLM", inst_path, "ClassGUID")
                                if str(cls_guid or "").lower() not in wanted_classes:
                                    continue
                                msi_path = rf"{inst_path}\Device Parameters\Interrupt Management\MessageSignaledInterruptProperties"
                                try:
                                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, msi_path, 0, winreg.KEY_READ):
                                        out.append(msi_path)
                                except OSError:
                                    continue
                    except OSError:
                        continue
        except Exception:
            pass
        self._pci_msi_cache = out
        return out

    def _write_qos_policies_reg(self, apps: list, enable: bool):
        """Записывает или удаляет официальные политики QoS DSCP 46 напрямую в реестре (работает на Home и Pro)."""
        if enable:
            for app in apps:
                sub = rf"{self.QOS_POLICY_PATH}\SystemHub-UDP-{app}"
                with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, sub, 0, winreg.KEY_SET_VALUE) as k:
                    winreg.SetValueEx(k, "Version", 0, winreg.REG_SZ, "1.0")
                    winreg.SetValueEx(k, "Application Name", 0, winreg.REG_SZ, app)
                    winreg.SetValueEx(k, "Protocol", 0, winreg.REG_SZ, "UDP")
                    winreg.SetValueEx(k, "Local Port", 0, winreg.REG_SZ, "*")
                    winreg.SetValueEx(k, "Local IP", 0, winreg.REG_SZ, "*")
                    winreg.SetValueEx(k, "Local IP Prefix Length", 0, winreg.REG_SZ, "*")
                    winreg.SetValueEx(k, "Remote Port", 0, winreg.REG_SZ, "*")
                    winreg.SetValueEx(k, "Remote IP", 0, winreg.REG_SZ, "*")
                    winreg.SetValueEx(k, "Remote IP Prefix Length", 0, winreg.REG_SZ, "*")
                    winreg.SetValueEx(k, "DSCP Value", 0, winreg.REG_SZ, "46")
                    winreg.SetValueEx(k, "Throttle Rate", 0, winreg.REG_SZ, "-1")
        else:
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.QOS_POLICY_PATH, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
                    to_del = []
                    i = 0
                    while True:
                        try:
                            name = winreg.EnumKey(k, i)
                            i += 1
                            if name.startswith("SystemHub-UDP-"):
                                to_del.append(name)
                        except OSError:
                            break
                    for name in to_del:
                        try:
                            winreg.DeleteKey(k, name)
                        except OSError:
                            pass
            except FileNotFoundError:
                pass

    def _apply_step(self, st: dict, enable: bool):
        t = st["type"]
        if t == "reg":
            val = st["on"] if enable else st["off"]
            self._write_reg(st["hive"], st["path"], st["name"], st["valType"], val)
        elif t == "mouse_spi":
            self._apply_mouse_spi(enable)
        elif t == "service":
            self._set_service_start(st["name"], st["on"] if enable else st["off"])
        elif t == "power":
            if enable:
                # 1. Пробуем классическую схему (на ПК с S3)
                if not self._is_s0_standby():
                    for target in (GUID_ULTIMATE, GUID_HIGH_PERF):
                        subprocess.run(["powercfg", "-duplicatescheme", target], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
                        subprocess.run(["powercfg", "/setactive", target], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
                        act = self._get_active_power_guid()
                        if target in act:
                            return
                # 2. Modern Standby S0 (как на новых ПК/ноутбуках Windows 11): штатный Overlay
                if not self._set_overlay_uuid(GUID_OVERLAY_BEST_PERF):
                    raise RuntimeError("Не удалось переключить схему или Overlay питания Windows")
            else:
                self._set_overlay_uuid(GUID_OVERLAY_ZERO)
                act = self._get_active_power_guid()
                if (GUID_ULTIMATE in act) or (GUID_HIGH_PERF in act) or (not self._is_s0_standby()):
                    subprocess.run(["powercfg", "/setactive", GUID_BALANCED], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
        elif t == "power_param":
            val = st["on"] if enable else st["off"]
            self._apply_power_param(st["sub"], st["setting"], val, val if st.get("dc") else None)
            self._refresh_power_params_cache(force=True)
        elif t == "nic_nagle":
            guids = self._list_active_tcp_guids()
            if not guids:
                raise RuntimeError("Активные сетевые интерфейсы не найдены")
            for g in guids:
                path = rf"{self.TCP_IFACES_PATH}\{g}"
                v = 1 if enable else None
                self._write_reg("HKLM", path, "TCPNoDelay", "dword", v)
                self._write_reg("HKLM", path, "TcpAckFrequency", "dword", v)
        elif t == "qos_gaming":
            apps = st.get("apps") or ["cs2.exe", "valorant-win64-shipping.exe", "dota2.exe", "r5apex.exe", "tslgame.exe", "deadlock.exe", "discord.exe"]
            # Сначала гарантированно пишем/чистим официальный ключ политик QoS (сразу ловит PermissionError без админа)
            self._write_qos_policies_reg(apps, enable)
            # Дополнительно уведомляем стек NetQos (best-effort, чтобы не падать на Windows Home)
            apps_lit = ",".join(f"'{a}'" for a in apps)
            try:
                if enable:
                    ps = (
                        "try { Remove-NetQosPolicy -Name 'SystemHub-UDP-*' -PolicyStore ActiveStore -Confirm:$false -ErrorAction SilentlyContinue; "
                        f"foreach ($a in @({apps_lit})) {{ "
                        "New-NetQosPolicy -Name ('SystemHub-UDP-' + $a) -PolicyStore ActiveStore -AppPathNameMatchCondition $a -IPProtocolMatchCondition UDP -DSCPAction 46 -ErrorAction SilentlyContinue | Out-Null } } catch {}"
                    )
                else:
                    ps = "try { Remove-NetQosPolicy -Name 'SystemHub-UDP-*' -Confirm:$false -ErrorAction SilentlyContinue; Remove-NetQosPolicy -Name 'SystemHub-UDP-*' -PolicyStore ActiveStore -Confirm:$false -ErrorAction SilentlyContinue } catch {}"
                self._run_ps(ps, timeout=10)
            except Exception:
                pass
            self._refresh_net_flags_cache(force=True)
        elif t == "nic_power":
            subs = self._find_active_nic_subkeys()
            if not subs:
                raise RuntimeError("Сетевой адаптер не найден в реестре")
            # Проверяем права записью первого ключа до запуска PowerShell
            target_pnp = 24 if enable else 0
            for s in subs:
                self._write_reg("HKLM", s["subkey"], "PnPCapabilities", "dword", target_pnp)
            kw_list = ",".join(f"'{k}'" for k in self.NIC_ADV_DISABLE_KEYS)
            try:
                if enable:
                    ps = (
                        "try { $r = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object RouteMetric, InterfaceMetric | Select-Object -First 1 InterfaceIndex; "
                        "if ($r) { $ad = Get-NetAdapter -InterfaceIndex $r.InterfaceIndex -ErrorAction SilentlyContinue; "
                        "if ($ad) { Disable-NetAdapterPowerManagement -Name $ad.Name -ErrorAction SilentlyContinue; "
                        f"foreach ($kw in @({kw_list})) {{ "
                        "$p = Get-NetAdapterAdvancedProperty -Name $ad.Name -RegistryKeyword $kw -ErrorAction SilentlyContinue; "
                        "if ($p) { Set-NetAdapterAdvancedProperty -Name $ad.Name -RegistryKeyword $kw -RegistryValue 0 -ErrorAction SilentlyContinue } } } } } catch {}"
                    )
                else:
                    ps = (
                        "try { $r = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object RouteMetric, InterfaceMetric | Select-Object -First 1 InterfaceIndex; "
                        "if ($r) { $ad = Get-NetAdapter -InterfaceIndex $r.InterfaceIndex -ErrorAction SilentlyContinue; "
                        "if ($ad) { Enable-NetAdapterPowerManagement -Name $ad.Name -ErrorAction SilentlyContinue; "
                        "$p = Get-NetAdapterAdvancedProperty -Name $ad.Name -RegistryKeyword '*InterruptModeration' -ErrorAction SilentlyContinue; "
                        "if ($p) { Set-NetAdapterAdvancedProperty -Name $ad.Name -RegistryKeyword '*InterruptModeration' -RegistryValue 1 -ErrorAction SilentlyContinue } } } } catch {}"
                    )
                self._run_ps(ps, timeout=8)
            except Exception:
                pass
            # Фиксируем PnPCapabilities повторно ПОСЛЕ PowerShell, чтобы драйвер не откатил значение обратно
            for s in subs:
                self._write_reg("HKLM", s["subkey"], "PnPCapabilities", "dword", target_pnp)
        elif t == "nic_rsc":
            # Глобальное отключение/включение RSC в стеке TCP/IP Windows (работает на Wi-Fi и LAN без обрыва маршрута)
            state_arg = "rsc=disabled" if enable else "rsc=enabled"
            r = subprocess.run(
                ["netsh", "int", "tcp", "set", "global", state_arg],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=6,
            )
            if r.returncode != 0:
                err_txt = (_decode_out(r.stderr) + " " + _decode_out(r.stdout)).strip()
                low = err_txt.lower()
                if any(w in low for w in ("elevation", "access", "администратор", "отказано", "повышен")):
                    raise PermissionError(err_txt or "Требуются права администратора")
                raise RuntimeError(err_txt or "Не удалось переключить RSC")
            # Дополнительно пробуем переключить RSC на физическом адаптере (best-effort)
            verb = "Disable-NetAdapterRsc" if enable else "Enable-NetAdapterRsc"
            try:
                ps = (
                    "try { Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object Status -eq 'Up' | "
                    f"ForEach-Object {{ {verb} -Name $_.Name -ErrorAction SilentlyContinue }} }} catch {{}}"
                )
                self._run_ps(ps, timeout=8)
            except Exception:
                pass
            self._refresh_net_flags_cache(force=True)
        elif t == "netsh_tcp":
            # В Windows 11 netsh heuristics больше не действует — переключаем реальные рабочие параметры TCP-стека
            if enable:
                cmds = [
                    ["netsh", "int", "tcp", "set", "global", "timestamps=disabled", "ecncapability=disabled", "rss=enabled"],
                ]
            else:
                cmds = [
                    ["netsh", "int", "tcp", "set", "global", "timestamps=default", "ecncapability=default", "rss=default"],
                ]
            for c in cmds:
                r = subprocess.run(c, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=6)
                if r.returncode != 0:
                    err_txt = (_decode_out(r.stderr) + " " + _decode_out(r.stdout)).strip()
                    low = err_txt.lower()
                    if any(w in low for w in ("elevation", "access", "администратор", "отказано", "повышен")):
                        raise PermissionError(err_txt or "Требуются права администратора")
                    raise RuntimeError(err_txt or "Не удалось изменить параметры TCP")
            self._refresh_net_flags_cache(force=True)
        elif t == "gpu_perf":
            for ad in self._find_gpu_class_subkeys():
                if ad["vendor"] == "nvidia":
                    if enable:
                        self._write_reg("HKLM", ad["subkey"], "PowerMizerEnable", "dword", 1)
                        self._write_reg("HKLM", ad["subkey"], "PowerMizerLevel", "dword", 1)
                        self._write_reg("HKLM", ad["subkey"], "PowerMizerLevelAC", "dword", 1)
                    else:
                        self._write_reg("HKLM", ad["subkey"], "PowerMizerEnable", "dword", None)
                        self._write_reg("HKLM", ad["subkey"], "PowerMizerLevel", "dword", None)
                        self._write_reg("HKLM", ad["subkey"], "PowerMizerLevelAC", "dword", None)
                elif ad["vendor"] == "amd" and not ad.get("isRx9000"):
                    self._write_reg("HKLM", ad["subkey"], "EnableUlps", "dword", 0 if enable else 1)
        elif t == "msi_mode":
            targets = self._find_pci_msi_subkeys()
            if not targets:
                raise RuntimeError("PCI-устройства GPU/сети с поддержкой MSI не найдены")
            for path in targets:
                self._write_reg("HKLM", path, "MSISupported", "dword", 1 if enable else 0)

    def _revert_step(self, b: dict):
        t = b["type"]
        if t == "reg":
            self._write_reg(b["hive"], b["path"], b["name"], b["valType"], b["value"] if b["existed"] else None)
        elif t == "mouse_spi":
            self._apply_mouse_spi(False, b.get("t1", 6), b.get("t2", 10), b.get("speed", 1))
        elif t == "service":
            self._set_service_start(b["name"], b["mode"])
        elif t == "power":
            self._set_overlay_uuid(b.get("overlay") or GUID_OVERLAY_ZERO)
            if b.get("guid"):
                subprocess.run(["powercfg", "/setactive", b["guid"]], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
        elif t == "power_param":
            self._apply_power_param(b["sub"], b["setting"], b["ac"], b.get("dc"))
            self._refresh_power_params_cache(force=True)
        elif t == "nic_nagle":
            for inf in b.get("ifaces", []):
                path = rf"{self.TCP_IFACES_PATH}\{inf['guid']}"
                self._write_reg("HKLM", path, "TCPNoDelay", "dword", inf["ndVal"] if inf["ndExisted"] else None)
                self._write_reg("HKLM", path, "TcpAckFrequency", "dword", inf["ackVal"] if inf["ackExisted"] else None)
        elif t == "qos_gaming":
            self._apply_step(b, False)
        elif t == "nic_power":
            for s in b.get("subs", []):
                self._write_reg("HKLM", s["subkey"], "PnPCapabilities", "dword", s["value"] if s["existed"] else None)
        elif t == "nic_rsc":
            self._apply_step({"type": "nic_rsc"}, False)
        elif t == "netsh_tcp":
            if not b.get("wasTuned", False):
                self._apply_step({"type": "netsh_tcp"}, False)
        elif t == "gpu_perf":
            for ent in b.get("entries", []):
                self._write_reg("HKLM", ent["subkey"], ent["name"], "dword", ent["value"] if ent["existed"] else None)
        elif t == "msi_mode":
            for ent in b.get("entries", []):
                self._write_reg("HKLM", ent["path"], "MSISupported", "dword", ent["value"] if ent["existed"] else None)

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
            return {"ok": False, "id": tweak_id, "error": "Твик не найден"}

        with self._lock:
            was_active = self._is_tweak_active(tweak)
            snap = None
            # Сохраняем бэкап только если твик ещё не был активен (чтобы откат не возвращал состояние ON)
            if enable and tweak_id not in self._backups and not was_active:
                snap = [self._snapshot_step(st) for st in tweak["steps"]]

            try:
                if not enable:
                    reverted = False
                    if tweak_id in self._backups:
                        for b in self._backups[tweak_id]:
                            self._revert_step(b)
                        del self._backups[tweak_id]
                        self._save_backups()
                        reverted = True
                    # Если после отката бэкапа параметр всё ещё ON (например, был включён до SystemHub) — выключаем принудительно
                    if self._is_tweak_active(tweak):
                        for st in tweak["steps"]:
                            self._apply_step(st, False)
                    actual = self._is_tweak_active(tweak)
                    if actual:
                        return {
                            "ok": False,
                            "id": tweak_id,
                            "enabled": True,
                            "error": f"Windows не дала отключить «{tweak['title']}» (возможно, параметр удерживается драйвером или политикой)",
                        }
                    return {"ok": True, "id": tweak_id, "enabled": False, "reverted": reverted}

                # Включение твика: при частичной ошибке откатываем уже применённые шаги
                applied_steps = []
                try:
                    for idx, st in enumerate(tweak["steps"]):
                        self._apply_step(st, True)
                        applied_steps.append(idx)
                except Exception:
                    if snap:
                        for idx in reversed(applied_steps):
                            try:
                                self._revert_step(snap[idx])
                            except Exception:
                                pass
                    raise

                actual = self._is_tweak_active(tweak)
                if not actual:
                    return {
                        "ok": False,
                        "id": tweak_id,
                        "enabled": False,
                        "error": f"Windows не применила «{tweak['title']}» (возможно, настройка ограничена драйвером или схемой питания)",
                    }

                if snap is not None:
                    self._backups[tweak_id] = snap
                    self._save_backups()
                return {"ok": True, "id": tweak_id, "enabled": True}
            except PermissionError:
                return {"ok": False, "id": tweak_id, "needsAdmin": True, "error": "Для системного твика нужны права администратора"}
            except Exception as e:
                return {"ok": False, "id": tweak_id, "error": str(e)}

    def revert_all(self) -> dict:
        reverted = 0
        errors = []
        with self._lock:
            for tid in list(self._backups.keys()):
                try:
                    for b in self._backups[tid]:
                        self._revert_step(b)
                    del self._backups[tid]
                    reverted += 1
                except PermissionError:
                    errors.append("Для отката части системных твиков нужны права администратора")
                except Exception as e:
                    errors.append(str(e))
            self._save_backups()
            self._refresh_net_flags_cache(force=True)
            self._refresh_power_params_cache(force=True)
        return {"ok": len(errors) == 0, "reverted": reverted, "needsAdmin": any(e and "администратор" in e for e in errors)}

    @staticmethod
    def create_restore_point() -> dict:
        ps = (
            '[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; '
            'Enable-ComputerRestore -Drive "$env:SystemDrive\\"; '
            'Checkpoint-Computer -Description "SystemHub Backup" -RestorePointType "MODIFY_SETTINGS"'
        )
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=35,
            )
            out = _decode_out(res.stdout).strip()
            err = _decode_out(res.stderr).strip()
            combined = (err + " " + out).strip()
            if res.returncode == 0 and "1440" not in combined and "already been created" not in combined.lower() and "уже создана" not in combined.lower():
                return {"ok": True}
            low = combined.lower()
            if "1440" in low or "already been created" in low or "frequency" in low or "24" in low or "уже создана" in low:
                return {"ok": False, "error": "Точка восстановления уже создавалась за последние 24 часа (лимит Windows)"}
            if "access" in low or "privilege" in low or "отказано" in low or "администратор" in low or "elevation" in low:
                return {"ok": False, "needsAdmin": True, "error": "Для создания точки восстановления нужны права администратора"}
            return {"ok": False, "error": combined[:180] or "Не удалось создать точку восстановления"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
