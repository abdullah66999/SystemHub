# -*- coding: utf-8 -*-
"""
Игровой модуль SystemHub:
  - Управление высоким разрешением таймера Windows (0.5 мс через NtSetTimerResolution)
  - Авто-буст при запуске игр (приоритет процесса + таймер 0.5 мс + очистка ОЗУ)
  - Быстрый замер пинга и джиттера до игровых серверов (EU / СНГ)
  - Сброс DNS и кэша шейдеров DirectX (без удаления конфигов игр)
"""

from network_engine import ping_all_servers
import ctypes
import os
import shutil
import subprocess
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


class GamingEngine:
    def __init__(self):
        self._ntdll = getattr(ctypes, "windll", None) and ctypes.windll.ntdll
        self._timer_locked = False
        self._last_game_name = None
        self._boosted_pids = set()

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
            # 5000 (в единицах по 100 нс) = ровно 0.50 мс
            res = self._ntdll.NtSetTimerResolution(ctypes.c_ulong(5000), ctypes.c_bool(bool(enable)), ctypes.byref(cur))
            if res == 0:
                self._timer_locked = bool(enable)
                return {"ok": True, "currentMs": round(cur.value / 10000.0, 2), "locked": self._timer_locked}
        except Exception:
            pass
        return {"ok": False}

    def check_and_apply_auto_boost(self, auto_boost: bool, auto_clean_ram: bool, manual_timer: bool, clean_ram_fn):
        found_game = None
        found_pids = []
        try:
            for proc in psutil.process_iter(["pid", "name"]):
                low = (proc.info.get("name") or "").lower()
                if low in WATCHED_GAMES:
                    found_game = WATCHED_GAMES[low]
                    found_pids.append(proc.info["pid"])
        except Exception:
            pass

        just_started = bool(found_game and found_game != self._last_game_name)
        priority_applied = False
        freed_mb = None

        if found_game and auto_boost:
            # Ставим высокий приоритет процессам игры (безопасно пропускаем защищённые античитом)
            for pid in found_pids:
                try:
                    p = psutil.Process(pid)
                    if pid not in self._boosted_pids:
                        p.nice(psutil.HIGH_PRIORITY_CLASS)
                        self._boosted_pids.add(pid)
                    priority_applied = True
                except Exception:
                    pass
            if not self._timer_locked:
                self.set_timer_05ms(True)
            if just_started and auto_clean_ram and clean_ram_fn:
                try:
                    r = clean_ram_fn()
                    freed_mb = r.get("freedMb", 0)
                except Exception:
                    pass
        else:
            self._boosted_pids.clear()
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
            "freedMb": freed_mb,
            **timer_info,
        }

    def ping_servers(self) -> list:
        return ping_all_servers()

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
