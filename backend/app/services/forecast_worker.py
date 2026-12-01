"""Bounded transport to one isolated historical forecast process per backend."""
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
from threading import Lock, Thread


class WorkerUnavailable(RuntimeError):
    pass


class WorkerBusy(WorkerUnavailable):
    pass


class WorkerTimedOut(WorkerUnavailable):
    pass


class ForecastInputError(ValueError):
    pass


class ForecastWorker:
    def __init__(self, workspace=None, *, stage4=False):
        self.stage4 = stage4
        self.modern = None
        default = Path(__file__).resolve().parents[4] / "final year project"
        self.workspace = Path(workspace or os.getenv("LUMEN_FORECAST_WORKSPACE") or default).resolve()
        self.process = None
        self.guard = Lock()
        self.stations = ()

    @staticmethod
    def _read_stdout(stream, replies):
        try:
            while line := stream.readline(2_000_001):
                if len(line) > 2_000_000 or not line.endswith(b"\n"):
                    break
                replies.put(json.loads(line))
        except (OSError, ValueError):
            pass
        finally:
            replies.put(None)

    def _receive(self, timeout):
        try:
            reply = self.replies.get(timeout=timeout)
        except Empty as exc:
            raise WorkerTimedOut("Forecast worker timed out.") from exc
        if not isinstance(reply, dict):
            raise WorkerUnavailable("Forecast worker stopped or returned an invalid response.")
        return reply

    def _start(self):
        python = self.workspace / "stage3b/.venv/Scripts/python.exe"
        script = self.workspace / "stage3c2/forecast_worker.py"
        if self.stage4:
            python = self.workspace / "stage4a-runtime/Scripts/python.exe"
            script = self.workspace / "stage4b_worker.py"
        if not python.is_file() or not script.is_file():
            raise WorkerUnavailable("Stage 3B Python or the forecast worker is missing.")
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "USERPROFILE",
                                          "LOCALAPPDATA", "APPDATA") if k in os.environ}
        env.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONIOENCODING="utf-8")
        self.replies = Queue()
        self.process = subprocess.Popen(
            [str(python), "-I", "-B", "-u", str(script)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=self.workspace, env=env, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        Thread(target=self._read_stdout, args=(self.process.stdout, self.replies), daemon=True).start()
        ready = self._receive(45)
        if not ready.get("ready"):
            raise WorkerUnavailable(ready.get("startup_error", "Forecast worker did not initialize."))
        self.stations = tuple(ready["stations"])

    def predict(self, issue, horizon, variant, station):
        if not self.stage4 and variant == "primary" and os.getenv("LUMEN_FORECAST_STAGE4", "true") == "true":
            with self.guard:
                if self.modern is None:
                    self.modern = ForecastWorker(self.workspace, stage4=True)
            return self.modern.predict(issue, horizon, variant, station)
        if not self.guard.acquire(blocking=False):
            raise WorkerBusy("Forecast worker is busy. Retry after the current request.")
        try:
            if self.process is None or self.process.poll() is not None:
                self._stop(force=True)
                self._start()
            request = json.dumps({"issue": issue, "horizon": horizon, "variant": variant, "station": station})
            self.process.stdin.write((request + "\n").encode("utf-8"))
            self.process.stdin.flush()
            reply = self._receive(25)
            if "input_error" in reply:
                raise ForecastInputError(reply["input_error"])
            if "inference_error" in reply:
                raise WorkerUnavailable(reply["inference_error"])
            if "result" not in reply:
                raise WorkerUnavailable("Forecast worker returned an incomplete response.")
            return reply["result"]
        except (OSError, WorkerUnavailable) as exc:
            self._stop(force=True)
            if isinstance(exc, WorkerUnavailable):
                raise
            raise WorkerUnavailable("Forecast worker could not be started or reached.") from exc
        finally:
            self.guard.release()

    @staticmethod
    def _kill_tree(process):
        # Windows venv launchers can own a child interpreter with the pipe handles.
        taskkill = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32/taskkill.exe"
        try:
            subprocess.run([str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=subprocess.CREATE_NO_WINDOW, timeout=4, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if process.poll() is None:
            process.kill()

    def _stop(self, force=False):
        process = self.process
        if process is None:
            return
        try:
            if force and process.poll() is None:
                self._kill_tree(process)
            process.stdin.close()
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self._kill_tree(process)
            process.wait(timeout=3)
        finally:
            if process.poll() is not None:
                process.stdout.close()
                self.process = None
                self.stations = ()

    def close(self):
        if self.modern is not None:
            self.modern.close()
        with self.guard:
            self._stop()
