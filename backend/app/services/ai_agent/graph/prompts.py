"""Runtime guidance shared by every AI Agent provider."""

from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def runtime_guidance() -> str:
    path = Path(__file__).resolve().parents[1] / "agent_akuntan.md"
    try:
        return path.read_text(encoding="utf-8").split("## Rujukan", 1)[0].strip()
    except FileNotFoundError as exc:
        raise RuntimeError(f"Panduan runtime AI Agent tidak tersedia: {path}") from exc
