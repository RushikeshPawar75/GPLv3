"""Run an installation as a list of steps that can be cancelled and retried."""

import asyncio
import os
import re
import signal
import time
import uuid

LOG_LINES = 600
HISTORY_LINES = 20000


class StepError(Exception):
    pass


class Job:
    def __init__(self, steps, secrets=(), on_finish=None):
        """steps is a list of (id, title, coroutine function taking the job)."""
        self.id = uuid.uuid4().hex
        self.status = "running"
        self.logs = []  # a line ending in "\r" is a progress line that the next output replaces
        self.full_logs = []
        self.total = 0  # lines ever added, so the screen knows which ones are new
        self.on_finish = on_finish
        self.result = {}
        self._plan = steps
        self._secrets = [s for s in secrets if s]
        self.steps = [{"id": i, "title": t, "state": "waiting"} for i, t, _ in steps]
        self.task = None
        self.started = time.time()
        self.finished = None
        self.locked = False

    def log(self, text):
        """Add a message of our own. A progress line before it is kept."""
        for buffer in (self.logs, self.full_logs):
            if buffer and buffer[-1].endswith("\r"):
                buffer[-1] = buffer[-1][:-1]
        self._add(text)

    def output(self, text):
        """Add a line printed by a command, replacing a progress line before it."""
        if self.logs and self.logs[-1].endswith("\r"):
            self.logs.pop()
            self.full_logs.pop()
            self.total -= 1
        self._add(text)

    def _add(self, text):
        for secret in self._secrets:
            text = text.replace(secret, "••••")
        self.total += 1
        for buffer, limit in ((self.logs, LOG_LINES), (self.full_logs, HISTORY_LINES)):
            buffer.append(text)
            del buffer[:-limit]

    def _finish(self, status):
        self.status, self.finished = status, time.time()
        if self.on_finish:
            self.on_finish(self)

    def snapshot(self):
        done = sum(s["state"] == "done" for s in self.steps)
        steps = [{"id": s["id"], "title": s["title"], "state": s["state"],
                  "seconds": int((s.get("finished") or time.time()) - s["started"]) if "started" in s else None}
                 for s in self.steps]
        return {"id": self.id, "status": self.status, "steps": steps, "logs": self.logs, "total": self.total,
                "progress": round(100 * done / len(self.steps)), "result": self.result,
                "locked": self.locked, "elapsed": int((self.finished or time.time()) - self.started)}

    async def run(self, argv, cwd=None, env=None, stdin=None):
        """Run a command, copying its output to the log. Cancelling stops everything it started."""
        process = await asyncio.create_subprocess_exec(
            *argv, cwd=cwd, env=env, stdin=asyncio.subprocess.DEVNULL if stdin is None else asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, start_new_session=True)
        try:
            if stdin is not None:
                process.stdin.write(stdin.encode())
                process.stdin.close()
            pending = b""
            while chunk := await process.stdout.read(4096):
                data = pending + chunk
                # A "\r" at the very end may be the first half of "\r\n".
                held = b"\r" if data.endswith(b"\r") else b""
                *parts, pending = re.split(rb"(\r\n|\n|\r)", data[:len(data) - len(held)])
                pending += held
                for line, end in zip(parts[::2], parts[1::2]):
                    if line.strip():
                        self.output(line.decode(errors="replace") + ("\r" if end == b"\r" else ""))
            if pending.strip():
                self.output(pending.rstrip(b"\r").decode(errors="replace"))
            code = await process.wait()
        except asyncio.CancelledError:
            stop_group(process.pid)
            raise
        if code:
            raise StepError(f"A command failed (exit code {code}). The details are below.")

    def start(self):
        self.status = "running"
        self.finished = None
        self.task = asyncio.create_task(self._run())

    async def _run(self):
        for step, (_, title, action) in zip(self.steps, self._plan):
            if step["state"] == "done":
                continue
            step["state"] = "running"
            step["started"] = time.time()
            step.pop("finished", None)
            self.log(f"== {title}")
            try:
                await action(self)
            except asyncio.CancelledError:
                raise
            except Exception as error:  # any failure must leave the job retryable
                step["state"], step["finished"] = "failed", time.time()
                self.result["error"] = str(error) or type(error).__name__
                self.log(self.result["error"])
                self._finish("failed")
                return
            step["state"], step["finished"] = "done", time.time()
        self.log("Finished.")
        self._finish("done")

    def cancel(self):
        if self.status != "running" or self.locked:
            return
        self.task.cancel()
        for step in self.steps:
            if step["state"] == "running":
                step["state"], step["finished"] = "failed", time.time()
        self.log("Cancelled.")
        self._finish("cancelled")

    def retry(self):
        if self.status not in ("failed", "cancelled"):
            return
        self.result.pop("error", None)
        for step in self.steps:
            if step["state"] == "failed":
                step["state"] = "waiting"
        self.start()


def stop_group(pid):
    """Stop a process we started, together with its children."""
    try:
        os.killpg(pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
