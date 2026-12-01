# -*- coding: utf-8 -*-
"""
Расширенные модули безопасности SystemHub (без подписок и платных API):
  - Мини-фаервол (нативные правила Windows Firewall: блокировка/разблокировка выхода программ в сеть в 1 клик)
  - Сканер ссылок (открытая база abuse.ch URLhaus + локальный анти-фишинг и проверка поддельных доменов)
  - Анти-клиппер (WinAPI-мониторинг подмены криптокошельков в буфере обмена с определением процесса-виновника)
  - Аудит системного щита: скрытый прокси/PAC Windows, файл hosts (с 1-клик очисткой и бэкапом), рискованные расширения браузеров
"""

import ctypes
from ctypes import wintypes
import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.parse
import urllib.request
import winreg
import psutil

from sys_monitor import PROTECTED_PROCESSES, snapshot_all_processes

FW_RULE_PREFIX = "SystemHub-Block-"

# Популярные бренды, под которые чаще всего маскируются фишинговые сайты (гейминг, мессенджеры, крипта, банки)
PROTECTED_BRANDS = (
    "steamcommunity.com",
    "steampowered.com",
    "discord.com",
    "discordapp.com",
    "telegram.org",
    "faceit.com",
    "roblox.com",
    "epicgames.com",
    "github.com",
    "google.com",
    "microsoft.com",
    "binance.com",
    "bybit.com",
    "okx.com",
    "metamask.io",
    "trustwallet.com",
    "sberbank.ru",
    "tbank.ru",
    "tinkoff.ru",
    "gosuslugi.ru",
)

SHORTENER_HOSTS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "clck.ru", "cutt.ly", "rb.gy",
    "is.gd", "shorturl.at", "vk.cc", "ow.ly", "rebrand.ly", "tiny.cc",
}

RISKY_TLDS = {".tk", ".ml", ".ga", ".cf", ".gq", ".xyz", ".top", ".click", ".zip", ".mov", ".buzz", ".monster", ".icu", ".rest"}
DANGEROUS_URL_EXTS = (".exe", ".msi", ".scr", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".hta", ".lnk", ".iso", ".img", ".dll", ".cab")

# Регулярки популярных криптокошельков для Анти-клиппера (BTC, ETH/EVM, TRON, TON, SOL)
WALLET_PATTERNS = [
    ("BTC", re.compile(r"^(?:bc1[a-z0-9]{25,62}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$")),
    ("ETH/EVM", re.compile(r"^0x[a-fA-F0-9]{40}$")),
    ("TRC20/TRON", re.compile(r"^T[1-9A-HJ-NP-Za-km-z]{33}$")),
    ("TON", re.compile(r"^(?:UQ|EQ)[A-Za-z0-9_-]{46}$")),
]

# Опасные комбинации разрешений расширений Chromium-браузеров
HIGH_RISK_EXT_PERMS = {"debugger", "webRequestBlocking", "nativeMessaging", "proxy", "clipboardRead"}
BROAD_HOST_PATTERNS = {"<all_urls>", "*://*/*", "http://*/*", "https://*/*"}


def _decode_console(raw: bytes) -> str:
    if not raw:
        return ""
    for enc in ("utf-8", "cp866", "cp1251"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="ignore")


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if abs(len(a) - len(b)) > 3:
        return 4
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


# =============================================================================
# 1. АНТИ-КЛИППЕР (мониторинг буфера обмена на подмену криптокошельков)
# =============================================================================

class ClipperGuard:
    """Сверхлёгкий сторож буфера обмена (<0.05 мс на тик через GetClipboardSequenceNumber)."""

    CF_UNICODETEXT = 13

    def __init__(self):
        self._user32 = getattr(ctypes, "windll", None) and ctypes.windll.user32
        self._kernel32 = getattr(ctypes, "windll", None) and ctypes.windll.kernel32
        self._last_seq = 0
        self._last_wallet = None       # (coin, addr, monotonic_ts)
        self._last_alert_key = ""

    def _read_clipboard_text(self) -> str:
        if not self._user32 or not self._kernel32:
            return ""
        u32 = self._user32
        k32 = self._kernel32
        k32.GlobalLock.argtypes = [ctypes.c_void_p]
        k32.GlobalLock.restype = ctypes.c_void_p
        k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        u32.GetClipboardData.restype = ctypes.c_void_p

        if not u32.OpenClipboard(None):
            return ""
        try:
            h_data = u32.GetClipboardData(self.CF_UNICODETEXT)
            if not h_data:
                return ""
            ptr = k32.GlobalLock(h_data)
            if not ptr:
                return ""
            try:
                raw = ctypes.wstring_at(ptr)
                return raw[:140].strip() if raw else ""
            finally:
                k32.GlobalUnlock(h_data)
        except Exception:
            return ""
        finally:
            try:
                u32.CloseClipboard()
            except Exception:
                pass

    def _get_clipboard_owner_info(self) -> tuple:
        """Пытается определить процесс-владельца окна, который записал данные в буфер обмена."""
        if not self._user32:
            return "", "", 0
        try:
            hwnd = self._user32.GetClipboardOwner()
            if not hwnd:
                return "", "", 0
            pid = wintypes.DWORD(0)
            self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return "", "", 0
            p = psutil.Process(int(pid.value))
            return p.name() or "", p.exe() or "", int(pid.value)
        except Exception:
            return "", "", 0

    @staticmethod
    def _detect_wallet(text: str):
        if not text or len(text) < 25 or len(text) > 95 or " " in text or "\n" in text:
            return None
        for coin, rx in WALLET_PATTERNS:
            if rx.match(text):
                return coin, text
        return None

    def check(self, enabled: bool) -> list:
        if not enabled or not self._user32:
            self._last_seq = 0
            self._last_wallet = None
            return []

        try:
            seq = int(self._user32.GetClipboardSequenceNumber())
        except Exception:
            return []

        if self._last_seq == 0:
            self._last_seq = seq
            return []
        if seq == self._last_seq:
            return []
        self._last_seq = seq

        txt = self._read_clipboard_text()
        hit = self._detect_wallet(txt)
        now = time.monotonic()
        if not hit:
            return []

        coin, addr = hit
        prev = self._last_wallet
        self._last_wallet = (coin, addr, now)

        # Клипперы подменяют адрес мгновенно (обычно за 0.05–2.2 сек после копирования)
        if prev and prev[0] == coin and prev[1] != addr and (now - prev[2]) <= 2.8:
            owner_name, owner_exe, owner_pid = self._get_clipboard_owner_info()
            # Игнорируем случай, если пользователь сам копировал адреса в браузере/мессенджере
            benign_owners = {"chrome.exe", "msedge.exe", "firefox.exe", "yandex.exe", "opera.exe", "brave.exe", "telegram.exe", "discord.exe"}
            if owner_name.lower() in benign_owners and (now - prev[2]) > 0.65:
                return []

            alert_key = f"{coin}:{prev[1][:10]}->{addr[:10]}"
            if alert_key == self._last_alert_key:
                return []
            self._last_alert_key = alert_key

            suspect_label = owner_name or "Скрытый фоновый процесс"
            return [{
                "kind": "clipper",
                "name": f"Анти-клиппер: подмена {coin} ({suspect_label})",
                "path": owner_exe or f"Буфер обмена ({coin})",
                "pids": [owner_pid] if owner_pid else [],
                "level": "danger",
                "riskScore": 95,
                "signed": False,
                "reasons": [
                    f"За {round(now - prev[2], 2)} с адрес {coin} в буфере обмена был подменён!",
                    f"Было: {prev[1][:12]}…{prev[1][-6:]} → Стало: {addr[:12]}…{addr[-6:]}",
                    f"Источник записи в буфер: {suspect_label}" + (f" (PID {owner_pid})" if owner_pid else ""),
                ],
                "canQuarantine": bool(owner_exe and os.path.isfile(owner_exe)),
            }]
        return []


# =============================================================================
# 2. МИНИ-ФАЕРВОЛ (нативный Windows Firewall — блокировка выхода программ в сеть)
# =============================================================================

def _list_systemhub_fw_rules() -> list:
    """Читает созданные SystemHub правила блокировки из реестра брандмауэра Windows (~2 мс)."""
    rules = {}
    reg_path = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy\FirewallRules"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path, 0, winreg.KEY_READ) as k:
            i = 0
            while True:
                try:
                    _, val, _ = winreg.EnumValue(k, i)
                    i += 1
                except OSError:
                    break
                if not isinstance(val, str) or FW_RULE_PREFIX not in val:
                    continue
                fields = {}
                for part in val.split("|"):
                    if "=" in part:
                        fk, fv = part.split("=", 1)
                        fields[fk] = fv
                rname = fields.get("Name", "")
                if not rname.startswith(FW_RULE_PREFIX):
                    continue
                if fields.get("Action") != "Block":
                    continue
                app_path = os.path.expandvars(fields.get("App", ""))
                direction = fields.get("Dir", "Out")
                # Группируем парные Out/In правила в одну карточку
                base_name = rname.removesuffix(" (IN)").removesuffix(" (OUT)")
                rec = rules.setdefault(base_name, {
                    "ruleName": base_name,
                    "displayName": base_name.removeprefix(FW_RULE_PREFIX),
                    "path": app_path,
                    "directions": [],
                    "active": fields.get("Active", "TRUE").upper() == "TRUE",
                })
                if direction not in rec["directions"]:
                    rec["directions"].append(direction)
    except Exception:
        pass
    out = list(rules.values())
    out.sort(key=lambda x: x["displayName"].lower())
    return out


def list_firewall_state(batch_sig_fn=None) -> dict:
    """Возвращает активные программы с выходом в сеть + список заблокированных правил SystemHub."""
    blocked_rules = _list_systemhub_fw_rules()
    blocked_paths = {os.path.normcase(r["path"]): r["ruleName"] for r in blocked_rules if r.get("path")}

    snap = snapshot_all_processes()
    pid_info = {pid: (name, round(rss / (1024 * 1024), 1)) for pid, name, rss, _ in snap}

    conns_by_pid = {}
    try:
        for c in psutil.net_connections(kind="inet"):
            pid = c.pid
            if not pid:
                continue
            rec = conns_by_pid.setdefault(pid, {"count": 0, "remotes": set(), "ports": set()})
            rec["count"] += 1
            if c.raddr:
                ip = getattr(c.raddr, "ip", None)
                port = getattr(c.raddr, "port", None)
                if ip and not ip.startswith(("127.", "::1", "0.0.0.0")):
                    rec["remotes"].add(ip)
                if port:
                    rec["ports"].add(int(port))
    except Exception:
        pass

    apps_by_exe = {}
    for pid, cinfo in conns_by_pid.items():
        if pid not in pid_info:
            continue
        pname, ram_mb = pid_info[pid]
        low = pname.lower()
        if low in ("system", "idle", "systemhub.exe", "systemhub-daemon.exe"):
            continue
        try:
            exe = psutil.Process(pid).exe()
        except Exception:
            exe = ""
        if not exe or not os.path.isfile(exe):
            continue
        norm_exe = os.path.normcase(exe)
        item = apps_by_exe.setdefault(norm_exe, {
            "name": pname,
            "displayName": pname[:-4] if low.endswith(".exe") else pname,
            "path": exe,
            "sockets": 0,
            "remotes": set(),
            "ports": set(),
            "ramMb": 0.0,
            "protected": low in PROTECTED_PROCESSES,
            "blocked": norm_exe in blocked_paths,
            "ruleName": blocked_paths.get(norm_exe),
        })
        item["sockets"] += cinfo["count"]
        item["remotes"].update(cinfo["remotes"])
        item["ports"].update(cinfo["ports"])
        item["ramMb"] = round(item["ramMb"] + ram_mb, 1)

    exe_paths = [v["path"] for v in apps_by_exe.values()]
    sigs = batch_sig_fn(exe_paths) if (batch_sig_fn and exe_paths) else {}

    active_apps = []
    for item in apps_by_exe.values():
        sig = sigs.get(item["path"], {})
        suspicious_ports = sorted(p for p in item["ports"] if p in {3333, 4444, 5555, 6666, 7777, 14444, 31337})
        active_apps.append({
            "name": item["name"],
            "displayName": item["displayName"],
            "path": item["path"],
            "sockets": item["sockets"],
            "remoteCount": len(item["remotes"]),
            "sampleRemotes": sorted(item["remotes"])[:3],
            "suspiciousPorts": suspicious_ports,
            "ramMb": item["ramMb"],
            "signed": bool(sig.get("signed")),
            "signer": sig.get("signer", ""),
            "protected": item["protected"],
            "blocked": item["blocked"],
            "ruleName": item["ruleName"],
        })

    # Сначала неподписанные и с подозрительными портами, затем по числу сокетов
    active_apps.sort(key=lambda x: (0 if x["suspiciousPorts"] else 1, 0 if not x["signed"] and not x["protected"] else 1, -x["sockets"]))
    return {
        "ok": True,
        "activeApps": active_apps[:35],
        "blockedRules": blocked_rules,
    }


def block_firewall_app(exe_path: str, label: str = "") -> dict:
    """Создаёт правила блокировки входящего и исходящего трафика для программы в Windows Firewall."""
    clean = (exe_path or "").strip().strip('"')
    if not clean or not os.path.isfile(clean):
        return {"ok": False, "error": "Исполняемый файл программы не найден"}

    norm = os.path.normcase(os.path.abspath(clean))
    fname = os.path.basename(clean)
    if fname.lower() in ("systemhub.exe", "systemhub-daemon.exe", "svchost.exe", "lsass.exe", "csrss.exe"):
        return {"ok": False, "error": "Критически важный системный процесс нельзя блокировать в фаерволе"}

    safe_label = re.sub(r"[^a-zA-Z0-9А-Яа-я._ -]", "", (label or os.path.splitext(fname)[0])).strip()[:42] or "App"
    base_rule = f"{FW_RULE_PREFIX}{safe_label}"

    # Сначала чистим дубликаты, затем добавляем OUT и IN
    for suffix, direction in ((" (OUT)", "out"), (" (IN)", "in")):
        rname = base_rule + suffix
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={rname}"],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=5,
        )
        r = subprocess.run(
            [
                "netsh", "advfirewall", "firewall", "add", "rule",
                f"name={rname}",
                f"dir={direction}",
                "action=block",
                f"program={os.path.abspath(clean)}",
                "enable=yes",
                "profile=any",
            ],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=6,
        )
        if r.returncode != 0:
            err = (_decode_console(r.stderr) + " " + _decode_console(r.stdout)).strip()
            low = err.lower()
            if any(w in low for w in ("elevation", "администратор", "повышен", "access", "отказано")):
                return {"ok": False, "needsAdmin": True, "error": "Для управления фаерволом Windows нужен Режим Админа"}
            return {"ok": False, "error": err[:180] or "Не удалось добавить правило брандмауэра"}

    return {"ok": True, "ruleName": base_rule, "path": os.path.abspath(clean), "name": safe_label}


def unblock_firewall_app(rule_name: str) -> dict:
    """Удаляет правила блокировки SystemHub из Windows Firewall."""
    base = (rule_name or "").strip()
    if not base or not base.startswith(FW_RULE_PREFIX):
        return {"ok": False, "error": "Можно удалять только правила, созданные в SystemHub"}

    removed_any = False
    last_err = ""
    for candidate in (base + " (OUT)", base + " (IN)", base):
        r = subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={candidate}"],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=6,
        )
        if r.returncode == 0:
            removed_any = True
        else:
            err = (_decode_console(r.stderr) + " " + _decode_console(r.stdout)).strip()
            low = err.lower()
            if any(w in low for w in ("elevation", "администратор", "повышен", "access", "отказано")):
                return {"ok": False, "needsAdmin": True, "error": "Для снятия блокировки фаервола нужен Режим Админа"}
            last_err = err

    if not removed_any:
        return {"ok": False, "error": last_err[:160] or "Правило уже удалено"}
    return {"ok": True, "ruleName": base}


# =============================================================================
# 3. СКАНЕР ССЫЛОК (URLhaus abuse.ch + анти-фишинг + редиректы)
# =============================================================================

def scan_url(raw_url: str) -> dict:
    """Проверяет URL по локальной эвристике фишинга и бесплатной открытой базе abuse.ch URLhaus."""
    url = (raw_url or "").strip()
    if not url:
        return {"ok": False, "error": "Введите ссылку для проверки"}
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url

    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return {"ok": False, "error": "Некорректный формат ссылки"}

    host = (parsed.hostname or "").lower().strip(".")
    if not host or "." not in host:
        return {"ok": False, "error": "Не удалось распознать домен в ссылке"}

    score = 0
    reasons = []
    urlhaus_hit = None
    final_url = url

    # 1. Безопасная проверка редиректа для сокращалок (только HEAD, без скачивания тела!)
    is_shortener = host in SHORTENER_HOSTS
    if is_shortener:
        score += 18
        reasons.append(f"Используется сокращатель ссылок ({host}) — скрывает реальный адрес")
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "SystemHub-URLGuard/1.5"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                if resp.url and resp.url != url:
                    final_url = resp.url
                    parsed = urllib.parse.urlparse(final_url)
                    host = (parsed.hostname or host).lower().strip(".")
        except Exception:
            pass

    path_low = (parsed.path or "").lower()

    # 2. Локальная эвристика фишинга и дропперов
    if parsed.scheme == "http":
        score += 12
        reasons.append("Нешифрованное соединение HTTP (без HTTPS)")

    if "@" in (parsed.netloc or ""):
        score += 45
        reasons.append("Трюк с символом «@» в адресе — классическая подмена домена")

    if re.match(r"^\d{1,3}(?:\.\d{1,3}){3}$", host):
        score += 40
        reasons.append("Ссылка ведёт напрямую на голый IP-адрес вместо домена")

    if "xn--" in host:
        score += 38
        reasons.append("Punycode-домен (возможна подмена латинских букв кириллицей / IDN-фишинг)")

    for tld in RISKY_TLDS:
        if host.endswith(tld):
            score += 18
            reasons.append(f"Доменная зона повышенного риска ({tld})")
            break

    if any(path_low.endswith(ext) for ext in DANGEROUS_URL_EXTS):
        score += 35
        reasons.append(f"Прямая ссылка на скачивание исполняемого/опасного файла ({os.path.splitext(path_low)[1]})")

    # Проверка подделки популярных брендов (тайпосквоттинг и бренд в поддомене)
    host_parts = host.split(".")
    reg_domain = ".".join(host_parts[-2:]) if len(host_parts) >= 2 else host
    for brand in PROTECTED_BRANDS:
        brand_root = brand.split(".")[0]
        if host == brand or host.endswith("." + brand):
            break
        # Бренд в чужом домене (напр. steamcommunity-drop.xyz или discord.gift-free.ru)
        if brand_root in host and reg_domain != brand:
            score += 55
            reasons.append(f"Подозрение на фишинг: имя «{brand_root}» используется на стороннем домене ({reg_domain})")
            break
        # Опечатка в 1–2 символа (steancommunity.com, discoord.com)
        dist = _levenshtein(reg_domain, brand)
        if 1 <= dist <= 2:
            score += 65
            reasons.append(f"Фишинговый двойник (тайпосквоттинг): «{reg_domain}» почти копирует «{brand}»")
            break

    # 3. Запрос к открытой базе abuse.ch URLhaus (100% бесплатно, без ключей)
    urlhaus_checked = False
    try:
        data_url = urllib.parse.urlencode({"url": final_url}).encode("utf-8")
        req = urllib.request.Request(
            "https://urlhaus-api.abuse.ch/v1/url/",
            data=data_url,
            headers={"User-Agent": "SystemHub-Security/1.5"},
        )
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            if resp.status == 200:
                urlhaus_checked = True
                j = json.loads(resp.read().decode("utf-8", errors="ignore"))
                if j.get("query_status") == "ok":
                    threat = j.get("threat") or "malware_download"
                    tags = ", ".join((j.get("tags") or [])[:4])
                    urlhaus_hit = f"{threat}" + (f" ({tags})" if tags else "")
                    score = max(score, 95)
                    reasons.insert(0, f"НАЙДЕНО В БАЗЕ URLhaus (abuse.ch): {urlhaus_hit}")
    except Exception:
        pass

    if not urlhaus_hit:
        try:
            data_host = urllib.parse.urlencode({"host": host}).encode("utf-8")
            req2 = urllib.request.Request(
                "https://urlhaus-api.abuse.ch/v1/host/",
                data=data_host,
                headers={"User-Agent": "SystemHub-Security/1.5"},
            )
            with urllib.request.urlopen(req2, timeout=4.0) as resp2:
                if resp2.status == 200:
                    urlhaus_checked = True
                    j2 = json.loads(resp2.read().decode("utf-8", errors="ignore"))
                    if j2.get("query_status") == "ok" and int(j2.get("url_count") or 0) > 0:
                        cnt = int(j2.get("url_count"))
                        urlhaus_hit = f"Домен замечен в URLhaus ({cnt} вредоносных URL)"
                        score = max(score, 85)
                        reasons.insert(0, f"База URLhaus (abuse.ch): домен «{host}» раздавал вредоносные файлы ({cnt} шт.)")
        except Exception:
            pass

    # Резолв IP для справки
    resolved_ip = None
    try:
        resolved_ip = socket.gethostbyname(host)
    except Exception:
        pass

    score = min(100, score)
    level = "danger" if score >= 60 else "suspicious" if score >= 25 else "safe"
    return {
        "ok": True,
        "kind": "url",
        "name": host,
        "url": url,
        "finalUrl": final_url,
        "host": host,
        "resolvedIp": resolved_ip,
        "urlhausChecked": urlhaus_checked,
        "urlhausHit": urlhaus_hit,
        "riskScore": score,
        "level": level,
        "reasons": reasons or ["Признаков фишинга и совпадений в базе URLhaus не обнаружено"],
        "timestamp": time.strftime("%H:%M:%S"),
    }


# =============================================================================
# 4. АУДИТ СИСТЕМНОГО ЩИТА (Прокси Windows, файл hosts, расширения браузеров)
# =============================================================================

def audit_system_shield() -> dict:
    """Проверяет прокси/PAC Windows, файл hosts и подозрительные расширения браузеров."""
    # 1. Системный прокси и PAC-скрипт
    proxy_info = {"enabled": False, "server": "", "pacUrl": "", "level": "safe", "note": "Системный прокси отключён"}
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
            0,
            winreg.KEY_READ,
        ) as k:
            try:
                pe, _ = winreg.QueryValueEx(k, "ProxyEnable")
                proxy_info["enabled"] = bool(int(pe))
            except Exception:
                pass
            try:
                ps, _ = winreg.QueryValueEx(k, "ProxyServer")
                proxy_info["server"] = str(ps or "").strip()
            except Exception:
                pass
            try:
                pac, _ = winreg.QueryValueEx(k, "AutoConfigURL")
                proxy_info["pacUrl"] = str(pac or "").strip()
            except Exception:
                pass
    except Exception:
        pass

    if proxy_info["pacUrl"]:
        pac_low = proxy_info["pacUrl"].lower()
        is_local = any(x in pac_low for x in ("127.0.0.1", "localhost"))
        proxy_info["level"] = "suspicious" if is_local else "danger"
        proxy_info["note"] = (
            f"Активен локальный PAC-скрипт ({proxy_info['pacUrl']})"
            if is_local
            else f"Сторонний PAC-скрипт перехватывает трафик: {proxy_info['pacUrl']}"
        )
    elif proxy_info["enabled"] and proxy_info["server"]:
        srv_low = proxy_info["server"].lower()
        is_local = any(x in srv_low for x in ("127.0.0.1", "localhost"))
        proxy_info["level"] = "safe" if is_local else "danger"
        proxy_info["note"] = (
            f"Локальный прокси/VPN ({proxy_info['server']})"
            if is_local
            else f"Внешний системный прокси: {proxy_info['server']} — проверьте, если вы его не задавали"
        )

    # 2. Файл hosts
    hosts_path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "drivers", "etc", "hosts")
    hosts_entries = []
    suspicious_hosts = []
    sec_keywords = ("kaspersky", "drweb", "virustotal", "malwarebytes", "defender", "microsoft", "windowsupdate", "eset", "avast", "bitdefender", "github")
    try:
        if os.path.isfile(hosts_path):
            with open(hosts_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    raw = line.strip()
                    if not raw or raw.startswith("#"):
                        continue
                    parts = raw.split()
                    if len(parts) < 2:
                        continue
                    ip, dom = parts[0], parts[1].lower()
                    if dom in ("localhost", "localhost.localdomain", "broadcasthost", "ip6-localhost", "ip6-loopback"):
                        continue
                    is_bad = any(k in dom for k in sec_keywords) and ip in ("0.0.0.0", "127.0.0.1", "::1")
                    rec = {"ip": ip, "domain": dom, "suspicious": is_bad}
                    hosts_entries.append(rec)
                    if is_bad:
                        suspicious_hosts.append(rec)
    except Exception:
        pass

    hosts_info = {
        "path": hosts_path,
        "customCount": len(hosts_entries),
        "suspiciousCount": len(suspicious_hosts),
        "entries": hosts_entries[:25],
        "level": "danger" if suspicious_hosts else ("suspicious" if len(hosts_entries) > 8 else "safe"),
    }

    # 3. Аудит расширений браузеров (Chrome, Edge, Brave, Yandex, Opera)
    local_app = os.environ.get("LOCALAPPDATA", "")
    roaming_app = os.environ.get("APPDATA", "")
    browser_ext_dirs = [
        ("Chrome", os.path.join(local_app, r"Google\Chrome\User Data\Default\Extensions")),
        ("Edge", os.path.join(local_app, r"Microsoft\Edge\User Data\Default\Extensions")),
        ("Yandex", os.path.join(local_app, r"Yandex\YandexBrowser\User Data\Default\Extensions")),
        ("Brave", os.path.join(local_app, r"BraveSoftware\Brave-Browser\User Data\Default\Extensions")),
        ("Opera", os.path.join(roaming_app, r"Opera Software\Opera Stable\Extensions")),
    ]
    risky_extensions = []
    total_extensions = 0
    for bname, ext_root in browser_ext_dirs:
        if not ext_root or not os.path.isdir(ext_root):
            continue
        try:
            for ext_id in os.listdir(ext_root):
                ext_dir = os.path.join(ext_root, ext_id)
                if not os.path.isdir(ext_dir):
                    continue
                versions = sorted(os.listdir(ext_dir), reverse=True)
                manifest_path = None
                for v in versions[:2]:
                    cand = os.path.join(ext_dir, v, "manifest.json")
                    if os.path.isfile(cand):
                        manifest_path = cand
                        break
                if not manifest_path:
                    continue
                total_extensions += 1
                try:
                    with open(manifest_path, "r", encoding="utf-8", errors="ignore") as mf:
                        m = json.load(mf)
                except Exception:
                    continue

                ext_name = str(m.get("name") or ext_id)
                if ext_name.startswith("__MSG_"):
                    # Пробуем вытащить локализованное имя из _locales/ru или en
                    key = ext_name.strip("_").replace("MSG_", "")
                    for loc in ("ru", "en", "en_US"):
                        lp = os.path.join(os.path.dirname(manifest_path), "_locales", loc, "messages.json")
                        if os.path.isfile(lp):
                            try:
                                with open(lp, "r", encoding="utf-8", errors="ignore") as lf:
                                    lm = json.load(lf)
                                for k2, v2 in lm.items():
                                    if k2.lower() == key.lower() and isinstance(v2, dict) and v2.get("message"):
                                        ext_name = v2["message"]
                                        break
                            except Exception:
                                pass
                            if not ext_name.startswith("__MSG_"):
                                break

                perms = set(str(x) for x in (m.get("permissions") or []) if isinstance(x, str))
                host_perms = set(str(x) for x in (m.get("host_permissions") or []) if isinstance(x, str))
                all_p = perms | host_perms
                hit_high = sorted(all_p & HIGH_RISK_EXT_PERMS)
                has_broad = bool(all_p & BROAD_HOST_PATTERNS)
                has_cookies = "cookies" in all_p

                risk_notes = []
                if "debugger" in hit_high:
                    risk_notes.append("Полный доступ debugger ко всем вкладкам")
                if "nativeMessaging" in hit_high:
                    risk_notes.append("Связь с локальными программами Windows (nativeMessaging)")
                if "proxy" in hit_high:
                    risk_notes.append("Управление прокси-трафиком браузера")
                if has_broad and has_cookies:
                    risk_notes.append("Читает cookies на всех сайтах (<all_urls>)")
                elif "webRequestBlocking" in hit_high and has_broad:
                    risk_notes.append("Перехват и подмена трафика на всех сайтах")

                if risk_notes:
                    risky_extensions.append({
                        "browser": bname,
                        "id": ext_id,
                        "name": ext_name[:48],
                        "version": str(m.get("version") or ""),
                        "reasons": risk_notes,
                        "level": "danger" if ("debugger" in hit_high) else "suspicious",
                    })
        except Exception:
            continue

    return {
        "ok": True,
        "proxy": proxy_info,
        "hosts": hosts_info,
        "browsers": {
            "totalScanned": total_extensions,
            "risky": risky_extensions[:25],
            "level": "danger" if any(e["level"] == "danger" for e in risky_extensions) else ("suspicious" if risky_extensions else "safe"),
        },
        "timestamp": time.strftime("%H:%M:%S"),
    }


def fix_system_proxy() -> dict:
    """Отключает системный прокси и удаляет AutoConfigURL (PAC) текущего пользователя."""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
            0,
            winreg.KEY_SET_VALUE,
        ) as k:
            winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, 0)
            for vn in ("AutoConfigURL", "ProxyServer"):
                try:
                    winreg.DeleteValue(k, vn)
                except FileNotFoundError:
                    pass
        # Уведомляем WinINet об изменении настроек сети мгновенно
        try:
            wininet = ctypes.WinDLL("wininet")
            wininet.InternetSetOptionW(None, 39, None, 0)  # INTERNET_OPTION_SETTINGS_CHANGED
            wininet.InternetSetOptionW(None, 37, None, 0)  # INTERNET_OPTION_REFRESH
        except Exception:
            pass
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def clean_hosts_entries(backup_dir: str) -> dict:
    """Удаляет вредоносные блокировки антивирусных/системных доменов из hosts (предварительно сохраняя бэкап)."""
    hosts_path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "drivers", "etc", "hosts")
    if not os.path.isfile(hosts_path):
        return {"ok": False, "error": "Файл hosts не найден"}
    sec_keywords = ("kaspersky", "drweb", "virustotal", "malwarebytes", "defender", "microsoft", "windowsupdate", "eset", "avast", "bitdefender", "github")
    try:
        with open(hosts_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()

        kept = []
        removed = 0
        for line in lines:
            raw = line.strip()
            if raw and not raw.startswith("#"):
                parts = raw.split()
                if len(parts) >= 2:
                    ip, dom = parts[0], parts[1].lower()
                    if any(k in dom for k in sec_keywords) and ip in ("0.0.0.0", "127.0.0.1", "::1"):
                        removed += 1
                        continue
            kept.append(line)

        if removed == 0:
            return {"ok": True, "removed": 0}

        os.makedirs(backup_dir, exist_ok=True)
        shutil.copy2(hosts_path, os.path.join(backup_dir, "hosts.backup"))
        with open(hosts_path, "w", encoding="utf-8") as f:
            f.writelines(kept)
        return {"ok": True, "removed": removed}
    except PermissionError:
        return {"ok": False, "needsAdmin": True, "error": "Для очистки файла hosts нужен Режим Админа"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
