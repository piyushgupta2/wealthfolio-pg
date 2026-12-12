from datetime import datetime

from .models import ApiModel


class JobStatus(ApiModel):
    state: str
    updated_at: datetime | None = None
    completed: int = 0
    failed: int = 0
    sources: dict[str, int] = {}


class DispatchReceipt(ApiModel):
    status_url: str
