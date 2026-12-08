from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.core.config import settings


def dispatch_email(
    to_email: str,
    subject: str,
    template: str,
    payload: dict[str, Any],
) -> Path | None:
    """
    Dispatch transactional email.
    In local_outbox mode (default for dev/testing), writes a deterministic JSON file
    under backend/.local_outbox/ and never exposes secret tokens over HTTP responses.
    """
    if settings.EMAIL_PROVIDER == "local_outbox":
        outbox_dir = settings.outbox_root
        outbox_dir.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc)
        safe_email = to_email.replace("@", "_at_").replace("/", "_").replace("\\", "_")
        filename = f"{now.strftime('%Y%m%dT%H%M%SZ')}_{template}_{safe_email}_{uuid4().hex[:8]}.json"
        file_path = outbox_dir / filename
        record = {
            "id": str(uuid4()),
            "to": to_email,
            "subject": subject,
            "template": template,
            "payload": payload,
            "created_at": now.isoformat(),
        }
        file_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        return file_path
    return None
