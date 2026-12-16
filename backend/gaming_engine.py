# -*- coding: utf-8 -*-
"""
Игровой модуль SystemHub:
  - Управление высоким разрешением таймера Windows (0.5 мс через NtSetTimerResolution)
  - Авто-буст при запуске игр (приоритет High + таймер 0.5 мс + очистка ОЗУ)
  - ISLC-режим: тихий автосброс кэшированной памяти (Standby RAM) при нехватке свободной памяти в игре
  - Game Focus: мягкое понижение приоритета тяжёлого фона (браузеры/торренты/лаунчеры) на время катки с откатом после выхода
  - Детектор «воров FPS» и оверлеев + сравнение «Было / Стало»
"""

from network_engine import ping_all_servers
import ctypes
from ctypes import wintypes
import glob
import json
import os
import re
import shutil
import subprocess
import time
import winreg
import psutil

# Константы Win32 для Pavise-режима усыпления фона (EcoQoS + Memory Priority + CPU Sets)
PROCESS_SET_INFORMATION = 0x0200
PROCESS_SET_LIMITED_INFORMATION = 0x2000
ProcessMemoryPriority = 0
ProcessPowerThrottling = 4
PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1


class _PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
    _fields_ = [
        ("Version", wintypes.ULONG),
        ("ControlMask", wintypes.ULONG),
        ("StateMask", wintypes.ULONG),
    ]


class _MEMORY_PRIORITY_INFORMATION(ctypes.Structure):
    _fields_ = [("MemoryPriority", wintypes.ULONG)]


class _SYSTEM_CPU_SET_INFORMATION_CPUSET(ctypes.Structure):
    _fields_ = [
        ("Id", wintypes.ULONG),
        ("Group", wintypes.WORD),
        ("LogicalProcessorIndex", ctypes.c_ubyte),
        ("CoreIndex", ctypes.c_ubyte),
        ("LastLevelCacheIndex", ctypes.c_ubyte),
        ("NumaNodeIndex", ctypes.c_ubyte),
        ("EfficiencyClass", ctypes.c_ubyte),
        ("AllFlags", ctypes.c_ubyte),
        ("Reserved", wintypes.ULONG),
        ("AllocationTag", ctypes.c_uint64),
    ]


class _SYSTEM_CPU_SET_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.ULONG),
        ("Type", wintypes.ULONG),
        ("CpuSet", _SYSTEM_CPU_SET_INFORMATION_CPUSET),
    ]


CS2_PRO_VIDEO_PRESET = {
    "setting.mat_vsync": "0",
    "setting.r_low_latency": "1",
    "setting.shaderquality": "0",
    "setting.particle_detail": "0",
    "setting.r_ao_quality": "0",
    "setting.r_high_dynamic_range": "0",
    "setting.r_player_visibility_mode": "1",
    "setting.msaa_samples": "2",
    "setting.r_csgo_cmaa_enable": "0",
    "setting.csm_max_shadow_dist_override": "240",
}

CS2_RECOMMENDED_LAUNCH_OPTS = "+fps_max 0 +engine_low_latency_sleep_after_client_tick true"

WATCHED_GAMES = {
    "cs2.exe": "CS2",
    "valorant-win64-shipping.exe": "Valorant",
    "r5apex.exe": "Apex Legends",
    "dota2.exe": "Dota 2",
    "tslgame.exe": "PUBG",
    "fortniteclient-win64-shipping.exe": "Fortnite",
    "rustclient.exe": "Rust",
    "overwatch.exe": "Overwatch 2",
    "rainbowsix.exe": "Rainbow Six Siege",
    "rainbowsix_vulkan.exe": "Rainbow Six Siege",
    "gta5.exe": "GTA V",
    "gta5_enhanced.exe": "GTA V Enhanced",
    "escapefromtarkov.exe": "Escape from Tarkov",
    "fc25.exe": "EA Sports FC 25",
    "fc26.exe": "EA Sports FC 26",
    "deadlock.exe": "Deadlock",
    "marvel-win64-shipping.exe": "Marvel Rivals",
    "cyberpunk2077.exe": "Cyberpunk 2077",
}

BG_THROTTLE_NAMES = {
    "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "yandex.exe", "brave.exe",
    "qbittorrent.exe", "utorrent.exe", "bittorrent.exe",
    "epicgameslauncher.exe", "battle.net.exe", "onedrive.exe", "yandexdisk.exe", "steamwebhelper.exe",
}

FPS_THIEF_RULES = {
    "qbittorrent.exe": ("Торрент-клиент", "Забивает интернет-канал и диск в фоне — сильно повышает пинг и статтеры."),
    "utorrent.exe": ("Торрент-клиент", "Сильная нагрузка на диск и сеть во время матча."),
    "overwolf.exe": ("Оверлей Overwolf", "Известен просадками 1% Low FPS в CS2 и шутерах."),
    "wallpaper32.exe": ("Анимированные обои", "Загружает видеокарту и VRAM в фоне, если не включена авто-пауза."),
    "wallpaper64.exe": ("Анимированные обои", "Загружает видеокарту и VRAM в фоне."),
    "obs64.exe": ("OBS Studio", "Кодирование видео или перехват экрана отбирает до 5-15% GPU/CPU."),
    "chrome.exe": ("Браузер Chrome", "Держит открытые вкладки в ОЗУ и может отбирать ядра CPU."),
    "msedge.exe": ("Браузер Edge", "Фоновые вкладки и WebView2 занимают ОЗУ."),
    "yandex.exe": ("Яндекс Браузер", "Тяжёлый процесс в фоне, особенно при открытом видео."),
    "steamwebhelper.exe": ("Браузер Steam", "Многопроцессный интерфейс Steam, потребляет сотни МБ ОЗУ."),
    "epicgameslauncher.exe": ("Epic Games Launcher", "Часто качает фоновые патчи или рендерит окно на GPU."),
    "onedrive.exe": ("Облако OneDrive", "Может внезапно начать синхронизацию файлов и забить диск/сеть."),
    "gamebar.exe": ("Xbox Game Bar", "Оверлей записи Microsoft, добавляет инпут-лаг в играх."),
}


class GamingEngine:
    def __init__(self, data_dir: str = "."):
        self._ntdll = getattr(ctypes, "windll", None) and ctypes.windll.ntdll
        self._timer_locked = False
        self._last_game_name = None
        self._boosted_pids = set()
        self._lowered_pids = {}  # pid -> original nice
        self._last_standby_purge = 0.0
        self._baseline_path = os.path.join(data_dir, "benchmark-baseline.json")
        self._baseline_loaded = False
        self._baseline_cache = None
        self._affinity_backup = {}  # pid -> (orig_affinity_list, orig_ionice, used_cpu_sets)
        self._paused_services = []  # службы Windows Update, приостановленные на время катки
        self._cpu_topo = self._detect_cpu_topology()
        self._thermal_peak_cpu = None
        self._thermal_peak_gpu = None
        self._thermal_warn_count = 0
        self._last_thermal_warn_ts = 0.0

    @staticmethod
    def _detect_cpu_topology() -> dict:
        """Определяет P-ядра / E-ядра через GetSystemCpuSetInformation для мягкого CPU Sets планирования."""
        k32 = getattr(ctypes, "windll", None) and ctypes.windll.kernel32
        info = {"hybrid": False, "pCoreSetIds": [], "eCoreSetIds": [], "nonZeroSetIds": [], "totalLogical": os.cpu_count() or 1}
        if not k32 or not hasattr(k32, "GetSystemCpuSetInformation"):
            return info
        try:
            needed = wintypes.ULONG(0)
            k32.GetSystemCpuSetInformation(None, 0, ctypes.byref(needed), 0, 0)
            if needed.value <= 0:
                return info
            buf = (ctypes.c_ubyte * needed.value)()
            ok = k32.GetSystemCpuSetInformation(buf, needed.value, ctypes.byref(needed), 0, 0)
            if not ok:
                return info
            offset = 0
            entries = []
            while offset + 8 <= needed.value:
                sz = ctypes.c_ulong.from_buffer(buf, offset).value
                if sz < ctypes.sizeof(_SYSTEM_CPU_SET_INFORMATION) or offset + sz > needed.value:
                    break
                rec = _SYSTEM_CPU_SET_INFORMATION.from_buffer(buf, offset)
                if rec.Type == 0:
                    entries.append((rec.CpuSet.Id, rec.CpuSet.LogicalProcessorIndex, rec.CpuSet.EfficiencyClass))
                offset += sz
            if not entries:
                return info
            eff_classes = sorted({e[2] for e in entries})
            if len(eff_classes) >= 2:
                max_eff = eff_classes[-1]
                info["hybrid"] = True
                info["pCoreSetIds"] = [e[0] for e in entries if e[2] == max_eff]
                info["eCoreSetIds"] = [e[0] for e in entries if e[2] < max_eff]
            if len(entries) >= 6:
                info["nonZeroSetIds"] = [e[0] for e in entries if e[1] >= 2]
            info["totalLogical"] = len(entries)
        except Exception:
            pass
        return info

    @staticmethod
    def _set_process_eco_qos(pid: int, enable: bool) -> bool:
        """Переводит фоновый процесс в EcoQoS (Efficiency Mode) и снижает Memory Priority до 1 (как в Pavise-Game)."""
        k32 = getattr(ctypes, "windll", None) and ctypes.windll.kernel32
        if not k32 or not hasattr(k32, "SetProcessInformation"):
            return False
        h = k32.OpenProcess(PROCESS_SET_INFORMATION, False, int(pid))
        if not h:
            return False
        ok_any = False
        try:
            pt = _PROCESS_POWER_THROTTLING_STATE(
                PROCESS_POWER_THROTTLING_CURRENT_VERSION,
                PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
                PROCESS_POWER_THROTTLING_EXECUTION_SPEED if enable else 0,
            )
            if k32.SetProcessInformation(h, ProcessPowerThrottling, ctypes.byref(pt), ctypes.sizeof(pt)):
                ok_any = True
            mp = _MEMORY_PRIORITY_INFORMATION(1 if enable else 5)
            if k32.SetProcessInformation(h, ProcessMemoryPriority, ctypes.byref(mp), ctypes.sizeof(mp)):
                ok_any = True
        except Exception:
            pass
        finally:
            k32.CloseHandle(h)
        return ok_any

    @staticmethod
    def _set_process_cpu_sets(pid: int, set_ids: list) -> bool:
        """Мягкое закрепление процесса за набором ядер (CPU Sets) — безопасно для VAC/FACEIT."""
        k32 = getattr(ctypes, "windll", None) and ctypes.windll.kernel32
        if not k32 or not hasattr(k32, "SetProcessDefaultCpuSets"):
            return False
        h = k32.OpenProcess(PROCESS_SET_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            if not set_ids:
                return bool(k32.SetProcessDefaultCpuSets(h, None, 0))
            arr = (wintypes.ULONG * len(set_ids))(*set_ids)
            return bool(k32.SetProcessDefaultCpuSets(h, arr, len(set_ids)))
        except Exception:
            return False
        finally:
            k32.CloseHandle(h)

    def _pause_update_services(self):
        """Приостанавливает Windows Update / Delivery Optimization ровно на время игровой сессии."""
        if self._paused_services:
            return
        for svc, stop_cmd in (("wuauserv", "pause"), ("DoSvc", "stop")):
            try:
                q = subprocess.run(["sc", "query", svc], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=3)
                txt = (q.stdout or b"").decode("utf-8", errors="ignore")
                if "RUNNING" in txt.upper():
                    r = subprocess.run(["sc", stop_cmd, svc], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
                    if r.returncode == 0:
                        self._paused_services.append((svc, "continue" if stop_cmd == "pause" else "start"))
            except Exception:
                continue

    def restore_paused_services(self):
        """Возвращает приостановленные службы обновлений после выхода из игры."""
        for svc, resume_cmd in list(self._paused_services):
            try:
                subprocess.run(["sc", resume_cmd, svc], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
            except Exception:
                pass
        self._paused_services.clear()

    def get_timer_status(self) -> dict:
        if not self._ntdll:
            return {"currentMs": 15.6, "minMs": 15.6, "maxMs": 0.5, "locked": False}
        mn = ctypes.c_ulong()
        mx = ctypes.c_ulong()
        cur = ctypes.c_ulong()
        try:
            self._ntdll.NtQueryTimerResolution(ctypes.byref(mn), ctypes.byref(mx), ctypes.byref(cur))
            return {
                "currentMs": round(cur.value / 10000.0, 2),
                "minMs": round(mn.value / 10000.0, 2),
                "maxMs": round(mx.value / 10000.0, 2),
                "locked": self._timer_locked,
            }
        except Exception:
            return {"currentMs": 15.6, "minMs": 15.6, "maxMs": 0.5, "locked": False}

    def set_timer_05ms(self, enable: bool) -> dict:
        if not self._ntdll:
            return {"ok": False}
        cur = ctypes.c_ulong()
        try:
            res = self._ntdll.NtSetTimerResolution(ctypes.c_ulong(5000), ctypes.c_bool(bool(enable)), ctypes.byref(cur))
            if res == 0:
                self._timer_locked = bool(enable)
                return {"ok": True, "currentMs": round(cur.value / 10000.0, 2), "locked": self._timer_locked}
        except Exception:
            pass
        return {"ok": False}

    def restore_background_priorities(self):
        for pid, orig_nice in list(self._lowered_pids.items()):
            try:
                self._set_process_eco_qos(pid, False)
                self._set_process_cpu_sets(pid, [])
                p = psutil.Process(pid)
                p.nice(orig_nice)
                try:
                    p.ionice(psutil.IOPRIO_NORMAL)
                except Exception:
                    pass
            except Exception:
                pass
        self._lowered_pids.clear()
        self.restore_paused_services()

    def restore_game_optimizations(self):
        for pid, backup in list(self._affinity_backup.items()):
            orig_aff, orig_io, used_cpu_sets = backup if len(backup) == 3 else (backup[0], backup[1], False)
            try:
                if used_cpu_sets:
                    self._set_process_cpu_sets(pid, [])
                p = psutil.Process(pid)
                if orig_aff and not used_cpu_sets:
                    p.cpu_affinity(orig_aff)
                if orig_io is not None:
                    p.ionice(orig_io)
            except Exception:
                pass
        self._affinity_backup.clear()

    def _apply_game_anti_stutter(self, pid: int) -> bool:
        """Мягко сажает игру на P-ядра (гибридные Intel) или ядра 2..N через CPU Sets + повышает I/O приоритет."""
        applied = False
        try:
            p = psutil.Process(pid)
            if pid not in self._affinity_backup:
                try:
                    orig_aff = p.cpu_affinity()
                except Exception:
                    orig_aff = None
                try:
                    orig_io = p.ionice()
                except Exception:
                    orig_io = None
                used_sets = False
                target_sets = self._cpu_topo.get("pCoreSetIds") if self._cpu_topo.get("hybrid") else self._cpu_topo.get("nonZeroSetIds")
                if target_sets and len(target_sets) >= 4:
                    used_sets = self._set_process_cpu_sets(pid, target_sets)
                    if used_sets:
                        applied = True
                if not used_sets and orig_aff and len(orig_aff) >= 6:
                    target_cores = [c for c in orig_aff if c >= 2]
                    if len(target_cores) >= 4:
                        p.cpu_affinity(target_cores)
                        applied = True
                self._affinity_backup[pid] = (orig_aff, orig_io, used_sets)
            else:
                applied = True
            try:
                p.ionice(psutil.IOPRIO_HIGH)
                applied = True
            except Exception:
                pass
        except Exception:
            pass
        return applied

    def apply_borderless_window(self, target_exe: str = None) -> dict:
        """Превращает активное/запущенное окно игры в Borderless Fullscreen без чёрного экрана при Alt+Tab."""
        user32 = getattr(ctypes, "windll", None) and ctypes.windll.user32
        if not user32:
            return {"ok": False, "error": "Win32 User32 недоступен"}

        wanted_names = {target_exe.lower()} if target_exe else set(WATCHED_GAMES.keys())
        matched = []

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def enum_cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return True
            try:
                pname = psutil.Process(pid.value).name().lower()
            except Exception:
                return True
            if pname in wanted_names:
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    matched.append((hwnd, buf.value, pname))
            return True

        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        if not matched:
            return {"ok": False, "error": "Запустите поддерживаемую игру для перевода в Borderless"}

        hwnd, title, _ = matched[0]
        GWL_STYLE = -16
        GWL_EXSTYLE = -20
        WS_CAPTION = 0x00C00000
        WS_THICKFRAME = 0x00040000
        WS_MINIMIZEBOX = 0x00020000
        WS_MAXIMIZEBOX = 0x00010000
        WS_SYSMENU = 0x00080000
        WS_EX_DLGMODALFRAME = 0x00000001
        WS_EX_CLIENTEDGE = 0x00000200
        WS_EX_STATICEDGE = 0x00020000

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", ctypes.c_ulong)]

        try:
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            exstyle = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            new_style = style & ~(WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU)
            new_ex = exstyle & ~(WS_EX_DLGMODALFRAME | WS_EX_CLIENTEDGE | WS_EX_STATICEDGE)
            user32.SetWindowLongW(hwnd, GWL_STYLE, new_style)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_ex)

            mon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            user32.GetMonitorInfoW(mon, ctypes.byref(mi))
            r = mi.rcMonitor
            w = max(800, r.right - r.left)
            h = max(600, r.bottom - r.top)
            SWP_FRAMECHANGED = 0x0020
            SWP_NOZORDER = 0x0004
            SWP_SHOWWINDOW = 0x0040
            user32.SetWindowPos(hwnd, 0, r.left, r.top, w, h, SWP_FRAMECHANGED | SWP_NOZORDER | SWP_SHOWWINDOW)
            return {"ok": True, "title": title}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _apply_bg_focus(self, snapshot: list = None):
        if snapshot is not None:
            candidates = [(pid, name) for pid, name, _, _ in snapshot if name and name.lower() in BG_THROTTLE_NAMES]
        else:
            candidates = []
            for proc in psutil.process_iter(["pid", "name"]):
                n = proc.info.get("name") or ""
                if n.lower() in BG_THROTTLE_NAMES:
                    candidates.append((proc.info["pid"], n))
        e_cores = self._cpu_topo.get("eCoreSetIds") if self._cpu_topo.get("hybrid") else []
        for pid, _ in candidates:
            if pid in self._lowered_pids:
                continue
            try:
                p = psutil.Process(pid)
                orig = p.nice()
                if orig not in (psutil.IDLE_PRIORITY_CLASS, psutil.BELOW_NORMAL_PRIORITY_CLASS):
                    self._lowered_pids[pid] = orig
                    p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                    try:
                        p.ionice(psutil.IOPRIO_VERYLOW)
                    except Exception:
                        try:
                            p.ionice(psutil.IOPRIO_LOW)
                        except Exception:
                            pass
                    # Pavise-техника: Efficiency Mode (EcoQoS) + Memory Priority 1 + перенос на E-ядра
                    self._set_process_eco_qos(pid, True)
                    if e_cores:
                        self._set_process_cpu_sets(pid, e_cores)
            except Exception:
                continue
        self._pause_update_services()

    def check_and_apply_auto_boost(
        self,
        auto_boost: bool,
        auto_clean_ram: bool,
        manual_timer: bool,
        clean_ram_fn,
        auto_standby_islc: bool = False,
        standby_mb: int = 0,
        avail_gb: float = 8.0,
        purge_standby_fn=None,
        game_focus_bg: bool = False,
        snapshot: list = None,
        anti_stutter: bool = True,
        cpu_temp=None,
        gpu_temp=None,
        thermal_alerts: bool = True,
    ):
        found_game = None
        found_pids = []
        try:
            if snapshot is not None:
                for pid, name, _, _ in snapshot:
                    low = (name or "").lower()
                    if low in WATCHED_GAMES:
                        found_game = WATCHED_GAMES[low]
                        found_pids.append(pid)
            else:
                for proc in psutil.process_iter(["pid", "name"]):
                    low = (proc.info.get("name") or "").lower()
                    if low in WATCHED_GAMES:
                        found_game = WATCHED_GAMES[low]
                        found_pids.append(proc.info["pid"])
        except Exception:
            pass

        just_started = bool(found_game and found_game != self._last_game_name)
        priority_applied = False
        affinity_applied = False
        freed_mb = None
        standby_auto_freed = 0
        thermal_alert = None

        if cpu_temp is not None:
            self._thermal_peak_cpu = max(self._thermal_peak_cpu or 0, float(cpu_temp))
        if gpu_temp is not None:
            self._thermal_peak_gpu = max(self._thermal_peak_gpu or 0, float(gpu_temp))

        if thermal_alerts and (time.monotonic() - self._last_thermal_warn_ts) > 180:
            if cpu_temp is not None and float(cpu_temp) >= 89:
                self._thermal_warn_count += 1
                self._last_thermal_warn_ts = time.monotonic()
                thermal_alert = f"Высокий нагрев CPU ({cpu_temp}°C) — возможен троттлинг!"
            elif gpu_temp is not None and float(gpu_temp) >= 85:
                self._thermal_warn_count += 1
                self._last_thermal_warn_ts = time.monotonic()
                thermal_alert = f"Горячая видеокарта ({gpu_temp}°C) — проверьте охлаждение!"

        if found_game and auto_boost:
            for pid in found_pids:
                try:
                    p = psutil.Process(pid)
                    if pid not in self._boosted_pids:
                        p.nice(psutil.HIGH_PRIORITY_CLASS)
                        self._boosted_pids.add(pid)
                    priority_applied = True
                    if anti_stutter:
                        if self._apply_game_anti_stutter(pid):
                            affinity_applied = True
                except Exception:
                    pass
            if not anti_stutter and self._affinity_backup:
                self.restore_game_optimizations()
            if not self._timer_locked:
                self.set_timer_05ms(True)
            if just_started and auto_clean_ram and clean_ram_fn:
                try:
                    r = clean_ram_fn()
                    freed_mb = r.get("freedMb", 0)
                except Exception:
                    pass
            if game_focus_bg:
                self._apply_bg_focus(snapshot=snapshot)
            elif self._lowered_pids:
                self.restore_background_priorities()

            # ISLC-режим во время матча: если свободной мало (< 4.5 ГБ), а Standby > 2.2 ГБ
            if (
                auto_standby_islc
                and purge_standby_fn
                and standby_mb >= 2200
                and avail_gb <= 4.5
                and (time.monotonic() - self._last_standby_purge) > 90
            ):
                self._last_standby_purge = time.monotonic()
                pr = purge_standby_fn()
                standby_auto_freed = pr.get("freedMb", 0)
        else:
            self._boosted_pids.clear()
            if self._affinity_backup:
                self.restore_game_optimizations()
            if self._lowered_pids:
                self.restore_background_priorities()
            want_timer = bool(manual_timer)
            if self._timer_locked != want_timer:
                self.set_timer_05ms(want_timer)

        prev = self._last_game_name
        self._last_game_name = found_game
        timer_info = self.get_timer_status()
        return {
            "activeGame": found_game,
            "justStarted": just_started and bool(auto_boost),
            "justStopped": bool(prev and not found_game and auto_boost),
            "prevGame": prev,
            "priorityApplied": priority_applied,
            "affinityApplied": affinity_applied or bool(self._affinity_backup),
            "hybridCpu": bool(self._cpu_topo.get("hybrid")),
            "bgThrottledCount": len(self._lowered_pids),
            "pausedUpdatesCount": len(self._paused_services),
            "freedMb": freed_mb,
            "standbyAutoFreedMb": standby_auto_freed,
            "thermalPeakCpu": self._thermal_peak_cpu,
            "thermalPeakGpu": self._thermal_peak_gpu,
            "thermalWarnCount": self._thermal_warn_count,
            "thermalAlert": thermal_alert,
            **timer_info,
        }

    @staticmethod
    def detect_fps_thieves(snapshot: list = None) -> list:
        """Находит запущенные фоновые оверлеи, браузеры и торренты из общего снимка процессов (< 0.3 мс)."""
        found = {}
        if snapshot is not None:
            for _, name, rss, _ in snapshot:
                if not name:
                    continue
                low = name.lower()
                if low not in FPS_THIEF_RULES:
                    continue
                mb = rss / (1024 * 1024)
                title, reason = FPS_THIEF_RULES[low]
                rec = found.setdefault(low, {
                    "name": name,
                    "title": title,
                    "reason": reason,
                    "ramMb": 0.0,
                    "count": 0,
                })
                rec["ramMb"] += mb
                rec["count"] += 1
        else:
            for proc in psutil.process_iter(["name", "memory_info"]):
                try:
                    name = proc.info.get("name") or ""
                    low = name.lower()
                    if low not in FPS_THIEF_RULES:
                        continue
                    mi = proc.info.get("memory_info")
                    mb = (mi.rss / (1024 * 1024)) if mi else 0.0
                    title, reason = FPS_THIEF_RULES[low]
                    rec = found.setdefault(low, {
                        "name": name,
                        "title": title,
                        "reason": reason,
                        "ramMb": 0.0,
                        "count": 0,
                    })
                    rec["ramMb"] += mb
                    rec["count"] += 1
                except Exception:
                    continue
        items = list(found.values())
        for it in items:
            it["ramMb"] = round(it["ramMb"], 1)
        items.sort(key=lambda x: x["ramMb"], reverse=True)
        return items

    def save_baseline(self, metrics: dict, timer_ms: float) -> dict:
        snap = {
            "ts": round(time.time() * 1000),
            "ramAvailGb": metrics.get("ramAvailGb", 0),
            "standbyRamMb": metrics.get("standbyRamMb", 0),
            "processCount": metrics.get("processCount", 0),
            "timerMs": timer_ms,
        }
        try:
            with open(self._baseline_path, "w", encoding="utf-8") as f:
                json.dump(snap, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        self._baseline_cache = snap
        self._baseline_loaded = True
        return snap

    def load_baseline(self):
        if self._baseline_loaded:
            return self._baseline_cache
        self._baseline_loaded = True
        if os.path.exists(self._baseline_path):
            try:
                with open(self._baseline_path, "r", encoding="utf-8") as f:
                    self._baseline_cache = json.load(f)
                    return self._baseline_cache
            except Exception:
                pass
        self._baseline_cache = None
        return None

    def ping_servers(self, custom_servers: list = None) -> list:
        return ping_all_servers(custom_servers)

    @staticmethod
    def clean_game_caches() -> dict:
        dns_ok = False
        try:
            res = subprocess.run(["ipconfig", "/flushdns"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
            dns_ok = res.returncode == 0
        except Exception:
            pass

        local_app = os.environ.get("LOCALAPPDATA", "")
        cache_dirs = [
            os.path.join(local_app, "D3DSCache"),
            os.path.join(local_app, "NVIDIA", "DXCache"),
            os.path.join(local_app, "AMD", "DxCache"),
        ]
        freed_bytes = 0
        for dpath in cache_dirs:
            if not os.path.isdir(dpath):
                continue
            for entry in os.scandir(dpath):
                try:
                    if entry.is_file(follow_symlinks=False):
                        sz = entry.stat().st_size
                        os.unlink(entry.path)
                        freed_bytes += sz
                    elif entry.is_dir(follow_symlinks=False):
                        sz = 0
                        for root, _, files in os.walk(entry.path):
                            for fn in files:
                                try:
                                    sz += os.path.getsize(os.path.join(root, fn))
                                except Exception:
                                    pass
                        shutil.rmtree(entry.path, ignore_errors=False)
                        freed_bytes += sz
                except Exception:
                    continue

        return {
            "ok": True,
            "dnsFlushed": dns_ok,
            "freedMb": round(freed_bytes / (1024 * 1024), 1),
        }

    # === CS2 PRO TUNER (автопоиск Steam + cs2_video.txt + бэкап/откат) ===

    @staticmethod
    def _find_steam_path() -> str:
        for path, val_name in (
            (r"Software\Valve\Steam", "SteamPath"),
            (r"Software\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ) as k:
                    v, _ = winreg.QueryValueEx(k, val_name)
                    if v and os.path.isdir(str(v)):
                        return os.path.normpath(str(v))
            except Exception:
                pass
        for fallback in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam", r"D:\Steam"):
            if os.path.isdir(fallback):
                return fallback
        return ""

    @classmethod
    def _find_cs2_video_cfg(cls) -> str:
        steam = cls._find_steam_path()
        if not steam:
            return ""
        pattern = os.path.join(steam, "userdata", "*", "730", "local", "cfg", "cs2_video.txt")
        files = [p for p in glob.glob(pattern) if os.path.isfile(p)]
        if not files:
            return ""
        files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        return files[0]

    @staticmethod
    def _parse_kv_settings(text: str) -> dict:
        out = {}
        for m in re.finditer(r'"(setting\.[^"]+)"\s+"([^"]*)"', text):
            out[m.group(1)] = m.group(2)
        return out

    @classmethod
    def get_cs2_tuner_status(cls) -> dict:
        """Проверяет конфиг CS2 (cs2_video.txt), наличие бэкапа и процент соответствия Pro FPS пресету."""
        cfg_path = cls._find_cs2_video_cfg()
        if not cfg_path:
            return {
                "found": False,
                "path": "",
                "hasBackup": False,
                "optimizedCount": 0,
                "totalCount": len(CS2_PRO_VIDEO_PRESET),
                "isOptimized": False,
                "launchOptions": CS2_RECOMMENDED_LAUNCH_OPTS,
                "current": {},
            }
        try:
            text = open(cfg_path, "r", encoding="utf-8", errors="ignore").read()
        except Exception:
            text = ""
        cur = cls._parse_kv_settings(text)
        matched = 0
        for k, want in CS2_PRO_VIDEO_PRESET.items():
            val = str(cur.get(k, "")).strip()
            if val == want or (k == "setting.r_low_latency" and val in ("1", "2")):
                matched += 1
        bak = cfg_path + ".systemhub.bak"
        return {
            "found": True,
            "path": cfg_path,
            "hasBackup": os.path.isfile(bak),
            "optimizedCount": matched,
            "totalCount": len(CS2_PRO_VIDEO_PRESET),
            "isOptimized": matched >= len(CS2_PRO_VIDEO_PRESET) - 1,
            "launchOptions": CS2_RECOMMENDED_LAUNCH_OPTS,
            "current": {
                "vsync": cur.get("setting.mat_vsync", "?"),
                "reflex": cur.get("setting.r_low_latency", "?"),
                "ao": cur.get("setting.r_ao_quality", "?"),
                "shaders": cur.get("setting.shaderquality", "?"),
                "particles": cur.get("setting.particle_detail", "?"),
                "msaa": cur.get("setting.msaa_samples", "?"),
            },
        }

    @classmethod
    def apply_cs2_pro_preset(cls) -> dict:
        """Применяет проверенный Pro FPS пресет в cs2_video.txt с автоматическим бэкапом."""
        cfg_path = cls._find_cs2_video_cfg()
        if not cfg_path:
            return {"ok": False, "error": "Файл cs2_video.txt не найден (запустите CS2 хотя бы один раз через Steam)"}
        try:
            text = open(cfg_path, "r", encoding="utf-8", errors="ignore").read()
            bak = cfg_path + ".systemhub.bak"
            if not os.path.isfile(bak):
                shutil.copy2(cfg_path, bak)

            updated = text
            cur = cls._parse_kv_settings(text)
            for k, v in CS2_PRO_VIDEO_PRESET.items():
                if k == "setting.r_low_latency" and str(cur.get(k, "")).strip() == "2":
                    continue
                pat = re.compile(rf'("{re.escape(k)}"\s+")[^"]*(")')
                if pat.search(updated):
                    updated = pat.sub(rf'\g<1>{v}\g<2>', updated, count=1)
                else:
                    # Вставляем перед последней закрывающей скобкой блока video.cfg
                    pos = updated.rfind("}")
                    if pos != -1:
                        updated = updated[:pos] + f'\t"{k}"\t\t"{v}"\n' + updated[pos:]

            with open(cfg_path, "w", encoding="utf-8") as f:
                f.write(updated)
            return {"ok": True, "status": cls.get_cs2_tuner_status()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @classmethod
    def restore_cs2_backup(cls) -> dict:
        """Откатывает cs2_video.txt из резервной копии SystemHub."""
        cfg_path = cls._find_cs2_video_cfg()
        if not cfg_path:
            return {"ok": False, "error": "Файл cs2_video.txt не найден"}
        bak = cfg_path + ".systemhub.bak"
        if not os.path.isfile(bak):
            return {"ok": False, "error": "Резервная копия конфига CS2 не найдена"}
        try:
            shutil.copy2(bak, cfg_path)
            return {"ok": True, "status": cls.get_cs2_tuner_status()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @staticmethod
    def audit_fps_bottlenecks(tweaks_list: list, thieves_list: list = None) -> dict:
        """Радар тормозов FPS для CS2: проверяет главные системные ограничители и считает готовность ПК."""
        tmap = {t.get("id"): bool(t.get("enabled")) for t in (tweaks_list or [])}
        checks = [
            {
                "id": "disable_vbs_hvci",
                "title": "Изоляция ядра (VBS / HVCI)",
                "ok": tmap.get("disable_vbs_hvci", False),
                "okText": "Отключена (макс. CPU FPS)",
                "badText": "Активна — отбирает 5–15% FPS в CS2",
                "impact": "high",
                "fixTweakId": "disable_vbs_hvci",
                "weight": 25,
            },
            {
                "id": "global_timer_win11",
                "title": "Глобальный таймер 0.5 мс (Win 11)",
                "ok": tmap.get("global_timer_win11", False),
                "okText": "Активен глобально для CS2",
                "badText": "Только локально — CS2 не видит 0.5 мс",
                "impact": "high",
                "fixTweakId": "global_timer_win11",
                "weight": 20,
            },
            {
                "id": "disable_mpo",
                "title": "Windows MPO (MPO-GPU-FIX)",
                "ok": tmap.get("disable_mpo", False),
                "okText": "Отключён (плавный 1% Low и Alt+Tab)",
                "badText": "Включён — риск статтеров DWM/GPU",
                "impact": "high",
                "fixTweakId": "disable_mpo",
                "weight": 15,
            },
            {
                "id": "disable_core_parking",
                "title": "Парковка ядер CPU",
                "ok": tmap.get("disable_core_parking", False),
                "okText": "Выключена (все ядра активны)",
                "badText": "Ядра могут усыпляться в матче",
                "impact": "medium",
                "fixTweakId": "disable_core_parking",
                "weight": 15,
            },
            {
                "id": "gpu_cs2_perf",
                "title": "GPU Max Performance + TDR",
                "ok": tmap.get("gpu_cs2_perf", False),
                "okText": "Применён профиль макс. частот",
                "badText": "Стандартный энергосберегающий профиль",
                "impact": "medium",
                "fixTweakId": "gpu_cs2_perf",
                "weight": 15,
            },
            {
                "id": "msi_mode_gpu_nic",
                "title": "MSI Mode для GPU и сети",
                "ok": tmap.get("msi_mode_gpu_nic", False),
                "okText": "Включён (низкая задержка прерываний)",
                "badText": "Не настроен на всех контроллерах",
                "impact": "medium",
                "fixTweakId": "msi_mode_gpu_nic",
                "weight": 10,
            },
        ]
        score = sum(c["weight"] for c in checks if c["ok"])
        if thieves_list:
            score = max(0, score - min(15, len(thieves_list) * 5))
        return {
            "score": score,
            "thievesCount": len(thieves_list or []),
            "items": checks,
        }
