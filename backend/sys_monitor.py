# -*- coding: utf-8 -*-
"""
Живой мониторинг системы, управление процессами и безопасная очистка оперативной памяти (MemReduct-стиль).
"""

import ctypes
from ctypes import wintypes
import os
import shutil
import time
import psutil

# Процессы ядра Windows, которые нельзя выгружать из интерфейса во избежание сбоя системы
PROTECTED_PROCESSES = {
    "system",
    "system idle process",
    "registry",
    "memcompression",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "lsaiso.exe",
    "svchost.exe",
    "fontdrvhost.exe",
    "winlogon.exe",
    "dwm.exe",
    "sihost.exe",
    "explorer.exe",
    "taskmgr.exe",
    "ctfmon.exe",
    "audiodg.exe",
    "spoolsv.exe",
    "conhost.exe",
    "runtimebroker.exe",
    "searchhost.exe",
    "startmenuexperiencehost.exe",
    "shellexperiencehost.exe",
    "systemhub.exe",
    "systemhub-daemon.exe",
    "devicehub.exe",
    "devicehub-daemon.exe",
    "electron.exe",
    "python.exe",
}


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _enable_privilege(priv_name: str) -> bool:
    """Включает привилегию процесса Windows (использует use_last_error=True и точные 64-бит сигнатуры)."""
    try:
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        TOKEN_ADJUST_PRIVILEGES = 0x0020
        TOKEN_QUERY = 0x0008
        SE_PRIVILEGE_ENABLED = 0x00000002

        class LUID(ctypes.Structure):
            _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

        class LUID_AND_ATTRIBUTES(ctypes.Structure):
            _fields_ = [("Luid", LUID), ("Attributes", wintypes.DWORD)]

        class TOKEN_PRIVILEGES(ctypes.Structure):
            _fields_ = [("PrivilegeCount", wintypes.DWORD), ("Privileges", LUID_AND_ATTRIBUTES * 1)]

        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        advapi32.OpenProcessToken.restype = wintypes.BOOL
        advapi32.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.POINTER(LUID)]
        advapi32.LookupPrivilegeValueW.restype = wintypes.BOOL
        advapi32.AdjustTokenPrivileges.argtypes = [
            wintypes.HANDLE, wintypes.BOOL, ctypes.POINTER(TOKEN_PRIVILEGES),
            wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
        ]
        advapi32.AdjustTokenPrivileges.restype = wintypes.BOOL

        h_token = wintypes.HANDLE()
        if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY, ctypes.byref(h_token)):
            return False
        try:
            luid = LUID()
            if not advapi32.LookupPrivilegeValueW(None, priv_name, ctypes.byref(luid)):
                return False
            tp = TOKEN_PRIVILEGES()
            tp.PrivilegeCount = 1
            tp.Privileges[0].Luid = luid
            tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED
            ctypes.set_last_error(0)
            ok = advapi32.AdjustTokenPrivileges(h_token, False, ctypes.byref(tp), 0, None, None)
            return bool(ok and ctypes.get_last_error() == 0)
        finally:
            kernel32.CloseHandle(h_token)
    except Exception:
        return False


class _PERFORMANCE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("CommitTotal", ctypes.c_size_t),
        ("CommitLimit", ctypes.c_size_t),
        ("CommitPeak", ctypes.c_size_t),
        ("PhysicalTotal", ctypes.c_size_t),
        ("PhysicalAvailable", ctypes.c_size_t),
        ("SystemCache", ctypes.c_size_t),
        ("KernelTotal", ctypes.c_size_t),
        ("KernelPaged", ctypes.c_size_t),
        ("KernelNonpaged", ctypes.c_size_t),
        ("PageSize", ctypes.c_size_t),
        ("HandleCount", ctypes.c_ulong),
        ("ProcessCount", ctypes.c_ulong),
        ("ThreadCount", ctypes.c_ulong),
    ]


def _get_standby_cache_mb() -> int:
    try:
        pi = _PERFORMANCE_INFORMATION()
        pi.cb = ctypes.sizeof(pi)
        if ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(pi), pi.cb):
            return max(0, round((pi.SystemCache * pi.PageSize) / (1024 * 1024)))
    except Exception:
        pass
    return 0


class SystemMonitor:
    def __init__(self):
        self._last_net = psutil.net_io_counters()
        self._last_disk = psutil.disk_io_counters()
        self._last_ts = time.monotonic()
        # Первый холостой вызов для инициализации счётчиков CPU
        psutil.cpu_percent(interval=None)

    def get_metrics(self) -> dict:
        now = time.monotonic()
        dt = max(0.2, now - self._last_ts)

        cpu_pct = round(psutil.cpu_percent(interval=None), 1)
        freq = psutil.cpu_freq()
        mem = psutil.virtual_memory()

        net_now = psutil.net_io_counters()
        rx_mbps = round(((net_now.bytes_recv - self._last_net.bytes_recv) * 8) / dt / 1_000_000, 2)
        tx_mbps = round(((net_now.bytes_sent - self._last_net.bytes_sent) * 8) / dt / 1_000_000, 2)
        self._last_net = net_now

        disk_now = psutil.disk_io_counters()
        disk_read_mbs = 0.0
        disk_write_mbs = 0.0
        if disk_now and self._last_disk:
            disk_read_mbs = round((disk_now.read_bytes - self._last_disk.read_bytes) / dt / (1024 * 1024), 1)
            disk_write_mbs = round((disk_now.write_bytes - self._last_disk.write_bytes) / dt / (1024 * 1024), 1)
        self._last_disk = disk_now
        self._last_ts = now

        disks = []
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in (part.opts or "").lower() or not part.fstype:
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
                disks.append({
                    "mount": part.mountpoint.rstrip("\\"),
                    "totalGb": round(usage.total / (1024 ** 3), 1),
                    "usedGb": round(usage.used / (1024 ** 3), 1),
                    "freeGb": round(usage.free / (1024 ** 3), 1),
                    "percent": round(usage.percent, 1),
                })
            except Exception:
                continue

        uptime_sec = max(0, int(time.time() - psutil.boot_time()))
        batt = None
        try:
            b = psutil.sensors_battery()
            if b:
                batt = {"percent": round(b.percent), "plugged": bool(b.power_plugged)}
        except Exception:
            pass

        return {
            "isAdmin": is_admin(),
            "cpuPercent": cpu_pct,
            "cpuFreqGhz": round(freq.current / 1000, 2) if freq and freq.current else None,
            "cpuCores": psutil.cpu_count(logical=False) or psutil.cpu_count(),
            "cpuThreads": psutil.cpu_count(logical=True),
            "ramPercent": round(mem.percent, 1),
            "ramUsedGb": round(mem.used / (1024 ** 3), 2),
            "ramTotalGb": round(mem.total / (1024 ** 3), 1),
            "ramAvailGb": round(mem.available / (1024 ** 3), 2),
            "standbyRamMb": _get_standby_cache_mb(),
            "netDownMbps": max(0.0, rx_mbps),
            "netUpMbps": max(0.0, tx_mbps),
            "diskReadMbs": max(0.0, disk_read_mbs),
            "diskWriteMbs": max(0.0, disk_write_mbs),
            "disks": disks,
            "uptimeSec": uptime_sec,
            "battery": batt,
            "processCount": len(psutil.pids()),
        }

    def get_processes(self, limit: int = 80) -> list:
        """Возвращает сгруппированные по приложению процессы с потреблением RAM и CPU."""
        grouped = {}
        cores = max(1, psutil.cpu_count(logical=True) or 1)
        for proc in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent"]):
            try:
                info = proc.info
                name = info.get("name") or ""
                if not name or name.lower() == "system idle process":
                    continue
                mem_info = info.get("memory_info")
                rss_mb = (mem_info.rss / (1024 * 1024)) if mem_info else 0.0
                cpu = (info.get("cpu_percent") or 0.0) / cores
                low = name.lower()
                if low not in grouped:
                    grouped[low] = {
                        "name": name,
                        "displayName": name[:-4] if low.endswith(".exe") else name,
                        "pids": [info["pid"]],
                        "ramMb": rss_mb,
                        "cpuPercent": cpu,
                        "protected": low in PROTECTED_PROCESSES,
                    }
                else:
                    grouped[low]["pids"].append(info["pid"])
                    grouped[low]["ramMb"] += rss_mb
                    grouped[low]["cpuPercent"] += cpu
            except Exception:
                continue

        items = []
        for entry in grouped.values():
            entry["ramMb"] = round(entry["ramMb"], 1)
            entry["cpuPercent"] = round(min(100.0, entry["cpuPercent"]), 1)
            entry["count"] = len(entry["pids"])
            items.append(entry)

        items.sort(key=lambda x: x["ramMb"], reverse=True)
        return items[:limit]

    @staticmethod
    def kill_process_group(name: str) -> dict:
        low = (name or "").strip().lower()
        if not low or low in PROTECTED_PROCESSES:
            return {"ok": False, "error": "Системный процесс защищён от выгрузки"}
        killed = 0
        denied = 0
        freed_mb = 0.0
        for proc in psutil.process_iter(["name", "memory_info"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                if pname == low:
                    mi = proc.info.get("memory_info")
                    if mi:
                        freed_mb += mi.rss / (1024 * 1024)
                    proc.terminate()
                    killed += 1
            except psutil.AccessDenied:
                denied += 1
            except Exception:
                continue
        if killed == 0 and denied > 0:
            return {"ok": False, "needsAdmin": True, "error": "Нет прав для закрытия процесса — запустите SystemHub как Админ"}
        if killed == 0:
            return {"ok": False, "error": "Процесс уже закрыт"}
        return {"ok": True, "killed": killed, "freedMb": round(freed_mb, 1)}

    @staticmethod
    def purge_standby_list() -> dict:
        """Сбрасывает кэшированную память (Modified + Standby List, ISLC-режим) без тормозов открытой игры."""
        if not is_admin() or not _enable_privilege("SeProfileSingleProcessPrivilege"):
            return {"ok": False, "needsAdmin": True, "freedMb": 0}
        before_cache = _get_standby_cache_mb()
        try:
            ntdll = ctypes.WinDLL("ntdll")
            ntdll.NtSetSystemInformation.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong]
            ntdll.NtSetSystemInformation.restype = ctypes.c_ulong
            ok_any = False
            for cmd_val in (3, 4, 5):
                c = ctypes.c_int(cmd_val)
                if ntdll.NtSetSystemInformation(80, ctypes.byref(c), ctypes.sizeof(c)) == 0:
                    ok_any = True
            time.sleep(0.15)
            after_cache = _get_standby_cache_mb()
            return {"ok": ok_any, "freedMb": max(0, before_cache - after_cache), "standbyRamMb": after_cache}
        except Exception as e:
            return {"ok": False, "error": str(e), "freedMb": 0}

    @staticmethod
    def clean_ram() -> dict:
        """Безопасно сбрасывает рабочие наборы процессов, системный файловый кэш, Modified и Standby List (MemReduct-метод)."""
        before_used = psutil.virtual_memory().used
        before_standby = _get_standby_cache_mb()

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
        psapi.EmptyWorkingSet.restype = wintypes.BOOL

        PROCESS_SET_QUOTA = 0x0100
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        PROCESS_VM_READ = 0x0010

        admin_now = is_admin()
        if admin_now:
            _enable_privilege("SeDebugPrivilege")

        trimmed = 0
        for proc in psutil.process_iter(["pid", "name"]):
            pid = proc.info.get("pid")
            if not pid or pid <= 4:
                continue
            h = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ, False, int(pid))
            if not h:
                h = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if h:
                try:
                    if psapi.EmptyWorkingSet(h):
                        trimmed += 1
                finally:
                    kernel32.CloseHandle(h)

        standby_purged = False
        file_cache_purged = False
        if admin_now:
            if _enable_privilege("SeIncreaseQuotaPrivilege"):
                try:
                    kernel32.SetSystemFileCacheSize.argtypes = [ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
                    kernel32.SetSystemFileCacheSize.restype = wintypes.BOOL
                    if kernel32.SetSystemFileCacheSize(ctypes.c_size_t(-1), ctypes.c_size_t(-1), 0):
                        file_cache_purged = True
                except Exception:
                    pass

            if _enable_privilege("SeProfileSingleProcessPrivilege"):
                try:
                    ntdll = ctypes.WinDLL("ntdll")
                    ntdll.NtSetSystemInformation.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong]
                    ntdll.NtSetSystemInformation.restype = ctypes.c_ulong
                    # 2=EmptyWorkingSets, 3=FlushModifiedList, 4=PurgeStandbyList, 5=PurgeLowPriorityStandby, 4 ещё раз после Flush
                    ok_count = 0
                    for cmd_val in (2, 3, 4, 5, 4):
                        c = ctypes.c_int(cmd_val)
                        rc = ntdll.NtSetSystemInformation(80, ctypes.byref(c), ctypes.sizeof(c))
                        if rc == 0:
                            ok_count += 1
                    standby_purged = ok_count > 0
                except Exception:
                    pass

        time.sleep(0.25)
        after_used = psutil.virtual_memory().used
        after_standby = _get_standby_cache_mb()
        freed_mb = max(0, round((before_used - after_used) / (1024 * 1024)))
        standby_freed_mb = max(0, before_standby - after_standby)
        return {
            "ok": True,
            "isAdmin": admin_now,
            "trimmedProcesses": trimmed,
            "standbyPurged": standby_purged,
            "fileCachePurged": file_cache_purged,
            "freedMb": freed_mb,
            "standbyFreedMb": standby_freed_mb,
            "standbyLeftMb": after_standby,
        }

    @staticmethod
    def clean_temp_files() -> dict:
        """Очищает пользовательский Temp, кэш Windows Temp и мини-кэш без удаления активных файлов."""
        folders = [
            os.environ.get("TEMP"),
            os.environ.get("TMP"),
        ]
        if is_admin():
            folders.append(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Temp"))

        seen_dirs = set()
        deleted_files = 0
        freed_bytes = 0
        for folder in folders:
            if not folder or not os.path.isdir(folder):
                continue
            norm = os.path.normcase(os.path.abspath(folder))
            if norm in seen_dirs:
                continue
            seen_dirs.add(norm)
            for entry in os.scandir(folder):
                try:
                    if entry.is_file(follow_symlinks=False):
                        sz = entry.stat().st_size
                        os.unlink(entry.path)
                        freed_bytes += sz
                        deleted_files += 1
                    elif entry.is_dir(follow_symlinks=False):
                        sz = 0
                        for root, _, files in os.walk(entry.path):
                            for f in files:
                                try:
                                    sz += os.path.getsize(os.path.join(root, f))
                                except Exception:
                                    pass
                        shutil.rmtree(entry.path, ignore_errors=False)
                        freed_bytes += sz
                        deleted_files += 1
                except Exception:
                    continue

        return {
            "ok": True,
            "deletedCount": deleted_files,
            "freedMb": round(freed_bytes / (1024 * 1024), 1),
        }
