"""Development-friendly email: messages are logged and written to an outbox
folder instead of being sent over SMTP. Swap `deliver` for an SMTP/SES client
in production without touching callers."""

import uuid
from collections import deque
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)

# In-process ring buffer used by tests and the dev-only outbox endpoint.
OUTBOX: deque[dict] = deque(maxlen=100)


def deliver(to: str, subject: str, body: str) -> None:
    s = get_settings()
    message = {
        "id": uuid.uuid4().hex,
        "to": to,
        "subject": subject,
        "body": body,
        "sent_at": datetime.now(UTC).isoformat(),
    }
    OUTBOX.append(message)
    log.info("email_sent", to=to, subject=subject, body=body)
    try:
        out = Path(s.email_outbox_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{message['sent_at'][:19].replace(':', '-')}_{message['id'][:8]}.txt").write_text(
            f"To: {to}\nSubject: {subject}\n\n{body}\n", encoding="utf-8"
        )
    except OSError:
        log.warning("email_outbox_write_failed")
