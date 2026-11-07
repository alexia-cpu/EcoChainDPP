"""Límite de intentos (ventana deslizante de 60 s) para /auth/login.

En memoria del proceso: suficiente para el prototipo (una réplica). Con varias réplicas
cada una contaría por separado; entonces habría que moverlo a Redis o a la BD.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit: int, window: float = 60.0):
        self.limit, self.window = limit, window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, *keys: str) -> int:
        """Registra un intento para cada clave. Devuelve 0 si se permite, o los segundos
        que hay que esperar si alguna clave ha superado el límite."""
        now = time.monotonic()
        wait = 0.0
        with self._lock:
            for key in keys:
                q = self._hits[key]
                while q and q[0] <= now - self.window:
                    q.popleft()
                if len(q) >= self.limit:
                    wait = max(wait, q[0] + self.window - now)
            if wait:
                return max(1, int(wait + 0.999))
            for key in keys:
                self._hits[key].append(now)
        return 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
