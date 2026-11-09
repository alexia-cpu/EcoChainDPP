"""Cursor de los listados: (created_at, id) del último elemento de la página anterior, en base64."""
from __future__ import annotations

import base64
import json
from datetime import datetime
from uuid import UUID

from .errors import ApiError


def encode_cursor(created_at: datetime, item_id: str) -> str:
    raw = json.dumps([created_at.isoformat(), item_id])
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> tuple[str, str]:
    try:
        created_at, item_id = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        return datetime.fromisoformat(created_at).isoformat(), str(UUID(item_id))
    except (ValueError, TypeError):  # incluye base64 y JSON malformados
        raise ApiError(422, "Datos inválidos", "cursor no válido") from None
