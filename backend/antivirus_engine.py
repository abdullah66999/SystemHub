# -*- coding: utf-8 -*-
"""
Гибридный антивирусный модуль SystemHub (офлайн + open-source + ИИ-анализ):
  - Встроенный движок YARA-X (правила на майнеры, стилеры, ратники, дропперы и отключение защиты)
  - Статический анализ PE-заголовков и энтропии через pefile (выявление крипторов и опасных WinAPI)
  - Проверка электронных подписей Windows (Authenticode) с кэшированием
  - Бесплатная сверка SHA-256 через открытые базы (MalwareBazaar / CIRCL hashlookup) без подписок
  - Аудит процессов, скрытого планировщика задач, файла hosts и временных папок
  - Изоляция угроз в Карантин и лёгкий фоновый сторож новых процессов
"""

from collections import Counter
import hashlib
import json
import math
import os
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
import psutil

from sys_monitor import PROTECTED_PROCESSES, is_admin

try:
    import yara_x
except Exception:
    yara_x = None

try:
    import pefile
except Exception:
    pefile = None


# Встроенная подборка open-source правил YARA-X с низким уровнем ложных срабатываний
BUILTIN_YARA_RULES = r"""
rule Crypto_Miner_Behavior {
    meta:
        title = "Признаки скрытого криптомайнера"
        severity = "danger"
    strings:
        $s1 = "stratum+tcp://" nocase
        $s2 = "stratum+ssl://" nocase
        $s3 = "xmrig" nocase
        $s4 = "--donate-level" nocase
        $s5 = "randomx" nocase
        $s6 = "moneroocean" nocase
        $s7 = "cryptonight" nocase
    condition:
        2 of them
}

rule Infostealer_Credential_Exfil {
    meta:
        title = "Подозрение на стилер паролей/токенов"
        severity = "danger"
    strings:
        $c1 = "CryptUnprotectData" ascii wide
        $c2 = "Login Data" ascii wide
        $c3 = "Local State" ascii wide
        $c4 = "discord\\Local Storage\\leveldb" nocase ascii wide
        $c5 = "tdata" ascii wide
        $e1 = "discord.com/api/webhooks/" nocase ascii wide
        $e2 = "discordapp.com/api/webhooks/" nocase ascii wide
        $e3 = "api.telegram.org/bot" nocase ascii wide
    condition:
        (any of ($e*)) and (any of ($c*))
}

rule PowerShell_Obfuscated_Dropper {
    meta:
        title = "Скрытый загрузчик PowerShell"
        severity = "danger"
    strings:
        $enc1 = "-EncodedCommand" nocase ascii wide
        $enc2 = "FromBase64String" nocase ascii wide
        $hid1 = "-WindowStyle Hidden" nocase ascii wide
        $hid2 = "-w hidden" nocase ascii wide
        $dl1 = "DownloadString" nocase ascii wide
        $dl2 = "DownloadFile" nocase ascii wide
        $dl3 = "Invoke-WebRequest" nocase ascii wide
        $iex = "Invoke-Expression" nocase ascii wide
    condition:
        (($enc1 or $enc2) and ($hid1 or $hid2 or $iex)) or (($hid1 or $hid2) and any of ($dl*))
}

rule Defense_Tampering_Commands {
    meta:
        title = "Попытка отключить защиту или удалить тени Windows"
        severity = "danger"
    strings:
        $d1 = "DisableRealtimeMonitoring" nocase ascii wide
        $d2 = "sc stop WinDefend" nocase ascii wide
        $d3 = "vssadmin delete shadows" nocase ascii wide
        $d4 = "netsh advfirewall set allprofiles state off" nocase ascii wide
        $d5 = "bcdedit /set {default} recoveryenabled No" nocase ascii wide
    condition:
        any of them
}

rule Classic_RAT_Signatures {
    meta:
        title = "Сигнатуры удалённого доступа (RAT)"
        severity = "danger"
    strings:
        $r1 = "AsyncClient" ascii wide
        $r1b = "Anti_Analysis" ascii wide
        $r1c = "ClientSocket" ascii wide
        $r2 = "Bladabindi" ascii wide
        $r3 = "Quasar.Client.Program" ascii wide
        $r4 = "Remcos_Mutex" ascii wide
        $r5 = "njRAT 0." nocase ascii wide
        $r6 = "DcRatBy" ascii wide
    condition:
        ($r1 and ($r1b or $r1c)) or any of ($r2, $r3, $r4, $r5, $r6)
}

rule Clipper_Clipboard_Hijack {
    meta:
        title = "Подмена криптокошельков в буфере обмена (Clipper)"
        severity = "danger"
    strings:
        $clip1 = "GetClipboardData" ascii wide
        $clip2 = "SetClipboardData" ascii wide
        $btc = "bc1q" ascii wide
        $eth = "^0x[a-fA-F0-9]{40}" ascii wide
        $trc = "^T[A-Za-z1-9]{33}" ascii wide
    condition:
        ($clip1 and $clip2) and (2 of ($btc, $eth, $trc))
}

rule Keylogger_Injection_Combo {
    meta:
        title = "Опасное сочетание API (перехват клавиш / инъекция)"
        severity = "suspicious"
    strings:
        $k1 = "SetWindowsHookEx" ascii wide
        $k2 = "GetAsyncKeyState" ascii wide
        $k3 = "GetForegroundWindow" ascii wide
        $i1 = "VirtualAllocEx" ascii wide
        $i2 = "WriteProcessMemory" ascii wide
        $i3 = "CreateRemoteThread" ascii wide
    condition:
        ($k1 and $k2 and $k3) or ($i1 and $i2 and $i3)
}
"""

SCAN_EXTENSIONS = {
    ".exe", ".dll", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse", ".vbe", ".hta", ".scr", ".com", ".pif"
}
SCRIPT_EXTENSIONS = {".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse", ".vbe", ".hta"}

RISKY_PATH_HINTS = (
    "\\temp\\",
    "\\appdata\\local\\temp\\",
    "\\users\\public\\",
    "\\programdata\\",
    "\\downloads\\",
    "\\recycle",
)

DANGEROUS_IMPORTS = {
    "VirtualAllocEx",
    "WriteProcessMemory",
    "CreateRemoteThread",
    "NtUnmapViewOfSection",
    "SetWindowsHookExA",
    "SetWindowsHookExW",
    "GetAsyncKeyState",
    "CryptUnprotectData",
    "GetClipboardData",
    "SetClipboardData",
    "URLDownloadToFileA",
    "URLDownloadToFileW",
}


def _shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = Counter(data)
    total = len(data)
    return round(-sum((c / total) * math.log2(c / total) for c in counts.values()), 2)


def _sha256_file(path: str, max_bytes: int = 120 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    read_total = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
            read_total += len(chunk)
            if read_total >= max_bytes:
                break
    return h.hexdigest()


class AntivirusEngine:
    """Локальный сканер YARA-X + PE-анализатор + карантин + фоновый сторож."""

    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.quarantine_dir = os.path.join(data_dir, "quarantine")
        self.quarantine_index = os.path.join(self.quarantine_dir, "index.json")
        self.custom_rules_path = os.path.join(data_dir, "yara_rules.yar")
        os.makedirs(self.quarantine_dir, exist_ok=True)

        self._rules = None
        self._rules_count = 0
        self._sig_cache = {}
        self._hash_cache = {}
        self._seen_pids = set()
        self._alerted_paths = set()
        self._last_guard_check = 0.0
        self._last_scan_report = None

    def _ensure_yara(self):
        if self._rules is not None:
            return self._rules
        if yara_x is None:
            return None
        try:
            comp = yara_x.Compiler()
            comp.add_source(BUILTIN_YARA_RULES)
            rules_count = BUILTIN_YARA_RULES.count("rule ")
            if os.path.isfile(self.custom_rules_path):
                try:
                    with open(self.custom_rules_path, "r", encoding="utf-8", errors="ignore") as f:
                        extra = f.read().strip()
                    if extra:
                        comp.add_source(extra)
                        rules_count += extra.count("rule ")
                except Exception:
                    pass
            self._rules = comp.build()
            self._rules_count = rules_count
        except Exception:
            self._rules = None
        return self._rules

    def get_status(self) -> dict:
        self._ensure_yara()
        quarantine = self.list_quarantine()
        return {
            "yaraReady": self._rules is not None,
            "yaraRulesCount": self._rules_count,
            "pefileReady": pefile is not None,
            "quarantineCount": len(quarantine),
            "lastScan": self._last_scan_report,
        }

    def _batch_verify_signatures(self, paths: list) -> dict:
        """Пакетно проверяет электронные подписи Windows (Authenticode) с кэшированием по размеру/mtime."""
        results = {}
        to_query = []
        for p in paths:
            if not p or not os.path.isfile(p):
                continue
            try:
                st = os.stat(p)
                key = (os.path.normcase(p), st.st_size, int(st.st_mtime))
                if key in self._sig_cache:
                    results[p] = self._sig_cache[key]
                else:
                    to_query.append((p, key))
            except Exception:
                continue

        if not to_query:
            return results

        # Запрашиваем батчами до 35 путей за один вызов PowerShell
        for idx in range(0, len(to_query), 35):
            chunk = to_query[idx : idx + 35]
            ps_paths = ",".join("'" + p.replace("'", "''") + "'" for p, _ in chunk)
            ps_cmd = (
                f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                f"@({ps_paths}) | ForEach-Object {{ "
                f"$s = Get-AuthenticodeSignature -LiteralPath $_ -ErrorAction SilentlyContinue; "
                f"[PSCustomObject]@{{ "
                f"Path = $_; "
                f"Status = if($s){{$s.Status.ToString()}}else{{'Unknown'}}; "
                f"Signer = if($s -and $s.SignerCertificate){{$s.SignerCertificate.Subject}}else{{''}} "
                f"}} }} | ConvertTo-Json -Compress"
            )
            try:
                res = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps_cmd],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=10,
                    creationflags=0x08000000,
                )
                raw = (res.stdout or "").strip()
                parsed = json.loads(raw) if raw else []
                if isinstance(parsed, dict):
                    parsed = [parsed]
                by_path = {os.path.normcase(item.get("Path", "")): item for item in parsed}
                for orig_path, cache_key in chunk:
                    info = by_path.get(os.path.normcase(orig_path), {})
                    status = info.get("Status") or "Unknown"
                    signer_raw = info.get("Signer") or ""
                    cn = ""
                    if "CN=" in signer_raw:
                        cn = signer_raw.split("CN=", 1)[1].split(",", 1)[0].strip().strip('"')
                    sig_obj = {
                        "signed": status == "Valid",
                        "status": status,
                        "signer": cn or signer_raw[:48],
                    }
                    self._sig_cache[cache_key] = sig_obj
                    results[orig_path] = sig_obj
            except Exception:
                for orig_path, _ in chunk:
                    results[orig_path] = {"signed": False, "status": "Unknown", "signer": ""}
        return results

    def _lookup_sha256_open_db(self, sha256: str) -> dict:
        """Бесплатная сверка хэша в открытых базах (CIRCL hashlookup + MalwareBazaar)."""
        if sha256 in self._hash_cache:
            return self._hash_cache[sha256]

        out = {"knownClean": False, "knownMalware": False, "malwareTag": "", "source": ""}
        # 1. CIRCL NSRL (без ключа) — подтверждает официальные системные/популярные файлы
        try:
            req = urllib.request.Request(
                f"https://hashlookup.circl.lu/lookup/sha256/{sha256}",
                headers={"User-Agent": "SystemHub-AV/1.4"},
            )
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    if data and (data.get("FileName") or data.get("ProductName")):
                        out["knownClean"] = True
                        out["source"] = f"NSRL ({data.get('ProductName') or data.get('FileName')})"
                        self._hash_cache[sha256] = out
                        return out
        except Exception:
            pass

        # 2. MalwareBazaar abuse.ch (бесплатный публичный endpoint, при недоступности/401 просто пропускается)
        try:
            body = urllib.parse.urlencode({"query": "get_info", "hash": sha256}).encode("utf-8")
            req = urllib.request.Request(
                "https://mb-api.abuse.ch/api/v1/",
                data=body,
                headers={"User-Agent": "SystemHub-AV/1.4"},
            )
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                if data.get("query_status") == "ok" and data.get("data"):
                    item = data["data"][0]
                    out["knownMalware"] = True
                    out["malwareTag"] = item.get("signature") or item.get("tags", ["Malware"])[0]
                    out["source"] = "MalwareBazaar"
        except Exception:
            pass

        self._hash_cache[sha256] = out
        return out

    def _scan_yara_and_pe(self, path: str, max_bytes: int = 35 * 1024 * 1024) -> dict:
        """Выполняет YARA-X скан и статический анализ PE-заголовков/энтропии."""
        yara_hits = []
        suspicious_apis = []
        max_entropy = 0.0
        packed_warning = False
        script_snippet = ""

        try:
            sz = os.path.getsize(path)
            if sz == 0 or sz > max_bytes:
                return {
                    "yaraHits": [],
                    "suspiciousApis": [],
                    "entropyMax": 0.0,
                    "packedWarning": False,
                    "scriptSnippet": "",
                }
            with open(path, "rb") as f:
                data = f.read(max_bytes)
        except Exception:
            return {
                "yaraHits": [],
                "suspiciousApis": [],
                "entropyMax": 0.0,
                "packedWarning": False,
                "scriptSnippet": "",
            }

        rules = self._ensure_yara()
        if rules is not None:
            try:
                res = rules.scan(data)
                for mr in res.matching_rules:
                    meta = {k: v for k, v in getattr(mr, "metadata", [])}
                    yara_hits.append({
                        "rule": mr.identifier,
                        "title": meta.get("title", mr.identifier),
                        "severity": meta.get("severity", "suspicious"),
                    })
            except Exception:
                pass

        ext = os.path.splitext(path)[1].lower()
        if ext in SCRIPT_EXTENSIONS:
            script_snippet = data[:2400].decode("utf-8", errors="replace").strip()

        if pefile is not None and data[:2] == b"MZ":
            pe = None
            try:
                pe = pefile.PE(data=data, fast_load=True)
                pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
                for sec in getattr(pe, "sections", []):
                    ent = _shannon_entropy(sec.get_data()[:262144])
                    if ent > max_entropy:
                        max_entropy = ent
                if max_entropy >= 7.35:
                    packed_warning = True

                seen_apis = set()
                for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
                    for imp in getattr(entry, "imports", []):
                        fn = (imp.name or b"").decode("utf-8", errors="ignore")
                        if fn in DANGEROUS_IMPORTS and fn not in seen_apis:
                            seen_apis.add(fn)
                            suspicious_apis.append(fn)
            except Exception:
                pass
            finally:
                if pe is not None:
                    try:
                        pe.close()
                    except Exception:
                        pass

        return {
            "yaraHits": yara_hits,
            "suspiciousApis": suspicious_apis[:10],
            "entropyMax": max_entropy,
            "packedWarning": packed_warning,
            "scriptSnippet": script_snippet,
        }

    def analyze_single_file(self, path: str, sig_info: dict = None, check_hash_db: bool = True) -> dict:
        """Глубокий анализ одного файла: подпись, YARA-X, PE-структура, SHA-256."""
        if not os.path.isfile(path):
            return {"ok": False, "error": "Файл не найден"}

        if sig_info is None:
            sig_info = self._batch_verify_signatures([path]).get(path, {"signed": False, "status": "Unknown", "signer": ""})

        static = self._scan_yara_and_pe(path)
        sha256 = _sha256_file(path)
        hash_info = self._lookup_sha256_open_db(sha256) if check_hash_db else {"knownClean": False, "knownMalware": False}

        score = 0
        reasons = []
        low_path = os.path.normcase(path)
        in_risky_dir = any(h in low_path for h in RISKY_PATH_HINTS)

        if hash_info.get("knownMalware"):
            score += 95
            reasons.append(f"Найден в базе угроз MalwareBazaar ({hash_info.get('malwareTag')})")

        for hit in static["yaraHits"]:
            if hit["severity"] == "danger":
                score += 65
            else:
                score += 35
            reasons.append(f"YARA-X: {hit['title']}")

        if not sig_info.get("signed") and not hash_info.get("knownClean"):
            if in_risky_dir:
                score += 26
                reasons.append("Нет цифровой подписи и запуск из пользовательской/временной папки")
            else:
                score += 12
                reasons.append("Файл не имеет цифровой подписи издателя")

        if static["packedWarning"] and not sig_info.get("signed"):
            score += 16
            reasons.append(f"Высокая энтропия ({static['entropyMax']}) — код сжат или упакован")

        if len(static["suspiciousApis"]) >= 3 and not sig_info.get("signed"):
            score += 16
            reasons.append(f"Потенциально опасные WinAPI: {', '.join(static['suspiciousApis'][:4])}")

        if hash_info.get("knownClean"):
            score = max(0, score - 40)
        elif sig_info.get("signed"):
            score = max(0, score - 35)

        score = min(100, score)
        if score >= 65:
            level = "danger"
        elif score >= 28:
            level = "suspicious"
        else:
            level = "safe"

        try:
            size_mb = round(os.path.getsize(path) / (1024 * 1024), 2)
        except Exception:
            size_mb = 0.0

        return {
            "ok": True,
            "name": os.path.basename(path),
            "path": path,
            "sizeMb": size_mb,
            "sha256": sha256,
            "signed": bool(sig_info.get("signed")),
            "signer": sig_info.get("signer", ""),
            "knownClean": bool(hash_info.get("knownClean")),
            "knownMalware": bool(hash_info.get("knownMalware")),
            "yaraMatches": [h["title"] for h in static["yaraHits"]],
            "entropyMax": static["entropyMax"],
            "suspiciousApis": static["suspiciousApis"],
            "scriptSnippet": static["scriptSnippet"],
            "riskScore": score,
            "level": level,
            "reasons": reasons or ["Подозрительных признаков не обнаружено"],
        }

    def scan_target_path(self, target_path: str) -> dict:
        """Сканирует один файл или папку (до 250 исполняемых/скриптовых файлов)."""
        clean_path = (target_path or "").strip().strip('"')
        if not clean_path or not os.path.exists(clean_path):
            return {"ok": False, "error": "Путь не найден"}

        t0 = time.monotonic()
        if os.path.isfile(clean_path):
            res = self.analyze_single_file(clean_path, check_hash_db=True)
            findings = [res] if res.get("ok") else []
            return {
                "ok": True,
                "mode": "file",
                "target": clean_path,
                "scannedFiles": 1,
                "threatsCount": sum(1 for f in findings if f["level"] == "danger"),
                "suspiciousCount": sum(1 for f in findings if f["level"] == "suspicious"),
                "findings": findings,
                "durationSec": round(time.monotonic() - t0, 2),
            }

        candidates = []
        for root, _, files in os.walk(clean_path):
            for fname in files:
                if os.path.splitext(fname)[1].lower() in SCAN_EXTENSIONS:
                    candidates.append(os.path.join(root, fname))
                    if len(candidates) >= 250:
                        break
            if len(candidates) >= 250:
                break

        sigs = self._batch_verify_signatures(candidates)
        findings = []
        for fp in candidates:
            info = sigs.get(fp, {"signed": False, "status": "Unknown", "signer": ""})
            # В папках: быстрый YARA+PE для всех, но онлайн хэш-чек только для подозрительных, чтобы не тормозить
            res = self.analyze_single_file(fp, sig_info=info, check_hash_db=False)
            if res.get("ok") and res["level"] != "safe":
                if not info.get("signed"):
                    hinfo = self._lookup_sha256_open_db(res["sha256"])
                    if hinfo.get("knownMalware"):
                        res["knownMalware"] = True
                        res["level"] = "danger"
                        res["riskScore"] = 95
                        res["reasons"].insert(0, f"База MalwareBazaar: {hinfo.get('malwareTag')}")
                    elif hinfo.get("knownClean"):
                        res["knownClean"] = True
                        res["riskScore"] = max(0, res["riskScore"] - 40)
                        if res["riskScore"] < 28:
                            res["level"] = "safe"
                if res["level"] != "safe":
                    findings.append(res)

        findings.sort(key=lambda x: x["riskScore"], reverse=True)
        return {
            "ok": True,
            "mode": "folder",
            "target": clean_path,
            "scannedFiles": len(candidates),
            "threatsCount": sum(1 for f in findings if f["level"] == "danger"),
            "suspiciousCount": sum(1 for f in findings if f["level"] == "suspicious"),
            "findings": findings[:50],
            "durationSec": round(time.monotonic() - t0, 2),
        }

    def _audit_hosts_file(self) -> list:
        """Проверяет системный файл hosts на подмену антивирусных или популярных доменов."""
        hosts_path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "drivers", "etc", "hosts")
        issues = []
        if not os.path.isfile(hosts_path):
            return issues
        watched_keywords = (
            "microsoft", "windowsupdate", "kaspersky", "drweb", "eset", "avast",
            "malwarebytes", "virustotal", "abuse.ch", "google.com", "steampowered", "github"
        )
        custom_entries = []
        try:
            with open(hosts_path, "r", encoding="utf-8", errors="ignore") as f:
                for raw in f:
                    line = raw.split("#", 1)[0].strip()
                    if not line:
                        continue
                    parts = line.split()
                    if len(parts) < 2:
                        continue
                    domain = parts[1].lower()
                    if domain in ("localhost", "localhost.localdomain"):
                        continue
                    custom_entries.append((parts[0], domain))
                    if any(k in domain for k in watched_keywords):
                        issues.append({
                            "kind": "hosts",
                            "name": f"hosts: {domain}",
                            "path": hosts_path,
                            "level": "danger",
                            "riskScore": 80,
                            "signed": False,
                            "reasons": [f"Домен {domain} перенаправлен на {parts[0]} — возможная блокировка обновлений или фишинг"],
                            "canQuarantine": False,
                        })
        except Exception:
            pass
        if len(custom_entries) > 25 and not issues:
            issues.append({
                "kind": "hosts",
                "name": f"hosts ({len(custom_entries)} записей)",
                "path": hosts_path,
                "level": "suspicious",
                "riskScore": 35,
                "signed": False,
                "reasons": [f"В системном файле hosts добавлено {len(custom_entries)} сторонних перенаправлений"],
                "canQuarantine": False,
            })
        return issues

    def _audit_scheduled_tasks(self) -> list:
        """Ищет подозрительные задачи Планировщика Windows с запуском из Temp/AppData или PowerShell -enc."""
        issues = []
        ps_cmd = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "Get-ScheduledTask -ErrorAction SilentlyContinue | "
            "Where-Object { $_.State -ne 'Disabled' -and $_.TaskPath -notlike '\\Microsoft\\*' } | "
            "ForEach-Object { $a = $_.Actions | Select-Object -First 1; "
            "[PSCustomObject]@{ Name = $_.TaskName; Path = $a.Execute + ' ' + $a.Arguments; Exec = $a.Execute; Args = $a.Arguments } } | "
            "ConvertTo-Json -Compress"
        )
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=8,
                creationflags=0x08000000,
            )
            raw = (res.stdout or "").strip()
            if not raw:
                return issues
            tasks = json.loads(raw)
            if isinstance(tasks, dict):
                tasks = [tasks]
            for t in tasks:
                exec_str = (t.get("Exec") or "").strip()
                args_str = (t.get("Args") or "").strip()
                full = f"{exec_str} {args_str}".lower()
                reasons = []
                score = 0
                if any(h in full for h in ("\\temp\\", "\\users\\public\\", "appdata\\local\\temp")):
                    score += 45
                    reasons.append("Задача планировщика запускается из временной папки")
                if any(h in full for h in ("-encodedcommand", "-enc ", "downloadstring", "iex ")):
                    score += 65
                    reasons.append("Скрытый загрузчик PowerShell по расписанию")
                elif any(h in full for h in ("-w hidden", "windowstyle hidden")):
                    score += 35
                    reasons.append("Задача запускает скрытое окно без уведомления")
                if score >= 45:
                    issues.append({
                        "kind": "task",
                        "name": f"Задача: {t.get('Name')}",
                        "path": f"{exec_str} {args_str}".strip(),
                        "taskName": t.get("Name"),
                        "level": "danger" if score >= 65 else "suspicious",
                        "riskScore": min(100, score),
                        "signed": False,
                        "reasons": reasons,
                        "canQuarantine": False,
                    })
        except Exception:
            pass
        return issues

    def scan_system(self, mode: str = "quick") -> dict:
        """Комплексный аудит ПК: процессы, подписи, YARA-X, планировщик задач, hosts (+ Temp/Загрузки в deep)."""
        t0 = time.monotonic()
        findings = []
        seen_paths = set()
        proc_map = {}

        for proc in psutil.process_iter(["pid", "name", "exe"]):
            try:
                exe = proc.info.get("exe")
                pname = proc.info.get("name") or ""
                if not exe or not os.path.isfile(exe):
                    continue
                low_name = pname.lower()
                if low_name in PROTECTED_PROCESSES:
                    continue
                norm_exe = os.path.normcase(exe)
                seen_paths.add(exe)
                proc_map.setdefault(norm_exe, []).append((proc.info["pid"], pname))
            except Exception:
                continue

        target_list = list(seen_paths)
        # При глубокой проверке добавляем файлы из Temp и Загрузок
        if mode == "deep":
            extra_dirs = [
                os.environ.get("TEMP"),
                os.path.join(os.path.expanduser("~"), "Downloads"),
            ]
            for d in extra_dirs:
                if not d or not os.path.isdir(d):
                    continue
                for root, _, files in os.walk(d):
                    for fn in files:
                        if os.path.splitext(fn)[1].lower() in SCAN_EXTENSIONS:
                            target_list.append(os.path.join(root, fn))
                            if len(target_list) >= 240:
                                break
                    if len(target_list) >= 240:
                        break

        sigs = self._batch_verify_signatures(target_list)
        checked_paths = set()
        for fp in target_list:
            norm = os.path.normcase(fp)
            if norm in checked_paths:
                continue
            checked_paths.add(norm)
            sig = sigs.get(fp, {"signed": False, "status": "Unknown", "signer": ""})
            in_risky = any(h in norm for h in RISKY_PATH_HINTS)

            # Быстрая оптимизация: подписанные файлы не из рискованных папок быстро проверяем только на YARA
            if sig.get("signed") and not in_risky:
                static = self._scan_yara_and_pe(fp, max_bytes=16 * 1024 * 1024)
                if not static["yaraHits"]:
                    continue

            res = self.analyze_single_file(fp, sig_info=sig, check_hash_db=(mode == "deep" and not sig.get("signed")))
            if not res.get("ok"):
                continue

            pids_for_exe = proc_map.get(norm, [])
            is_running = len(pids_for_exe) > 0
            # Отсекаем совсем мелкий шум (просто неподписанный обычный софт без YARA/API)
            if res["level"] == "safe":
                continue

            is_sys_protected = norm.startswith(os.path.normcase(r"C:\Windows\System32")) or os.path.basename(norm) in PROTECTED_PROCESSES
            res["kind"] = "process" if is_running else "file"
            res["isRunning"] = is_running
            res["pids"] = [pid for pid, _ in pids_for_exe]
            res["canQuarantine"] = not is_sys_protected
            findings.append(res)

        findings.extend(self._audit_hosts_file())
        findings.extend(self._audit_scheduled_tasks())
        findings.sort(key=lambda x: x.get("riskScore", 0), reverse=True)

        report = {
            "ok": True,
            "mode": mode,
            "scannedObjects": len(checked_paths),
            "threatsCount": sum(1 for f in findings if f["level"] == "danger"),
            "suspiciousCount": sum(1 for f in findings if f["level"] == "suspicious"),
            "findings": findings[:60],
            "durationSec": round(time.monotonic() - t0, 2),
            "timestamp": time.strftime("%H:%M:%S"),
        }
        self._last_scan_report = report
        return report

    def check_background_guard(self, enabled: bool) -> list:
        """Лёгкий фоновый сторож: следит только за новыми процессами без подписи в Temp/AppData."""
        if not enabled:
            self._seen_pids.clear()
            return []
        now = time.monotonic()
        if now - self._last_guard_check < 8.0:
            return []
        self._last_guard_check = now

        current_pids = set(psutil.pids())
        if not self._seen_pids:
            self._seen_pids = current_pids
            return []

        new_pids = current_pids - self._seen_pids
        self._seen_pids = current_pids
        if not new_pids:
            return []

        alerts = []
        for pid in list(new_pids)[:12]:
            try:
                p = psutil.Process(pid)
                exe = p.exe()
                if not exe or not os.path.isfile(exe):
                    continue
                norm = os.path.normcase(exe)
                if norm in self._alerted_paths:
                    continue
                if (p.name() or "").lower() in PROTECTED_PROCESSES:
                    continue
                in_risky = any(h in norm for h in RISKY_PATH_HINTS)
                if not in_risky:
                    continue
                res = self.analyze_single_file(exe, check_hash_db=False)
                if res.get("ok") and not res.get("signed") and res["level"] in ("suspicious", "danger"):
                    self._alerted_paths.add(norm)
                    res["kind"] = "process"
                    res["isRunning"] = True
                    res["pids"] = [pid]
                    res["canQuarantine"] = True
                    alerts.append(res)
            except Exception:
                continue
        return alerts

    def _load_quarantine_index(self) -> list:
        if not os.path.isfile(self.quarantine_index):
            return []
        try:
            with open(self.quarantine_index, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save_quarantine_index(self, items: list):
        with open(self.quarantine_index, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)

    def list_quarantine(self) -> list:
        items = self._load_quarantine_index()
        return [it for it in items if os.path.isfile(it.get("vaultPath", ""))]

    def quarantine_file(self, path: str, reason: str = "") -> dict:
        """Останавливает активный процесс (если запущен) и изолирует файл в папку карантина."""
        clean_path = (path or "").strip()
        if not clean_path or not os.path.isfile(clean_path):
            return {"ok": False, "error": "Файл не найден или уже удалён"}

        norm_target = os.path.normcase(os.path.abspath(clean_path))
        fname_low = os.path.basename(clean_path).lower()
        if fname_low in PROTECTED_PROCESSES or norm_target.startswith(os.path.normcase(r"C:\Windows\System32")):
            return {"ok": False, "error": "Системный компонент Windows защищён от карантина"}

        # Завершаем процессы, запущенные именно с этого пути
        for proc in psutil.process_iter(["pid", "exe"]):
            try:
                pexe = proc.info.get("exe")
                if pexe and os.path.normcase(os.path.abspath(pexe)) == norm_target:
                    proc.terminate()
            except psutil.AccessDenied:
                return {"ok": False, "needsAdmin": True, "error": "Нет прав остановить процесс — включите Режим Админа"}
            except Exception:
                continue
        time.sleep(0.25)

        qid = uuid.uuid4().hex[:12]
        vault_path = os.path.join(self.quarantine_dir, f"{qid}.quar")
        sha256 = _sha256_file(clean_path)
        try:
            shutil.move(clean_path, vault_path)
        except PermissionError:
            return {"ok": False, "needsAdmin": True, "error": "Нет прав перенести файл — запустите SystemHub как Админ"}
        except Exception as e:
            return {"ok": False, "error": f"Не удалось изолировать файл: {e}"}

        items = self.list_quarantine()
        items.insert(0, {
            "id": qid,
            "name": os.path.basename(clean_path),
            "originalPath": clean_path,
            "vaultPath": vault_path,
            "sha256": sha256,
            "reason": reason or "Подозрительная активность",
            "date": time.strftime("%d.%m.%Y %H:%M"),
        })
        self._save_quarantine_index(items)
        return {"ok": True, "id": qid, "items": items}

    def restore_quarantine(self, qid: str) -> dict:
        """Восстанавливает файл из карантина на исходное место."""
        items = self.list_quarantine()
        target = next((x for x in items if x["id"] == qid), None)
        if not target:
            return {"ok": False, "error": "Запись в карантине не найдена"}
        try:
            os.makedirs(os.path.dirname(target["originalPath"]), exist_ok=True)
            shutil.move(target["vaultPath"], target["originalPath"])
        except PermissionError:
            return {"ok": False, "needsAdmin": True, "error": "Нужны права администратора для восстановления в эту папку"}
        except Exception as e:
            return {"ok": False, "error": f"Ошибка восстановления: {e}"}

        remaining = [x for x in items if x["id"] != qid]
        self._save_quarantine_index(remaining)
        return {"ok": True, "items": remaining}

    def delete_quarantine(self, qid: str) -> dict:
        """Удаляет изолированный файл из карантина навсегда."""
        items = self.list_quarantine()
        target = next((x for x in items if x["id"] == qid), None)
        if target and os.path.isfile(target.get("vaultPath", "")):
            try:
                os.unlink(target["vaultPath"])
            except Exception as e:
                return {"ok": False, "error": f"Не удалось удалить: {e}"}
        remaining = [x for x in items if x["id"] != qid]
        self._save_quarantine_index(remaining)
        return {"ok": True, "items": remaining}
