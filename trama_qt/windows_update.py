"""Prepare and launch a verified Windows update after Trama closes."""

from base64 import b64encode
import ctypes
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess
import sys
from zipfile import BadZipFile, ZipFile

from PySide6.QtCore import QThread, Signal


_BLOCK = 1024**2
_MAX_EXPANDED_BYTES = 4 * 1024**3
_BAD_WINDOWS_CHARS = re.compile(r'[<>:"\\|?*\x00-\x1f]')
_is_reserved = getattr(ntpath, "isreserved", lambda part: PureWindowsPath(part).is_reserved())


class PreparePortable(QThread):
    progress = Signal(int)

    def __init__(self, archive, staging, parent):
        super().__init__(parent)
        self.archive = archive
        self.staging = staging
        self.ready = False

    def run(self):
        try:
            with ZipFile(self.archive) as source:
                total = sum(member.file_size for member in source.infolist())
                if not 0 < total <= _MAX_EXPANDED_BYTES:
                    raise ValueError("Invalid bundle size")
                paths = set()
                copied = 0
                percent = 0
                for member in source.infolist():
                    if self.isInterruptionRequested():
                        return
                    parts = member.orig_filename.rstrip("/").split("/")
                    if (parts[0] != "Trama" or stat.S_ISLNK(member.external_attr >> 16)
                            or any(_BAD_WINDOWS_CHARS.search(part) or part.endswith((".", " "))
                                   or not part or _is_reserved(part) for part in parts)):
                        raise ValueError("Invalid bundle path")
                    relative = "/".join(parts).casefold()
                    if relative in paths:
                        raise ValueError("Duplicate bundle path")
                    paths.add(relative)
                    target = self.staging.joinpath(*parts)
                    if member.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with source.open(member) as reader, target.open("xb") as writer:
                        while block := reader.read(_BLOCK):
                            if self.isInterruptionRequested():
                                return
                            writer.write(block)
                            copied += len(block)
                            progress = copied * 100 // total
                            if progress != percent:
                                self.progress.emit(progress)
                                percent = progress
            bundle = self.staging / "Trama"
            self.ready = (bundle / "Trama.exe").is_file() and (bundle / "_internal").is_dir()
        except (OSError, ValueError, RuntimeError, BadZipFile):
            self.ready = False


_RUN_UPDATE = r"""
$ErrorActionPreference = 'Stop'
$app = $env:TRAMA_UPDATE_APP
$package = $env:TRAMA_UPDATE_PACKAGE
$errorMessage = $env:TRAMA_UPDATE_ERROR
$workingDirectory = Split-Path -LiteralPath $app
try {
    $previous = Get-Process -Id ([int]$env:TRAMA_UPDATE_PID) -ErrorAction SilentlyContinue
    if ($previous -and !$previous.WaitForExit(60000)) { throw 'Trama is still running.' }
    if ($package) {
        $arguments = @('/SILENT', '/NORESTART', '/NOCLOSEAPPLICATIONS', '/SP-',
                       ('/LANG=' + $env:TRAMA_UPDATE_LANG), ('/DIR="' + $workingDirectory + '"'))
        $installer = Start-Process -FilePath $package -ArgumentList $arguments -Wait -PassThru
        if ($installer.ExitCode -ne 0) { throw ('Installer exit code ' + $installer.ExitCode) }
    }
    Remove-Item Env:TRAMA_UPDATE_* -ErrorAction SilentlyContinue
    Start-Process -FilePath $app -WorkingDirectory $workingDirectory
} catch {
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show($errorMessage, 'Trama')
} finally {
    if ($package) {
        Remove-Item -LiteralPath $package -ErrorAction SilentlyContinue
        try { [IO.Directory]::Delete((Split-Path -LiteralPath $package)) } catch {}
    }
}
"""


def launch_update(executable, *, installer=None, italian, error_message):
    system_root = os.environ.get("SystemRoot")
    if not system_root:
        raise OSError("Windows system directory unavailable")
    powershell = Path(system_root) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    environment = dict(os.environ, TRAMA_UPDATE_APP=str(executable),
                       TRAMA_UPDATE_PACKAGE=str(installer) if installer else "",
                       TRAMA_UPDATE_PID=str(os.getpid()),
                       TRAMA_UPDATE_LANG="italian" if italian else "english",
                       TRAMA_UPDATE_ERROR=error_message, PYINSTALLER_RESET_ENVIRONMENT="1")
    command = b64encode(_RUN_UPDATE.encode("utf-16le")).decode("ascii")
    # PyInstaller's DLL directory must not interfere with a system executable.
    set_dll_directory = ctypes.windll.kernel32.SetDllDirectoryW
    set_dll_directory.argtypes = [ctypes.c_wchar_p]
    set_dll_directory(None)
    try:
        subprocess.Popen([str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
                         cwd=powershell.parent, env=environment, creationflags=subprocess.CREATE_NO_WINDOW)
    finally:
        set_dll_directory(getattr(sys, "_MEIPASS", None))
