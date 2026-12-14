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
import json
import os
import shutil
import subprocess
import time
import psutil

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
        self._affinity_backup = {}  # pid -> (orig_affinity_list, orig_ionice)
        self._thermal_peak_cpu = None
        self._thermal_peak_gpu = None
        self._thermal_warn_count = 0
        self._last_thermal_warn_ts = 0.0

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
                p = psutil.Process(pid)
                p.nice(orig_nice)
                try:
                    p.ionice(psutil.IOPRIO_NORMAL)
                except Exception:
                    pass
            except Exception:
                pass
        self._lowered_pids.clear()

    def restore_game_optimizations(self):
        for pid, (orig_aff, orig_io) in list(self._affinity_backup.items()):
            try:
                p = psutil.Process(pid)
                if orig_aff:
                    p.cpu_affinity(orig_aff)
                if orig_io is not None:
                    p.ionice(orig_io)
            except Exception:
                pass
        self._affinity_backup.clear()

    def _apply_game_anti_stutter(self, pid: int) -> bool:
        """Отвязывает игру от Core 0 (прерывания ОС) и повышает I/O приоритет — работает на любых CPU."""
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
                self._affinity_backup[pid] = (orig_aff, orig_io)
            orig_aff, _ = self._affinity_backup[pid]
            if orig_aff and len(orig_aff) >= 6:
                target_cores = [c for c in orig_aff if c >= 2]
                if len(target_cores) >= 4:
                    p.cpu_affinity(target_cores)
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
                        p.ionice(psutil.IOPRIO_LOW)
                    except Exception:
                        pass
            except Exception:
                continue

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
            "bgThrottledCount": len(self._lowered_pids),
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
