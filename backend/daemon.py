# -*- coding: utf-8 -*-
"""
Главный фоновый демон SystemHub:
  - NDJSON протокол stdin/stdout для Electron
  - Живой мониторинг CPU / RAM / дисков / сети / процессов
  - Очистка ОЗУ и временных файлов
  - Управление автозагрузкой, твиками с откатом и встроенными приложениями
"""

import json
import os
import sys
import threading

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
from appx_manager import list_bloat_apps, remove_appx_packages
from gaming_engine import GamingEngine
from network_engine import NetworkEngine

DEFAULT_CONFIG = {
    "pollIntervalSec": 2,
    "autoCleanRam": False,
    "autoCleanThresholdPct": 80,
    "gameAutoBoost": False,
    "gameAutoCleanRam": True,
    "manualTimer05ms": False,
    "wifiAntiScanOnGame": True,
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
        self.gaming = GamingEngine()
        self.network = NetworkEngine(DATA_DIR)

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
        return cfg

    def _save_config(self):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _send(self, msg: dict):
        with self._stdout_lock:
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

    def _emit_network_snapshot(self):
        info = self.network.get_network_overview()
        procs = self.network.get_network_processes(PROTECTED_PROCESSES, limit=14)
        self._send({"type": "network_info", "info": info, "procs": procs})

    def _emit_metrics(self, include_lists: bool = False):
        metrics = self.monitor.get_metrics()
        gaming_state = self.gaming.check_and_apply_auto_boost(
            bool(self.config.get("gameAutoBoost")),
            bool(self.config.get("gameAutoCleanRam", True)),
            bool(self.config.get("manualTimer05ms")),
            self.monitor.clean_ram,
        )
        self.network.sync_wifi_game_guard(
            gaming_state.get("activeGame"),
            bool(self.config.get("wifiAntiScanOnGame", True)) and bool(self.config.get("gameAutoBoost")),
        )
        payload = {
            "type": "metrics",
            "metrics": metrics,
            "gaming": gaming_state,
            "processes": self.monitor.get_processes(limit=75),
            "networkProcs": self.network.get_network_processes(PROTECTED_PROCESSES, limit=14),
            "config": self.config,
        }
        if include_lists:
            payload["startup"] = list_startup_items()
            payload["tweaks"] = self.tweaks.list_tweaks()
            if self.network._last_overview is None:
                threading.Thread(target=self._emit_network_snapshot, daemon=True).start()
            else:
                self._send({"type": "network_info", "info": self.network._last_overview, "procs": payload["networkProcs"]})
        self._send(payload)

    def _poll_loop(self):
        import time
        tick = 0
        while not self._stop.is_set():
            try:
                metrics = self.monitor.get_metrics()
                gaming_state = self.gaming.check_and_apply_auto_boost(
                    bool(self.config.get("gameAutoBoost")),
                    bool(self.config.get("gameAutoCleanRam", True)),
                    bool(self.config.get("manualTimer05ms")),
                    self.monitor.clean_ram,
                )
                self.network.sync_wifi_game_guard(
                    gaming_state.get("activeGame"),
                    bool(self.config.get("wifiAntiScanOnGame", True)) and bool(self.config.get("gameAutoBoost")),
                )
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

                net_procs = self.network.get_network_processes(PROTECTED_PROCESSES, limit=14)
                payload = {
                    "type": "metrics",
                    "metrics": metrics,
                    "gaming": gaming_state,
                    "processes": self.monitor.get_processes(limit=75),
                    "networkProcs": net_procs,
                    "config": self.config,
                }
                if tick == 0:
                    payload["startup"] = list_startup_items()
                    payload["tweaks"] = self.tweaks.list_tweaks()
                    threading.Thread(target=self._emit_network_snapshot, daemon=True).start()
                self._send(payload)
                tick += 1
            except Exception:
                pass

            interval = max(1, min(10, int(self.config.get("pollIntervalSec", 2))))
            self._poll_trigger.wait(timeout=interval)
            self._poll_trigger.clear()

    def _handle_command(self, cmd: dict):
        action = cmd.get("action")

        if action == "get_all":
            self._emit_metrics(include_lists=True)

        elif action == "refresh_startup":
            self._send({"type": "startup_list", "items": list_startup_items()})

        elif action == "toggle_startup":
            res = toggle_startup_item(cmd.get("id"), bool(cmd.get("enabled")))
            self._send({"type": "action_result", "action": action, **res})
            self._send({"type": "startup_list", "items": list_startup_items()})

        elif action == "delete_startup":
            res = delete_startup_item(cmd.get("id"))
            self._send({"type": "action_result", "action": action, **res})
            self._send({"type": "startup_list", "items": list_startup_items()})

        elif action == "kill_process":
            res = self.monitor.kill_process_group(cmd.get("name"))
            if res.get("ok"):
                self._send({"type": "toast", "body": f"Выгружено ({cmd.get('name')}): ~{res.get('freedMb', 0)} МБ"})
            else:
                self._send({"type": "toast", "body": res.get("error", "Не удалось завершить процесс")})
            self._poll_trigger.set()

        elif action == "clean_ram":
            res = self.monitor.clean_ram()
            self._send({"type": "toast", "body": f"Оперативная память очищена: освобождено {res.get('freedMb', 0)} МБ"})
            self._send({"type": "action_result", "action": action, **res})
            self._poll_trigger.set()

        elif action == "clean_temp":
            res = self.monitor.clean_temp_files()
            self._send({"type": "toast", "body": f"Временные файлы очищены: {res.get('freedMb', 0)} МБ"})
            self._send({"type": "action_result", "action": action, **res})

        elif action == "game_boost":
            ram_res = self.monitor.clean_ram()
            temp_res = self.monitor.clean_temp_files()
            for tid in ("game_mode", "disable_game_dvr", "disable_fse", "raw_mouse"):
                self.tweaks.apply_tweak(tid, True)
            self._send({
                "type": "toast",
                "body": f"Игровой буст: ОЗУ +{ram_res.get('freedMb', 0)} МБ, Temp +{temp_res.get('freedMb', 0)} МБ",
            })
            self._emit_metrics(include_lists=True)

        elif action == "refresh_tweaks":
            self._send({"type": "tweaks_list", "items": self.tweaks.list_tweaks()})

        elif action == "apply_tweak":
            res = self.tweaks.apply_tweak(cmd.get("id"), bool(cmd.get("enabled")))
            self._send({"type": "action_result", "action": action, **res})
            self._send({"type": "tweaks_list", "items": self.tweaks.list_tweaks()})

        elif action == "revert_all_tweaks":
            res = self.tweaks.revert_all()
            if res.get("ok"):
                self._send({"type": "toast", "body": f"Откачено изменений: {res.get('reverted', 0)}"})
            self._send({"type": "action_result", "action": action, **res})
            self._send({"type": "tweaks_list", "items": self.tweaks.list_tweaks()})

        elif action == "create_restore_point":
            def _bg():
                res = self.tweaks.create_restore_point()
                if res.get("ok"):
                    self._send({"type": "toast", "body": "Точка восстановления Windows создана"})
                self._send({"type": "action_result", "action": action, **res})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "refresh_apps":
            def _bg():
                items = list_bloat_apps()
                self._send({"type": "apps_list", "items": items})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "remove_apps":
            pkg_ids = cmd.get("packageIds") or []
            def _bg():
                res = remove_appx_packages(pkg_ids)
                self._send({"type": "toast", "body": f"Удалено приложений: {res.get('removed', 0)}"})
                self._send({"type": "apps_list", "items": list_bloat_apps()})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "set_config":
            patch = cmd.get("config", {})
            if isinstance(patch, dict):
                self.config.update(patch)
                self._save_config()
                self._poll_trigger.set()

        elif action == "ping_servers":
            def _bg():
                res = self.gaming.ping_servers()
                self._send({"type": "ping_result", "items": res})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "clean_game_caches":
            def _bg():
                res = self.gaming.clean_game_caches()
                dns_txt = "DNS сброшен" if res.get("dnsFlushed") else "Кэш"
                self._send({"type": "toast", "body": f"{dns_txt}, кэш шейдеров очищен: {res.get('freedMb', 0)} МБ"})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "refresh_network":
            threading.Thread(target=self._emit_network_snapshot, daemon=True).start()

        elif action == "benchmark_dns":
            def _bg():
                res = self.network.benchmark_dns()
                self._send({"type": "dns_benchmark", "items": res})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "set_dns_preset":
            preset_id = cmd.get("presetId")
            def _bg():
                res = self.network.set_dns_preset(preset_id)
                if res.get("ok"):
                    self._send({"type": "toast", "body": f"DNS обновлён: {res['preset']['name']}"})
                self._send({"type": "action_result", "action": action, **res})
                self._emit_network_snapshot()
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "set_wifi_autoconfig":
            enabled = bool(cmd.get("enabled", True))
            def _bg():
                res = self.network.set_wifi_autoconfig(enabled, by_game=False)
                if res.get("ok"):
                    msg = "Фоновый поиск Wi-Fi включён" if enabled else "Фоновый поиск Wi-Fi отключён (анти-спайк)"
                    self._send({"type": "toast", "body": msg})
                self._send({"type": "action_result", "action": action, **res})
                self._emit_network_snapshot()
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "flush_network":
            def _bg():
                res = self.network.flush_network_stack()
                self._send({"type": "toast", "body": "Кэш DNS, ARP и маршрутов очищен"})
                self._send({"type": "action_result", "action": action, **res})
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "run_traceroute":
            host = cmd.get("host", "162.254.198.1")
            def _bg():
                res = self.network.run_traceroute(host)
                self._send({"type": "traceroute_result", **res})
            threading.Thread(target=_bg, daemon=True).start()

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
            threading.Thread(target=_bg, daemon=True).start()

        elif action == "start_live_ping":
            self._start_live_ping(cmd.get("host"))

        elif action == "stop_live_ping":
            self._stop_live_ping()

        elif action == "quit":
            self._stop_live_ping()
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


if __name__ == "__main__":
    SystemHubDaemon().run()
