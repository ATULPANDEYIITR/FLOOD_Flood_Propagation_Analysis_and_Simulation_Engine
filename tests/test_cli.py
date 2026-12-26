"""Dependency-free integration tests for the flood simulator command line."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


parser = argparse.ArgumentParser()
parser.add_argument("--executable", required=True)
ARGS, REMAINDER = parser.parse_known_args()
EXECUTABLE = Path(ARGS.executable).resolve()


class FloodSimulatorCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory(prefix="flood-simulator-test-")
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def write_dem(self, content: str, name: str = "dem.csv") -> Path:
        path = self.root / name
        path.write_text(content, encoding="utf-8")
        return path

    def run_engine(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(EXECUTABLE), *arguments],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_help_and_version(self) -> None:
        help_result = self.run_engine("--help")
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertIn("--rainfall-mm-per-hour", help_result.stdout)
        self.assertIn("50,000,000 cell-step updates", help_result.stdout)
        version_result = self.run_engine("--version")
        self.assertEqual(version_result.returncode, 0, version_result.stderr)
        self.assertRegex(version_result.stdout.strip(), r"^flood_simulator \\d+\\.\\d+\\.\\d+$")

    def test_missing_dem_is_rejected(self) -> None:
        result = self.run_engine()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--dem is required", result.stderr)

    def test_rainfall_infiltration_and_mass_balance(self) -> None:
        dem = self.write_dem("10,10\n10,10\n")
        output = self.root / "results"
        result = self.run_engine(
            "--dem", str(dem),
            "--output-dir", str(output),
            "--rainfall-mm-per-hour", "10",
            "--duration-hours", "1",
            "--time-step-seconds", "60",
            "--cell-size-m", "10",
            "--infiltration-mm-per-hour", "5",
            "--routing-rate-per-second", "0",
            "--output-interval-steps", "20",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        with (output / "depth_final.csv").open(encoding="utf-8", newline="") as handle:
            depths = [[float(value) for value in row] for row in csv.reader(handle)]
        for row in depths:
            for depth in row:
                self.assertAlmostEqual(depth, 0.005, places=8)

        summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
        configuration = summary["configuration"]
        version_result = self.run_engine("--version")
        self.assertEqual(summary["model_version"], version_result.stdout.strip().split(" ", 1)[1])
        self.assertEqual(summary["summary_schema_version"], 1)
        self.assertEqual(summary["elevation_units"], "m")
        self.assertEqual(summary["volume_units"], "m^3")
        self.assertEqual(configuration["rainfall_mm_per_hour"], 10.0)
        self.assertEqual(configuration["time_step_seconds"], 60.0)
        self.assertEqual(configuration["routing_rate_per_second"], 0.0)
        self.assertEqual(configuration["output_interval_steps"], 20)
        balance = summary["mass_balance"]
        self.assertAlmostEqual(balance["precipitation_m3"], 4.0, places=8)
        self.assertAlmostEqual(balance["infiltration_m3"], 2.0, places=8)
        self.assertAlmostEqual(balance["stored_water_m3"], 2.0, places=8)
        self.assertAlmostEqual(balance["error_m3"], 0.0, places=8)
        self.assertEqual(summary["steps"], 60)
        self.assertEqual(len(summary["time_series"]), 4)
        self.assertTrue((output / "water_surface_final.csv").is_file())

    def test_surface_routing_conserves_water(self) -> None:
        dem = self.write_dem("10,0\n")
        output = self.root / "routing-results"
        result = self.run_engine(
            "--dem", str(dem),
            "--output-dir", str(output),
            "--rainfall-mm-per-hour", "10",
            "--duration-hours", "1",
            "--time-step-seconds", "60",
            "--cell-size-m", "10",
            "--routing-rate-per-second", "0.005",
            "--flood-depth-threshold-m", "0.001",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        with (output / "depth_final.csv").open(encoding="utf-8", newline="") as handle:
            depths = [float(value) for row in csv.reader(handle) for value in row]
        self.assertGreater(depths[1], depths[0])
        summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
        self.assertAlmostEqual(summary["mass_balance"]["precipitation_m3"], 2.0, places=8)
        self.assertAlmostEqual(summary["mass_balance"]["error_m3"], 0.0, places=8)
        self.assertEqual(summary["final_state"]["flooded_cells"], 1)

    def test_short_final_step_is_applied_and_recorded(self) -> None:
        dem = self.write_dem("0\\n")
        output = self.root / "partial-step-results"
        result = self.run_engine(
            "--dem", str(dem),
            "--output-dir", str(output),
            "--rainfall-mm-per-hour", "10",
            "--duration-hours", "0.001",
            "--time-step-seconds", "2",
            "--cell-size-m", "10",
            "--infiltration-mm-per-hour", "0",
            "--routing-rate-per-second", "0",
            "--output-interval-steps", "10",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        with (output / "depth_final.csv").open(encoding="utf-8", newline="") as handle:
            depth = float(next(csv.reader(handle))[0])
        summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))

        self.assertEqual(summary["steps"], 2)
        self.assertAlmostEqual(summary["duration_seconds"], 3.6, places=10)
        self.assertAlmostEqual(depth, 0.00001, places=10)
        self.assertEqual(len(summary["time_series"]), 2)
        self.assertAlmostEqual(summary["time_series"][-1]["elapsed_seconds"], 3.6, places=10)
        self.assertAlmostEqual(summary["mass_balance"]["precipitation_m3"], 0.001, places=10)
        self.assertAlmostEqual(summary["mass_balance"]["stored_water_m3"], 0.001, places=10)
        self.assertAlmostEqual(summary["mass_balance"]["error_m3"], 0.0, places=10)

    def test_open_edge_drainage_is_accounted_for(self) -> None:
        dem = self.write_dem("0\n")
        output = self.root / "drainage-results"
        result = self.run_engine(
            "--dem", str(dem),
            "--output-dir", str(output),
            "--rainfall-mm-per-hour", "10",
            "--duration-hours", "1",
            "--time-step-seconds", "60",
            "--cell-size-m", "10",
            "--edge-drainage-rate-per-second", "0.005",
            "--routing-rate-per-second", "0",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
        balance = summary["mass_balance"]
        self.assertGreater(balance["boundary_outflow_m3"], 0.0)
        self.assertAlmostEqual(balance["precipitation_m3"],
                               balance["boundary_outflow_m3"] + balance["stored_water_m3"],
                               places=8)

    def test_crlf_dem_is_supported_and_trailing_comma_is_rejected(self) -> None:
        valid_dem = self.write_dem("0,1\r\n2,3\r\n", "windows-lines.csv")
        valid = self.run_engine("--dem", str(valid_dem), "--output-dir", str(self.root / "crlf-output"))
        self.assertEqual(valid.returncode, 0, valid.stderr)

        malformed_dem = self.write_dem("0,1,\r\n", "trailing-comma.csv")
        malformed = self.run_engine("--dem", str(malformed_dem))
        self.assertNotEqual(malformed.returncode, 0)
        self.assertIn("trailing comma", malformed.stderr)

    def test_computation_and_time_series_limits_are_enforced(self) -> None:
        grid = "\n".join([",".join(["0"] * 10) for _ in range(10)]) + "\n"
        dem = self.write_dem(grid, "workload.csv")
        workload = self.run_engine(
            "--dem", str(dem), "--duration-hours", "10",
            "--time-step-seconds", "0.06", "--output-interval-steps", "1000000",
        )
        self.assertNotEqual(workload.returncode, 0)
        self.assertIn("50,000,000 cell-step computation budget", workload.stderr)

        one_cell = self.write_dem("0\n", "one-cell.csv")
        time_series = self.run_engine(
            "--dem", str(one_cell), "--duration-hours", "1",
            "--time-step-seconds", "0.0036", "--output-interval-steps", "4",
        )
        self.assertNotEqual(time_series.returncode, 0)
        self.assertIn("250,000 records", time_series.stderr)

    def test_invalid_and_ragged_inputs_are_rejected(self) -> None:
        valid_dem = self.write_dem("0,1\n2,3\n")
        bad_number = self.run_engine("--dem", str(valid_dem), "--rainfall-mm-per-hour", "nan")
        self.assertNotEqual(bad_number.returncode, 0)
        self.assertIn("finite numeric", bad_number.stderr)

        locale_decimal = self.run_engine(
            "--dem", str(valid_dem), "--rainfall-mm-per-hour", "12,5"
        )
        self.assertNotEqual(locale_decimal.returncode, 0)
        self.assertIn("finite numeric", locale_decimal.stderr)

        non_finite_dem = self.write_dem("nan\\n", "non-finite.csv")
        non_finite = self.run_engine("--dem", str(non_finite_dem))
        self.assertNotEqual(non_finite.returncode, 0)
        self.assertIn("elevation", non_finite.stderr)

        ragged_dem = self.write_dem("0,1\n2\n", "ragged.csv")
        ragged = self.run_engine("--dem", str(ragged_dem))
        self.assertNotEqual(ragged.returncode, 0)
        self.assertIn("inconsistent row width", ragged.stderr)

        empty_field_dem = self.write_dem("0,,1\n", "empty-field.csv")
        empty_field = self.run_engine("--dem", str(empty_field_dem))
        self.assertNotEqual(empty_field.returncode, 0)
        self.assertIn("empty elevation value", empty_field.stderr)

        invalid_range = self.run_engine(
            "--dem", str(valid_dem), "--rainfall-mm-per-hour", "1000001"
        )
        self.assertNotEqual(invalid_range.returncode, 0)
        self.assertIn("must not exceed 1,000,000", invalid_range.stderr)

        zero_interval = self.run_engine(
            "--dem", str(valid_dem), "--output-interval-steps", "0"
        )
        self.assertNotEqual(zero_interval.returncode, 0)
        self.assertIn("output interval must be at least one step", zero_interval.stderr)


if __name__ == "__main__":
    unittest.main(argv=[__file__], verbosity=2)
