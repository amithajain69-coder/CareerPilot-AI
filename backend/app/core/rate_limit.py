import asyncio
from collections import OrderedDict, deque
from math import ceil
from time import monotonic

from fastapi import HTTPException, Request


class InMemoryRateLimiter:
    def __init__(self, max_clients: int = 10_000) -> None:
        self._attempts: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()
        self._lock = asyncio.Lock()
        self._max_clients = max_clients

    async def enforce(
        self,
        request: Request,
        *,
        action: str,
        limit: int,
        window_seconds: int,
    ) -> None:
        client_host = request.client.host if request.client is not None else "unknown"
        key = (action, client_host)
        now = monotonic()
        async with self._lock:
            attempts = self._attempts.get(key)
            if attempts is None:
                attempts = deque()
                self._attempts[key] = attempts
            else:
                while attempts and attempts[0] <= now - window_seconds:
                    attempts.popleft()

            if len(attempts) >= limit:
                retry_after = max(1, ceil(attempts[0] + window_seconds - now))
                self._attempts.move_to_end(key)
                raise HTTPException(
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                )

            attempts.append(now)
            self._attempts.move_to_end(key)
            if len(self._attempts) > self._max_clients:
                self._attempts.popitem(last=False)
