"""Local model candidate and activation endpoints."""

import logging
import os
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, UploadFile

from backend.ml.history import MAX_BYTES, InvalidHistory, train_history
from backend.scripts.dry_run import forecast

router = APIRouter(prefix="/api", tags=["Forecast models"])
IST = ZoneInfo("Asia/Kolkata")
ROOT = Path(__file__).resolve().parents[3]
logger = logging.getLogger(__name__)
training = Lock()


def model_store():
    return Path(os.getenv("TIRUPATI_MODEL_STORE") or ROOT / ".model-runs").resolve()


def active_model(default):
    store = model_store()
    pointer = store / "active"
    if not pointer.is_file():
        return default
    try:
        version = UUID(pointer.read_text(encoding="utf-8").strip())
    except (OSError, ValueError) as error:
        raise HTTPException(503, "The active model pointer is invalid.") from error
    return store / str(version)


@router.post("/upload-csv", status_code=201)
def upload_history(file: UploadFile):
    version = str(uuid4())
    day = datetime.now(IST).date()
    store = model_store()
    content = file.file.read(MAX_BYTES + 1)
    if not training.acquire(blocking=False):
        raise HTTPException(409, "Another CSV is training. Try again when it finishes.")
    try:
        store.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=store) as temporary:
            candidate = Path(temporary) / "candidate"
            metrics = train_history(content, day, candidate, version)
            preview_rows = forecast(day, candidate)["rows"]
            if len(preview_rows) != 120:
                raise ValueError("Candidate produced an incomplete forecast.")
            candidate.rename(store / version)
    except InvalidHistory as error:
        raise HTTPException(422, error.detail) from error
    except Exception as error:
        logger.exception("Candidate training failed")
        raise HTTPException(500, "Training failed. The active model is unchanged.") from error
    finally:
        training.release()
    preview = {}
    for row in preview_rows:
        tier = preview.setdefault(row["tier"], {"room_nights": 0, "capacity": 0})
        tier["room_nights"] += row["forecast_rooms"]
        tier["capacity"] += row["capacity"]
    return {"version": version, "metrics": metrics, "forecast_preview": preview, "status": "candidate"}


@router.post("/model-runs/{version}/activate")
def activate_history(version: UUID):
    store = model_store()
    candidate = store / str(version)
    if not all((candidate / name).is_file() for name in ("model.json", "metrics.json")):
        raise HTTPException(404, "Model candidate not found.")
    try:
        forecast(datetime.now(IST).date(), candidate)
        with TemporaryDirectory(dir=store) as temporary:
            pointer = Path(temporary) / "active"
            pointer.write_text(str(version), encoding="utf-8")
            os.replace(pointer, store / "active")
    except Exception as error:
        logger.exception("Candidate activation failed")
        raise HTTPException(500, "Activation failed. The prior model is unchanged.") from error
    return {"version": str(version), "status": "active"}
