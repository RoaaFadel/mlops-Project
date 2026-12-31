from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import logging
import time
from typing import Any
import uuid

logger = logging.getLogger("ai381.tracing")


@dataclass
class SpanRecord:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    stage: str
    name: str
    status: str
    duration_ms: float
    timestamp: str
    metadata: dict[str, Any]


def new_trace_id() -> str:
    return uuid.uuid4().hex


@contextmanager
def trace_span(
    trace_id: str,
    stage: str,
    name: str,
    parent_span_id: str | None = None,
    metadata: dict[str, Any] | None = None,
):
    span_id = uuid.uuid4().hex[:16]
    start = time.perf_counter()
    status = "ok"
    safe_meta = dict(metadata or {})
    try:
        yield span_id
    except Exception as exc:
        status = "error"
        safe_meta["error_type"] = type(exc).__name__
        raise
    finally:
        duration_ms = round((time.perf_counter() - start) * 1000, 3)
        record = SpanRecord(
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
            stage=stage,
            name=name,
            status=status,
            duration_ms=duration_ms,
            timestamp=datetime.now(timezone.utc).isoformat(),
            metadata=safe_meta,
        )
        logger.info(json.dumps(asdict(record), ensure_ascii=False))
