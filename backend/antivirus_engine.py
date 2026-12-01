# -*- coding: utf-8 -*-
"""
Гибридный антивирусный модуль SystemHub на базе проверенных open-source движков и методик:
  - YARA-X (встроенные правила + автообновляемая открытая база YARA-Forge Core на ~5000+ правил)
  - Статический анализ PE-заголовков, секций и энтропии через pefile
  - Поведенческие и форензик-проверки в стиле Neo23x0 Loki / Autoruns:
      * Маскировка под системные процессы Windows (svchost/lsass/csrss вне C:\\Windows)
      * Бесфайловые атаки LOLBins (cmdline PowerShell/mshta/certutil/rundll32)
      * Сетевые C2/Stratum-соединения от неподписанных процессов из Temp/AppData
      * Перехваты реестра IFEO Debugger, Winlogon Shell/Userinit и автозапуск Run/RunOnce
      * Аудит скрытых задач Планировщика Windows и системного файла hosts
  - Бесплатная сверка SHA-256 через CIRCL NSRL и MalwareBazaar + подписи Authenticode
  - Карантин файлов и фоновый сторож новых процессов
"""

from collections import Counter
import ctypes
from ctypes import wintypes
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
import winreg
import zipfile
import psutil

from sys_monitor import PROTECTED_PROCESSES
from antivirus_tools import (
    ClipperGuard,
    audit_system_shield,
    block_firewall_app,
    clean_hosts_entries,
    fix_system_proxy,
    list_firewall_state,
    scan_url as _scan_url_tool,
    unblock_firewall_app,
)

try:
    import yara_x
except Exception:
    yara_x = None

try:
    import pefile
except Exception:
    pefile = None


YARA_FORGE_CORE_URL = "https://github.com/YARAHQ/yara-forge/releases/latest/download/yara-forge-rules-core.zip"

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

rule AMSI_ETW_Bypass_Patch {
    meta:
        title = "Попытка обойти проверку AMSI/ETW в памяти"
        severity = "danger"
    strings:
        $a1 = "AmsiScanBuffer" ascii wide
        $a2 = "EtwEventWrite" ascii wide
        $p1 = "VirtualProtect" ascii wide
        $p2 = "amsi.dll" nocase ascii wide
    condition:
        ($a1 or $a2) and $p1 and $p2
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
    ".exe", ".dll", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse", ".vbe", ".hta", ".scr", ".com", ".pif", ".lnk", ".zip"
}
DOWNLOAD_WATCH_EXTS = {
    ".exe", ".dll", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse", ".vbe", ".hta", ".scr", ".com", ".pif", ".lnk", ".zip"
}
ARCHIVE_INNER_EXTS = {
    ".exe", ".dll", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse", ".vbe", ".hta", ".scr", ".com", ".pif", ".lnk"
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

# Системные имена Windows, которые обязаны жить только внутри C:\Windows
CORE_WINDOWS_BINARIES = {
    "svchost.exe", "lsass.exe", "csrss.exe", "wininit.exe", "services.exe",
    "smss.exe", "winlogon.exe", "dwm.exe", "taskhostw.exe", "spoolsv.exe",
    "conhost.exe", "sihost.exe", "explorer.exe", "lsaiso.exe", "ctfmon.exe",
}

LOLBIN_EXECUTABLES = {
    "powershell.exe", "pwsh.exe", "cmd.exe", "mshta.exe", "wscript.exe",
    "cscript.exe", "rundll32.exe", "regsvr32.exe", "certutil.exe", "bitsadmin.exe",
}

LOLBIN_STRONG_RE = re.compile(
    r"(-encodedcommand|\s-enc\s|frombase64string|downloadstring|downloadfile|"
    r"invoke-expression|\biex\b|-urlcache|javascript:|vbscript:|/i:http|"
    r"http[s]?://[^\s]+\.(ps1|bat|vbs|hta|exe|dll)|\\temp\\)",
    re.IGNORECASE,
)
LOLBIN_HIDDEN_RE = re.compile(r"(-windowstyle\s+hidden|\s-w\s+hidden)", re.IGNORECASE)

SUSPICIOUS_C2_PORTS = {1337, 3333, 4444, 5555, 6666, 7777, 8888, 9999, 14444, 31337}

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


def _win_verify_trust_embedded(path: str) -> bool:
    """Мгновенно (~2мс) проверяет встроенную Authenticode-подпись через wintrust.dll."""
    try:
        wintrust = ctypes.WinDLL("wintrust.dll", use_last_error=True)

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.ULONG), ("Data2", wintypes.USHORT), ("Data3", wintypes.USHORT), ("Data4", ctypes.c_ubyte * 8)]

        class WINTRUST_FILE_INFO(ctypes.Structure):
            _fields_ = [("cbStruct", wintypes.DWORD), ("pcwszFilePath", wintypes.LPCWSTR), ("hFile", wintypes.HANDLE), ("pgKnownSubject", ctypes.POINTER(GUID))]

        class WINTRUST_DATA(ctypes.Structure):
            _fields_ = [
                ("cbStruct", wintypes.DWORD), ("pPolicyCallbackData", ctypes.c_void_p), ("pSIPClientData", ctypes.c_void_p),
                ("dwUIChoice", wintypes.DWORD), ("fdwRevocationChecks", wintypes.DWORD), ("dwUnionChoice", wintypes.DWORD),
                ("pFile", ctypes.POINTER(WINTRUST_FILE_INFO)), ("dwStateAction", wintypes.DWORD), ("hWVTStateData", wintypes.HANDLE),
                ("pwszURLReference", wintypes.LPCWSTR), ("dwProvFlags", wintypes.DWORD), ("dwUIContext", wintypes.DWORD),
                ("pSignatureSettings", ctypes.c_void_p),
            ]

        action_guid = GUID(0x00AAC56B, 0xCD44, 0x11D0, (ctypes.c_ubyte * 8)(0x8C, 0xC2, 0x00, 0xC0, 0x4F, 0xC2, 0x95, 0xEE))
        wintrust.WinVerifyTrust.argtypes = [wintypes.HWND, ctypes.POINTER(GUID), ctypes.POINTER(WINTRUST_DATA)]
        wintrust.WinVerifyTrust.restype = ctypes.c_long

        fi = WINTRUST_FILE_INFO(cbStruct=ctypes.sizeof(WINTRUST_FILE_INFO), pcwszFilePath=path, hFile=None, pgKnownSubject=None)
        wd = WINTRUST_DATA(
            cbStruct=ctypes.sizeof(WINTRUST_DATA), dwUIChoice=2, fdwRevocationChecks=0,
            dwUnionChoice=1, pFile=ctypes.pointer(fi), dwStateAction=1, dwProvFlags=0x00001010,
        )
        rc = wintrust.WinVerifyTrust(wintypes.HWND(0), ctypes.byref(action_guid), ctypes.byref(wd))
        wd.dwStateAction = 2
        wintrust.WinVerifyTrust(wintypes.HWND(0), ctypes.byref(action_guid), ctypes.byref(wd))
        return rc == 0
    except Exception:
        return False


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
    """Локальный сканер YARA-X + YARA-Forge + PE-анализатор + поведенческие проверки + карантин."""

    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.quarantine_dir = os.path.join(data_dir, "quarantine")
        self.quarantine_index = os.path.join(self.quarantine_dir, "index.json")
        self.yara_forge_path = os.path.join(data_dir, "yara-forge-core.yar")
        self.yara_compiled_path = os.path.join(data_dir, "yara-forge-compiled.yrx")
        self.yara_meta_path = os.path.join(data_dir, "yara-forge-meta.json")
        self.custom_rules_path = os.path.join(data_dir, "yara_rules.yar")
        self.exclusions_path = os.path.join(data_dir, "av-exclusions.json")
        self.history_path = os.path.join(data_dir, "av-history.json")
        os.makedirs(self.quarantine_dir, exist_ok=True)

        self._rules = None
        self._rules_count = 0
        self._has_forge = False
        self._yara_forge_updated = ""
        self._sig_cache = {}
        self._static_cache = {}
        self._hash_cache = {}
        self._seen_pids = set()
        self._alerted_paths = set()
        self._last_guard_check = 0.0
        self._last_dl_check = 0.0
        self._seen_downloads = {}  # norm_path -> (mtime_ns, size)
        self._dl_seeded = False
        self._clipper = ClipperGuard()
        self._exclusions = self._load_exclusions()
        self._history = self._load_history()
        self._last_scan_report = None

    @staticmethod
    def _find_bundled_forge_zip() -> str:
        here = os.path.dirname(os.path.abspath(__file__))
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        for cand in (
            os.path.abspath(os.path.join(exe_dir, "..", "assets", "yara-forge-core.zip")),
            os.path.abspath(os.path.join(here, "..", "assets", "yara-forge-core.zip")),
            os.path.abspath(os.path.join(here, "..", "public", "assets", "yara-forge-core.zip")),
        ):
            if os.path.isfile(cand):
                return cand
        return ""

    def _load_forge_source(self) -> tuple:
        """Возвращает (yar_text, updated_label, source_sig) из локальной или встроенной базы YARA-Forge."""
        if os.path.isfile(self.yara_forge_path):
            try:
                st = os.stat(self.yara_forge_path)
                with open(self.yara_forge_path, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
                label = ""
                if os.path.isfile(self.yara_meta_path):
                    with open(self.yara_meta_path, "r", encoding="utf-8") as mf:
                        label = json.load(mf).get("updatedAt", "")
                return txt, (label or "обновлена"), f"ext:{st.st_size}:{int(st.st_mtime)}"
            except Exception:
                pass

        bundled = self._find_bundled_forge_zip()
        if bundled:
            try:
                st = os.stat(bundled)
                with zipfile.ZipFile(bundled, "r") as zf:
                    member = next((n for n in zf.namelist() if n.endswith(".yar")), None)
                    if member:
                        txt = zf.read(member).decode("utf-8", errors="replace")
                        return txt, "встроена", f"zip:{st.st_size}:{int(st.st_mtime)}"
            except Exception:
                pass
        return "", "", "none"

    def _ensure_yara(self, force_reload: bool = False):
        if self._rules is not None and not force_reload:
            return self._rules
        if yara_x is None:
            return None
        try:
            forge_txt, forge_label, src_sig = self._load_forge_source()
            builtin_cnt = BUILTIN_YARA_RULES.count("\nrule ") + 1

            # Быстрая загрузка бинарного кэша (.yrx), если база не менялась
            if (
                not force_reload
                and not os.path.isfile(self.custom_rules_path)
                and os.path.isfile(self.yara_compiled_path)
                and os.path.isfile(self.yara_meta_path)
            ):
                try:
                    with open(self.yara_meta_path, "r", encoding="utf-8") as mf:
                        meta = json.load(mf)
                    if meta.get("cacheSig") == src_sig and meta.get("totalRules"):
                        with open(self.yara_compiled_path, "rb") as cf:
                            self._rules = yara_x.Rules.deserialize_from(cf)
                        self._rules_count = int(meta["totalRules"])
                        self._has_forge = bool(src_sig != "none")
                        self._yara_forge_updated = forge_label
                        return self._rules
                except Exception:
                    pass

            comp = yara_x.Compiler(relaxed_re_syntax=True)
            comp.ignore_invalid_rules(True)
            comp.add_source(BUILTIN_YARA_RULES)
            rules_count = builtin_cnt

            if forge_txt.strip():
                comp.add_source(forge_txt)
                rules_count += forge_txt.count("\nrule ")
                self._has_forge = True

            if os.path.isfile(self.custom_rules_path):
                try:
                    with open(self.custom_rules_path, "r", encoding="utf-8", errors="ignore") as f:
                        extra = f.read()
                    if extra.strip():
                        comp.add_source(extra)
                        rules_count += extra.count("\nrule ")
                except Exception:
                    pass

            self._rules = comp.build()
            self._rules_count = rules_count
            self._yara_forge_updated = forge_label

            # Сохраняем скомпилированный кэш для мгновенных запусков в будущем
            if not os.path.isfile(self.custom_rules_path):
                try:
                    with open(self.yara_compiled_path, "wb") as cf:
                        self._rules.serialize_into(cf)
                    meta_obj = {}
                    if os.path.isfile(self.yara_meta_path):
                        with open(self.yara_meta_path, "r", encoding="utf-8") as mf:
                            meta_obj = json.load(mf)
                    meta_obj.update({"cacheSig": src_sig, "totalRules": rules_count})
                    with open(self.yara_meta_path, "w", encoding="utf-8") as mf:
                        json.dump(meta_obj, mf, ensure_ascii=False)
                except Exception:
                    pass
        except Exception:
            self._rules = None
        return self._rules

    def update_yara_forge_rules(self) -> dict:
        """Бесплатно скачивает свежую open-source базу правил YARA-Forge Core (~5000 правил, ~1.6 МБ)."""
        if yara_x is None:
            return {"ok": False, "error": "Движок YARA-X недоступен"}
        try:
            req = urllib.request.Request(YARA_FORGE_CORE_URL, headers={"User-Agent": "SystemHub-AV/1.4"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                zbytes = resp.read()
            zf = zipfile.ZipFile(io.BytesIO(zbytes))
            target_member = next((n for n in zf.namelist() if n.endswith(".yar")), None)
            if not target_member:
                return {"ok": False, "error": "В архиве YARA-Forge не найден .yar файл"}
            yar_text = zf.read(target_member).decode("utf-8", errors="replace")

            comp = yara_x.Compiler(relaxed_re_syntax=True)
            comp.ignore_invalid_rules(True)
            comp.add_source(BUILTIN_YARA_RULES)
            comp.add_source(yar_text)
            built = comp.build()

            with open(self.yara_forge_path, "w", encoding="utf-8") as out:
                out.write(yar_text)
            st = os.stat(self.yara_forge_path)
            updated_at = time.strftime("%d.%m.%Y %H:%M")
            total_rules = BUILTIN_YARA_RULES.count("\nrule ") + 1 + yar_text.count("\nrule ")
            try:
                with open(self.yara_compiled_path, "wb") as cf:
                    built.serialize_into(cf)
            except Exception:
                pass
            with open(self.yara_meta_path, "w", encoding="utf-8") as mf:
                json.dump(
                    {
                        "updatedAt": updated_at,
                        "rules": yar_text.count("\nrule "),
                        "cacheSig": f"ext:{st.st_size}:{int(st.st_mtime)}",
                        "totalRules": total_rules,
                    },
                    mf,
                    ensure_ascii=False,
                )

            self._rules = built
            self._rules_count = total_rules
            self._has_forge = True
            self._yara_forge_updated = updated_at
            self._static_cache.clear()
            return {
                "ok": True,
                "rulesCount": self._rules_count,
                "updatedAt": updated_at,
                "hasForge": True,
            }
        except Exception as e:
            return {"ok": False, "error": f"Не удалось скачать YARA-Forge: {e}"}

    def get_status(self) -> dict:
        self._ensure_yara()
        quarantine = self.list_quarantine()
        return {
            "yaraReady": self._rules is not None,
            "yaraRulesCount": self._rules_count,
            "hasYaraForge": self._has_forge,
            "yaraForgeUpdated": self._yara_forge_updated,
            "pefileReady": pefile is not None,
            "quarantineCount": len(quarantine),
            "exclusionsCount": len(self._exclusions),
            "historyCount": len(self._history),
            "lastScan": self._last_scan_report,
        }

    # --- Белый список (Исключения) и Журнал событий ---

    def _load_exclusions(self) -> list:
        if os.path.isfile(self.exclusions_path):
            try:
                with open(self.exclusions_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return [str(x) for x in data if isinstance(x, str) and x.strip()]
            except Exception:
                pass
        return []

    def _save_exclusions(self):
        try:
            with open(self.exclusions_path, "w", encoding="utf-8") as f:
                json.dump(self._exclusions, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def is_excluded(self, path: str) -> bool:
        if not path or not self._exclusions:
            return False
        norm = os.path.normcase(os.path.abspath(path))
        for ex in self._exclusions:
            ex_norm = os.path.normcase(os.path.abspath(ex)).rstrip("\\/")
            if norm == ex_norm or norm.startswith(ex_norm + os.sep):
                return True
        return False

    def list_exclusions(self) -> list:
        out = []
        for p in self._exclusions:
            out.append({
                "path": p,
                "name": os.path.basename(p.rstrip("\\/")) or p,
                "isDir": os.path.isdir(p),
                "exists": os.path.exists(p),
            })
        return out

    def add_exclusion(self, path: str) -> dict:
        clean = (path or "").strip().strip('"')
        if not clean:
            return {"ok": False, "error": "Укажите файл или папку"}
        abs_p = os.path.abspath(clean)
        norm = os.path.normcase(abs_p)
        if not any(os.path.normcase(os.path.abspath(x)) == norm for x in self._exclusions):
            self._exclusions.insert(0, abs_p)
            self._save_exclusions()
            self.record_event("exclusion", f"Добавлено в белый список: {os.path.basename(abs_p) or abs_p}", abs_p, "safe")
        return {"ok": True, "items": self.list_exclusions()}

    def remove_exclusion(self, path: str) -> dict:
        norm = os.path.normcase(os.path.abspath((path or "").strip()))
        self._exclusions = [x for x in self._exclusions if os.path.normcase(os.path.abspath(x)) != norm]
        self._save_exclusions()
        return {"ok": True, "items": self.list_exclusions()}

    def _load_history(self) -> list:
        if os.path.isfile(self.history_path):
            try:
                with open(self.history_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return data[:50]
            except Exception:
                pass
        return []

    def _save_history(self):
        try:
            with open(self.history_path, "w", encoding="utf-8") as f:
                json.dump(self._history[:50], f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def record_event(self, kind: str, title: str, detail: str = "", level: str = "info"):
        ev = {
            "id": uuid.uuid4().hex[:10],
            "ts": int(time.time() * 1000),
            "date": time.strftime("%d.%m %H:%M:%S"),
            "kind": kind,
            "title": title,
            "detail": detail[:220],
            "level": level,
        }
        self._history.insert(0, ev)
        self._history = self._history[:50]
        self._save_history()

    def list_history(self) -> list:
        return list(self._history)

    def clear_history(self) -> dict:
        self._history = []
        self._save_history()
        return {"ok": True, "items": []}

    def _batch_verify_signatures(self, paths: list) -> dict:
        """Пакетно проверяет электронные подписи (WinVerifyTrust за 2с + Get-AuthenticodeSignature только для каталожных)."""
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
                elif _win_verify_trust_embedded(p):
                    sig_obj = {"signed": True, "status": "Valid", "signer": "Проверенная подпись"}
                    self._sig_cache[key] = sig_obj
                    results[p] = sig_obj
                else:
                    to_query.append((p, key))
            except Exception:
                continue

        if not to_query:
            return results

        for idx in range(0, len(to_query), 40):
            chunk = to_query[idx : idx + 40]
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
        """Выполняет YARA-X скан и статический анализ PE-заголовков/энтропии с кэшированием."""
        empty = {"yaraHits": [], "suspiciousApis": [], "entropyMax": 0.0, "packedWarning": False, "scriptSnippet": "", "sha256": ""}
        try:
            st = os.stat(path)
            if st.st_size == 0 or st.st_size > max_bytes:
                return empty
            cache_key = (os.path.normcase(path), st.st_size, int(st.st_mtime))
            if cache_key in self._static_cache:
                return self._static_cache[cache_key]
            with open(path, "rb") as f:
                data = f.read(max_bytes)
        except Exception:
            return empty

        sha256 = hashlib.sha256(data).hexdigest()
        yara_hits = []
        suspicious_apis = []
        max_entropy = 0.0
        packed_warning = False
        script_snippet = ""

        rules = self._ensure_yara()
        if rules is not None:
            try:
                res = rules.scan(data)
                for mr in res.matching_rules:
                    meta = {k: v for k, v in getattr(mr, "metadata", [])}
                    score_meta = meta.get("score")
                    # Пропускаем слишком слабые информационные правила из YARA-Forge (< 60), чтобы не плодить шум
                    if isinstance(score_meta, (int, float)) and score_meta < 60:
                        continue
                    title = meta.get("title") or meta.get("description") or mr.identifier
                    sev = meta.get("severity")
                    if not sev:
                        sev = "danger" if (isinstance(score_meta, (int, float)) and score_meta >= 75) else "suspicious"
                    yara_hits.append({
                        "rule": mr.identifier,
                        "title": str(title)[:95],
                        "severity": sev,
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

        result = {
            "yaraHits": yara_hits[:8],
            "suspiciousApis": suspicious_apis[:10],
            "entropyMax": max_entropy,
            "packedWarning": packed_warning,
            "scriptSnippet": script_snippet,
            "sha256": sha256,
        }
        self._static_cache[cache_key] = result
        return result

    def _analyze_zip_archive(self, path: str) -> dict:
        """Безопасная проверка содержимого .zip архива прямо в памяти (без распаковки на диск)."""
        self._ensure_yara()
        sha256 = _sha256_file(path)
        size_mb = round(os.path.getsize(path) / (1024 * 1024), 2)
        score = 0
        reasons = []
        yara_matches = []
        inspected = 0
        double_ext_rx = re.compile(r"\.(pdf|docx?|xlsx?|jpg|jpeg|png|mp4|txt|mp3)\.(exe|scr|bat|cmd|vbs|js|ps1|hta|com|pif|lnk)$", re.I)

        try:
            if os.path.getsize(path) > 60 * 1024 * 1024:
                return {
                    "ok": True, "name": os.path.basename(path), "path": path, "sizeMb": size_mb,
                    "sha256": sha256, "signed": False, "signer": "", "knownClean": False, "knownMalware": False,
                    "yaraMatches": [], "entropyMax": 0.0, "suspiciousApis": [], "scriptSnippet": "",
                    "riskScore": 0, "level": "safe",
                    "reasons": ["Архив крупнее 60 МБ пропущен от распаковки в ОЗУ — распакуйте в папку для проверки"],
                }
            with zipfile.ZipFile(path, "r") as zf:
                infos = zf.infolist()[:120]
                total_uncomp = 0
                for zi in infos:
                    if zi.is_dir():
                        continue
                    inner_name = os.path.basename(zi.filename)
                    inner_low = inner_name.lower()
                    ext = os.path.splitext(inner_low)[1]

                    if double_ext_rx.search(inner_low):
                        score += 75
                        reasons.append(f"Двойное расширение-приманка в архиве: {inner_name}")

                    if ext not in ARCHIVE_INNER_EXTS:
                        continue
                    if zi.flag_bits & 0x1:
                        score += 24
                        reasons.append(f"Запароленный архив с исполняемым файлом ({inner_name}) — классический способ обхода антивируса")
                        continue
                    if zi.file_size > 15 * 1024 * 1024 or (total_uncomp + zi.file_size) > 28 * 1024 * 1024:
                        continue
                    inspected += 1
                    if inspected > 20:
                        break
                    total_uncomp += zi.file_size
                    try:
                        raw = zf.read(zi)
                    except Exception:
                        continue

                    if self._rules is not None and raw:
                        try:
                            mres = self._rules.scan(raw)
                            for m in mres.matching_rules[:3]:
                                meta = dict(m.metadata)
                                title = meta.get("title") or m.identifier
                                sev = str(meta.get("severity") or "suspicious").lower()
                                score += 65 if sev == "danger" else 40
                                label = f"{inner_name}: {title}"
                                if label not in yara_matches:
                                    yara_matches.append(label)
                                    reasons.append(f"YARA внутри архива ({inner_name}): {title}")
                        except Exception:
                            pass

                    if ext in (".exe", ".dll", ".scr") and len(raw) > 2048:
                        ent = _shannon_entropy(raw[:262144])
                        if ent >= 7.35:
                            score += 18
                            reasons.append(f"Внутри архива упакованный/зашифрованный файл {inner_name} (энтропия {round(ent, 2)})")
                    elif ext in (".bat", ".ps1", ".vbs", ".js", ".hta"):
                        score += 16
                        reasons.append(f"Внутри архива обнаружен исполняемый скрипт: {inner_name}")
        except zipfile.BadZipFile:
            reasons.append("Архив повреждён или не является стандартным ZIP")
        except Exception as e:
            reasons.append(f"Ошибка разбора архива: {e}")

        score = min(100, score)
        level = "danger" if score >= 65 else ("suspicious" if score >= 28 else "safe")
        return {
            "ok": True,
            "name": os.path.basename(path),
            "path": path,
            "sizeMb": size_mb,
            "sha256": sha256,
            "signed": False,
            "signer": "",
            "knownClean": False,
            "knownMalware": False,
            "yaraMatches": yara_matches,
            "entropyMax": 0.0,
            "suspiciousApis": [],
            "scriptSnippet": "",
            "riskScore": score,
            "level": level,
            "canQuarantine": True,
            "reasons": reasons or [f"Архив проверен в памяти (внутренних исполняемых файлов: {inspected}) — угроз не найдено"],
        }

    def analyze_single_file(self, path: str, sig_info: dict = None, check_hash_db: bool = True) -> dict:
        """Глубокий анализ одного файла или .zip архива: подпись, YARA-X/Forge, PE-структура, SHA-256."""
        if not os.path.isfile(path):
            return {"ok": False, "error": "Файл не найден"}

        if path.lower().endswith(".zip"):
            return self._analyze_zip_archive(path)

        if sig_info is None:
            sig_info = self._batch_verify_signatures([path]).get(path, {"signed": False, "status": "Unknown", "signer": ""})

        static = self._scan_yara_and_pe(path)
        sha256 = static.get("sha256") or _sha256_file(path)
        hash_info = self._lookup_sha256_open_db(sha256) if check_hash_db else {"knownClean": False, "knownMalware": False}

        score = 0
        reasons = []
        low_path = os.path.normcase(path)
        fname_low = os.path.basename(low_path)
        in_risky_dir = any(h in low_path for h in RISKY_PATH_HINTS)
        win_dir = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows"))

        # Проверка маскировки под системные имена Windows (Loki heuristic)
        if fname_low in CORE_WINDOWS_BINARIES and not low_path.startswith(win_dir):
            score += 85
            reasons.append(f"Маскировка под системный процесс Windows ({fname_low} вне C:\\Windows)")

        if hash_info.get("knownMalware"):
            score += 95
            reasons.append(f"Найден в базе угроз MalwareBazaar ({hash_info.get('malwareTag')})")

        for hit in static["yaraHits"][:4]:
            if hit["severity"] == "danger":
                score += 65
            else:
                score += 35
            reasons.append(f"YARA: {hit['title']}")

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

    def scan_target_path(self, target_path: str, progress_cb=None) -> dict:
        """Сканирует один файл или папку (до 250 исполняемых/скриптовых файлов)."""
        clean_path = (target_path or "").strip().strip('"')
        if not clean_path or not os.path.exists(clean_path):
            return {"ok": False, "error": "Путь не найден"}

        t0 = time.monotonic()
        if os.path.isfile(clean_path):
            if progress_cb:
                progress_cb("Анализ файла (YARA + PE + подпись)…", 45)
            res = self.analyze_single_file(clean_path, check_hash_db=True)
            findings = [res] if res.get("ok") else []
            th = sum(1 for f in findings if f["level"] == "danger")
            su = sum(1 for f in findings if f["level"] == "suspicious")
            self.record_event(
                "file",
                f"Проверка файла: {os.path.basename(clean_path)}",
                "; ".join((res.get("reasons") or [])[:2]) if res.get("ok") else "",
                "danger" if th else ("suspicious" if su else "safe"),
            )
            return {
                "ok": True,
                "mode": "file",
                "target": clean_path,
                "scannedFiles": 1,
                "threatsCount": th,
                "suspiciousCount": su,
                "findings": findings,
                "durationSec": round(time.monotonic() - t0, 2),
                "timestamp": time.strftime("%H:%M:%S"),
            }

        if progress_cb:
            progress_cb("Сбор файлов в папке…", 15)
        candidates = []
        for root, _, files in os.walk(clean_path):
            for fname in files:
                if os.path.splitext(fname)[1].lower() in SCAN_EXTENSIONS:
                    fp_cand = os.path.join(root, fname)
                    if self.is_excluded(fp_cand):
                        continue
                    candidates.append(fp_cand)
                    if len(candidates) >= 250:
                        break
            if len(candidates) >= 250:
                break

        if progress_cb:
            progress_cb(f"Проверка подписей и YARA ({len(candidates)} файлов)…", 50)
        sigs = self._batch_verify_signatures(candidates)
        findings = []
        for fp in candidates:
            info = sigs.get(fp, {"signed": False, "status": "Unknown", "signer": ""})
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
        th = sum(1 for f in findings if f["level"] == "danger")
        su = sum(1 for f in findings if f["level"] == "suspicious")
        self.record_event(
            "folder",
            f"Проверка папки: {os.path.basename(clean_path.rstrip('\\\\/')) or clean_path} ({len(candidates)} файлов)",
            f"Угроз: {th} · подозрительных: {su}",
            "danger" if th else ("suspicious" if su else "safe"),
        )
        return {
            "ok": True,
            "mode": "folder",
            "target": clean_path,
            "scannedFiles": len(candidates),
            "threatsCount": th,
            "suspiciousCount": su,
            "findings": findings[:50],
            "durationSec": round(time.monotonic() - t0, 2),
            "timestamp": time.strftime("%H:%M:%S"),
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

    def _audit_registry_hijacks(self) -> list:
        """Быстрая проверка реестра (IFEO Debugger, Winlogon Shell/Userinit, RunOnce/Run в Temp) через winreg."""
        issues = []

        # 1. IFEO (Image File Execution Options) — подмена taskmgr/sethc/utilman/cmd
        ifeo_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options"
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ifeo_path) as base:
                idx = 0
                while True:
                    try:
                        sub_name = winreg.EnumKey(base, idx)
                        idx += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(base, sub_name) as sub:
                            dbg, _ = winreg.QueryValueEx(sub, "Debugger")
                            dbg_str = str(dbg or "").strip()
                            if dbg_str and "vsjitdebugger" not in dbg_str.lower():
                                issues.append({
                                    "kind": "registry",
                                    "name": f"IFEO перехват: {sub_name}",
                                    "path": f"HKLM\\...\\{sub_name} -> {dbg_str}",
                                    "level": "danger",
                                    "riskScore": 85,
                                    "signed": False,
                                    "reasons": [f"В реестре назначен отладчик-перехватчик: {dbg_str}"],
                                    "canQuarantine": False,
                                })
                    except OSError:
                        continue
        except OSError:
            pass

        # 2. Winlogon Shell / Userinit
        winlogon_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon"
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, winlogon_path) as wl:
                try:
                    shell_val, _ = winreg.QueryValueEx(wl, "Shell")
                    if shell_val and os.path.basename(str(shell_val).strip().lower()) != "explorer.exe":
                        issues.append({
                            "kind": "registry",
                            "name": "Winlogon Shell подменён",
                            "path": f"Shell = {shell_val}",
                            "level": "danger",
                            "riskScore": 85,
                            "signed": False,
                            "reasons": [f"Системная оболочка Windows изменена на: {shell_val}"],
                            "canQuarantine": False,
                        })
                except OSError:
                    pass
        except OSError:
            pass

        # 3. Run / RunOnce в HKCU и HKLM — ищем запуск из Temp / скрытые скрипты
        run_keys = [
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKCU Run"),
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\RunOnce", "HKCU RunOnce"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKLM Run"),
        ]
        for hive, subkey, label in run_keys:
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    i = 0
                    while True:
                        try:
                            vname, vdata, _ = winreg.EnumValue(k, i)
                            i += 1
                        except OSError:
                            break
                        cmd_str = str(vdata or "")
                        low_cmd = cmd_str.lower()
                        is_strong = bool(LOLBIN_STRONG_RE.search(cmd_str))
                        if any(h in low_cmd for h in ("\\temp\\", "\\users\\public\\")) or is_strong or LOLBIN_HIDDEN_RE.search(cmd_str):
                            issues.append({
                                "kind": "registry",
                                "name": f"Автозапуск ({label}): {vname}",
                                "path": cmd_str[:220],
                                "level": "danger" if is_strong else "suspicious",
                                "riskScore": 75 if is_strong else 45,
                                "signed": False,
                                "reasons": ["Подозрительная команда или запуск из временной папки в реестре автозапуска"],
                                "canQuarantine": False,
                            })
            except OSError:
                continue

        return issues

    def _audit_lolbins_and_c2(self, sigs: dict) -> list:
        """Ловит бесфайловые атаки LOLBins (PowerShell/mshta/certutil) и подозрительные C2-порты."""
        issues = []
        seen_cmds = set()

        for proc in psutil.process_iter(["pid", "name", "exe", "cmdline"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                if pname not in LOLBIN_EXECUTABLES:
                    continue
                cmdline_list = proc.info.get("cmdline") or []
                if len(cmdline_list) <= 1:
                    continue
                full_cmd = " ".join(str(x) for x in cmdline_list)
                is_strong = bool(LOLBIN_STRONG_RE.search(full_cmd))
                is_hidden = bool(LOLBIN_HIDDEN_RE.search(full_cmd))
                if is_strong or is_hidden:
                    sig_key = full_cmd[:160]
                    if sig_key in seen_cmds:
                        continue
                    seen_cmds.add(sig_key)
                    issues.append({
                        "kind": "lolbin",
                        "name": f"Скрипт в фоне ({proc.info.get('name')})" if not is_strong else f"Опасный скрипт ({proc.info.get('name')})",
                        "path": proc.info.get("exe") or pname,
                        "scriptSnippet": full_cmd[:1200],
                        "pids": [proc.info["pid"]],
                        "level": "danger" if is_strong else "suspicious",
                        "riskScore": 82 if is_strong else 42,
                        "signed": True,
                        "signer": "Системный интерпретатор (аргументы запуска)",
                        "reasons": [
                            f"Опасный URL/Base64/загрузчик в аргументах: {full_cmd[:130]}…"
                            if is_strong
                            else f"Скрытый запуск процесса без окна: {full_cmd[:130]}…"
                        ],
                        "canQuarantine": False,
                    })
            except Exception:
                continue

        # Проверка исходящих соединений от неподписанных программ из Temp/AppData/ProgramData
        try:
            pid_to_exe = {}
            for proc in psutil.process_iter(["pid", "exe"]):
                if proc.info.get("exe"):
                    pid_to_exe[proc.info["pid"]] = proc.info["exe"]

            seen_net = set()
            for conn in psutil.net_connections(kind="inet"):
                if conn.status != "ESTABLISHED" or not conn.raddr or not conn.pid:
                    continue
                rport = getattr(conn.raddr, "port", 0)
                rip = getattr(conn.raddr, "ip", "")
                if rip.startswith(("127.", "192.168.", "10.")):
                    continue
                exe_path = pid_to_exe.get(conn.pid, "")
                if not exe_path or exe_path in seen_net:
                    continue
                sig = sigs.get(exe_path, {})
                in_risky = any(h in os.path.normcase(exe_path) for h in RISKY_PATH_HINTS)
                if rport in SUSPICIOUS_C2_PORTS or (not sig.get("signed") and in_risky):
                    seen_net.add(exe_path)
                    issues.append({
                        "kind": "network_c2",
                        "name": f"Сеть: {os.path.basename(exe_path)} → {rip}:{rport}",
                        "path": exe_path,
                        "pids": [conn.pid],
                        "level": "danger" if rport in SUSPICIOUS_C2_PORTS else "suspicious",
                        "riskScore": 75 if rport in SUSPICIOUS_C2_PORTS else 42,
                        "signed": bool(sig.get("signed")),
                        "signer": sig.get("signer", ""),
                        "reasons": [
                            f"Исходящее соединение на порт {rport}" if rport in SUSPICIOUS_C2_PORTS
                            else f"Неподписанная программа из пользовательской папки держит сеть ({rip}:{rport})"
                        ],
                        "canQuarantine": not os.path.normcase(exe_path).startswith(os.path.normcase(r"C:\Windows")),
                    })
        except Exception:
            pass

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
                if score >= 35:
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

    def scan_system(self, mode: str = "quick", progress_cb=None) -> dict:
        """Комплексный аудит ПК: процессы, маскировка, LOLBins, C2, YARA, реестр IFEO, планировщик, hosts."""
        t0 = time.monotonic()
        findings = []
        seen_paths = set()
        proc_map = {}
        win_dir = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows"))

        if progress_cb:
            progress_cb("Сбор активных процессов…", 12)

        for proc in psutil.process_iter(["pid", "name", "exe"]):
            try:
                exe = proc.info.get("exe")
                pname = proc.info.get("name") or ""
                if not exe or not os.path.isfile(exe):
                    continue
                low_name = pname.lower()
                norm_exe = os.path.normcase(exe)
                # Не пропускаем системное имя, если exe лежит ВНЕ папки Windows (проверка маскировки!)
                if low_name in PROTECTED_PROCESSES and norm_exe.startswith(win_dir):
                    continue
                if low_name in ("systemhub.exe", "systemhub-daemon.exe"):
                    continue
                seen_paths.add(exe)
                proc_map.setdefault(norm_exe, []).append((proc.info["pid"], pname))
            except Exception:
                continue

        target_list = list(seen_paths)
        if mode == "deep":
            if progress_cb:
                progress_cb("Сбор файлов из Temp и Загрузок…", 24)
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

        if progress_cb:
            progress_cb(f"Проверка подписей ({len(target_list)} объектов)…", 42)
        sigs = self._batch_verify_signatures(target_list)

        if progress_cb:
            progress_cb("Сканирование движком YARA-X и PE-анализ…", 65)

        checked_paths = set()
        for fp in target_list:
            if self.is_excluded(fp):
                continue
            norm = os.path.normcase(fp)
            if norm in checked_paths:
                continue
            checked_paths.add(norm)
            sig = sigs.get(fp, {"signed": False, "status": "Unknown", "signer": ""})
            in_risky = any(h in norm for h in RISKY_PATH_HINTS)

            if sig.get("signed") and not in_risky:
                static = self._scan_yara_and_pe(fp, max_bytes=16 * 1024 * 1024)
                if not static["yaraHits"]:
                    continue

            res = self.analyze_single_file(fp, sig_info=sig, check_hash_db=False)
            if not res.get("ok") or res["level"] == "safe":
                continue

            pids_for_exe = proc_map.get(norm, [])
            is_running = len(pids_for_exe) > 0
            is_sys_protected = norm.startswith(os.path.normcase(r"C:\Windows\System32")) or (
                os.path.basename(norm) in PROTECTED_PROCESSES and norm.startswith(win_dir)
            )
            res["kind"] = "process" if is_running else "file"
            res["isRunning"] = is_running
            res["pids"] = [pid for pid, _ in pids_for_exe]
            res["canQuarantine"] = not is_sys_protected
            findings.append(res)

        if progress_cb:
            progress_cb("Аудит LOLBins, сети C2, реестра, задач и hosts…", 85)

        findings.extend(self._audit_lolbins_and_c2(sigs))
        findings.extend(self._audit_registry_hijacks())
        findings.extend(self._audit_hosts_file())
        findings.extend(self._audit_scheduled_tasks())
        findings.sort(key=lambda x: x.get("riskScore", 0), reverse=True)

        # Убираем дубликаты по пути/имени
        deduped = []
        seen_ids = set()
        for item in findings:
            uid = (item.get("kind"), item.get("path") or item.get("name"))
            if uid in seen_ids:
                continue
            seen_ids.add(uid)
            deduped.append(item)

        report = {
            "ok": True,
            "mode": mode,
            "scannedObjects": len(checked_paths),
            "threatsCount": sum(1 for f in deduped if f["level"] == "danger"),
            "suspiciousCount": sum(1 for f in deduped if f["level"] == "suspicious"),
            "findings": deduped[:60],
            "durationSec": round(time.monotonic() - t0, 2),
            "timestamp": time.strftime("%H:%M:%S"),
        }
        self._last_scan_report = report
        lvl = "danger" if report["threatsCount"] > 0 else ("suspicious" if report["suspiciousCount"] > 0 else "safe")
        mode_lbl = "Глубокий скан" if mode == "deep" else "Быстрая проверка ПК"
        self.record_event(
            "scan",
            f"{mode_lbl}: проверено {report['scannedObjects']} объектов",
            f"Угроз: {report['threatsCount']} · подозрительных: {report['suspiciousCount']} ({report['durationSec']}с)",
            lvl,
        )
        return report

    def check_background_guard(self, enabled: bool) -> list:
        """Лёгкий фоновый сторож: следит за новыми неподписанными процессами из Temp/AppData и маскировкой."""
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

        win_dir = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows"))
        alerts = []
        for pid in list(new_pids)[:12]:
            try:
                p = psutil.Process(pid)
                exe = p.exe()
                if not exe or not os.path.isfile(exe) or self.is_excluded(exe):
                    continue
                norm = os.path.normcase(exe)
                if norm in self._alerted_paths:
                    continue
                pname_low = (p.name() or "").lower()
                in_risky = any(h in norm for h in RISKY_PATH_HINTS)
                masquerade = pname_low in CORE_WINDOWS_BINARIES and not norm.startswith(win_dir)
                if not in_risky and not masquerade:
                    continue
                res = self.analyze_single_file(exe, check_hash_db=False)
                if res.get("ok") and not res.get("signed") and res["level"] in ("suspicious", "danger"):
                    self._alerted_paths.add(norm)
                    res["kind"] = "process"
                    res["isRunning"] = True
                    res["pids"] = [pid]
                    res["canQuarantine"] = True
                    alerts.append(res)
                    self.record_event("guard", f"Сторож процессов: {res['name']}", "; ".join(res.get("reasons", [])[:2]), res["level"])
            except Exception:
                continue
        return alerts

    def check_download_guard(self, enabled: bool) -> list:
        """Щит Загрузок: отслеживает новые скачанные файлы в Загрузках и на Рабочем столе до их запуска (~0.3 мс)."""
        if not enabled:
            self._seen_downloads.clear()
            self._dl_seeded = False
            return []

        now = time.monotonic()
        if now - self._last_dl_check < 4.0:
            return []
        self._last_dl_check = now

        home = os.path.expanduser("~")
        watch_dirs = [os.path.join(home, "Downloads"), os.path.join(home, "Desktop")]
        now_wall = time.time()
        current_map = {}
        new_files = []

        for d in watch_dirs:
            if not d or not os.path.isdir(d):
                continue
            try:
                with os.scandir(d) as it:
                    for entry in it:
                        try:
                            if not entry.is_file(follow_symlinks=False):
                                continue
                            ext = os.path.splitext(entry.name)[1].lower()
                            if ext not in DOWNLOAD_WATCH_EXTS:
                                continue
                            st = entry.stat()
                            norm = os.path.normcase(entry.path)
                            sig = (st.st_mtime_ns, st.st_size)
                            current_map[norm] = sig
                            if self._dl_seeded and self._seen_downloads.get(norm) != sig:
                                # Ждём ~1.5с после последней записи, чтобы браузер дописал файл
                                if st.st_size > 0 and (now_wall - st.st_mtime) >= 1.5:
                                    new_files.append(entry.path)
                                else:
                                    # Оставим на следующий тик
                                    current_map.pop(norm, None)
                        except Exception:
                            continue
            except Exception:
                continue

        if not self._dl_seeded:
            self._seen_downloads = current_map
            self._dl_seeded = True
            return []

        self._seen_downloads = current_map
        alerts = []
        for fp in new_files[:4]:
            if self.is_excluded(fp):
                continue
            try:
                res = self.analyze_single_file(fp, check_hash_db=True)
                if not res.get("ok"):
                    continue
                res["kind"] = "download"
                res["canQuarantine"] = True
                if res["level"] in ("danger", "suspicious"):
                    alerts.append(res)
                    self.record_event("download", f"Щит Загрузок: подозрительный файл {res['name']}", "; ".join(res.get("reasons", [])[:2]), res["level"])
                else:
                    self.record_event("download", f"Щит Загрузок: {res['name']} — чисто", fp, "safe")
            except Exception:
                continue
        return alerts

    def check_clipper_guard(self, enabled: bool) -> list:
        """Проверяет буфер обмена на подмену криптокошельков клиппером."""
        alerts = self._clipper.check(enabled)
        for a in alerts:
            self.record_event("clipper", a["name"], "; ".join(a.get("reasons", [])[:2]), "danger")
        return alerts

    def scan_url(self, raw_url: str) -> dict:
        res = _scan_url_tool(raw_url)
        if res.get("ok"):
            self.record_event("url", f"Проверка ссылки: {res['host']}", "; ".join(res.get("reasons", [])[:2]), res["level"])
        return res

    def list_firewall(self) -> dict:
        return list_firewall_state(batch_sig_fn=self._batch_verify_signatures)

    def block_firewall(self, exe_path: str, label: str = "") -> dict:
        res = block_firewall_app(exe_path, label)
        if res.get("ok"):
            self.record_event("firewall", f"Фаервол: заблокирован доступ {res['name']}", res["path"], "suspicious")
        return res

    def unblock_firewall(self, rule_name: str) -> dict:
        res = unblock_firewall_app(rule_name)
        if res.get("ok"):
            self.record_event("firewall", f"Фаервол: разблокировано {rule_name.removeprefix('SystemHub-Block-')}", rule_name, "safe")
        return res

    def audit_system_shield(self) -> dict:
        return audit_system_shield()

    def fix_system_proxy(self) -> dict:
        res = fix_system_proxy()
        if res.get("ok"):
            self.record_event("audit", "Сброшен системный прокси / PAC-скрипт Windows", "ProxyEnable=0", "safe")
        return res

    def clean_hosts_entries(self) -> dict:
        res = clean_hosts_entries(self.data_dir)
        if res.get("ok") and res.get("removed", 0) > 0:
            self.record_event("audit", f"Очищен файл hosts (удалено записей: {res['removed']})", "Сохранён бэкап hosts.backup", "safe")
        return res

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
        win_dir = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows"))
        if norm_target.startswith(win_dir) or fname_low in ("systemhub.exe", "systemhub-daemon.exe"):
            return {"ok": False, "error": "Системный компонент Windows защищён от карантина"}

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
        self.record_event("quarantine", f"Изолирован в карантин: {os.path.basename(clean_path)}", clean_path, "danger")
        return {"ok": True, "id": qid, "items": items}

    def restore_quarantine(self, qid: str) -> dict:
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
