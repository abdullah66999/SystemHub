# -*- coding: utf-8 -*-
"""
Живой мониторинг системы, управление процессами и безопасная очистка оперативной памяти (MemReduct-стиль).
"""

import ctypes
from ctypes import wintypes
import json
import os
import shutil
import subprocess
import threading
import time
import psutil

# Процессы ядра Windows, которые нельзя выгружать из интерфейса во избежание сбоя системы
PROTECTED_PROCESSES = {
    "system",
    "system idle process",
    "registry",
    "memcompression",
    "memory compression",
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


_IS_ADMIN_CACHED = None


def is_admin() -> bool:
    global _IS_ADMIN_CACHED
    if _IS_ADMIN_CACHED is not None:
        return _IS_ADMIN_CACHED
    try:
        _IS_ADMIN_CACHED = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        _IS_ADMIN_CACHED = False
    return _IS_ADMIN_CACHED


# Нативные структуры NtQuerySystemInformation(SystemProcessInformation=5) для мгновенного снимка всех процессов (~15 мс вместо 3000 мс psutil)
class _UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", ctypes.c_void_p),
    ]


class _SYSTEM_PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("NextEntryOffset", wintypes.ULONG),
        ("NumberOfThreads", wintypes.ULONG),
        ("WorkingSetPrivateSize", ctypes.c_int64),
        ("HardFaultCount", wintypes.ULONG),
        ("NumberOfThreadsHighWatermark", wintypes.ULONG),
        ("CycleTime", ctypes.c_uint64),
        ("CreateTime", ctypes.c_int64),
        ("UserTime", ctypes.c_int64),
        ("KernelTime", ctypes.c_int64),
        ("ImageName", _UNICODE_STRING),
        ("BasePriority", ctypes.c_long),
        ("UniqueProcessId", ctypes.c_void_p),
        ("InheritedFromUniqueProcessId", ctypes.c_void_p),
        ("HandleCount", wintypes.ULONG),
        ("SessionId", wintypes.ULONG),
        ("UniqueProcessKey", ctypes.c_size_t),
        ("PeakVirtualSize", ctypes.c_size_t),
        ("VirtualSize", ctypes.c_size_t),
        ("PageFaultCount", wintypes.ULONG),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivatePageCount", ctypes.c_size_t),
    ]


_NTDLL_PROC = None
_PROC_BUF_SIZE = 768 * 1024


def snapshot_all_processes() -> list:
    """Единым системным вызовом ядра Windows возвращает [(pid, name, rss_bytes, cpu_100ns), ...] за ~15–25 мс."""
    global _NTDLL_PROC, _PROC_BUF_SIZE
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        try:
            if _NTDLL_PROC is None:
                dll = ctypes.WinDLL("ntdll")
                dll.NtQuerySystemInformation.argtypes = [
                    wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG)
                ]
                dll.NtQuerySystemInformation.restype = wintypes.ULONG
                _NTDLL_PROC = dll

            size = _PROC_BUF_SIZE
            ret_len = wintypes.ULONG(0)
            buf = None
            for _ in range(6):
                buf = (ctypes.c_byte * size)()
                status = _NTDLL_PROC.NtQuerySystemInformation(5, buf, size, ctypes.byref(ret_len))
                if status == 0:
                    _PROC_BUF_SIZE = max(512 * 1024, min(size, ret_len.value + 131072))
                    break
                if status == 0xC0000004:  # STATUS_INFO_LENGTH_MISMATCH
                    size = max(size * 2, ret_len.value + 131072)
                    continue
                buf = None
                break

            if buf is not None:
                base_addr = ctypes.addressof(buf)
                offset = 0
                out = []
                while True:
                    spi = _SYSTEM_PROCESS_INFORMATION.from_address(base_addr + offset)
                    pid = int(spi.UniqueProcessId or 0)
                    if spi.ImageName.Buffer and spi.ImageName.Length:
                        name = ctypes.wstring_at(spi.ImageName.Buffer, spi.ImageName.Length // 2)
                    else:
                        name = "System Idle Process" if pid == 0 else "System"
                    rss = int(spi.WorkingSetSize)
                    cpu_100ns = int(spi.UserTime) + int(spi.KernelTime)
                    out.append((pid, name, rss, cpu_100ns))
                    if spi.NextEntryOffset == 0:
                        break
                    offset += spi.NextEntryOffset
                return out
        except Exception:
            pass

    # Фолбэк на psutil (если вдруг 32-бит Python)
    out = []
    for proc in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            info = proc.info
            mi = info.get("memory_info")
            out.append((info.get("pid") or 0, info.get("name") or "", mi.rss if mi else 0, 0))
        except Exception:
            continue
    return out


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


class _NvmlUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _NvmlMemory(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


class _PdhCounterValueDbl(ctypes.Structure):
    _fields_ = [("CStatus", wintypes.DWORD), ("doubleValue", ctypes.c_double)]


class _PdhCounterItemW(ctypes.Structure):
    _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", _PdhCounterValueDbl)]


class _HardwareSensors:
    """Асинхронный сборщик температур CPU/GPU и загрузки видеокарты/VRAM без тормозов основного потока."""

    PDH_FMT_DOUBLE = 0x00000200

    def __init__(self):
        self._lock = threading.Lock()
        self._cpu_temp_c = None
        self._gpu = None
        self._pdh = None
        self._pdh_query = None
        self._temp_counter = None
        self._gpu_mem_counter = None
        self._gpu_eng_counter = None
        self._nvml = None
        self._nvml_handle = None
        self._nvml_name = None
        self._wmi_gpu_name = None
        self._wmi_vram_total_mb = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="HardwareSensors", daemon=True)
        self._thread.start()

    def _init_nvml(self):
        for dll_path in (
            os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvml.dll"),
            r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll",
        ):
            if not os.path.exists(dll_path):
                continue
            try:
                nvml = ctypes.CDLL(dll_path)
                nvml.nvmlInit_v2.restype = ctypes.c_int
                nvml.nvmlDeviceGetHandleByIndex_v2.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)]
                nvml.nvmlDeviceGetHandleByIndex_v2.restype = ctypes.c_int
                nvml.nvmlDeviceGetName.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint]
                nvml.nvmlDeviceGetName.restype = ctypes.c_int
                nvml.nvmlDeviceGetUtilizationRates.argtypes = [ctypes.c_void_p, ctypes.POINTER(_NvmlUtilization)]
                nvml.nvmlDeviceGetUtilizationRates.restype = ctypes.c_int
                nvml.nvmlDeviceGetMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_NvmlMemory)]
                nvml.nvmlDeviceGetMemoryInfo.restype = ctypes.c_int
                nvml.nvmlDeviceGetTemperature.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
                nvml.nvmlDeviceGetTemperature.restype = ctypes.c_int
                if nvml.nvmlInit_v2() == 0:
                    handle = ctypes.c_void_p()
                    if nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(handle)) == 0 and handle:
                        buf = ctypes.create_string_buffer(96)
                        name = "NVIDIA GPU"
                        if nvml.nvmlDeviceGetName(handle, buf, 96) == 0:
                            name = buf.value.decode("utf-8", errors="ignore").strip() or name
                        self._nvml = nvml
                        self._nvml_handle = handle
                        self._nvml_name = name
                        return
            except Exception:
                continue

    def _init_wmi_gpu_fallback(self):
        if self._wmi_gpu_name is not None:
            return
        try:
            res = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; Get-CimInstance Win32_VideoController | Select-Object Name, AdapterRAM | ConvertTo-Json -Compress",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=4,
                creationflags=0x08000000,
            )
            raw = (res.stdout or "").strip()
            if raw:
                items = json.loads(raw)
                if isinstance(items, dict):
                    items = [items]
                best = max(items, key=lambda x: int(x.get("AdapterRAM") or 0), default={})
                self._wmi_gpu_name = str(best.get("Name") or "")
                ram_bytes = int(best.get("AdapterRAM") or 0)
                if ram_bytes > 0:
                    self._wmi_vram_total_mb = round(ram_bytes / (1024 * 1024))
                return
        except Exception:
            pass
        self._wmi_gpu_name = ""

    def _init_pdh(self):
        try:
            pdh = ctypes.WinDLL("pdh.dll", use_last_error=True)
            pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wintypes.HANDLE)]
            pdh.PdhOpenQueryW.restype = ctypes.c_ulong
            pdh.PdhAddEnglishCounterW.argtypes = [
                wintypes.HANDLE,
                wintypes.LPCWSTR,
                ctypes.c_size_t,
                ctypes.POINTER(wintypes.HANDLE),
            ]
            pdh.PdhAddEnglishCounterW.restype = ctypes.c_ulong
            pdh.PdhCollectQueryData.argtypes = [wintypes.HANDLE]
            pdh.PdhCollectQueryData.restype = ctypes.c_ulong
            pdh.PdhGetFormattedCounterArrayW.argtypes = [
                wintypes.HANDLE,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
                ctypes.POINTER(wintypes.DWORD),
                ctypes.c_void_p,
            ]
            pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_ulong

            q = wintypes.HANDLE()
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(q)) != 0:
                return
            self._pdh = pdh
            self._pdh_query = q

            tc = wintypes.HANDLE()
            if pdh.PdhAddEnglishCounterW(q, r"\Thermal Zone Information(*)\Temperature", 0, ctypes.byref(tc)) == 0:
                self._temp_counter = tc

            if not self._nvml:
                mc = wintypes.HANDLE()
                ec = wintypes.HANDLE()
                if pdh.PdhAddEnglishCounterW(q, r"\GPU Adapter Memory(*)\Dedicated Usage", 0, ctypes.byref(mc)) == 0:
                    self._gpu_mem_counter = mc
                if pdh.PdhAddEnglishCounterW(q, r"\GPU Engine(*engtype_3D)\Utilization Percentage", 0, ctypes.byref(ec)) == 0:
                    self._gpu_eng_counter = ec
        except Exception:
            self._pdh = None

    def _read_pdh_array(self, counter_handle) -> list:
        if not self._pdh or not counter_handle:
            return []
        buf_size = wintypes.DWORD(0)
        item_count = wintypes.DWORD(0)
        self._pdh.PdhGetFormattedCounterArrayW(
            counter_handle, self.PDH_FMT_DOUBLE, ctypes.byref(buf_size), ctypes.byref(item_count), None
        )
        if buf_size.value == 0:
            return []
        buf = (ctypes.c_byte * buf_size.value)()
        rc = self._pdh.PdhGetFormattedCounterArrayW(
            counter_handle, self.PDH_FMT_DOUBLE, ctypes.byref(buf_size), ctypes.byref(item_count), buf
        )
        if rc != 0:
            return []
        arr = ctypes.cast(buf, ctypes.POINTER(_PdhCounterItemW))
        return [
            (arr[i].szName or "", arr[i].FmtValue.doubleValue)
            for i in range(item_count.value)
            if arr[i].FmtValue.CStatus in (0, 1)
        ]

    def _sample_once(self):
        if self._nvml is None:
            self._init_nvml()
        if self._pdh is None:
            self._init_pdh()

        cpu_temp_c = None
        gpu_info = None

        if self._pdh and self._pdh_query:
            try:
                self._pdh.PdhCollectQueryData(self._pdh_query)
                if self._temp_counter:
                    temps = []
                    for _, val in self._read_pdh_array(self._temp_counter):
                        c = val - 273.15 if val > 150.0 else val
                        if 15.0 <= c <= 120.0:
                            temps.append(c)
                    if temps:
                        cpu_temp_c = round(max(temps))
            except Exception:
                pass

        if self._nvml and self._nvml_handle:
            try:
                u = _NvmlUtilization()
                m = _NvmlMemory()
                t = ctypes.c_uint(0)
                load_pct = None
                if self._nvml.nvmlDeviceGetUtilizationRates(self._nvml_handle, ctypes.byref(u)) == 0:
                    load_pct = int(u.gpu)
                vram_used_mb = 0
                vram_total_mb = 0
                if self._nvml.nvmlDeviceGetMemoryInfo(self._nvml_handle, ctypes.byref(m)) == 0 and m.total > 0:
                    vram_used_mb = round(m.used / (1024 * 1024))
                    vram_total_mb = round(m.total / (1024 * 1024))
                gpu_temp_c = None
                if self._nvml.nvmlDeviceGetTemperature(self._nvml_handle, 0, ctypes.byref(t)) == 0 and 10 <= t.value <= 120:
                    gpu_temp_c = int(t.value)
                gpu_info = {
                    "name": self._nvml_name or "NVIDIA GPU",
                    "loadPct": load_pct if load_pct is not None else 0,
                    "vramUsedMb": vram_used_mb,
                    "vramTotalMb": vram_total_mb,
                    "vramPercent": round((vram_used_mb / vram_total_mb) * 100, 1) if vram_total_mb else 0,
                    "tempC": gpu_temp_c,
                }
            except Exception:
                pass
        else:
            # Фолбэк для AMD / Intel GPU через PDH + WMI
            self._init_wmi_gpu_fallback()
            if self._wmi_gpu_name or self._gpu_mem_counter or self._gpu_eng_counter:
                ded_mb = 0
                if self._gpu_mem_counter:
                    vals = [v for _, v in self._read_pdh_array(self._gpu_mem_counter) if v > 0]
                    if vals:
                        ded_mb = round(max(vals) / (1024 * 1024))
                load_pct = 0
                if self._gpu_eng_counter:
                    eng_vals = [v for _, v in self._read_pdh_array(self._gpu_eng_counter) if v >= 0]
                    if eng_vals:
                        load_pct = min(100, round(sum(eng_vals)))
                total_mb = self._wmi_vram_total_mb
                gpu_info = {
                    "name": self._wmi_gpu_name or "Видеокарта",
                    "loadPct": load_pct,
                    "vramUsedMb": ded_mb,
                    "vramTotalMb": total_mb,
                    "vramPercent": round((ded_mb / total_mb) * 100, 1) if total_mb else 0,
                    "tempC": None,
                }

        with self._lock:
            self._cpu_temp_c = cpu_temp_c
            self._gpu = gpu_info

    def _loop(self):
        while not self._stop.is_set():
            try:
                self._sample_once()
            except Exception:
                pass
            self._stop.wait(timeout=2.5)

    def snapshot(self) -> tuple:
        with self._lock:
            return self._cpu_temp_c, self._gpu


class SystemMonitor:
    def __init__(self):
        self._last_net = psutil.net_io_counters()
        self._last_disk = psutil.disk_io_counters()
        self._last_ts = time.monotonic()
        self._sensors = _HardwareSensors()
        self._disks_cache = []
        self._disks_ts = 0.0
        self._cpu_cores_phys = psutil.cpu_count(logical=False) or psutil.cpu_count()
        self._cpu_cores_log = max(1, psutil.cpu_count(logical=True) or 1)
        self._prev_proc_cpu = {}
        self._prev_proc_ts = time.monotonic()
        self._sig_cache = {}  # low_name -> (signed_bool_or_none, exe_path)
        self._sig_inflight = set()
        # Первый холостой вызов для инициализации счётчиков CPU
        psutil.cpu_percent(interval=None)

    @staticmethod
    def _verify_file_authenticode(file_path: str):
        """Нативная проверка цифровой подписи Windows Authenticode через wintrust.dll (~1-3 мс)."""
        if not file_path or not os.path.isfile(file_path):
            return None
        try:
            wintrust = ctypes.WinDLL("wintrust")
        except Exception:
            return None

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

        class WINTRUST_FILE_INFO(ctypes.Structure):
            _fields_ = [("cbStruct", wintypes.DWORD), ("pcwszFilePath", wintypes.LPCWSTR), ("hFile", wintypes.HANDLE), ("pgKnownSubject", ctypes.POINTER(GUID))]

        class WINTRUST_DATA(ctypes.Structure):
            _fields_ = [
                ("cbStruct", wintypes.DWORD),
                ("pPolicyCallbackData", ctypes.c_void_p),
                ("pSIPClientData", ctypes.c_void_p),
                ("dwUIChoice", wintypes.DWORD),
                ("fdwRevocationChecks", wintypes.DWORD),
                ("dwUnionChoice", wintypes.DWORD),
                ("pFile", ctypes.POINTER(WINTRUST_FILE_INFO)),
                ("dwStateAction", wintypes.DWORD),
                ("hWVTStateData", wintypes.HANDLE),
                ("pwszURLReference", wintypes.LPCWSTR),
                ("dwProvFlags", wintypes.DWORD),
                ("dwUIContext", wintypes.DWORD),
                ("pSignatureSettings", ctypes.c_void_p),
            ]

        import uuid
        action_guid = GUID.from_buffer_copy(uuid.UUID("{00AAC56B-CD44-11d0-8CC2-00C04FC295EE}").bytes_le)
        finfo = WINTRUST_FILE_INFO()
        finfo.cbStruct = ctypes.sizeof(WINTRUST_FILE_INFO)
        finfo.pcwszFilePath = file_path

        wtd = WINTRUST_DATA()
        wtd.cbStruct = ctypes.sizeof(WINTRUST_DATA)
        wtd.dwUIChoice = 2  # WTD_UI_NONE
        wtd.fdwRevocationChecks = 0  # WTD_REVOKE_NONE (без сетевого OCSP запроса)
        wtd.dwUnionChoice = 1  # WTD_CHOICE_FILE
        wtd.pFile = ctypes.pointer(finfo)
        wtd.dwStateAction = 1  # WTD_STATEACTION_VERIFY
        wtd.dwProvFlags = 0x00000010 | 0x00000200  # CACHE_ONLY_URL_RETRIEVAL

        try:
            wintrust.WinVerifyTrust.argtypes = [wintypes.HWND, ctypes.POINTER(GUID), ctypes.c_void_p]
            wintrust.WinVerifyTrust.restype = ctypes.c_long
            rc = wintrust.WinVerifyTrust(None, ctypes.byref(action_guid), ctypes.byref(wtd))
            wtd.dwStateAction = 2  # WTD_STATEACTION_CLOSE
            wintrust.WinVerifyTrust(None, ctypes.byref(action_guid), ctypes.byref(wtd))
            return rc == 0
        except Exception:
            return None

    def _inspect_signatures_bg(self, batch: list):
        for low, pid in batch:
            try:
                exe_path = ""
                try:
                    exe_path = psutil.Process(int(pid)).exe() or ""
                except Exception:
                    pass
                signed = self._verify_file_authenticode(exe_path) if exe_path else None
                self._sig_cache[low] = (signed, exe_path)
            except Exception:
                self._sig_cache[low] = (None, "")
            finally:
                self._sig_inflight.discard(low)

    def snapshot_processes(self) -> list:
        return snapshot_all_processes()

    def get_metrics(self, process_count: int = None) -> dict:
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

        # Кэшируем объём разделов на 10с — диски не меняются каждые 2с
        if not self._disks_cache or (now - self._disks_ts) >= 10.0:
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
            self._disks_cache = disks
            self._disks_ts = now

        uptime_sec = max(0, int(time.time() - psutil.boot_time()))
        batt = None
        try:
            b = psutil.sensors_battery()
            if b:
                batt = {"percent": round(b.percent), "plugged": bool(b.power_plugged)}
        except Exception:
            pass

        cpu_temp_c, gpu_info = self._sensors.snapshot()

        return {
            "isAdmin": is_admin(),
            "cpuPercent": cpu_pct,
            "cpuTempC": cpu_temp_c,
            "cpuFreqGhz": round(freq.current / 1000, 2) if freq and freq.current else None,
            "cpuCores": self._cpu_cores_phys,
            "cpuThreads": self._cpu_cores_log,
            "ramPercent": round(mem.percent, 1),
            "ramUsedGb": round(mem.used / (1024 ** 3), 2),
            "ramTotalGb": round(mem.total / (1024 ** 3), 1),
            "ramAvailGb": round(mem.available / (1024 ** 3), 2),
            "standbyRamMb": _get_standby_cache_mb(),
            "gpu": gpu_info,
            "netDownMbps": max(0.0, rx_mbps),
            "netUpMbps": max(0.0, tx_mbps),
            "diskReadMbs": max(0.0, disk_read_mbs),
            "diskWriteMbs": max(0.0, disk_write_mbs),
            "disks": self._disks_cache,
            "uptimeSec": uptime_sec,
            "battery": batt,
            "processCount": process_count if process_count is not None else len(psutil.pids()),
        }

    def get_processes(self, limit: int = 80, snapshot: list = None) -> list:
        """Возвращает сгруппированные по приложению процессы с потреблением RAM и CPU из единого WinAPI-снимка."""
        snap = snapshot if snapshot is not None else snapshot_all_processes()
        now = time.monotonic()
        dt = max(0.15, now - self._prev_proc_ts)
        denom = dt * 1e7 * self._cpu_cores_log

        grouped = {}
        next_cpu = {}
        prev_cpu = self._prev_proc_cpu

        for pid, name, rss, cpu_100ns in snap:
            if not name:
                continue
            low = name.lower()
            if low == "system idle process":
                continue
            next_cpu[pid] = cpu_100ns
            prev = prev_cpu.get(pid)
            cpu = 0.0
            if prev is not None and cpu_100ns >= prev:
                cpu = ((cpu_100ns - prev) / denom) * 100.0
            rss_mb = rss / (1024 * 1024)
            entry = grouped.get(low)
            if entry is None:
                grouped[low] = {
                    "name": name,
                    "displayName": name[:-4] if low.endswith(".exe") else name,
                    "pids": [pid],
                    "ramMb": rss_mb,
                    "cpuPercent": cpu,
                    "protected": low in PROTECTED_PROCESSES,
                }
            else:
                entry["pids"].append(pid)
                entry["ramMb"] += rss_mb
                entry["cpuPercent"] += cpu

        self._prev_proc_cpu = next_cpu
        self._prev_proc_ts = now

        items = []
        sig_todo = []
        for entry in grouped.values():
            entry["ramMb"] = round(entry["ramMb"], 1)
            entry["cpuPercent"] = round(min(100.0, entry["cpuPercent"]), 1)
            entry["count"] = len(entry["pids"])
            low = entry["name"].lower()
            cached = self._sig_cache.get(low)
            if cached is not None:
                entry["signed"] = cached[0]
                entry["exePath"] = cached[1]
            else:
                entry["signed"] = None
                entry["exePath"] = ""
                if not entry["protected"] and low not in self._sig_inflight and len(sig_todo) < 12:
                    self._sig_inflight.add(low)
                    sig_todo.append((low, entry["pids"][0]))
            items.append(entry)

        if sig_todo:
            threading.Thread(target=self._inspect_signatures_bg, args=(sig_todo,), daemon=True).start()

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
    def clean_ram(purge_standby: bool = True) -> dict:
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
        if admin_now and purge_standby:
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
    def clean_ram_heavy(kill_names: list, purge_standby: bool = True) -> dict:
        """Жёсткая зачистка ОЗУ: закрывает выбранный тяжёлый фон + сбрасывает рабочие наборы и Standby."""
        before_used = psutil.virtual_memory().used
        before_standby = _get_standby_cache_mb()

        killed_apps = 0
        killed_procs = 0
        killed_ram_mb = 0.0
        denied_apps = []
        seen = set()

        for raw_name in kill_names or []:
            name = (raw_name or "").strip()
            low = name.lower()
            if not low or low in seen or low in PROTECTED_PROCESSES:
                continue
            seen.add(low)
            res = SystemMonitor.kill_process_group(name)
            if res.get("ok"):
                killed_apps += 1
                killed_procs += int(res.get("killed", 0))
                killed_ram_mb += float(res.get("freedMb", 0))
            elif res.get("needsAdmin"):
                denied_apps.append(name)

        if killed_apps > 0:
            time.sleep(0.3)

        trim_res = SystemMonitor.clean_ram(purge_standby=bool(purge_standby))

        after_used = psutil.virtual_memory().used
        after_standby = _get_standby_cache_mb()
        total_freed_mb = max(0, round((before_used - after_used) / (1024 * 1024)))
        standby_freed_mb = max(0, before_standby - after_standby)

        return {
            **trim_res,
            "killedApps": killed_apps,
            "killedProcesses": killed_procs,
            "killedRamMb": round(killed_ram_mb, 1),
            "deniedApps": denied_apps,
            "freedMb": total_freed_mb,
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
