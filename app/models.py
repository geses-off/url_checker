from pydantic import Field, BaseModel
from typing import Optional

class CheckResult(BaseModel):
    url: str
    ip: str | None = None
    port_open: bool = False
    status_code: int | None = None
    latency_ms: float = 0.0
    status_label: str 
    detail: str

class CheckRequest(BaseModel):
    urls: list[str]
    timeout: float = 10.0
