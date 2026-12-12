from typing import Literal

from pydantic import BaseModel

DatabaseStatus = Literal["ok", "not_configured", "error"]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    environment: str
    database: DatabaseStatus
