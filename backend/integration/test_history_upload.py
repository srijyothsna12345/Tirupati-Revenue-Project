import os
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.ml.history import InvalidHistory, read_history

SAMPLE = Path(__file__).resolve().parents[2] / "fixtures" / "history.csv"
HEADER = b"date,room_type,occupancy,price\n"


class HistoryUploadTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {"TIRUPATI_MODEL_STORE": self.directory.name,
                                "SUPABASE_URL": "", "SUPABASE_SERVICE_ROLE_KEY": ""}).start()
        self.client = TestClient(app, base_url="http://127.0.0.1:5173")

    def upload(self, content, **options):
        return self.client.post("/api/upload-csv", files={"file": ("history.csv", content, "text/csv")}, **options)

    def test_strict_validation_reports_line_numbers_and_tier_coverage(self):
        invalid = HEADER + (b"2025-01-01,Deluxe,40,4200\n2025-01-01,Deluxe,40,4200\n"
                            b"2025-01-02,Standard,NaN,2800\n2025-01-02,Standard,40,inf\n"
                            b"2027-01-01,Standard,40,2800\n")
        with self.assertRaises(InvalidHistory) as raised:
            read_history(invalid, date(2026, 12, 30))
        self.assertEqual([row["row"] for row in raised.exception.detail["errors"]], [3, 4, 5, 6])
        insufficient = self.upload(HEADER + b"2025-01-01,Deluxe,40,4200\n")
        self.assertEqual(insufficient.status_code, 422)
        self.assertEqual(insufficient.json()["detail"]["coverage"]["Deluxe"]["days"], 1)
        self.assertEqual(self.upload(b"date,type,occupancy,price\n").status_code, 422)
        self.assertEqual(self.upload(b"\xff").status_code, 422)

    def test_only_same_origin_bounded_multipart_is_accepted(self):
        self.assertEqual(self.upload(HEADER, headers={"Origin": "https://elsewhere.example"}).status_code, 403)
        self.assertEqual(self.client.post("/api/upload-csv", json={"file": "history.csv"}).status_code, 415)
        self.assertEqual(self.upload(b"x" * (3 * 1024 * 1024)).status_code, 413)
        self.assertEqual(self.client.post(f"/api/model-runs/{uuid4()}/activate").status_code, 404)

    def test_candidate_preview_requires_explicit_activation_and_failure_preserves_it(self):
        baseline = self.client.get("/api/pricing").json()
        response = self.upload(SAMPLE.read_bytes())
        self.assertEqual(response.status_code, 201, response.text)
        candidate = response.json()
        self.assertEqual(candidate["status"], "candidate")
        self.assertEqual(len(candidate["forecast_preview"]), 4)
        self.assertEqual(candidate["metrics"]["coverage"]["Standard"]["days"], 730)
        self.assertNotIn("booked", candidate["metrics"]["features"])
        self.assertEqual(self.client.get("/api/health").json()["model_version"], baseline["model_version"])

        activation = self.client.post(f"/api/model-runs/{candidate['version']}/activate")
        self.assertEqual(activation.status_code, 200, activation.text)
        active = self.client.get("/api/pricing").json()
        self.assertEqual(active["model_version"], candidate["version"])
        self.assertEqual(len(active["rows"]), 120)
        self.assertEqual([row["live_rate"] for row in active["rows"]],
                         [row["live_rate"] for row in baseline["rows"]])
        store = Path(self.directory.name)
        files_before = {path.relative_to(store): path.read_bytes()
                        for path in store.rglob("*") if path.is_file()}
        entries_before = set(store.iterdir())
        with patch("backend.ml.history.XGBRegressor.fit", side_effect=RuntimeError("test failure")) as fit, \
             patch("backend.app.routes.models.logger"):
            failure = self.upload(SAMPLE.read_bytes())
        fit.assert_called_once()
        self.assertEqual(failure.status_code, 500)
        self.assertEqual(failure.json()["detail"], "Training failed. The active model is unchanged.")
        self.assertEqual(set(store.iterdir()), entries_before)
        self.assertEqual({path.relative_to(store): path.read_bytes()
                          for path in store.rglob("*") if path.is_file()}, files_before)
        self.assertEqual(self.client.get("/api/pricing").json(), active)

        retry = self.upload(SAMPLE.read_bytes())
        self.assertEqual(retry.status_code, 201, retry.text)
        self.assertNotEqual(retry.json()["version"], candidate["version"])
        self.assertEqual(self.client.get("/api/health").json()["model_version"], candidate["version"])
