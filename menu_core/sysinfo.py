"""Informações do computador no estilo neofetch, só com a biblioteca padrão.

Cada campo é uma função que devolve uma ou mais linhas ``(rótulo, valor)``.
Qualquer erro numa função apenas omite aquele campo: a tela inicial nunca
quebra por causa de um comando ausente ou de uma permissão negada.

Campos que não mudam durante a sessão (SO, CPU, GPU, shell...) são
calculados uma vez; uptime, data, memória, discos e IP a cada desenho.
"""

from __future__ import annotations

import datetime as _dt
import os
import platform as _stdplatform
import re
import shutil
import socket
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

IS_WINDOWS = os.name == "nt"
IS_MAC = sys.platform == "darwin"

FIELDS = ("os", "host", "kernel", "uptime", "datetime", "shell",
          "cpu", "memory", "gpu", "disks", "ip")

MAX_DISKS = 4


# ---------------------------------------------------------------- utilidades

def _run(argv: list[str], timeout: float = 2.0) -> str:
    """Saída de um comando, ou "" se ele não existe/falha/demora."""
    exe = shutil.which(argv[0])
    if not exe:
        return ""
    try:
        flags = 0x08000000 if IS_WINDOWS else 0  # CREATE_NO_WINDOW
        res = subprocess.run([exe, *argv[1:]], capture_output=True, text=True,
                             timeout=timeout, creationflags=flags)
        return res.stdout if res.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


def _reg(path: str, name: str, root: str = "HKEY_LOCAL_MACHINE"):
    import winreg
    with winreg.OpenKey(getattr(winreg, root), path) as key:
        return winreg.QueryValueEx(key, name)[0]


def _size(n: float) -> str:
    """Bytes em MiB/GiB/TiB como o neofetch (base 1024)."""
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024 or unit == "TiB":
            return f"{n:.0f}{unit}" if unit in ("B", "KiB", "MiB") else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}TiB"


def _usage(used: float, total: float) -> str:
    pct = used / total * 100 if total else 0
    return f"{_size(used)} / {_size(total)} ({pct:.0f}%)"


# ---------------------------------------------------------------- campos fixos

@lru_cache(maxsize=None)
def os_name() -> str:
    arch = _stdplatform.machine()
    if IS_WINDOWS:
        base = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
        product = _reg(base, "ProductName")
        build = int(_reg(base, "CurrentBuildNumber"))
        if build >= 22000:  # o registro continua dizendo "Windows 10" no 11
            product = product.replace("Windows 10", "Windows 11")
        try:
            product += f" {_reg(base, 'DisplayVersion')}"
        except OSError:
            pass
        return f"{product} {arch}"
    if IS_MAC:
        return f"macOS {_stdplatform.mac_ver()[0]} {arch}"
    try:
        info = _stdplatform.freedesktop_os_release()
        name = info.get("PRETTY_NAME") or info.get("NAME", "Linux")
    except (OSError, AttributeError):
        name = "Linux"
    if "ANDROID_ROOT" in os.environ:
        name = "Android (Termux)"
    return f"{name} {arch}"


@lru_cache(maxsize=None)
def kernel() -> str:
    if IS_WINDOWS:
        return _stdplatform.version()  # 10.0.26200
    return _stdplatform.release()


@lru_cache(maxsize=None)
def hostname() -> str:
    return socket.gethostname()


@lru_cache(maxsize=None)
def shell() -> str:
    if IS_WINDOWS:
        return _windows_shell()
    path = os.environ.get("SHELL", "")
    if not path:
        return ""
    name = Path(path).name
    first = _run([path, "--version"], timeout=1.0).splitlines()
    match = re.search(r"(\d+\.\d+(\.\d+)?)", first[0]) if first else None
    return f"{name} {match.group(1)}" if match else name


_WIN_SHELLS = {
    "powershell.exe": "Windows PowerShell", "pwsh.exe": "PowerShell",
    "cmd.exe": "CMD", "bash.exe": "bash", "nu.exe": "nushell", "wsl.exe": "WSL",
}


def _windows_shell() -> str:
    """Sobe a árvore de processos e pega o shell mais externo.

    O ``launch.cmd`` sempre roda dentro de um cmd.exe; por isso não paramos no
    primeiro shell, e sim no último antes de um programa que não é shell
    (Windows Terminal, VS Code, explorer).
    """
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snap in (None, wintypes.HANDLE(-1).value):
        return ""
    parents: dict[int, tuple[int, str]] = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            parents[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile.lower())
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)

    found, pid, seen = "", os.getpid(), set()
    while pid in parents and pid not in seen:
        seen.add(pid)
        pid, _ = parents[pid]
        name = parents.get(pid, (0, ""))[1]
        if name in _WIN_SHELLS:
            found = _WIN_SHELLS[name]
        elif name and name not in ("py.exe", "python.exe", "pythonw.exe", "conhost.exe", "openconsole.exe"):
            break
    return found


@lru_cache(maxsize=None)
def cpu() -> str:
    name = ""
    if IS_WINDOWS:
        name = _reg(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
    elif IS_MAC:
        name = _run(["sysctl", "-n", "machdep.cpu.brand_string"]).strip()
    else:
        for line in Path("/proc/cpuinfo").read_text(errors="replace").splitlines():
            if line.lower().startswith(("model name", "hardware", "processor\t: a")):
                name = line.split(":", 1)[1]
                break
    name = re.sub(r"\((R|TM|tm)\)|CPU|Processor|\d+-Core", "", name)
    name = re.sub(r"\s+", " ", name).strip()
    return f"{name} ({os.cpu_count()})" if name else ""


@lru_cache(maxsize=None)
def gpus() -> tuple[str, ...]:
    found: list[str] = []
    if IS_WINDOWS:
        import winreg
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                sub = winreg.EnumKey(key, i)
                if not sub.isdigit():
                    continue
                try:
                    desc = _reg(f"{base}\\{sub}", "DriverDesc")
                except OSError:
                    continue
                if desc and "basic" not in desc.lower() and desc not in found:
                    found.append(desc)
    elif IS_MAC:
        for line in _run(["system_profiler", "SPDisplaysDataType"], timeout=4).splitlines():
            if "Chipset Model:" in line:
                found.append(line.split(":", 1)[1].strip())
    else:
        for line in _run(["lspci", "-mm"]).splitlines():
            if re.search(r'"(VGA compatible controller|3D controller|Display controller)"', line):
                parts = re.findall(r'"([^"]*)"', line)
                if len(parts) >= 3:
                    found.append(f"{parts[1]} {parts[2]}".replace(" Corporation", ""))
    return tuple(found)


# ---------------------------------------------------------------- campos vivos

def uptime() -> str:
    if IS_WINDOWS:
        import ctypes
        k32 = ctypes.WinDLL("kernel32")
        k32.GetTickCount64.restype = ctypes.c_ulonglong
        secs = k32.GetTickCount64() // 1000
    elif IS_MAC:
        match = re.search(r"sec = (\d+)", _run(["sysctl", "-n", "kern.boottime"]))
        if not match:
            return ""
        secs = int(_dt.datetime.now().timestamp()) - int(match.group(1))
    else:
        secs = int(float(Path("/proc/uptime").read_text().split()[0]))
    days, rem = divmod(int(secs), 86400)
    hours, mins = rem // 3600, rem % 3600 // 60
    parts = []
    if days:
        parts.append(f"{days} day{'s' if days != 1 else ''}")
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    parts.append(f"{mins} min{'s' if mins != 1 else ''}")
    return ", ".join(parts)


def now() -> str:
    return _dt.datetime.now().strftime("%d/%m/%Y %H:%M:%S")


def memory() -> str:
    if IS_WINDOWS:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(st)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return ""
        total, avail = st.ullTotalPhys, st.ullAvailPhys
    elif IS_MAC:
        total = int(_run(["sysctl", "-n", "hw.memsize"]).strip() or 0)
        vm = _run(["vm_stat"])
        page = int(re.search(r"page size of (\d+)", vm).group(1)) if "page size" in vm else 4096
        pages = {k: int(v) for k, v in re.findall(r"Pages (free|inactive|speculative):\s+(\d+)", vm)}
        avail = sum(pages.values()) * page
    else:
        info = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, value = line.partition(":")
            info[key] = int(value.split()[0]) * 1024
        total, avail = info["MemTotal"], info.get("MemAvailable", info.get("MemFree", 0))
    return _usage(total - avail, total) if total else ""


def disks() -> list[tuple[str, str]]:
    mounts: list[str] = []
    if IS_WINDOWS:
        import ctypes
        k32 = ctypes.windll.kernel32
        mask = k32.GetLogicalDrives()
        for i in range(26):
            root = f"{chr(65 + i)}:\\"
            if mask >> i & 1 and k32.GetDriveTypeW(root) == 3:  # DRIVE_FIXED
                mounts.append(root)
    elif IS_MAC:
        mounts = ["/"] + [str(p) for p in Path("/Volumes").glob("*") if p.is_dir() and not p.is_symlink()]
    else:
        real = {"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "zfs", "ntfs", "ntfs3", "exfat", "vfat", "fuseblk"}
        seen_dev = set()
        for line in Path("/proc/mounts").read_text().splitlines():
            dev, mnt, fs = line.split()[:3]
            mnt = mnt.replace("\\040", " ")
            if fs in real and dev not in seen_dev and not mnt.startswith(("/boot", "/snap", "/var/lib")):
                seen_dev.add(dev)
                mounts.append(mnt)
    out = []
    for n, mnt in enumerate(mounts[:MAX_DISKS], start=1):
        try:
            du = shutil.disk_usage(mnt)
        except OSError:
            continue
        label = f"Disk ({mnt})" if n == 1 else f"Disk {n} ({mnt})"
        out.append((label, _usage(du.used, du.total)))
    return out


def local_ip() -> tuple[str, str]:
    """(interface, IP) da rota padrão. Não envia pacotes: ``connect`` em UDP
    só escolhe a rota."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))  # TEST-NET-1 (RFC 5737), nunca roteado de verdade
        ip = s.getsockname()[0]
    return _iface_for(ip), ip


def _iface_for(ip: str) -> str:
    try:
        if IS_WINDOWS:
            import ctypes
            iphlp = ctypes.windll.iphlpapi
            index = ctypes.c_ulong()
            dest = int.from_bytes(socket.inet_aton("192.0.2.1"), "little")
            if iphlp.GetBestInterface(ctypes.c_ulong(dest), ctypes.byref(index)):
                return ""
            luid = ctypes.c_ulonglong()
            if iphlp.ConvertInterfaceIndexToLuid(index, ctypes.byref(luid)):
                return ""
            alias = ctypes.create_unicode_buffer(257)
            if iphlp.ConvertInterfaceLuidToAlias(ctypes.byref(luid), alias, len(alias)):
                return ""
            return alias.value
        if IS_MAC:
            match = re.search(r"interface: (\S+)", _run(["route", "-n", "get", "default"]))
            return match.group(1) if match else ""
        for line in Path("/proc/net/route").read_text().splitlines()[1:]:
            fields = line.split()
            if len(fields) > 1 and fields[1] == "00000000":
                return fields[0]
    except (OSError, AttributeError, ValueError):
        pass
    return ""


# ---------------------------------------------------------------- montagem

def collect(fields=FIELDS, host: str = "") -> list[tuple[str, str]]:
    """Linhas ``(rótulo, valor)`` na ordem de ``fields``; campos com erro somem."""
    def one(field: str) -> list[tuple[str, str]]:
        if field == "os":
            return [("OS", os_name())]
        if field == "host":
            return [("Host", host or hostname())]
        if field == "kernel":
            return [("Kernel", kernel())]
        if field == "uptime":
            return [("Uptime", uptime())]
        if field == "datetime":
            return [("Date and Hour", now())]
        if field == "shell":
            return [("Shell", shell())]
        if field == "cpu":
            return [("CPU", cpu())]
        if field == "memory":
            return [("Memory", memory())]
        if field == "gpu":
            names = gpus()
            return [("GPU" if i == 0 else f"GPU {i + 1}", g) for i, g in enumerate(names)]
        if field == "disks":
            return disks()
        if field == "ip":
            iface, ip = local_ip()
            return [(f"Local IP ({iface})" if iface else "Local IP", ip)]
        return []

    rows = []
    for field in fields:
        try:
            rows += [(k, v) for k, v in one(field) if v]
        except Exception:  # noqa: BLE001 - um campo com erro não pode derrubar a tela
            continue
    return rows
