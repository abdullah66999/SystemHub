# -*- coding: utf-8 -*-
"""
Главный фоновый демон SystemHub:
  - NDJSON протокол stdin/stdout для Electron
  - Живой мониторинг CPU / RAM / Standby Cache / дисков / сети / процессов
  - Очистка ОЗУ, Standby List (ISLC), геймерских кэшей и анализатор места на диске
  - Игровой авто-буст, Game Focus и системные твики (включая Windows AI деблоат) с откатом
  - Сетевой движок (радар 1с, DNS бенчмарк, CGNAT трассировка, Bufferbloat тест, свои IP)
  - Встроенный ИИ-помощник Google Gemini через прямой доступ / Vercel-релей / прокси
"""

import gc
import json
import os
import sys
import threading
import time

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
sys.stdin.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
DATA_DIR = os.environ.get("SYSTEMHUB_DATA_DIR") or ROOT_DIR
os.makedirs(DATA_DIR, exist_ok=True)
CONFIG_PATH = os.path.join(DATA_DIR, "systemhub-config.json")

from sys_monitor import SystemMonitor, PROTECTED_PROCESSES
from startup_manager import list_startup_items, toggle_startup_item, delete_startup_item
from tweaks_engine import TweaksEngine
from appx_manager import (
    list_bloat_apps,
    remove_appx_packages,
    list_installed_programs,
    uninstall_program_and_clean,
    list_winget_catalog,
    install_winget_app,
)
from gaming_engine import GamingEngine
from network_engine import NetworkEngine
from disk_cleaner import (
    scan_junk_categories,
    clean_junk_categories,
    analyze_disk_space,
    find_large_files,
    send_to_recycle_bin,
)
from ai_engine import AiEngine
from antivirus_engine import AntivirusEngine
from logs_doctor import (
    collect_windows_health_logs,
    fix_gpu_crash_action,
    reset_network_deep_action,
    repair_system_files_action,
    clean_crash_dumps_action,
)

DEFAULT_RELAY_URL = "https://systemhub-gemini-relay.vercel.app"

DEFAULT_CONFIG = {
    "pollIntervalSec": 2,
    "autoCleanRam": False,
    "autoCleanThresholdPct": 80,
    "gameAutoBoost": False,
    "gameAutoCleanRam": True,
    "autoStandbyIslc": True,
    "gameFocusBg": False,
    "gameAntiStutter": True,
    "gamingHudOverlay": False,
    "thermalAlerts": True,
    "manualTimer05ms": False,
    "wifiAntiScanOnGame": True,
    "antivirusGuard": False,
    "avDownloadGuard": False,
    "avClipperGuard": False,
    "customServers": [],
    "aiProvider": "auto",
    "aiBaseUrl": "",
    "geminiApiKey": "",
    "geminiRelayUrl": DEFAULT_RELAY_URL,
    "geminiProxyUrl": "",
    "geminiModel": "gemini-3.1-flash-lite-preview",
}


class SystemHubDaemon:
    def __init__(self):
        self._stdout_lock = threading.Lock()
        self._stop = threading.Event()
        self._poll_trigger = threading.Event()
        self._last_auto_clean = 0.0
        self._live_ping_stop = threading.Event()
        self._live_ping_thread = None

        self.config = self._load_config()
        self.monitor = SystemMonitor()
        self.tweaks = TweaksEngine(DATA_DIR)
        self.gaming = GamingEngine(DATA_DIR)
        self.network = NetworkEngine(DATA_DIR)
        self.ai = AiEngine()
        self.antivirus = AntivirusEngine(DATA_DIR)

        self._last_metrics = None
        self._last_gaming = None
        self._last_procs = []
        self._last_net_procs = []
        self._last_thieves = []
        self._last_ping = []
        self._last_traceroute = None
        self._last_bufferbloat = None
        self._ui_visible = True
        self._poll_tick = 0
        self._config_lock = threading.Lock()

    def _load_config(self) -> dict:
        cfg = dict(DEFAULT_CONFIG)
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                if isinstance(saved, dict):
                    cfg.update(saved)
            except Exception:
                pass
        # Подставляем встроенный Vercel-релей даже при сохранённом старом API-ключе,
        # чтобы в регионах с блокировкой Gemini облачный ИИ работал без VPN из коробки.
        if not (cfg.get("geminiRelayUrl") or "").strip() and not (cfg.get("geminiProxyUrl") or "").strip():
            cfg["geminiRelayUrl"] = DEFAULT_RELAY_URL
        return cfg

    def _save_config(self):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _send(self, msg: dict):
        if self._stop.is_set() or sys.stdout.closed:
            return
        with self._stdout_lock:
            if self._stop.is_set() or sys.stdout.closed:
                return
            try:
                sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
                sys.stdout.flush()
            except Exception:
                pass

    def _stop_live_ping(self):
        self._live_ping_stop.set()
        self._live_ping_thread = None

    def _start_live_ping(self, host: str):
        self._stop_live_ping()
        if not host:
            return
        ev = threading.Event()
        self._live_ping_stop = ev

        def _loop():
            while not self._stop.is_set() and not ev.is_set():
                try:
                    sample = self.network.probe_live_ping(host)
                    if not ev.is_set():
                        self._send({"type": "live_ping_tick", **sample})
                except Exception:
                    pass
                ev.wait(timeout=1.0)

        t = threading.Thread(target=_loop, name="LivePingRadar", daemon=True)
        self._live_ping_thread = t
        t.start()

    def _emit_config(self, client_rev=None):
        with self._config_lock:
            cfg = dict(self.config)
        msg = {"type": "config_updated", "config": cfg}
        if client_rev is not None:
            msg["clientRev"] = client_rev
        self._send(msg)

    def _emit_network_snapshot(self):
        info = self.network.get_network_overview()
        snap = self.monitor.snapshot_processes()
        pid_map = {pid: (name, rss / (1024 * 1024)) for pid, name, rss, _ in snap}
        procs = self.network.get_network_processes(PROTECTED_PROCESSES, limit=14, pid_map=pid_map)
        self._last_net_procs = procs
        self._send({"type": "network_info", "info": info, "procs": procs})

    def _collect_state(self, force_full: bool = False):
        full_ui = force_full or self._ui_visible
        need_snap = full_ui or bool(self.config.get("gameAutoBoost")) or bool(self.config.get("manualTimer05ms"))
        snap = self.monitor.snapshot_processes() if need_snap else None

        metrics = self.monitor.get_metrics(process_count=len(snap) if snap is not None else None)
        gaming_state = self.gaming.check_and_apply_auto_boost(
            bool(self.config.get("gameAutoBoost")),
            bool(self.config.get("gameAutoCleanRam", True)),
            bool(self.config.get("manualTimer05ms")),
            self.monitor.clean_ram,
            auto_standby_islc=bool(self.config.get("autoStandbyIslc", True)),
            standby_mb=metrics.get("standbyRamMb", 0),
            avail_gb=metrics.get("ramAvailGb", 8.0),
            purge_standby_fn=self.monitor.purge_standby_list,
            game_focus_bg=bool(self.config.get("gameFocusBg", False)),
            snapshot=snap,
            anti_stutter=bool(self.config.get("gameAntiStutter", True)),
            cpu_temp=metrics.get("cpuTempC"),
            gpu_temp=(metrics.get("gpu") or {}).get("tempC"),
            thermal_alerts=bool(self.config.get("thermalAlerts", True)),
        )
        if gaming_state.get("thermalAlert"):
            self._send({"type": "toast", "body": gaming_state["thermalAlert"]})
        self.network.sync_wifi_game_guard(
            gaming_state.get("activeGame"),
            bool(self.config.get("wifiAntiScanOnGame", True)) and bool(self.config.get("gameAutoBoost")),
        )

        if full_ui:
            procs = self.monitor.get_processes(limit=75, snapshot=snap)
            thieves = self.gaming.detect_fps_thieves(snapshot=snap)
            # Сетевые сокеты обновляем раз в 2 тика (каждые ~4с) или принудительно, используя уже снятый pid_map
            if force_full or (self._poll_tick % 2 == 0):
                pid_map = {pid: (name, rss / (1024 * 1024)) for pid, name, rss, _ in (snap or [])}
                net_procs = self.network.get_network_processes(PROTECTED_PROCESSES, limit=14, pid_map=pid_map)
            else:
                net_procs = self._last_net_procs
            self._last_procs = procs
            self._last_net_procs = net_procs
            self._last_thieves = thieves
        else:
            procs = self._last_procs
            net_procs = self._last_net_procs
            thieves = self._last_thieves

        baseline = self.gaming.load_baseline()
        self._last_metrics = metrics
        self._last_gaming = gaming_state

        # Не отправляем config в каждом тике metrics — конфиг синхронизируется отдельно через config_updated (убирает отскок тумблеров)
        payload = {
            "type": "metrics",
            "metrics": metrics,
            "gaming": gaming_state,
            "baseline": baseline,
        }
        if full_ui:
            payload["thieves"] = thieves
            payload["processes"] = procs
            payload["networkProcs"] = net_procs
        return payload

    def _emit_metrics(self, include_lists: bool = False):
        self._emit_config()
        payload = self._collect_state(force_full=True)
        if include_lists:
            def _bg_lists():
                self._send({"type": "startup_list", "items": list_startup_items(refresh_tasks=True)})
                self._send({"type": "tweaks_list", "items": self.tweaks.list_tweaks()})
                self._emit_network_snapshot()
            threading.Thread(target=_bg_lists, daemon=True).start()
        self._send(payload)

    def _poll_loop(self):
        tick = 0
        while not self._stop.is_set():
            try:
                self._poll_tick = tick
                payload = self._collect_state(force_full=(tick == 0))
                metrics = payload["metrics"]
                gaming_state = payload["gaming"]

                if gaming_state.get("justStarted"):
                    extra = f" · ОЗУ +{gaming_state['freedMb']} МБ" if gaming_state.get("freedMb") else ""
                    self._send({"type": "toast", "body": f"Игровой буст активен ({gaming_state['activeGame']}){extra}"})

                if (
                    self.config.get("autoCleanRam")
                    and metrics["ramPercent"] >= float(self.config.get("autoCleanThresholdPct", 80))
                    and (time.monotonic() - self._last_auto_clean) > 120
                ):
                    self._last_auto_clean = time.monotonic()
                    res = self.monitor.clean_ram()
                    if res.get("freedMb", 0) > 5:
                        self._send({"type": "toast", "body": f"Авто-очистка ОЗУ: освобождено {res['freedMb']} МБ"})

                if tick == 0:
                    self._emit_config()
                    def _init_lists():
                        self._send({"type": "startup_list", "items": list_startup_items(refresh_tasks=True)})
                        self._send({"type": "tweaks_list", "items": self.tweaks.list_tweaks()})
                        self._emit_network_snapshot()
                        self._send({"type": "av_status", **self.antivirus.get_status()})
                        self._send({"type": "av_quarantine", "items": self.antivirus.list_quarantine()})
                        self._send({"type": "av_exclusions", "items": self.antivirus.list_exclusions()})
                        self._send({"type": "av_history", "items": self.antivirus.list_history()})
                    threading.Thread(target=_init_lists, daemon=True).start()

                all_av_alerts = []
                proc_alerts = self.antivirus.check_background_guard(bool(self.config.get("antivirusGuard")))
                if proc_alerts:
                    all_av_alerts.extend(proc_alerts)
                dl_alerts = self.antivirus.check_download_guard(bool(self.config.get("avDownloadGuard")))
                if dl_alerts:
                    all_av_alerts.extend(dl_alerts)
                clip_alerts = self.antivirus.check_clipper_guard(bool(self.config.get("avClipperGuard")))
                if clip_alerts:
                    all_av_alerts.extend(clip_alerts)
                if all_av_alerts:
                    self._send({"type": "av_alert", "items": all_av_alerts})
                    self._send({"type": "av_history", "items": self.antivirus.list_history()})
                    first = all_av_alerts[0]
                    self._send({"type": "toast", "body": f"Защита: {first.get('name')}!"})

                self._send(payload)
                tick += 1
            except Exception:
                pass

            base_interval = max(1, min(10, int(self.config.get("pollIntervalSec", 2))))
            # Когда окно свёрнуто в трей — редкий энергосберегающий опрос (минимум CPU в играх)
            interval = base_interval if self._ui_visible else max(base_interval, 4)
            self._poll_trigger.wait(timeout=interval)
            self._poll_trigger.clear()

    def _run_bg(self, action: str, fn):
        """Запускает фоновую задачу с гарантированным перехватом исключений, чтобы кнопки UI не зависали."""
        def _wrapped():
            try:
                fn()
            except Exception as e:
                self._send({"type": "action_result", "action": action, "ok": False, "error": str(e)})
        threading.Thread(target=_wrapped, daemon=True).start()

    def _build_ai_snapshot(self) -> dict:
        """Формирует обезличенный снимок состояния ПК для ИИ без секретов и личных файлов."""
        tweak_summary = [
            {"id": t["id"], "cat": t["category"], "title": t["title"], "enabled": t["enabled"]}
            for t in self.tweaks.list_tweaks()
        ]
        av_last = self.antivirus._last_scan_report
        av_summary = None
        if isinstance(av_last, dict):
            av_summary = {
                "threatsCount": av_last.get("threatsCount", 0),
                "suspiciousCount": av_last.get("suspiciousCount", 0),
                "timestamp": av_last.get("timestamp"),
            }
        return {
            "metrics": self._last_metrics or {},
            "gaming": self._last_gaming or {},
            "networkOverview": self.network._last_overview or {},
            "lastPingServers": self._last_ping,
            "lastTraceroute": self._last_traceroute,
            "lastBufferbloat": self._last_bufferbloat,
            "lastSecurityScan": av_summary,
            "windowsErrorLogs": collect_windows_health_logs(),
            "topProcesses": [
                {"name": p["name"], "ramMb": p["ramMb"], "cpuPct": p["cpuPercent"], "protected": p["protected"]}
                for p in (self._last_procs or [])[:16]
            ],
            "networkProcesses": (self._last_net_procs or [])[:12],
            "availableTweaks": tweak_summary,
        }

    def _handle_command(self, cmd: dict):
        action = cmd.get("action")

        if action == "get_all":
            threading.Thread(target=lambda: self._emit_metrics(include_lists=True), daemon=True).start()

        elif action == "refresh_startup":
            def _bg():
                self._send({"type": "startup_list", "items": list_startup_items()})
                self._send({"type": "action_result", "action": action, "ok": True})
            self._run_bg(action, _bg)

        elif action == "toggle_startup":
            item_id = cmd.get("id")
            want_en = bool(cmd.get("enabled"))
            def _bg():
                res = toggle_startup_item(item_id, want_en)
                self._send({"type": "startup_list", "items": list_startup_items(refresh_tasks=str(item_id or "").startswith("TASK:"))})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "delete_startup":
            def _bg():
                res = delete_startup_item(cmd.get("id"))
                self._send({"type": "action_result", "action": action, **res})
                self._send({"type": "startup_list", "items": list_startup_items()})
            self._run_bg(action, _bg)

        elif action == "kill_process":
            res = self.monitor.kill_process_group(cmd.get("name"))
            if res.get("ok"):
                self._send({"type": "toast", "body": f"Выгружено ({cmd.get('name')}): ~{res.get('freedMb', 0)} МБ"})
            else:
                self._send({"type": "action_result", "action": action, **res})
            self._poll_trigger.set()

        elif action == "clean_ram":
            def _bg():
                res = self.monitor.clean_ram()
                if res.get("standbyPurged"):
                    msg = f"ОЗУ −{res.get('freedMb', 0)} МБ · Standby кэш −{res.get('standbyFreedMb', 0)} МБ (процессов: {res.get('trimmedProcesses', 0)})"
                elif not res.get("isAdmin"):
                    msg = f"Сброшено: −{res.get('freedMb', 0)} МБ (для чистки Standby кэша {res.get('standbyLeftMb', 0)} МБ включите Режим Админа)"
                else:
                    msg = f"Память очищена: освобождено {res.get('freedMb', 0)} МБ"
                self._send({"type": "toast", "body": msg})
                self._send({"type": "action_result", "action": action, **res})
                self._poll_trigger.set()
            self._run_bg(action, _bg)

        elif action == "clean_ram_heavy":
            kill_names = cmd.get("killNames") or []
            purge_sb = bool(cmd.get("purgeStandby", True))
            def _bg():
                res = self.monitor.clean_ram_heavy(kill_names, purge_standby=purge_sb)
                parts = []
                if res.get("killedApps"):
                    parts.append(f"Выгружено программ: {res['killedApps']}")
                parts.append(f"ОЗУ −{res.get('freedMb', 0)} МБ")
                if res.get("standbyPurged"):
                    parts.append(f"Standby −{res.get('standbyFreedMb', 0)} МБ")
                elif not res.get("isAdmin") and res.get("standbyLeftMb", 0) > 0:
                    parts.append(f"для Standby {res['standbyLeftMb']} МБ нужен Админ")
                self._send({"type": "toast", "body": " · ".join(parts)})
                self._send({"type": "action_result", "action": action, **res})
                self._poll_trigger.set()
            self._run_bg(action, _bg)

        elif action == "purge_standby":
            def _bg():
                res = self.monitor.purge_standby_list()
                if res.get("ok"):
                    self._send({"type": "toast", "body": f"Standby кэш сброшен (ISLC): освобождено ~{res.get('freedMb', 0)} МБ"})
                else:
                    res.setdefault("error", "Для сброса Standby-кэша (ISLC) нужны права администратора")
                self._send({"type": "action_result", "action": action, **res})
                self._poll_trigger.set()
            self._run_bg(action, _bg)

        elif action == "clean_temp":
            def _bg():
                res = self.monitor.clean_temp_files()
                self._send({"type": "toast", "body": f"Временные файлы очищены: {res.get('freedMb', 0)} МБ"})
                self._send({"type": "action_result", "action": action, **res})
                self._poll_trigger.set()
            self._run_bg(action, _bg)

        elif action == "game_boost":
            def _bg():
                ram_res = self.monitor.clean_ram()
                temp_res = self.monitor.clean_temp_files()
                applied = 0
                skipped_admin = 0
                for tid in ("game_mode", "disable_game_dvr", "disable_fse", "raw_mouse", "ultimate_power", "disable_usb_suspend"):
                    r = self.tweaks.apply_tweak(tid, True)
                    if r.get("ok"):
                        applied += 1
                    elif r.get("needsAdmin"):
                        skipped_admin += 1
                suffix = f", твиков: {applied}" + (" (для питания/USB включите Админа)" if skipped_admin else "")
                self._send({
                    "type": "toast",
                    "body": f"Игровой буст: ОЗУ −{ram_res.get('freedMb', 0)} МБ, Temp −{temp_res.get('freedMb', 0)} МБ{suffix}",
                })
                self._send({"type": "action_result", "action": action, "ok": True, "applied": applied})
                self._send({"type": "tweaks_list", "items": self.tweaks.list_tweaks()})
                self._poll_trigger.set()
            self._run_bg(action, _bg)

        elif action == "apply_borderless":
            def _bg():
                res = self.gaming.apply_borderless_window(cmd.get("exe"))
                if res.get("ok"):
                    self._send({"type": "toast", "body": f"Borderless включён: {res.get('title', 'Игра')}"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "cs2_tuner_status":
            def _bg():
                st = self.gaming.get_cs2_tuner_status()
                self._send({"type": "action_result", "action": action, "ok": True, "status": st})
            self._run_bg(action, _bg)

        elif action == "cs2_apply_preset":
            def _bg():
                res = self.gaming.apply_cs2_pro_preset()
                if res.get("ok"):
                    self._send({"type": "toast", "body": "Pro FPS пресет применён к cs2_video.txt (бэкап сохранён)"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "cs2_restore_backup":
            def _bg():
                res = self.gaming.restore_cs2_backup()
                if res.get("ok"):
                    self._send({"type": "toast", "body": "Конфиг CS2 (cs2_video.txt) откачен из резервной копии"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "save_baseline":
            m = self._last_metrics or self.monitor.get_metrics()
            g = self._last_gaming or self.gaming.get_timer_status()
            snap = self.gaming.save_baseline(m, g.get("currentMs", 15.6))
            self._send({"type": "toast", "body": "Зафиксирована точка «Было» — сравнение с текущим состоянием активно"})
            self._send({"type": "action_result", "action": action, "ok": True, "baseline": snap})
            self._poll_trigger.set()

        elif action == "refresh_tweaks":
            self._run_bg(action, lambda: self._send({"type": "tweaks_list", "items": self.tweaks.list_tweaks()}))

        elif action == "apply_tweak":
            tid = cmd.get("id")
            en = bool(cmd.get("enabled"))
            def _bg():
                res = self.tweaks.apply_tweak(tid, en)
                self._send({"type": "tweaks_list", "items": self.tweaks.list_tweaks()})
                if res.get("ok"):
                    self._send({"type": "toast", "body": "Параметр применён" if en else "Параметр отключён / откачен"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "revert_all_tweaks":
            def _bg():
                res = self.tweaks.revert_all()
                if res.get("ok"):
                    self._send({"type": "toast", "body": f"Откачено изменений: {res.get('reverted', 0)}"})
                elif res.get("needsAdmin"):
                    res.setdefault("error", "Для отката части системных твиков нужны права администратора")
                self._send({"type": "action_result", "action": action, **res})
                self._send({"type": "tweaks_list", "items": self.tweaks.list_tweaks()})
            self._run_bg(action, _bg)

        elif action == "create_restore_point":
            def _bg():
                res = self.tweaks.create_restore_point()
                if res.get("ok"):
                    self._send({"type": "toast", "body": "Точка восстановления Windows создана"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "refresh_apps":
            def _bg():
                items = list_bloat_apps()
                self._send({"type": "apps_list", "items": items})
                self._send({"type": "action_result", "action": action, "ok": True})
            self._run_bg(action, _bg)

        elif action == "remove_apps":
            pkg_ids = cmd.get("packageIds") or []
            def _bg():
                res = remove_appx_packages(pkg_ids)
                if res.get("ok"):
                    self._send({"type": "toast", "body": f"Удалено приложений: {res.get('removed', 0)}"})
                self._send({"type": "action_result", "action": action, **res})
                self._send({"type": "apps_list", "items": list_bloat_apps()})
            self._run_bg(action, _bg)

        elif action == "list_programs":
            def _bg():
                items = list_installed_programs()
                wg = list_winget_catalog()
                self._send({"type": "programs_list", "items": items, "winget": wg})
                self._send({"type": "action_result", "action": action, "ok": True})
            self._run_bg(action, _bg)

        elif action == "uninstall_program":
            prog = cmd.get("program") or {}
            def _bg():
                res = uninstall_program_and_clean(prog)
                if res.get("ok"):
                    left_msg = f" · хвосты: −{res['leftoversMb']} МБ" if res.get("leftoversMb") else ""
                    self._send({"type": "toast", "body": f"Удалено: {res.get('name', 'программа')}{left_msg}"})
                self._send({"type": "action_result", "action": action, **res})
                self._send({"type": "programs_list", "items": list_installed_programs(), "winget": list_winget_catalog()})
            self._run_bg(action, _bg)

        elif action == "install_winget":
            pkg_id = cmd.get("id", "")
            def _bg():
                res = install_winget_app(pkg_id)
                if res.get("ok"):
                    self._send({"type": "toast", "body": f"Установлено через WinGet: {pkg_id}"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "set_ui_visible":
            self._ui_visible = bool(cmd.get("visible", True))
            if self._ui_visible:
                self._poll_trigger.set()

        elif action == "set_config":
            patch = cmd.get("config", {})
            client_rev = cmd.get("clientRev")
            if isinstance(patch, dict):
                with self._config_lock:
                    self.config.update(patch)
                    self._save_config()
                self._emit_config(client_rev=client_rev)
                self._poll_trigger.set()

        elif action == "add_custom_server":
            name = (cmd.get("name") or "").strip()
            host = (cmd.get("host") or "").strip()
            if not host:
                self._send({"type": "action_result", "action": action, "ok": False, "error": "Укажите IP или домен сервера"})
                return
            with self._config_lock:
                srv_list = list(self.config.get("customServers") or [])
                srv_list = [s for s in srv_list if s.get("host") != host]
                srv_list.append({
                    "id": f"custom_{int(time.time() * 1000) % 1000000}",
                    "name": name or host,
                    "host": host,
                    "region": "Свой сервер",
                    "custom": True,
                })
                self.config["customServers"] = srv_list
                self._save_config()
            self._emit_config()
            self._send({"type": "toast", "body": f"Сервер добавлен: {name or host}"})

        elif action == "remove_custom_server":
            sid = cmd.get("id")
            with self._config_lock:
                srv_list = [s for s in (self.config.get("customServers") or []) if s.get("id") != sid and s.get("host") != sid]
                self.config["customServers"] = srv_list
                self._save_config()
            self._emit_config()
            self._send({"type": "toast", "body": "Свой сервер удалён"})

        elif action == "ping_servers":
            def _bg():
                res = self.gaming.ping_servers(self.config.get("customServers", []))
                self._last_ping = res
                self._send({"type": "ping_result", "items": res})
            self._run_bg(action, _bg)

        elif action == "clean_game_caches":
            def _bg():
                res = self.gaming.clean_game_caches()
                dns_txt = "DNS сброшен" if res.get("dnsFlushed") else "Кэш"
                self._send({"type": "toast", "body": f"{dns_txt}, кэш шейдеров очищен: {res.get('freedMb', 0)} МБ"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "refresh_network":
            def _bg():
                self._emit_network_snapshot()
                self._send({"type": "action_result", "action": action, "ok": True})
            self._run_bg(action, _bg)

        elif action == "benchmark_dns":
            def _bg():
                res = self.network.benchmark_dns()
                self._send({"type": "dns_benchmark", "items": res})
            self._run_bg(action, _bg)

        elif action == "set_dns_preset":
            preset_id = cmd.get("presetId")
            def _bg():
                res = self.network.set_dns_preset(preset_id)
                if res.get("ok"):
                    self._send({"type": "toast", "body": f"DNS обновлён: {res['preset']['name']}"})
                self._send({"type": "action_result", "action": action, **res})
                self._emit_network_snapshot()
            self._run_bg(action, _bg)

        elif action == "set_wifi_autoconfig":
            enabled = bool(cmd.get("enabled", True))
            def _bg():
                res = self.network.set_wifi_autoconfig(enabled, by_game=False)
                if res.get("ok"):
                    msg = "Фоновый поиск Wi-Fi включён" if enabled else "Фоновый поиск Wi-Fi отключён (анти-спайк)"
                    self._send({"type": "toast", "body": msg})
                self._send({"type": "action_result", "action": action, **res})
                self._emit_network_snapshot()
            self._run_bg(action, _bg)

        elif action == "flush_network":
            def _bg():
                res = self.network.flush_network_stack()
                self._send({"type": "toast", "body": "Кэш DNS, ARP и маршрутов очищен"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "run_traceroute":
            host = cmd.get("host", "162.254.198.1")
            def _bg():
                res = self.network.run_traceroute(host)
                self._last_traceroute = res
                self._send({"type": "traceroute_result", **res})
            self._run_bg(action, _bg)

        elif action == "run_bufferbloat":
            host = cmd.get("host", "1.1.1.1")
            def _bg():
                res = self.network.run_bufferbloat_test(host)
                self._last_bufferbloat = res
                self._send({"type": "bufferbloat_result", **res})
            self._run_bg(action, _bg)

        elif action == "turbo_network_boost":
            def _bg():
                ids = (
                    "cs2_udp_qos",
                    "tcp_nodelay_nagle",
                    "nic_low_latency",
                    "disable_net_throttling",
                    "tcp_no_heuristics",
                    "disable_delivery_opt",
                )
                needs_admin = False
                applied = 0
                for tid in ids:
                    r = self.tweaks.apply_tweak(tid, True)
                    if r.get("ok"):
                        applied += 1
                    elif r.get("needsAdmin"):
                        needs_admin = True
                        break
                if needs_admin:
                    self._send({
                        "type": "action_result",
                        "action": action,
                        "ok": False,
                        "needsAdmin": True,
                        "error": "Для комплексного буста сети запустите SystemHub от имени администратора",
                    })
                else:
                    self.network.flush_network_stack()
                    self._send({"type": "toast", "body": f"Турбо-сеть активирована: {applied} оптимизаций + сброс кэша"})
                    self._send({"type": "action_result", "action": action, "ok": True, "applied": applied})
                    self._send({"type": "tweaks_list", "items": self.tweaks.list_tweaks()})
                    self._emit_network_snapshot()
            self._run_bg(action, _bg)

        elif action == "start_live_ping":
            self._start_live_ping(cmd.get("host"))

        elif action == "stop_live_ping":
            self._stop_live_ping()

        elif action == "scan_junk":
            def _bg():
                items = scan_junk_categories()
                self._send({"type": "junk_scan", "items": items})
                self._send({"type": "action_result", "action": action, "ok": True})
            self._run_bg(action, _bg)

        elif action == "clean_junk":
            cat_ids = cmd.get("catIds") or []
            def _bg():
                res = clean_junk_categories(cat_ids)
                self._send({"type": "toast", "body": f"Очищено игрового/системного кэша: {res.get('freedMb', 0)} МБ"})
                self._send({"type": "action_result", "action": action, **res})
                self._send({"type": "junk_scan", "items": scan_junk_categories()})
            self._run_bg(action, _bg)

        elif action == "analyze_disk":
            drive = cmd.get("drive", "C:")
            def _bg():
                res = analyze_disk_space(drive)
                self._send({"type": "disk_analysis", **res})
                self._send({"type": "action_result", "action": action, "ok": bool(res.get("ok"))})
            self._run_bg(action, _bg)

        elif action == "find_large_files":
            drive = cmd.get("drive", "C:")
            min_mb = int(cmd.get("minMb", 300) or 300)
            def _bg():
                res = find_large_files(drive, min_mb=min_mb)
                self._send({"type": "large_files", **res})
                self._send({"type": "action_result", "action": action, "ok": bool(res.get("ok"))})
            self._run_bg(action, _bg)

        elif action == "recycle_file":
            path_str = cmd.get("path", "")
            def _bg():
                res = send_to_recycle_bin(path_str)
                if res.get("ok"):
                    self._send({"type": "toast", "body": "Файл перемещён в Корзину Windows"})
                self._send({"type": "action_result", "action": action, "path": path_str, **res})
            self._run_bg(action, _bg)

        elif action == "ai_test":
            def _bg():
                cfg = dict(self.config)
                for src, dst in (("provider", "aiProvider"), ("baseUrl", "aiBaseUrl"), ("apiKey", "geminiApiKey"), ("relayUrl", "geminiRelayUrl"), ("proxyUrl", "geminiProxyUrl"), ("model", "geminiModel")):
                    if src in cmd:
                        cfg[dst] = cmd[src]
                res = self.ai.test_connection(cfg)
                if res.get("ok"):
                    self._send({"type": "toast", "body": f"ИИ готов ({res.get('model')})"})
                self._send({"type": "ai_test_result", **res})
            self._run_bg(action, _bg)

        elif action == "ai_diagnose":
            focus = cmd.get("focus", "general")
            def _bg():
                snap = self._build_ai_snapshot()
                res = self.ai.diagnose_system(self.config, snap, focus)
                self._send({"type": "ai_response", **res})
            self._run_bg(action, _bg)

        elif action == "ai_chat":
            msg_text = cmd.get("message", "")
            history = cmd.get("history", [])
            def _bg():
                snap = self._build_ai_snapshot()
                res = self.ai.chat_with_context(self.config, msg_text, snap, history)
                self._send({"type": "ai_response", **res})
            self._run_bg(action, _bg)

        elif action == "ai_explain":
            kind = cmd.get("kind", "process")
            name = cmd.get("name", "")
            detail = cmd.get("detail", "")
            def _bg():
                res = self.ai.explain_item(self.config, kind, name, detail)
                self._send({"type": "ai_explain_result", **res})
            self._run_bg(action, _bg)

        elif action == "fix_gpu_crash":
            def _bg():
                res = fix_gpu_crash_action(self.gaming.clean_game_caches)
                if res.get("ok"):
                    self._send({"type": "toast", "body": res.get("message", "Кэш GPU сброшен")})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "reset_network_deep":
            def _bg():
                res = reset_network_deep_action()
                if res.get("ok"):
                    self._send({"type": "toast", "body": res.get("message", "Сетевой стек сброшен")})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "repair_system_files":
            def _bg():
                res = repair_system_files_action()
                if res.get("ok"):
                    self._send({"type": "toast", "body": res.get("message", "Проверка SFC / DISM завершена")})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "clean_crash_dumps":
            def _bg():
                res = clean_crash_dumps_action()
                if res.get("ok"):
                    self._send({"type": "toast", "body": f"Удалено дампов: {res.get('deleted', 0)} (-{res.get('freedMb', 0)} МБ)"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "av_status":
            def _bg():
                self._send({"type": "av_status", **self.antivirus.get_status()})
                self._send({"type": "av_quarantine", "items": self.antivirus.list_quarantine()})
                self._send({"type": "av_exclusions", "items": self.antivirus.list_exclusions()})
                self._send({"type": "av_history", "items": self.antivirus.list_history()})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "av_scan_system":
            mode = cmd.get("mode", "quick")
            def _bg():
                try:
                    def _prog(phase, pct):
                        self._send({"type": "av_scan_progress", "phase": phase, "percent": pct})
                    res = self.antivirus.scan_system(mode, progress_cb=_prog)
                    self._send({"type": "av_scan_result", **res})
                    self._send({"type": "av_status", **self.antivirus.get_status()})
                    self._send({"type": "av_history", "items": self.antivirus.list_history()})
                    self._send({"type": "action_result", "action": action, **res})
                    if res.get("threatsCount", 0) > 0:
                        self._send({"type": "toast", "body": f"Найдено угроз: {res['threatsCount']} · подозрительных: {res.get('suspiciousCount', 0)}"})
                    elif res.get("suspiciousCount", 0) > 0:
                        self._send({"type": "toast", "body": f"Угроз не найдено · есть {res['suspiciousCount']} подозрительных объектов"})
                    else:
                        self._send({"type": "toast", "body": f"Проверка завершена ({res.get('scannedObjects', 0)} объектов) — угроз не найдено"})
                    gc.collect()
                except Exception as e:
                    self._send({"type": "action_result", "action": action, "ok": False, "error": str(e)})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "av_scan_path":
            target_path = cmd.get("path", "")
            def _bg():
                try:
                    def _prog(phase, pct):
                        self._send({"type": "av_scan_progress", "phase": phase, "percent": pct})
                    res = self.antivirus.scan_target_path(target_path, progress_cb=_prog)
                    self._send({"type": "av_scan_result", **res})
                    self._send({"type": "av_history", "items": self.antivirus.list_history()})
                    self._send({"type": "action_result", "action": action, **res})
                    if not res.get("ok"):
                        return
                    if res.get("threatsCount", 0) > 0:
                        self._send({"type": "toast", "body": f"Внимание: найдено угроз {res['threatsCount']}!"})
                    elif res.get("suspiciousCount", 0) > 0:
                        self._send({"type": "toast", "body": f"Обнаружены подозрительные признаки ({res['suspiciousCount']})"})
                    else:
                        self._send({"type": "toast", "body": f"Проверено ({res.get('scannedFiles', 1)}) — чисто"})
                except Exception as e:
                    self._send({"type": "action_result", "action": action, "ok": False, "error": str(e)})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "av_update_rules":
            def _bg():
                try:
                    res = self.antivirus.update_yara_forge_rules()
                    self._send({"type": "av_status", **self.antivirus.get_status()})
                    self._send({"type": "action_result", "action": action, **res})
                    if res.get("ok"):
                        self._send({"type": "toast", "body": f"База YARA-Forge обновлена: {res.get('rulesCount', 0)} правил"})
                except Exception as e:
                    self._send({"type": "action_result", "action": action, "ok": False, "error": str(e)})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "av_quarantine":
            path_to_q = cmd.get("path", "")
            reason = cmd.get("reason", "")
            def _bg():
                res = self.antivirus.quarantine_file(path_to_q, reason)
                if res.get("ok"):
                    self._send({"type": "av_quarantine", "items": res.get("items", [])})
                    self._send({"type": "av_status", **self.antivirus.get_status()})
                    self._send({"type": "toast", "body": "Файл остановлен и изолирован в карантин"})
                self._send({"type": "action_result", "action": action, **res})
                self._poll_trigger.set()
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "av_restore":
            qid = cmd.get("id", "")
            def _bg():
                res = self.antivirus.restore_quarantine(qid)
                if res.get("ok"):
                    self._send({"type": "av_quarantine", "items": res.get("items", [])})
                    self._send({"type": "av_status", **self.antivirus.get_status()})
                    self._send({"type": "toast", "body": "Файл восстановлен из карантина"})
                self._send({"type": "action_result", "action": action, **res})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "av_delete_quarantine":
            qid = cmd.get("id", "")
            def _bg():
                res = self.antivirus.delete_quarantine(qid)
                if res.get("ok"):
                    self._send({"type": "av_quarantine", "items": res.get("items", [])})
                    self._send({"type": "av_status", **self.antivirus.get_status()})
                    self._send({"type": "toast", "body": "Файл удалён из карантина навсегда"})
                self._send({"type": "action_result", "action": action, **res})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "av_ai_analyze":
            finding = cmd.get("finding") or {}
            def _bg():
                res = self.ai.analyze_security_finding(self.config, finding)
                self._send({"type": "av_ai_result", **res})
            self._run_bg(action, _bg)

        elif action == "av_scan_url":
            url = cmd.get("url", "")
            def _bg():
                res = self.antivirus.scan_url(url)
                self._send({"type": "av_url_result", **res})
                self._send({"type": "av_history", "items": self.antivirus.list_history()})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "av_firewall_list":
            def _bg():
                res = self.antivirus.list_firewall()
                self._send({"type": "av_firewall", **res})
                self._send({"type": "action_result", "action": action, "ok": True})
            self._run_bg(action, _bg)

        elif action == "av_firewall_block":
            exe_path = cmd.get("path", "")
            label = cmd.get("label", "")
            def _bg():
                res = self.antivirus.block_firewall(exe_path, label)
                if res.get("ok"):
                    self._send({"type": "toast", "body": f"Фаервол: доступ в сеть заблокирован ({res.get('name')})"})
                    self._send({"type": "av_firewall", **self.antivirus.list_firewall()})
                    self._send({"type": "av_history", "items": self.antivirus.list_history()})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "av_firewall_unblock":
            rule_name = cmd.get("ruleName", "")
            def _bg():
                res = self.antivirus.unblock_firewall(rule_name)
                if res.get("ok"):
                    self._send({"type": "toast", "body": "Блокировка в фаерволе снята"})
                    self._send({"type": "av_firewall", **self.antivirus.list_firewall()})
                    self._send({"type": "av_history", "items": self.antivirus.list_history()})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "av_exclusions_list":
            self._run_bg(action, lambda: self._send({"type": "av_exclusions", "items": self.antivirus.list_exclusions()}))

        elif action == "av_exclusion_add":
            target_p = cmd.get("path", "")
            def _bg():
                res = self.antivirus.add_exclusion(target_p)
                if res.get("ok"):
                    self._send({"type": "av_exclusions", "items": res.get("items", [])})
                    self._send({"type": "av_status", **self.antivirus.get_status()})
                    self._send({"type": "av_history", "items": self.antivirus.list_history()})
                    self._send({"type": "toast", "body": "Добавлено в белый список антивируса"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "av_exclusion_remove":
            target_p = cmd.get("path", "")
            def _bg():
                res = self.antivirus.remove_exclusion(target_p)
                if res.get("ok"):
                    self._send({"type": "av_exclusions", "items": res.get("items", [])})
                    self._send({"type": "av_status", **self.antivirus.get_status()})
                    self._send({"type": "toast", "body": "Удалено из белого списка"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "av_history_clear":
            def _bg():
                res = self.antivirus.clear_history()
                self._send({"type": "av_history", "items": []})
                self._send({"type": "toast", "body": "Журнал безопасности очищен"})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "av_system_audit":
            def _bg():
                res = self.antivirus.audit_system_shield()
                self._send({"type": "av_system_audit", **res})
                self._send({"type": "action_result", "action": action, "ok": True})
            self._run_bg(action, _bg)

        elif action == "av_fix_proxy":
            def _bg():
                res = self.antivirus.fix_system_proxy()
                if res.get("ok"):
                    self._send({"type": "toast", "body": "Системный прокси и PAC-скрипт сброшены"})
                    self._send({"type": "av_system_audit", **self.antivirus.audit_system_shield()})
                    self._send({"type": "av_history", "items": self.antivirus.list_history()})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "av_clean_hosts":
            def _bg():
                res = self.antivirus.clean_hosts_entries()
                if res.get("ok"):
                    rem = res.get("removed", 0)
                    msg = f"Очищен hosts (удалено блокировок: {rem}, бэкап сохранён)" if rem > 0 else "Вредоносных блокировок в hosts не найдено"
                    self._send({"type": "toast", "body": msg})
                    self._send({"type": "av_system_audit", **self.antivirus.audit_system_shield()})
                    self._send({"type": "av_history", "items": self.antivirus.list_history()})
                self._send({"type": "action_result", "action": action, **res})
            self._run_bg(action, _bg)

        elif action == "quit":
            self._stop_live_ping()
            self.gaming.restore_background_priorities()
            self.network.sync_wifi_game_guard(None, False)
            self.gaming.set_timer_05ms(False)
            self._stop.set()
            self._poll_trigger.set()

    def run(self):
        poll_thread = threading.Thread(target=self._poll_loop, name="SysMonitorLoop", daemon=True)
        poll_thread.start()
        try:
            for line in sys.stdin:
                line = line.strip()
                if not line:
                    continue
                try:
                    cmd = json.loads(line)
                    self._handle_command(cmd)
                except Exception as e:
                    self._send({"type": "error", "message": str(e)})
                if self._stop.is_set():
                    break
        except KeyboardInterrupt:
            pass
        finally:
            self._stop.set()
            self._poll_trigger.set()
            poll_thread.join(timeout=1.5)


if __name__ == "__main__":
    SystemHubDaemon().run()
