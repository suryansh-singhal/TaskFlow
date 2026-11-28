"""Development-only helpers. Mounted only when ENVIRONMENT=development."""

from fastapi import APIRouter

from app.services.email import OUTBOX

router = APIRouter(prefix="/dev", tags=["dev"])


@router.get("/outbox")
def outbox():
    """Emails 'sent' by this process (reset links, invitations)."""
    return list(OUTBOX)
