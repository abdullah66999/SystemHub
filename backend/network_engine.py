# -*- coding: utf-8 -*-
"""
Сетевой движок SystemHub для диагностики и стабилизации пинга (CS2 / шутеры):
  - Нативный Windows ICMP-пинг через iphlpapi.dll (без спама дочерних процессов)
  - Полная диагностика активного сетевого адаптера (Wi-Fi канал/сигнал, Ethernet, DNS, MTU)
  - Живой 1-секундный радар пинга с двойной проверкой «Сервер vs Роутер (Шлюз)»
  - Бенчмарк DNS по реальным UDP-запросам (порт 53) и переключение DNS в 1 клик
  - Быстрая трассировка маршрута с определением CGNAT (100.64.x.x) и узких мест
  - Безопасное управление фоновым сканированием Wi-Fi во время игр и мониторинг сетевых процессов
"""

from concurrent.futures import ThreadPoolExecutor
import ctypes
import ctypes.wintypes as wt
import ipaddress
import json
import os
import re
import socket
import subprocess
import time
import winreg
import psutil


# Проверенные серверные узлы для CS2 и СНГ/EU маршрутов
PING_SERVERS = [
    {"id": "msk", "name": "Москва · СНГ", "host": "77.88.8.8", "region": "RU / СНГ"},
    {"id": "cf", "name": "Европа · Edge", "host": "1.1.1.1", "region": "Быстрый маршрут"},
    {"id": "sto", "name": "Стокгольм · Valve", "host": "162.254.198.1", "region": "CS2 EU North"},
    {"id": "waw", "name": "Варшава · Valve", "host": "155.133.230.100", "region": "CS2 EU East"},
    {"id": "fra", "name": "Франкфурт · Valve", "host": "185.25.182.1", "region": "CS2 EU Central"},
    {"id": "vie", "name": "Вена · Valve", "host": "146.66.155.1", "region": "CS2 EU South"},
]

DNS_PRESETS = [
    {"id": "auto", "name": "Авто (DHCP провайдера)", "servers": [], "note": "Стандартные настройки роутера / провайдера"},
    {"id": "cloudflare", "name": "Cloudflare Gaming", "servers": ["1.1.1.1", "1.0.0.1"], "note": "Быстрый отклик и минимальные задержки резолва"},
    {"id": "yandex", "name": "Яндекс DNS (СНГ)", "servers": ["77.88.8.8", "77.88.8.1"], "note": "Оптимален для узлов по РФ и СНГ"},
    {"id": "google", "name": "Google Public DNS", "servers": ["8.8.8.8", "8.8.4.4"], "note": "Стабильная глобальная сеть Anycast"},
    {"id": "quad9", "name": "Quad9 DNS", "servers": ["9.9.9.9", "149.112.112.112"], "note": "Быстрые узлы и защита от вредоносных доменов"},
    {"id": "adguard", "name": "AdGuard DNS", "servers": ["94.140.14.14", "94.140.15.15"], "note": "Блокирует трекеры и лишнюю фоновую рекламу"},
]

NET_TAG_RULES = {
    "game": {"cs2.exe", "valorant-win64-shipping.exe", "dota2.exe", "r5apex.exe", "tslgame.exe", "deadlock.exe", "discord.exe", "steam.exe"},
    "vpn": {"xray.exe", "v2ray.exe", "hiddify.exe", "nekoray.exe", "nekobox.exe", "clash-verge.exe", "sing-box.exe", "wireguard.exe", "openvpn.exe", "amneziawg.exe", "amneziavpn.exe", "zapret.exe", "winws.exe"},
    "heavy": {"qbittorrent.exe", "utorrent.exe", "bittorrent.exe", "transmission-qt.exe", "epicgameslauncher.exe", "battle.net.exe", "onedrive.exe", "yandexdisk.exe", "steamwebhelper.exe"},
    "browser": {"chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "yandex.exe", "brave.exe"},
}


# Структуры Windows iphlpapi для быстрого нативного ICMP-пинга без запуска ping.exe
class _IP_OPTION_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Ttl", ctypes.c_ubyte),
        ("Tos", ctypes.c_ubyte),
        ("Flags", ctypes.c_ubyte),
        ("OptionsSize", ctypes.c_ubyte),
        ("OptionsData", ctypes.c_void_p),
    ]


class _ICMP_ECHO_REPLY(ctypes.Structure):
    _fields_ = [
        ("Address", wt.DWORD),
        ("Status", wt.ULONG),
        ("RoundTripTime", wt.ULONG),
        ("DataSize", wt.WORD),
        ("Reserved", wt.WORD),
        ("Data", ctypes.c_void_p),
        ("Options", _IP_OPTION_INFORMATION),
    ]


def _init_iphlpapi():
    lib = getattr(ctypes, "windll", None) and ctypes.windll.iphlpapi
    if not lib:
        return None
    lib.IcmpCreateFile.restype = wt.HANDLE
    lib.IcmpCloseHandle.argtypes = [wt.HANDLE]
    lib.IcmpCloseHandle.restype = wt.BOOL
    lib.IcmpSendEcho.argtypes = [
        wt.HANDLE,
        wt.DWORD,
        ctypes.c_void_p,
        wt.WORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wt.DWORD,
        wt.DWORD,
    ]
    lib.IcmpSendEcho.restype = wt.DWORD
    return lib


_IPHLPAPI = _init_iphlpapi()


def _decode_console(raw: bytes) -> str:
    if not raw:
        return ""
    for enc in ("utf-8", "cp866", "cp1251"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="ignore")


def icmp_ping_samples(host: str, count: int = 4, timeout_ms: int = 900) -> list:
    """Выполняет нативные ICMP Echo-запросы через iphlpapi.dll и возвращает список успешных RTT (мс)."""
    try:
        ip_str = socket.gethostbyname(host)
        addr = ctypes.c_uint32(int.from_bytes(socket.inet_aton(ip_str), "little")).value
    except Exception:
        return []

    if not _IPHLPAPI:
        return []

    h = _IPHLPAPI.IcmpCreateFile()
    if not h or h == wt.HANDLE(-1).value:
        return []

    rtts = []
    payload = b"SystemHubPingProbe123456"
    reply_buf = ctypes.create_string_buffer(ctypes.sizeof(_ICMP_ECHO_REPLY) + len(payload) + 64)
    try:
        for i in range(max(1, count)):
            res = _IPHLPAPI.IcmpSendEcho(
                h,
                addr,
                payload,
                len(payload),
                None,
                reply_buf,
                len(reply_buf),
                timeout_ms,
            )
            rep = _ICMP_ECHO_REPLY.from_buffer_copy(reply_buf)
            if res > 0 and rep.Status == 0:
                rtts.append(int(rep.RoundTripTime))
            if i + 1 < count:
                time.sleep(0.12)
    except Exception:
        pass
    finally:
        _IPHLPAPI.IcmpCloseHandle(h)
    return rtts


def ping_server_entry(srv: dict, count: int = 4, timeout_ms: int = 1100) -> dict:
    """Пингует сервер из PING_SERVERS и возвращает средний пинг, джиттер и потери."""
    rtts = icmp_ping_samples(srv["host"], count=count, timeout_ms=timeout_ms)
    if rtts:
        avg = round(sum(rtts) / len(rtts))
        jitter = max(rtts) - min(rtts) if len(rtts) > 1 else 0
        loss = round(((count - len(rtts)) / count) * 100)
        return {**srv, "ok": True, "avgMs": avg, "minMs": min(rtts), "maxMs": max(rtts), "jitterMs": jitter, "lossPct": max(0, loss)}
    return {**srv, "ok": False, "avgMs": None, "minMs": None, "maxMs": None, "jitterMs": None, "lossPct": 100}


def ping_all_servers(custom_servers: list = None) -> list:
    targets = list(PING_SERVERS)
    seen_hosts = {s["host"] for s in targets}
    for cs in (custom_servers or []):
        h = (cs.get("host") or "").strip()
        if not h or h in seen_hosts:
            continue
        seen_hosts.add(h)
        targets.append({
            "id": cs.get("id") or f"custom_{len(targets)}",
            "name": (cs.get("name") or h).strip(),
            "host": h,
            "region": cs.get("region") or "Свой сервер",
            "custom": True,
        })
    with ThreadPoolExecutor(max_workers=min(8, max(2, len(targets)))) as pool:
        return list(pool.map(ping_server_entry, targets))


def _format_link_speed(bps_or_str) -> str:
    if not bps_or_str:
        return "—"
    s = str(bps_or_str).strip()
    m = re.match(r"([\d.,]+)\s*(Gbps|Mbps|Гбит/с|Мбит/с)?", s, re.I)
    if not m:
        return s
    val = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "").lower()
    if "gbps" in unit or "гбит" in unit:
        return f"{round(val, 1):g} Гбит/с"
    if "mbps" in unit or "мбит" in unit:
        if val >= 1000:
            return f"{round(val / 1000, 1):g} Гбит/с"
        return f"{round(val):g} Мбит/с"
    return s


def _detect_dns_preset(servers: list, is_static: bool) -> str:
    if not is_static:
        return "auto"
    if not servers:
        return "auto"
    primary = servers[0]
    for p in DNS_PRESETS:
        if p["servers"] and p["servers"][0] == primary:
            return p["id"]
    return "custom"


def _is_cgnat_or_private(ip_str: str) -> str:
    try:
        ip = ipaddress.ip_address(ip_str)
        if ip in ipaddress.ip_network("100.64.0.0/10"):
            return "cgnat"
        if ip.is_private:
            return "private"
        return "public"
    except Exception:
        return "unknown"


class NetworkEngine:
    def __init__(self, data_dir: str):
        self._backup_path = os.path.join(data_dir, "network-backup.json")
        self._last_overview = None
        self._wifi_scan_disabled_by_game = False
        self._wifi_iface_locked = None

    @staticmethod
    def _run_ps(script: str, timeout: int = 8) -> tuple:
        full_ps = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; " + script
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", full_ps],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=timeout,
        )
        return res.returncode, _decode_console(res.stdout).strip(), _decode_console(res.stderr).strip()

    @staticmethod
    def _is_dns_static_in_registry(interface_guid: str) -> bool:
        if not interface_guid:
            return False
        path = rf"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\{interface_guid}"
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_READ) as k:
                val, _ = winreg.QueryValueEx(k, "NameServer")
                return bool(str(val).strip())
        except Exception:
            return False

    def get_network_overview(self) -> dict:
        ps = r"""
$r = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object RouteMetric, InterfaceMetric | Select-Object -First 1 InterfaceIndex, NextHop
if (-not $r) { '{}' ; exit 0 }
$ad = Get-NetAdapter -InterfaceIndex $r.InterfaceIndex -ErrorAction SilentlyContinue | Select-Object Name, InterfaceDescription, InterfaceIndex, InterfaceGuid, LinkSpeed, MediaType, PhysicalMediaType
$ip = Get-NetIPAddress -InterfaceIndex $r.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -First 1 IPAddress
$dns = @(Get-DnsClientServerAddress -InterfaceIndex $r.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty ServerAddresses)
$ipif = Get-NetIPInterface -InterfaceIndex $r.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -First 1 NlMtu
@{
  interfaceIndex = $r.InterfaceIndex
  gatewayIp = $r.NextHop
  adapterName = $ad.Name
  adapterDesc = $ad.InterfaceDescription
  adapterGuid = $ad.InterfaceGuid
  linkSpeed = $ad.LinkSpeed
  mediaType = $ad.MediaType
  localIp = $ip.IPAddress
  dnsServers = $dns
  mtu = $ipif.NlMtu
} | ConvertTo-Json -Compress
"""
        info = {
            "interfaceIndex": None,
            "adapterName": "Не определено",
            "adapterDesc": "",
            "connectionType": "Сеть",
            "isWifi": False,
            "linkSpeed": "—",
            "localIp": "—",
            "gatewayIp": "",
            "dnsServers": [],
            "dnsPresetId": "auto",
            "dnsStatic": False,
            "mtu": 1500,
            "wifiSsid": None,
            "wifiBand": None,
            "wifiChannel": None,
            "wifiSignalPct": None,
            "wifiRadio": None,
            "wifiAutoConfigEnabled": True,
        }
        try:
            code, out, _ = self._run_ps(ps, timeout=8)
            if code == 0 and out.startswith("{"):
                data = json.loads(out)
                if data:
                    idx = data.get("interfaceIndex")
                    ad_name = data.get("adapterName") or "Сеть"
                    ad_desc = data.get("adapterDesc") or ""
                    media = (data.get("mediaType") or "").lower()
                    is_wifi = "802.11" in media or "wireless" in ad_desc.lower() or "wi-fi" in ad_desc.lower() or "беспровод" in ad_name.lower()
                    dns_list = data.get("dnsServers") or []
                    if isinstance(dns_list, str):
                        dns_list = [dns_list]
                    is_static = self._is_dns_static_in_registry(data.get("adapterGuid") or "")

                    info.update({
                        "interfaceIndex": idx,
                        "adapterName": ad_name,
                        "adapterDesc": ad_desc,
                        "isWifi": is_wifi,
                        "connectionType": "Wi-Fi" if is_wifi else "Кабель Ethernet",
                        "linkSpeed": _format_link_speed(data.get("linkSpeed")),
                        "localIp": data.get("localIp") or "—",
                        "gatewayIp": data.get("gatewayIp") or "",
                        "dnsServers": dns_list,
                        "dnsStatic": is_static,
                        "dnsPresetId": _detect_dns_preset(dns_list, is_static),
                        "mtu": data.get("mtu") or 1500,
                    })

                    if is_wifi:
                        info.update(self._read_wifi_details(ad_name))
                        band = info.get("wifiBand")
                        if band:
                            info["connectionType"] = f"Wi-Fi {band}"

                    # Детектор активного VPN / прокси-конфликта для игровых пакетов
                    vpn_found = []
                    for p in psutil.process_iter(["name"]):
                        try:
                            n = p.info.get("name") or ""
                            if n.lower() in NET_TAG_RULES["vpn"] and n not in vpn_found:
                                vpn_found.append(n)
                        except Exception:
                            continue
                    ad_low = (ad_desc + " " + ad_name).lower()
                    tun_iface = any(k in ad_low for k in ("wintun", "wireguard", "tap-", "tun", "vpn", "sing-box", "nekobox"))
                    info["vpnActive"] = bool(vpn_found or tun_iface)
                    info["vpnNames"] = vpn_found
                    info["vpnTunnelRoute"] = tun_iface
        except Exception:
            pass

        self._last_overview = info
        return info

    @staticmethod
    def _read_wifi_details(adapter_name: str) -> dict:
        out = {}
        try:
            r1 = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
            txt1 = _decode_console(r1.stdout)
            m_ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", txt1, re.M)
            m_sig = re.search(r"(?:Signal|Сигнал)\s*:\s*(\d+)\s*%", txt1, re.M | re.I)
            m_band = re.search(r"(?:Band|Диапазон)\s*:\s*(.+)$", txt1, re.M | re.I)
            m_ch = re.search(r"(?:Channel|Канал)\s*:\s*(\d+)", txt1, re.M | re.I)
            m_rad = re.search(r"(?:Radio type|Тип радио)\s*:\s*(.+)$", txt1, re.M | re.I)
            if m_ssid:
                out["wifiSsid"] = m_ssid.group(1).strip()
            if m_sig:
                out["wifiSignalPct"] = int(m_sig.group(1))
            if m_band:
                out["wifiBand"] = m_band.group(1).strip().replace("GHz", "ГГц")
            if m_ch:
                out["wifiChannel"] = int(m_ch.group(1))
            if m_rad:
                out["wifiRadio"] = m_rad.group(1).strip()
        except Exception:
            pass

        try:
            r2 = subprocess.run(["netsh", "wlan", "show", "settings"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
            txt2 = _decode_console(r2.stdout)
            low = txt2.lower()
            ad_low = adapter_name.lower()
            for line in txt2.splitlines():
                ll = line.lower()
                if ad_low in ll and any(k in ll for k in ("автоматической конфигурации", "автонастрой", "auto configuration")):
                    if "отключен" in ll or "disabled" in ll:
                        out["wifiAutoConfigEnabled"] = False
                    elif "включен" in ll or "enabled" in ll:
                        out["wifiAutoConfigEnabled"] = True
                    break
        except Exception:
            pass
        return out

    @staticmethod
    def get_network_processes(protected_names: set, limit: int = 12, pid_map: dict = None) -> list:
        """Возвращает топ процессов с открытыми TCP/UDP сокетами (~10 мс с pid_map из общего снимка)."""
        groups = {}
        try:
            conns = psutil.net_connections(kind="inet")
        except Exception:
            return []

        pid_counts = {}
        for c in conns:
            pid = c.pid
            if not pid:
                continue
            rec = pid_counts.setdefault(pid, {"tcp": 0, "udp": 0})
            if c.type == socket.SOCK_DGRAM:
                rec["udp"] += 1
            else:
                rec["tcp"] += 1

        for pid, counts in pid_counts.items():
            try:
                if pid_map is not None:
                    info = pid_map.get(pid)
                    if not info:
                        continue
                    name, mem_mb = info
                else:
                    p = psutil.Process(pid)
                    name = p.name()
                    mem_mb = p.memory_info().rss / (1024 * 1024)
                low = name.lower()
                if low in protected_names or low == "system":
                    continue
            except Exception:
                continue

            role = "app"
            for tag, names_set in NET_TAG_RULES.items():
                if low in names_set:
                    role = tag
                    break

            g = groups.setdefault(low, {
                "name": name,
                "sockets": 0,
                "udpSockets": 0,
                "ramMb": 0.0,
                "role": role,
                "pidCount": 0,
            })
            g["sockets"] += counts["tcp"] + counts["udp"]
            g["udpSockets"] += counts["udp"]
            g["ramMb"] += mem_mb
            g["pidCount"] += 1

        role_priority = {"vpn": 0, "heavy": 1, "game": 2, "browser": 3, "app": 4}
        items = list(groups.values())
        for it in items:
            it["ramMb"] = round(it["ramMb"], 1)
        items.sort(key=lambda x: (role_priority.get(x["role"], 4), -x["sockets"]))
        return items[:limit]

    def benchmark_dns(self) -> list:
        """Замеряет реальную скорость UDP DNS-ответа (порт 53) и ICMP RTT до DNS-серверов."""
        ov = self._last_overview or self.get_network_overview()
        candidates = []
        gw = ov.get("gatewayIp")
        if gw:
            candidates.append({"id": "router", "name": f"Роутер / Провайдер ({gw})", "ip": gw})
        candidates.extend([
            {"id": "cloudflare", "name": "Cloudflare Gaming", "ip": "1.1.1.1"},
            {"id": "yandex", "name": "Яндекс DNS (СНГ)", "ip": "77.88.8.8"},
            {"id": "google", "name": "Google Public DNS", "ip": "8.8.8.8"},
            {"id": "quad9", "name": "Quad9 DNS", "ip": "9.9.9.9"},
            {"id": "adguard", "name": "AdGuard DNS", "ip": "94.140.14.14"},
        ])

        def _probe_one(c: dict) -> dict:
            ip = c["ip"]
            # Минимальный DNS A-запрос для valve.software
            pkt = b"\xab\xcd\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x05valve\x08software\x00\x00\x01\x00\x01"
            times = []
            for _ in range(3):
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.settimeout(0.95)
                t0 = time.perf_counter()
                try:
                    s.sendto(pkt, (ip, 53))
                    s.recvfrom(512)
                    times.append(round((time.perf_counter() - t0) * 1000, 1))
                except Exception:
                    pass
                finally:
                    s.close()
            icmp = icmp_ping_samples(ip, count=2, timeout_ms=700)
            dns_ms = sorted(times)[len(times) // 2] if times else None
            icmp_ms = round(sum(icmp) / len(icmp)) if icmp else None
            return {
                **c,
                "ok": dns_ms is not None,
                "dnsMs": dns_ms,
                "icmpMs": icmp_ms,
            }

        with ThreadPoolExecutor(max_workers=6) as pool:
            res = list(pool.map(_probe_one, candidates))
        res.sort(key=lambda x: (0 if x["ok"] else 1, x["dnsMs"] if x["dnsMs"] is not None else 9999))
        return res

    def set_dns_preset(self, preset_id: str) -> dict:
        preset = next((p for p in DNS_PRESETS if p["id"] == preset_id), None)
        if not preset:
            return {"ok": False, "error": "Неизвестный DNS-профиль"}
        ov = self._last_overview or self.get_network_overview()
        idx = ov.get("interfaceIndex")
        if not idx:
            return {"ok": False, "error": "Активный сетевой адаптер не найден"}

        if preset["servers"]:
            srv_arg = ",".join(f"'{s}'" for s in preset["servers"])
            cmd = f"Set-DnsClientServerAddress -InterfaceIndex {int(idx)} -ServerAddresses @({srv_arg}) -ErrorAction Stop"
        else:
            cmd = f"Set-DnsClientServerAddress -InterfaceIndex {int(idx)} -ResetServerAddresses -ErrorAction Stop"

        try:
            code, _, err = self._run_ps(cmd, timeout=8)
            if code != 0:
                low = err.lower()
                if "access" in low or "permission" in low or "отказано" in low or "privilege" in low:
                    return {"ok": False, "needsAdmin": True, "error": "Для смены DNS нужны права администратора"}
                return {"ok": False, "error": err or "Не удалось обновить DNS"}
            subprocess.run(["ipconfig", "/flushdns"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
            return {"ok": True, "preset": preset}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def set_wifi_autoconfig(self, enabled: bool, by_game: bool = False) -> dict:
        ov = self._last_overview or self.get_network_overview()
        if not ov.get("isWifi") and not self._wifi_iface_locked:
            return {"ok": False, "error": "Активное подключение работает по кабелю (Wi-Fi не используется)"}
        iface = self._wifi_iface_locked if (enabled and self._wifi_iface_locked) else ov.get("adapterName")
        if not iface:
            return {"ok": False, "error": "Wi-Fi интерфейс не найден"}

        mode = "yes" if enabled else "no"
        try:
            res = subprocess.run(
                ["netsh", "wlan", "set", "autoconfig", f"enabled={mode}", f"interface={iface}"],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=5,
            )
            txt = (_decode_console(res.stdout) + " " + _decode_console(res.stderr)).strip()
            if res.returncode != 0:
                low = txt.lower()
                if "elevation" in low or "администратор" in low or "access" in low or "отказано" in low:
                    return {"ok": False, "needsAdmin": True, "error": "Для отключения автоскана Wi-Fi нужны права администратора"}
                return {"ok": False, "error": txt or "Не удалось изменить автонастройку Wi-Fi"}

            if enabled:
                self._wifi_scan_disabled_by_game = False
                self._wifi_iface_locked = None
            else:
                self._wifi_scan_disabled_by_game = bool(by_game)
                self._wifi_iface_locked = iface
            return {"ok": True, "enabled": enabled, "interface": iface}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def sync_wifi_game_guard(self, active_game: str, guard_enabled: bool):
        """Во время запущенной игры отключает фоновый поиск сетей Wi-Fi и гарантированно возвращает обратно после игры."""
        if active_game and guard_enabled:
            if not self._wifi_scan_disabled_by_game:
                ov = self._last_overview or self.get_network_overview()
                if ov.get("isWifi") and ov.get("wifiAutoConfigEnabled", True):
                    self.set_wifi_autoconfig(False, by_game=True)
        elif self._wifi_scan_disabled_by_game:
            self.set_wifi_autoconfig(True, by_game=False)

    def probe_live_ping(self, target_host: str) -> dict:
        ov = self._last_overview or self.get_network_overview()
        gw = ov.get("gatewayIp") or ""

        def _probe_gw():
            if not gw:
                return None
            r = icmp_ping_samples(gw, count=1, timeout_ms=450)
            return r[0] if r else None

        def _probe_srv():
            r = icmp_ping_samples(target_host, count=1, timeout_ms=950)
            return r[0] if r else None

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_srv = pool.submit(_probe_srv)
            f_gw = pool.submit(_probe_gw)
            srv_ms = f_srv.result()
            gw_ms = f_gw.result()

        return {
            "ts": round(time.time() * 1000),
            "host": target_host,
            "ok": srv_ms is not None,
            "serverMs": srv_ms,
            "gatewayIp": gw,
            "gatewayMs": gw_ms,
            "gwOk": gw_ms is not None if gw else None,
        }

    def run_traceroute(self, host: str) -> dict:
        if not host or not re.match(r"^[a-zA-Z0-9.-]+$", host):
            return {"ok": False, "error": "Некорректный адрес сервера"}
        try:
            res = subprocess.run(
                ["tracert", "-d", "-h", "12", "-w", "420", host],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=16,
            )
            txt = _decode_console(res.stdout)
            hops = []
            cgnat_detected = False
            router_high_ms = False
            isp_jump_hop = None
            prev_ms = 0

            for line in txt.splitlines():
                m = re.match(r"^\s*(\d+)\s+(.+)$", line)
                if not m:
                    continue
                hop_num = int(m.group(1))
                rest = m.group(2).strip()
                ip_m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})\s*$", rest)
                ip_str = ip_m.group(1) if ip_m else "*"

                rtts = []
                for rm in re.finditer(r"(<1|\d+)\s*(?:ms|мс)", rest, re.I):
                    rtts.append(1 if rm.group(1) == "<1" else int(rm.group(1)))
                avg_ms = round(sum(rtts) / len(rtts)) if rtts else None

                zone = _is_cgnat_or_private(ip_str) if ip_str != "*" else "timeout"
                if hop_num == 1 and zone == "private":
                    zone_label = "Домашний роутер"
                    if avg_ms is not None and avg_ms >= 6:
                        router_high_ms = True
                elif zone == "cgnat":
                    zone_label = "CGNAT пул провайдера"
                    cgnat_detected = True
                elif zone == "private":
                    zone_label = "Внутренний узел провайдера"
                elif ip_str == "*":
                    zone_label = "Узел скрыт (ICMP фильтр)"
                else:
                    zone_label = "Магистраль"

                if avg_ms is not None:
                    if hop_num > 1 and (avg_ms - prev_ms) >= 35 and isp_jump_hop is None:
                        isp_jump_hop = hop_num
                    prev_ms = avg_ms

                hops.append({
                    "hop": hop_num,
                    "ip": ip_str,
                    "ms": avg_ms,
                    "zone": zone,
                    "zoneLabel": zone_label,
                })

            notes = []
            if router_high_ms:
                notes.append("На 1-м хопе (роутер) повышенная задержка — проверьте Wi-Fi 5 ГГц, кабель или нагрузку от других устройств.")
            else:
                notes.append("Путь до домашнего роутера быстрый — локальных потерь на входе нет.")
            if cgnat_detected:
                notes.append("Обнаружен CGNAT (100.64.x.x): ваш IP делится на группу абонентов провайдера. Перезагрузка роутера на 30 сек часто переводит на более свободный шлюз BRAS.")
            if isp_jump_hop:
                notes.append(f"Основной скачок задержки происходит начиная с хопа №{isp_jump_hop} (сеть провайдера / магистральный пиринг).")

            return {
                "ok": True,
                "host": host,
                "hops": hops,
                "cgnatDetected": cgnat_detected,
                "notes": notes,
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @staticmethod
    def flush_network_stack() -> dict:
        dns_ok = False
        try:
            r1 = subprocess.run(["ipconfig", "/flushdns"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
            dns_ok = r1.returncode == 0
        except Exception:
            pass
        try:
            subprocess.run(["netsh", "int", "ip", "delete", "destinationcache"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
        except Exception:
            pass
        try:
            subprocess.run(["arp", "-d", "*"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
        except Exception:
            pass
        return {"ok": True, "dnsFlushed": dns_ok}

    def run_bufferbloat_test(self, target_host: str = "1.1.1.1") -> dict:
        """Проверяет просадку пинга под искусственной загрузкой канала (тест Bufferbloat)."""
        import threading
        import urllib.request

        host = (target_host or "1.1.1.1").strip()
        if not re.match(r"^[a-zA-Z0-9.-]+$", host):
            host = "1.1.1.1"

        ov = self._last_overview or self.get_network_overview()
        gw = ov.get("gatewayIp") or ""

        idle_srv = icmp_ping_samples(host, count=6, timeout_ms=900)
        idle_gw = icmp_ping_samples(gw, count=4, timeout_ms=450) if gw else []
        if not idle_srv:
            return {"ok": False, "error": f"Узел {host} не отвечает на ICMP в покое"}

        stop_ev = threading.Event()
        dl_bytes = [0]
        dl_lock = threading.Lock()
        urls = [
            "https://speed.cloudflare.com/__down?bytes=20000000",
            "https://speed.cloudflare.com/__down?bytes=20000000",
        ]

        def _stress_worker(u: str):
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "SystemHub-Bufferbloat/1.2"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    while not stop_ev.is_set():
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        with dl_lock:
                            dl_bytes[0] += len(chunk)
            except Exception:
                pass

        threads = [threading.Thread(target=_stress_worker, args=(u,), daemon=True) for u in urls]
        t_start = time.perf_counter()
        for t in threads:
            t.start()

        time.sleep(0.35)
        loaded_srv = icmp_ping_samples(host, count=8, timeout_ms=1100)
        loaded_gw = icmp_ping_samples(gw, count=4, timeout_ms=550) if gw else []
        stop_ev.set()
        elapsed = max(0.5, time.perf_counter() - t_start)
        for t in threads:
            t.join(timeout=1.0)

        idle_avg = round(sum(idle_srv) / len(idle_srv))
        loaded_avg = round(sum(loaded_srv) / len(loaded_srv)) if loaded_srv else idle_avg
        delta_ms = max(0, loaded_avg - idle_avg)
        loss_pct = round(((8 - len(loaded_srv)) / 8) * 100)
        gw_idle = round(sum(idle_gw) / len(idle_gw)) if idle_gw else None
        gw_loaded = round(sum(loaded_gw) / len(loaded_gw)) if loaded_gw else None
        load_mbps = round((dl_bytes[0] * 8) / elapsed / 1_000_000, 1)

        if loss_pct >= 15 or delta_ms > 85:
            grade = "D"
            verdict = f"Сильный Bufferbloat (+{delta_ms} мс под нагрузкой). Когда дома кто-то качает или смотрит видео, пинг в CS2 резко улетает. Поможет QoS DSCP 46 и ограничение скорости торрентов / SQM в роутере."
        elif delta_ms > 40:
            grade = "C"
            verdict = f"Заметный Bufferbloat (+{delta_ms} мс под нагрузкой). Фоновые загрузки заметно портят джиттер — включите «Турбо-сеть» и избегайте закачек во время катки."
        elif delta_ms > 18:
            grade = "B"
            verdict = f"Умеренный Bufferbloat (+{delta_ms} мс под нагрузкой). Для игры приемлемо, если закрывать торренты."
        elif delta_ms > 6:
            grade = "A"
            verdict = f"Отличная устойчивость канала (+{delta_ms} мс под нагрузкой {load_mbps} Мбит/с). Очереди роутера справляются хорошо."
        else:
            grade = "A+"
            verdict = f"Идеальный канал (+{delta_ms} мс под нагрузкой {load_mbps} Мбит/с). Bufferbloat почти отсутствует."

        return {
            "ok": True,
            "host": host,
            "grade": grade,
            "idleAvgMs": idle_avg,
            "loadedAvgMs": loaded_avg,
            "deltaMs": delta_ms,
            "lossPct": loss_pct,
            "gwIdleMs": gw_idle,
            "gwLoadedMs": gw_loaded,
            "loadMbps": load_mbps,
            "verdict": verdict,
        }
