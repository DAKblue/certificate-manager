"""Start a copy of the EXE in a fresh project-local folder, then close its own window."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import time


class ProcessEntry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                ("name", wintypes.WCHAR * 260)]


kernel = ctypes.WinDLL("kernel32", use_last_error=True)
user = ctypes.WinDLL("user32", use_last_error=True)
kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
kernel.CloseHandle.argtypes = [wintypes.HANDLE]
user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user.IsWindowVisible.argtypes = [wintypes.HWND]


def descendants(root_pid):
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    entry = ProcessEntry(); entry.size = ctypes.sizeof(entry)
    pairs = []
    try:
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            pairs.append((entry.pid, entry.parent))
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    owned = {root_pid}
    while True:
        extended = owned | {pid for pid, parent in pairs if parent in owned}
        if extended == owned:
            return owned
        owned = extended


def windows(owned):
    found = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    @callback_type
    def visit(hwnd, _):
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in owned and user.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(512)
            user.GetWindowTextW(hwnd, title, 512)
            if title.value:
                found.append((hwnd, title.value, pid.value))
        return True
    user.EnumWindows(visit, 0)
    return found


def main():
    root = Path(__file__).resolve().parents[1]
    source = root / "dist" / "证件管家.exe"
    folder = root / "build" / ("exe-startup-" + time.strftime("%Y%m%d-%H%M%S"))
    folder.mkdir(parents=True)
    exe = folder / "证件管家.exe"
    shutil.copy2(source, exe)
    component_temp = folder / "component-temp"; component_temp.mkdir()
    environment = dict(os.environ, TEMP=str(component_temp), TMP=str(component_temp))
    environment.pop("QT_QPA_PLATFORM", None)
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    process = subprocess.Popen([str(exe)], cwd=folder, env=environment,
                               startupinfo=startup, creationflags=subprocess.CREATE_NO_WINDOW)
    found = []
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and process.poll() is None:
            found = windows(descendants(process.pid))
            if any(title.startswith("创建本机账户") for _, title, _ in found):
                break
            time.sleep(0.2)
        formats = sorted(path.name for path in component_temp.rglob("q*.dll") if path.name in ("qjpeg.dll", "qwebp.dll"))
        data = exe.read_bytes()
        pe_offset = struct.unpack_from("<I", data, 0x3c)[0]
        subsystem = struct.unpack_from("<H", data, pe_offset + 24 + 68)[0]
        result = dict(exe=str(source), isolated_directory=str(folder),
                      titles=[title for _, title, _ in found], image_plugins=formats, gui_subsystem=subsystem)
        assert any(title.startswith("创建本机账户") for _, title, _ in found), result
        assert subsystem == 2, "EXE must use the Windows GUI subsystem"
        assert formats == ["qjpeg.dll", "qwebp.dll"], result
        with sqlite3.connect(folder / "app.db") as connection:
            result["integrity"] = connection.execute("PRAGMA integrity_check").fetchone()[0]
            result["accounts"] = connection.execute("SELECT COUNT(*) FROM local_account").fetchone()[0]
            result["categories"] = connection.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
        assert result["integrity"] == "ok" and result["accounts"] == 0 and result["categories"] == 5
        result["log_inside_exe_directory"] = (folder / "logs" / "application.log").is_file()
        assert result["log_inside_exe_directory"]
    finally:
        # Only handles owned by the process launched above and its descendants are touched.
        for hwnd, _, _ in windows(descendants(process.pid)):
            user.PostMessageW(hwnd, 0x0010, 0, 0)
        process.wait(timeout=15)
    result["exit_code"] = process.returncode
    result["lock_removed"] = not (folder / "证件管家.lock").exists()
    assert result["exit_code"] == 0 and result["lock_removed"]
    (root / "build" / "packaged-startup-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
