"""HTTP integration tests for the FLOOD Simulation Studio application."""

from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import main as web


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def locate_engine() -> Path:
    configured = os.environ.get("FLOOD_SIMULATOR_BIN")
    candidates = [Path(configured)] if configured else []
    candidates.extend(
        [
            REPOSITORY_ROOT / "build" / "flood_simulator",
            REPOSITORY_ROOT / "build" / "flood_simulator.exe",
            REPOSITORY_ROOT / "build" / "Release" / "flood_simulator.exe",
            REPOSITORY_ROOT / "build" / "Release" / "flood_simulator",
        ]
    )
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.is_file():
            return resolved
    raise RuntimeError("Build flood_simulator before running the web integration tests.")


class FloodWebApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory(prefix="flood-web-test-")
        self.original_data_dir = web.DATA_DIR
        web.DATA_DIR = Path(self.temp_dir.name) / "runs"
        self.engine = locate_engine()
        self.client = TestClient(web.app)

    def tearDown(self) -> None:
        self.client.close()
        web.DATA_DIR = self.original_data_dir
        self.temp_dir.cleanup()

    def post_simulation(self, dem: bytes, filename: str = "terrain.csv"):
        return self.client.post(
            "/api/v1/simulations",
            files={"file": (filename, dem, "text/csv")},
            data={
                "rainfall_mm_per_hour": "10",
                "duration_hours": "0.001",
                "time_step_seconds": "2",
                "cell_size_m": "10",
                "infiltration_mm_per_hour": "0",
                "routing_rate_per_second": "0",
                "edge_drainage_rate_per_second": "0",
                "flood_depth_threshold_m": "0.000001",
                "output_interval_steps": "10",
            },
        )

    def test_health_dashboard_and_security_headers(self) -> None:
        health = self.client.get("/healthz")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")
        self.assertEqual(health.json()["engine"], "available")

        dashboard = self.client.get("/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn("FLOOD", dashboard.text)
        self.assertIn("simulation-form", dashboard.text)
        self.assertIn("Content-Security-Policy", dashboard.headers)
        self.assertEqual(dashboard.headers["X-Frame-Options"], "DENY")

        assets = self.client.get("/assets/app.js")
        self.assertEqual(assets.status_code, 200)
        self.assertIn("/api/v1/simulations", assets.text)

        rejected_host = self.client.get("/", headers={"Host": "untrusted.example"})
        self.assertEqual(rejected_host.status_code, 400)

        openapi = self.client.get("/openapi.json")
        self.assertEqual(openapi.status_code, 200)
        security_schemes = openapi.json()["components"]["securitySchemes"]
        self.assertTrue(any("apiKey" in scheme.get("type", "") for scheme in security_schemes.values()))

    def test_limits_endpoint_and_optional_api_key(self) -> None:
        limits = self.client.get("/api/v1/limits")
        self.assertEqual(limits.status_code, 200)
        self.assertEqual(limits.json()["maximum_cells"], 1_000_000)
        self.assertFalse(limits.json()["api_key_required"])

        with patch.dict(os.environ, {"FLOOD_API_KEY": "test-web-secret"}):
            denied = self.client.get("/api/v1/limits")
            self.assertEqual(denied.status_code, 401)
            accepted = self.client.get(
                "/api/v1/limits",
                headers={"X-API-Key": "test-web-secret"},
            )
            self.assertEqual(accepted.status_code, 200)
            self.assertTrue(accepted.json()["api_key_required"])

    def test_valid_simulation_persists_manifest_and_downloadable_artifacts(self) -> None:
        response = self.post_simulation(b"0,1\n2,3\n")
        self.assertEqual(response.status_code, 200, response.text)
        manifest = response.json()
        run_id = manifest["run_id"]

        self.assertEqual(manifest["status"], "completed")
        self.assertEqual(manifest["grid"], {"rows": 2, "columns": 2, "cell_size_m": 10.0})
        self.assertEqual(manifest["summary"]["steps"], 2)
        self.assertEqual(manifest["depth_preview"]["rows"], 2)
        self.assertEqual(manifest["depth_preview"]["columns"], 2)
        self.assertAlmostEqual(manifest["summary"]["duration_seconds"], 3.6, places=10)
        self.assertAlmostEqual(
            manifest["summary"]["mass_balance"]["error_m3"], 0.0, places=8
        )

        persisted = self.client.get(f"/api/v1/simulations/{run_id}")
        self.assertEqual(persisted.status_code, 200)
        self.assertEqual(persisted.json()["run_id"], run_id)

        depth = self.client.get(f"/api/v1/simulations/{run_id}/artifacts/depth_final.csv")
        self.assertEqual(depth.status_code, 200)
        self.assertIn("text/csv", depth.headers["content-type"])
        self.assertEqual(len(depth.text.strip().splitlines()), 2)

        summary = self.client.get(f"/api/v1/simulations/{run_id}/artifacts/summary.json")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json()["model_version"], manifest["model_version"])

        rejected = self.client.get(
            f"/api/v1/simulations/{run_id}/artifacts/../../manifest.json"
        )
        self.assertIn(rejected.status_code, (404, 422))

    def test_bad_dem_and_unsupported_file_are_rejected_before_engine(self) -> None:
        ragged = self.post_simulation(b"0,1\n2\n")
        self.assertEqual(ragged.status_code, 422)
        self.assertIn("expected 2", ragged.json()["detail"])

        unsupported = self.post_simulation(b"0,1\n", "terrain.txt")
        self.assertEqual(unsupported.status_code, 415)

        no_data = self.post_simulation(b"\n  \n")
        self.assertEqual(no_data.status_code, 422)

    def test_work_budget_is_enforced_before_engine_execution(self) -> None:
        grid = ("0,0,0,0,0,0,0,0,0,0\n" * 10).encode("utf-8")
        response = self.client.post(
            "/api/v1/simulations",
            files={"file": ("workload.csv", grid, "text/csv")},
            data={
                "duration_hours": "10",
                "time_step_seconds": "0.06",
                "output_interval_steps": "1000000",
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("50,000,000 cell-step", response.json()["detail"])

        invalid_step = self.client.post(
            "/api/v1/simulations",
            files={"file": ("tiny-step.csv", b"0\n", "text/csv")},
            data={"duration_hours": "1", "time_step_seconds": "1e-320"},
        )
        self.assertEqual(invalid_step.status_code, 422)
        self.assertIn("1,000,000 steps", invalid_step.json()["detail"])

    def test_dashboard_time_series_is_bounded_and_preserves_endpoints(self) -> None:
        original = [
            {"elapsed_seconds": float(index), "stored_water_m3": float(index)}
            for index in range(2_500)
        ]
        summary, source_count, displayed_count = web.dashboard_time_series(
            {"time_series": original, "summary_schema_version": 1}
        )
        self.assertEqual(source_count, 2_500)
        self.assertLessEqual(displayed_count, web.MAX_DASHBOARD_TIME_SERIES_POINTS)
        self.assertEqual(summary["time_series"][0]["elapsed_seconds"], 0.0)
        self.assertEqual(summary["time_series"][-1]["elapsed_seconds"], 2_499.0)
        self.assertEqual(len(original), 2_500)
        self.assertEqual(summary["summary_schema_version"], 1)

    def test_nonexistent_runs_and_artifacts_return_not_found(self) -> None:
        missing = self.client.get("/api/v1/simulations/" + ("a" * 32))
        self.assertEqual(missing.status_code, 404)
        unknown_artifact = self.client.get(
            "/api/v1/simulations/" + ("a" * 32) + "/artifacts/../../etc/passwd"
        )
        self.assertIn(unknown_artifact.status_code, (404, 422))


if __name__ == "__main__":
    unittest.main(verbosity=2)
