import asyncio
import os
import re
import tempfile
from pathlib import Path

STORAGE_KEY_PATTERN = re.compile(r"[0-9a-f]{32}\.(?:pdf|docx)\Z")


class LocalResumeStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    async def save(self, storage_key: str, content: bytes) -> None:
        await asyncio.to_thread(self._save, storage_key, content)

    async def read(self, storage_key: str) -> bytes:
        return await asyncio.to_thread(self._path_for(storage_key).read_bytes)

    async def delete(self, storage_key: str) -> None:
        await asyncio.to_thread(self._path_for(storage_key).unlink)

    def _path_for(self, storage_key: str) -> Path:
        if STORAGE_KEY_PATTERN.fullmatch(storage_key) is None:
            raise ValueError("Invalid resume storage key")
        return self._root / storage_key

    def _save(self, storage_key: str, content: bytes) -> None:
        destination = self._path_for(storage_key)
        self._root.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".resume-upload-",
            dir=self._root,
        )
        try:
            with os.fdopen(descriptor, "wb") as temporary_file:
                temporary_file.write(content)
            os.replace(temporary_name, destination)
        finally:
            temporary_path = Path(temporary_name)
            if temporary_path.exists():
                temporary_path.unlink()
