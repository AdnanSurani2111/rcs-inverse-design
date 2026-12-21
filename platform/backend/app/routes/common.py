"""Shared helpers for the route modules."""
from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd
from fastapi import HTTPException

from ..core.session import Session, get_session


def sess(sid: str) -> Session:
    try:
        return get_session(sid)
    except KeyError:
        raise HTTPException(status_code=404,
                            detail="Your session has expired (the server was restarted). Reload the page to start a new one.")


def require(cond: bool, msg: str, code: int = 409) -> None:
    if not cond:
        raise HTTPException(status_code=code, detail=msg)


def clean_json(obj: Any) -> Any:
    """Make numpy / pandas values JSON-safe (NaN -> None)."""
    return json.loads(json.dumps(obj, default=_default, allow_nan=True).replace("NaN", "null")
                      .replace("-Infinity", "null").replace("Infinity", "null"))


def _default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (pd.Timestamp,)):
        return o.isoformat()
    return str(o)
