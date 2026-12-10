"""What the gateway needs from a channel. Adapters implement this and hold no business logic."""
from __future__ import annotations

from typing import Protocol


class Channel(Protocol):
    def send_text(self, to: str, text: str) -> None: ...

    def send_document(self, to: str, filename: str, data: bytes, caption: str = "") -> None: ...
