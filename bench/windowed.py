"""Exercise actual top-level windows on a fresh, noninteractive Windows desktop.

Use a Windows development build that understands LUMA_WINDOW_TEST. Install
pywin32 and psutil, then run bench/compare.py with --windowed. Both browser
frames must be visible to Windows. Both test processes receive the same
--disable-backgrounding-occluded-windows option, since a separate desktop
would otherwise hide the foreground document. Nothing changes the active desktop.
This measures confirmed layout and frame visibility, not display presentation.
Keep samples containing window_size separate from hidden/headless runs.
"""

import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
import secrets
import time

EnumWindow = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)


class Desktop:
    def __init__(self):
        api = c.WinDLL("user32", use_last_error=True)

        def function(name, result, *args):
            fn = getattr(api, name)
            fn.restype, fn.argtypes = result, args
            return fn

        self._create = function("CreateDesktopW", w.HANDLE, w.LPCWSTR, w.LPCWSTR,
                                w.LPVOID, w.DWORD, w.DWORD, w.LPVOID)
        self._close = function("CloseDesktop", w.BOOL, w.HANDLE)
        self._enum = function("EnumDesktopWindows", w.BOOL, w.HANDLE, EnumWindow, w.LPARAM)
        self._owner = function("GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
        self._name = function("GetClassNameW", c.c_int, w.HWND, w.LPWSTR, c.c_int)
        self._visible = function("IsWindowVisible", w.BOOL, w.HWND)
        self._iconic = function("IsIconic", w.BOOL, w.HWND)
        self._bounds = function("GetClientRect", w.BOOL, w.HWND, c.POINTER(w.RECT))
        self.name = "LumaTrial-" + secrets.token_hex(12)
        self.handle = None

    def __enter__(self):
        # Read, create windows and menus, enumerate and write desktop objects.
        # Never switch the user's active desktop.
        self.handle = self._create(self.name, None, None, 0, 0xC7, None)
        if not self.handle:
            raise c.WinError(c.get_last_error())
        return self

    def __exit__(self, *exc):
        if not self._close(self.handle) and not exc[0]:
            raise c.WinError(c.get_last_error())
        self.handle = None

    def wait_window(self, process, browser, deadline):
        expected = {"chrome": "Chrome_WidgetWin_1", "luma": "Luma.Native.Browser.1"}[browser]
        visible = []

        @EnumWindow
        def inspect(hwnd, _):
            pid = w.DWORD()
            self._owner(hwnd, c.byref(pid))
            if pid.value != process.pid:
                return True
            name = c.create_unicode_buffer(128)
            self._name(hwnd, name, len(name))
            if name.value != expected:
                return True
            rect = w.RECT()
            if (self._visible(hwnd) and not self._iconic(hwnd) and self._bounds(hwnd, c.byref(rect))
                    and rect.right >= 400 and rect.bottom >= 200):
                visible.append((rect.right, rect.bottom))
            return True

        while time.perf_counter() < deadline and process.is_running():
            c.set_last_error(0)
            if not self._enum(self.handle, inspect, 0) and c.get_last_error():
                raise c.WinError(c.get_last_error())
            if visible:
                return visible[0]
            time.sleep(0.002)
        raise TimeoutError(f"No visible {browser} window on the test desktop")

    @contextmanager
    def launch(self, args, *, env, creationflags, **_):
        import win32process
        import win32event
        import subprocess
        if self.handle is None:
            raise RuntimeError("The isolated desktop is not open")
        # Python's STARTUPINFO does not pass lpDesktop to CreateProcess.
        startup = win32process.STARTUPINFO()
        startup.lpDesktop = self.name
        startup.dwFlags = subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 4  # SW_SHOWNOACTIVATE
        handle, thread, pid, _tid = win32process.CreateProcess(
            str(args[0]), subprocess.list2cmdline(args), None, None, False,
            creationflags | 0x400, env, None, startup)  # CREATE_UNICODE_ENVIRONMENT
        thread.Close()

        class Child:
            def poll(self):
                if win32event.WaitForSingleObject(handle, 0) == win32event.WAIT_TIMEOUT:
                    return None
                return win32process.GetExitCodeProcess(handle)

            def wait(self, timeout=None):
                limit = win32event.INFINITE if timeout is None else int(timeout * 1000)
                if win32event.WaitForSingleObject(handle, limit) == win32event.WAIT_TIMEOUT:
                    raise subprocess.TimeoutExpired('isolated browser', timeout)
                return self.poll()

            def kill(self):
                if self.poll() is None:
                    win32process.TerminateProcess(handle, 1)

        child = Child()
        child.pid = pid
        try:
            yield child
        finally:
            try:
                if child.poll() is None:
                    child.kill()
                    child.wait(5)
            finally:
                handle.Close()
