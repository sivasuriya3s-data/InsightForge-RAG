"""Admission control for agent runs.

Ollama serves one request at a time. If every question is accepted, abandoned or concurrent
questions queue behind each other and a trivial call can wait many minutes. Refusing early with a
clear message is better than a silent queue.
"""

import threading


class RunLimiter:
    def __init__(self, slots: int):
        if slots < 1:
            raise ValueError("slots must be at least 1")
        self._free = slots
        self._lock = threading.Lock()

    def try_acquire(self) -> bool:
        with self._lock:
            if self._free <= 0:
                return False
            self._free -= 1
            return True

    def release(self) -> None:
        with self._lock:
            self._free += 1

    @property
    def free(self) -> int:
        with self._lock:
            return self._free
