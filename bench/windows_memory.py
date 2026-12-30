"""Windows process counters for the isolated browser workload."""
import ctypes as ct
from functools import cache
import os

import psutil


PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class Counters(ct.Structure):
    # PROCESS_MEMORY_COUNTERS_EX2 from psapi.h. SIZE_T follows the caller's bitness.
    _fields_ = [
        ("cb", ct.c_uint32),
        ("PageFaultCount", ct.c_uint32),
        ("PeakWorkingSetSize", ct.c_size_t),
        ("WorkingSetSize", ct.c_size_t),
        ("QuotaPeakPagedPoolUsage", ct.c_size_t),
        ("QuotaPagedPoolUsage", ct.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ct.c_size_t),
        ("QuotaNonPagedPoolUsage", ct.c_size_t),
        ("PagefileUsage", ct.c_size_t),
        ("PeakPagefileUsage", ct.c_size_t),
        ("PrivateUsage", ct.c_size_t),
        ("PrivateWorkingSetSize", ct.c_size_t),
        ("SharedCommitUsage", ct.c_uint64),
    ]


class Reader:
    def __init__(self):
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        self.open = kernel.OpenProcess
        self.open.argtypes = [ct.c_uint32, ct.c_int, ct.c_uint32]
        self.open.restype = ct.c_void_p
        self.query = kernel.K32GetProcessMemoryInfo
        self.query.argtypes = [ct.c_void_p, ct.POINTER(Counters), ct.c_uint32]
        self.query.restype = ct.c_int
        self.close = kernel.CloseHandle
        self.close.argtypes = [ct.c_void_p]
        self.close.restype = ct.c_int

    def __call__(self, process):
        # Pin the process while checking the enumerated PID has not been reused.
        handle = self.open(PROCESS_QUERY_LIMITED_INFORMATION, False, process.pid)
        try:
            error = ct.get_last_error() if not handle else 0
            if not process.is_running():
                raise psutil.NoSuchProcess(process.pid)
            if not handle:
                raise ct.WinError(error)
            # Older systems can succeed with only the original, shorter structure.
            counters = Counters(PrivateWorkingSetSize=ct.c_size_t(-1).value)
            ok = self.query(handle, ct.byref(counters), ct.sizeof(counters))
            error = ct.get_last_error() if not ok else 0
            if not process.is_running():
                raise psutil.NoSuchProcess(process.pid)
            if not ok:
                raise ct.WinError(error)
            if (counters.cb != ct.sizeof(counters) or
                    counters.PrivateWorkingSetSize > counters.WorkingSetSize):
                raise RuntimeError("Incomplete Windows EX2 memory counters")
            return counters.PrivateUsage, counters.WorkingSetSize, counters.PrivateWorkingSetSize
        finally:
            if handle:
                self.close(handle)


@cache
def reader():
    """Choose one source before launching either browser. Never downgrade mid-sample."""
    if os.name != "nt":
        return None
    try:
        read = Reader()
        # A running Python interpreter must have private resident pages.
        if read(psutil.Process(os.getpid()))[2] > 0:
            return read
    except (AttributeError, OSError, RuntimeError):
        pass
    return None
