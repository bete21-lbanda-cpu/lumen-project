"""Supervise one Windows child process under a dedicated console process group."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def main():
    marker, *command = sys.argv[1:]
    stop = Path(marker)
    child = subprocess.Popen(command, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    while child.poll() is None:
        if stop.exists():
            try:
                child.send_signal(signal.CTRL_BREAK_EVENT)
                child.wait(timeout=35)
            except (OSError, subprocess.TimeoutExpired):
                print("Graceful stop unavailable; terminating the managed child tree.", flush=True)
                subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], check=False)
                child.wait(timeout=10)
            return 0
        time.sleep(0.25)
    return child.returncode


if __name__ == "__main__":
    sys.exit(main())
