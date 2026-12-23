"""Run an installation as a list of steps that can be cancelled and retried."""

import asyncio
import os
import signal
import time
import uuid

LOG_LINES = 600


class StepError(Exception):
    pass


class Job:
    def __init__(self, steps, secrets=()):
        """steps is a list of (id, title, coroutine function taking the job)."""
        self.id = uuid.uuid4().hex
        self.status = "running"
        self.logs = []
        self.result = {}
        self._plan = steps
        self._secrets = [s for s in secrets if s]
        self.steps = [{"id": i, "title": t, "state": "waiting"} for i, t, _ in steps]
        self.task = None
        self.started = time.time()
        self.finished = None
        self.locked = False

    def log(self, text):
        for secret in self._secrets:
            text = text.replace(secret, "••••")
        self.logs.append(text)
        del self.logs[:-LOG_LINES]

    def snapshot(self):
        done = sum(s["state"] == "done" for s in self.steps)
        return {"id": self.id, "status": self.status, "steps": self.steps, "logs": self.logs,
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
                # Progress bars redraw with "\r", so both characters end a line.
                *lines, pending = (pending + chunk).replace(b"\r", b"\n").split(b"\n")
                for line in lines:
                    if line.strip():
                        self.log(line.decode(errors="replace"))
            if pending.strip():
                self.log(pending.decode(errors="replace"))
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
            self.log(f"== {title}")
            try:
                await action(self)
            except asyncio.CancelledError:
                raise
            except Exception as error:  # any failure must leave the job retryable
                step["state"] = "failed"
                self.status, self.finished = "failed", time.time()
                self.result["error"] = str(error) or type(error).__name__
                self.log(self.result["error"])
                return
            step["state"] = "done"
        self.status, self.finished = "done", time.time()
        self.log("Finished.")

    def cancel(self):
        if self.status != "running" or self.locked:
            return
        self.task.cancel()
        self.status, self.finished = "cancelled", time.time()
        for step in self.steps:
            if step["state"] == "running":
                step["state"] = "failed"
        self.log("Cancelled.")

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
