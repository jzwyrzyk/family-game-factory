"""Diagnostic-only observer for synthetic GTK/WebKit process termination."""
import os
import shutil
import subprocess
import time
from pathlib import Path

debugger = shutil.which("gdb")
if not debugger:
    raise SystemExit("Native debugger unavailable on this runner")
seen = set()
while True:
    for path in Path("/proc").glob("[0-9]*/exe"):
        try:
            if path.lstat().st_uid != os.getuid() or path.resolve().name not in {"WebKitWebProcess", "WPEWebProcess"}:
                continue
        except OSError:
            continue
        pid = int(path.parent.name)
        if pid in seen:
            continue
        seen.add(pid)
        print("Observing", path.resolve().name, pid, flush=True)
        args = ["sudo", "-n", debugger, "--batch", "-nx", "-quiet", "-p", str(pid)]
        for line in (
            "set debuginfod enabled off", "set pagination off", "set print frame-arguments none", "set print thread-events off",
            "handle SIGPIPE nostop noprint pass", "handle SIGUSR1 nostop noprint pass",
            "handle SIGUSR2 nostop noprint pass", "continue", "bt 16", "detach",
        ):
            args.extend(["-ex", line])
        subprocess.Popen(args, stdin=subprocess.DEVNULL)
    time.sleep(0.4)
