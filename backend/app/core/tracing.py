"""
LangSmith Tracing Helpers

Fail-safe wrappers around langsmith's `trace` context manager used to
instrument the AI chat pipeline. Tracing is enabled via environment
variables (LANGSMITH_TRACING, LANGSMITH_API_KEY, LANGSMITH_PROJECT,
LANGSMITH_ENDPOINT) and every helper degrades to a no-op when disabled
or when langsmith is unavailable - chat never breaks because of tracing.
"""

import os
import sys
import logging
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

_tracing_enabled = False
_trace_fn = None


def _configure() -> None:
    """
    Export LangSmith settings into the process environment (pydantic
    reads .env without exporting it) and decide whether tracing is on.
    """
    global _tracing_enabled, _trace_fn

    if not settings.LANGSMITH_TRACING:
        return

    try:
        from langsmith.run_helpers import trace as _trace
    except Exception as e:
        logger.warning(f"[TRACING] langsmith not installed, tracing disabled: {e}")
        return

    # langsmith reads these directly from the environment
    os.environ.setdefault("LANGSMITH_TRACING", "true")
    if settings.LANGSMITH_API_KEY:
        os.environ.setdefault("LANGSMITH_API_KEY", settings.LANGSMITH_API_KEY)
    if settings.LANGSMITH_PROJECT:
        os.environ.setdefault("LANGSMITH_PROJECT", settings.LANGSMITH_PROJECT)
    if settings.LANGSMITH_ENDPOINT:
        os.environ.setdefault("LANGSMITH_ENDPOINT", settings.LANGSMITH_ENDPOINT)

    _trace_fn = _trace
    _tracing_enabled = True
    logger.info(
        f"[TRACING] LangSmith tracing enabled "
        f"(project={settings.LANGSMITH_PROJECT})"
    )


class _NullRun:
    """No-op stand-in for a langsmith RunTree when tracing is off."""

    outputs: Any = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@contextmanager
def traced_step(
    name: str,
    *,
    inputs: Optional[Dict[str, Any]] = None,
    run_type: str = "chain",
    metadata: Optional[Dict[str, Any]] = None,
) -> Iterator[Any]:
    """
    Open a LangSmith span. Yields a RunTree whose `.outputs` may be set
    inside the block; yields a no-op object when tracing is disabled.

    Errors inside the wrapped block always propagate - only tracing
    infrastructure failures are swallowed.
    """
    if not _tracing_enabled or _trace_fn is None:
        yield _NullRun()
        return

    try:
        cm = _trace_fn(
            name=name,
            run_type=run_type,
            inputs=inputs or {},
            metadata=metadata or {},
            project_name=settings.LANGSMITH_PROJECT or None,
        )
        run = cm.__enter__()
    except Exception as e:
        logger.debug(f"[TRACING] Failed to open span '{name}': {e}")
        yield _NullRun()
        return

    body_exc = None
    try:
        yield run
    except BaseException as e:  # propagate caller errors unchanged
        body_exc = e
        raise
    finally:
        try:
            if body_exc is None:
                cm.__exit__(None, None, None)
            else:
                cm.__exit__(type(body_exc), body_exc, body_exc.__traceback__)
        except Exception as e:
            logger.debug(f"[TRACING] Failed to close span '{name}': {e}")


# Configure once at import time (settings are already loaded)
_configure()
