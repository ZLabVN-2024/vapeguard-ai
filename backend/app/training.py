from __future__ import annotations

import asyncio
import sys
from collections import deque
from pathlib import Path

from .config import PROJECT_ROOT


class TrainingManager:
    def __init__(self) -> None:
        self.process: asyncio.subprocess.Process | None = None
        self.logs: deque[str] = deque(maxlen=300)
        self.return_code: int | None = None
        self._task: asyncio.Task | None = None

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.returncode is None

    async def start(self, epochs: int = 30, batch: int = 16, model: str = "yolo11s.pt") -> None:
        if self.running:
            raise RuntimeError("Mot tien trinh train dang chay")
        command = [
            sys.executable,
            str(PROJECT_ROOT / "scripts/train.py"),
            "--epochs",
            str(epochs),
            "--batch",
            str(batch),
            "--model",
            model,
        ]
        self.logs.clear()
        self.return_code = None
        self.process = await asyncio.create_subprocess_exec(
            *command,
            cwd=PROJECT_ROOT,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        self._task = asyncio.create_task(self._read())

    async def _read(self) -> None:
        assert self.process and self.process.stdout
        while line := await self.process.stdout.readline():
            self.logs.append(line.decode("utf-8", errors="replace").rstrip())
        self.return_code = await self.process.wait()

    async def stop(self) -> None:
        if self.running and self.process:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), timeout=10)
            except asyncio.TimeoutError:
                self.process.kill()
                await self.process.wait()

    def status(self) -> dict:
        return {"running": self.running, "return_code": self.return_code, "logs": list(self.logs)}


training_manager = TrainingManager()

