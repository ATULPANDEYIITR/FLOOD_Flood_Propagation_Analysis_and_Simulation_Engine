"""HTTP application around the FLOOD C++ simulation engine.

The C++ executable remains the only implementation of the numerical model.
This module validates uploads, enforces workload limits, invokes the engine,
and serves immutable run artifacts from an application-owned data directory.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import re
import secrets
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = Path(__file__).resolve().parent
STATIC_ROOT = APP_ROOT / "static"
DATA_DIR = Path(os.environ.get("FLOOD_DATA_DIR", REPOSITORY_ROOT / "data")).expanduser().resolve()

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_CELLS = 1_000_000
MAX_STEPS = 1_000_000
MAX_CELL_STEPS = 50_000_000
MAX_TIME_SERIES_RECORDS = 250_000
MAX_PREVIEW_ROWS = 120
MAX_PREVIEW_COLUMNS = 120
MAX_DASHBOARD_TIME_SERIES_POINTS = 1_000
MAX_CONCURRENT_SIMULATIONS = 2
SIMULATION_TIMEOUT_SECONDS = 180
SEMAPHORE_WAIT_SECONDS = 5
RUN_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
ARTIFACTS = {
    "depth_final.csv": ("depth_final.csv", "text/csv"),
    "water_surface_final.csv": ("water_surface_final.csv", "text/csv"),
    "summary.json": ("summary.json", "application/json"),
}
SIMULATION_SEMAPHORE = asyncio.Semaphore(MAX_CONCURRENT_SIMULATIONS)
LOGGER = logging.getLogger("flood.web")


def project_version() -> str:
    """Read the project version from CMake instead of duplicating it."""
    cmake_file = REPOSITORY_ROOT / "CMakeLists.txt"
    try:
        text = cmake_file.read_text(encoding="utf-8")
    except OSError:
        return "unknown"
    match = re.search(r"project\([^)]*?VERSION\s+([0-9]+\.[0-9]+\.[0-9]+)", text, re.DOTALL)
    return match.group(1) if match else "unknown"


APP_VERSION = project_version()


def simulator_binary() -> Path | None:
    """Resolve the engine binary without accepting a request-controlled path."""
    configured = os.environ.get("FLOOD_SIMULATOR_BIN")
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured).expanduser())
    candidates.extend(
        [
            REPOSITORY_ROOT / "bin" / "flood_simulator",
            REPOSITORY_ROOT / "bin" / "flood_simulator.exe",
            REPOSITORY_ROOT / "build" / "flood_simulator",
            REPOSITORY_ROOT / "build" / "flood_simulator.exe",
            REPOSITORY_ROOT / "build" / "Release" / "flood_simulator.exe",
            REPOSITORY_ROOT / "build" / "Release" / "flood_simulator",
        ]
    )
    for candidate in candidates:
        resolved = candidate.expanduser().resolve()
        if resolved.is_file():
            return resolved
    return None


API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)


async def require_api_key(supplied: str | None = Depends(API_KEY_HEADER)) -> None:
    """Require a constant-time checked API key when one is configured."""
    expected = os.environ.get("FLOOD_API_KEY", "").strip()
    if not expected:
        return
    supplied = supplied or ""
    if not supplied or not secrets.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=401,
            detail="A valid X-API-Key header is required.",
            headers={"WWW-Authenticate": "ApiKey"},
        )


def validate_dem_csv(path: Path) -> tuple[int, int]:
    """Validate the same simple, unquoted CSV grammar accepted by the C++ core."""
    rows = 0
    columns: int | None = None
    cells = 0
    try:
        with path.open("r", encoding="utf-8", newline="") as source:
            for line_number, line in enumerate(source, start=1):
                if len(line) > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=422, detail=f"DEM line {line_number} is too long.")
                stripped = line.strip()
                if not stripped:
                    continue
                values = stripped.split(",")
                if columns is None:
                    columns = len(values)
                elif len(values) != columns:
                    raise HTTPException(
                        status_code=422,
                        detail=f"DEM row {line_number} has {len(values)} columns; expected {columns}.",
                    )
                if not values or any(not value.strip() for value in values):
                    raise HTTPException(
                        status_code=422,
                        detail=f"DEM contains an empty elevation at line {line_number}.",
                    )
                for column_number, raw_value in enumerate(values, start=1):
                    try:
                        elevation = float(raw_value.strip())
                    except ValueError as exc:
                        raise HTTPException(
                            status_code=422,
                            detail=f"DEM value at line {line_number}, column {column_number} is not numeric.",
                        ) from exc
                    if not math.isfinite(elevation) or abs(elevation) > 1_000_000:
                        raise HTTPException(
                            status_code=422,
                            detail=(
                                f"DEM value at line {line_number}, column {column_number} "
                                "must be finite and within +/-1,000,000 metres."
                            ),
                        )
                rows += 1
                cells += len(values)
                if cells > MAX_CELLS:
                    raise HTTPException(status_code=422, detail="DEM exceeds the 1,000,000-cell limit.")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="DEM must be UTF-8 text without a byte-order mark.") from exc
    except OSError as exc:
        raise HTTPException(status_code=400, detail="The uploaded DEM could not be read.") from exc

    if rows == 0 or columns is None or columns == 0:
        raise HTTPException(status_code=422, detail="DEM contains no elevation cells.")
    return rows, columns


def validate_workload(
    rows: int,
    columns: int,
    duration_hours: float,
    time_step_seconds: float,
    output_interval_steps: int,
) -> int:
    estimated_step_value = (duration_hours * 3600.0) / time_step_seconds
    if (
        not math.isfinite(estimated_step_value)
        or estimated_step_value <= 0
        or estimated_step_value > MAX_STEPS
    ):
        raise HTTPException(
            status_code=422,
            detail="Simulation exceeds 1,000,000 steps. Increase the time step or reduce duration.",
        )
    estimated_steps = math.ceil(estimated_step_value)
    output_records = math.ceil(estimated_steps / output_interval_steps) + 1
    if output_records > MAX_TIME_SERIES_RECORDS:
        raise HTTPException(
            status_code=422,
            detail="Requested time series exceeds 250,000 records. Increase the output interval.",
        )
    cell_steps = estimated_steps * rows * columns
    if cell_steps > MAX_CELL_STEPS:
        raise HTTPException(
            status_code=422,
            detail="Simulation exceeds the 50,000,000 cell-step work budget. Use a smaller grid or fewer steps.",
        )
    return estimated_steps


async def save_upload(upload: UploadFile, destination: Path) -> int:
    total = 0
    try:
        with destination.open("wb") as output:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"DEM upload exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB limit.",
                    )
                output.write(chunk)
    except HTTPException:
        destination.unlink(missing_ok=True)
        raise
    except OSError as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="Could not store the uploaded DEM.") from exc
    if total == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="Uploaded DEM is empty.")
    return total


async def execute_engine(binary: Path, arguments: list[str]) -> tuple[str, str]:
    child_environment = {**os.environ, "LC_ALL": "C", "LANG": "C"}
    child_environment.pop("FLOOD_API_KEY", None)
    try:
        process = await asyncio.create_subprocess_exec(
            str(binary),
            *arguments,
            cwd=str(REPOSITORY_ROOT),
            env=child_environment,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        LOGGER.exception("Could not start the flood simulation engine.")
        raise HTTPException(status_code=503, detail="The simulation engine could not be started.") from exc

    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            process.communicate(),
            timeout=SIMULATION_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        process.kill()
        await process.communicate()
        raise HTTPException(
            status_code=504,
            detail=f"Simulation exceeded the {SIMULATION_TIMEOUT_SECONDS}-second execution limit.",
        ) from exc
    except BaseException:
        if process.returncode is None:
            process.kill()
            await process.wait()
        raise

    stdout = stdout_bytes.decode("utf-8", errors="replace")
    stderr = stderr_bytes.decode("utf-8", errors="replace")
    if process.returncode != 0:
        LOGGER.warning("Simulation engine returned exit code %s: %s", process.returncode, stderr[-1200:])
        safe_detail = stderr.strip().replace(str(DATA_DIR), "[simulation-data]")
        raise HTTPException(
            status_code=422,
            detail=(safe_detail[-600:] if safe_detail else "Simulation engine rejected the supplied data or parameters."),
        )
    return stdout, stderr

def read_grid(path: Path, expected_rows: int, expected_columns: int) -> list[list[float]]:
    values: list[list[float]] = []
    with path.open("r", encoding="utf-8", newline="") as source:
        for line in source:
            row = [float(value) for value in line.strip().split(",")]
            if len(row) != expected_columns:
                raise ValueError("Generated grid has an unexpected column count.")
            if not all(math.isfinite(value) for value in row):
                raise ValueError("Generated grid contains a non-finite value.")
            values.append(row)
    if len(values) != expected_rows:
        raise ValueError("Generated grid has an unexpected row count.")
    return values


def dashboard_time_series(
    summary: dict[str, object],
) -> tuple[dict[str, object], int, int]:
    """Bound API response size while leaving the engine's JSON artifact untouched."""
    raw_series = summary.get("time_series", [])
    if not isinstance(raw_series, list):
        raise ValueError("Simulation summary has an invalid time series.")
    source_count = len(raw_series)
    if source_count <= MAX_DASHBOARD_TIME_SERIES_POINTS:
        return summary, source_count, source_count

    stride = math.ceil(
        (source_count - 1) / (MAX_DASHBOARD_TIME_SERIES_POINTS - 1)
    )
    preview = raw_series[::stride]
    if preview[-1] is not raw_series[-1]:
        preview.append(raw_series[-1])
    dashboard_summary = {**summary, "time_series": preview}
    return dashboard_summary, source_count, len(preview)


def make_preview(grid: list[list[float]]) -> dict[str, object]:
    rows = len(grid)
    columns = len(grid[0]) if rows else 0
    preview_rows = min(rows, MAX_PREVIEW_ROWS)
    preview_columns = min(columns, MAX_PREVIEW_COLUMNS)
    preview: list[list[float]] = []
    for preview_row in range(preview_rows):
        row_start = preview_row * rows // preview_rows
        row_end = (preview_row + 1) * rows // preview_rows
        values: list[float] = []
        for preview_column in range(preview_columns):
            column_start = preview_column * columns // preview_columns
            column_end = (preview_column + 1) * columns // preview_columns
            cell_max = max(
                grid[row_index][column_index]
                for row_index in range(row_start, row_end)
                for column_index in range(column_start, column_end)
            )
            values.append(round(cell_max, 6))
        preview.append(values)
    return {"rows": preview_rows, "columns": preview_columns, "depth_m": preview}


def read_manifest(run_id: str) -> tuple[Path, dict[str, object]]:
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise HTTPException(status_code=404, detail="Simulation run was not found.")
    run_dir = (DATA_DIR / run_id).resolve()
    if run_dir.parent != DATA_DIR.resolve():
        raise HTTPException(status_code=404, detail="Simulation run was not found.")
    manifest_path = run_dir / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=404, detail="Simulation run was not found.") from exc
    return run_dir, manifest


app = FastAPI(
    title="FLOOD Simulation Studio API",
    description="Browser interface and API for the exploratory FLOOD C++ grid simulator.",
    version=APP_VERSION,
    docs_url="/docs",
    redoc_url=None,
)
allowed_hosts = [
    host.strip()
    for host in os.environ.get(
        "FLOOD_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver"
    ).split(",")
    if host.strip()
]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts or ["localhost", "127.0.0.1"])
app.mount("/assets", StaticFiles(directory=STATIC_ROOT), name="assets")
router = APIRouter(dependencies=[Depends(require_api_key)])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if request.url.path == "/api/v1/simulations" and content_length:
        try:
            request_size = int(content_length)
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
        if request_size > MAX_UPLOAD_BYTES + 256 * 1024:
            return JSONResponse(status_code=413, content={"detail": "Request body exceeds the upload limit."})

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
        "form-action 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'"
    )
    if request.url.path.startswith("/api/") or request.url.path == "/":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    return FileResponse(STATIC_ROOT / "index.html")


@app.get("/healthz", tags=["operations"])
async def health_check() -> JSONResponse:
    binary = simulator_binary()
    if binary is None:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "engine": "not-found", "version": APP_VERSION},
        )
    return JSONResponse(
        content={"status": "ok", "engine": "available", "version": APP_VERSION},
    )


@router.get("/limits", tags=["configuration"])
async def limits() -> dict[str, object]:
    return {
        "upload_limit_bytes": MAX_UPLOAD_BYTES,
        "maximum_cells": MAX_CELLS,
        "maximum_steps": MAX_STEPS,
        "maximum_cell_steps": MAX_CELL_STEPS,
        "maximum_time_series_records": MAX_TIME_SERIES_RECORDS,
        "maximum_concurrent_simulations": MAX_CONCURRENT_SIMULATIONS,
        "simulation_timeout_seconds": SIMULATION_TIMEOUT_SECONDS,
        "api_key_required": bool(os.environ.get("FLOOD_API_KEY", "").strip()),
        "model_warning": (
            "Exploratory grid model only. Not calibrated or validated for operational flood warnings, "
            "engineering design, or emergency decisions."
        ),
    }


@router.post("/simulations", tags=["simulations"])
async def create_simulation(
    file: Annotated[UploadFile, File(description="Headerless rectangular DEM CSV in metres.")],
    rainfall_mm_per_hour: Annotated[float, Form(ge=0, le=1_000_000)] = 50.0,
    duration_hours: Annotated[float, Form(gt=0, le=1_000_000)] = 1.0,
    time_step_seconds: Annotated[float, Form(gt=0, le=3_600_000)] = 60.0,
    cell_size_m: Annotated[float, Form(gt=0, le=1_000_000)] = 30.0,
    infiltration_mm_per_hour: Annotated[float, Form(ge=0, le=1_000_000)] = 0.0,
    routing_rate_per_second: Annotated[float, Form(ge=0, le=1_000_000)] = 0.005,
    edge_drainage_rate_per_second: Annotated[float, Form(ge=0, le=1_000_000)] = 0.0,
    flood_depth_threshold_m: Annotated[float, Form(gt=0, le=1_000_000)] = 0.1,
    output_interval_steps: Annotated[int, Form(ge=1, le=1_000_000)] = 10,
) -> dict[str, object]:
    filename = (file.filename or "elevation.csv").replace("\\", "/").rsplit("/", 1)[-1][:128]
    if Path(filename).suffix.lower() != ".csv":
        raise HTTPException(status_code=415, detail="Upload a .csv DEM file.")
    binary = simulator_binary()
    if binary is None:
        raise HTTPException(
            status_code=503,
            detail="The FLOOD C++ engine is not built. Follow the installation guide before starting the web app.",
        )

    try:
        await asyncio.wait_for(SIMULATION_SEMAPHORE.acquire(), timeout=SEMAPHORE_WAIT_SECONDS)
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=429,
            detail="The simulation queue is full. Retry after the active runs finish.",
            headers={"Retry-After": "5"},
        ) from exc

    run_id = uuid.uuid4().hex
    run_dir = DATA_DIR / run_id
    try:
        run_dir.mkdir(parents=True, exist_ok=False)
        dem_path = run_dir / "elevation.csv"
        results_dir = run_dir / "results"
        upload_bytes = await save_upload(file, dem_path)
        rows, columns = validate_dem_csv(dem_path)
        estimated_steps = validate_workload(
            rows, columns, duration_hours, time_step_seconds, output_interval_steps
        )

        arguments = [
            "--dem", str(dem_path),
            "--output-dir", str(results_dir),
            "--rainfall-mm-per-hour", str(rainfall_mm_per_hour),
            "--duration-hours", str(duration_hours),
            "--time-step-seconds", str(time_step_seconds),
            "--cell-size-m", str(cell_size_m),
            "--infiltration-mm-per-hour", str(infiltration_mm_per_hour),
            "--routing-rate-per-second", str(routing_rate_per_second),
            "--edge-drainage-rate-per-second", str(edge_drainage_rate_per_second),
            "--flood-depth-threshold-m", str(flood_depth_threshold_m),
            "--output-interval-steps", str(output_interval_steps),
        ]
        stdout, _ = await execute_engine(binary, arguments)

        expected_files = [results_dir / name for name in ARTIFACTS]
        if not all(path.is_file() for path in expected_files):
            raise HTTPException(status_code=500, detail="Simulation completed without all expected output files.")

        try:
            summary = json.loads((results_dir / "summary.json").read_text(encoding="utf-8"))
            summary, source_time_series_points, dashboard_time_series_points = dashboard_time_series(summary)
            depth_grid = read_grid(results_dir / "depth_final.csv", rows, columns)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            LOGGER.exception("Simulation %s produced invalid result files.", run_id)
            raise HTTPException(status_code=500, detail="Simulation output validation failed.") from exc

        mass_balance = summary.get("mass_balance", {})
        manifest: dict[str, object] = {
            "run_id": run_id,
            "status": "completed",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "input_filename": filename,
            "upload_bytes": upload_bytes,
            "model_version": summary.get("model_version", APP_VERSION),
            "grid": {"rows": rows, "columns": columns, "cell_size_m": cell_size_m},
            "estimated_steps": estimated_steps,
            "summary": summary,
            "time_series_preview": {
                "source_points": source_time_series_points,
                "displayed_points": dashboard_time_series_points,
            },
            "depth_preview": make_preview(depth_grid),
            "artifacts": {
                name: f"/api/v1/simulations/{run_id}/artifacts/{name}"
                for name in ARTIFACTS
            },
            "engine_output": stdout.strip()[-1000:],
            "warning": (
                "Exploratory model output only. Do not use as the sole basis for emergency response, "
                "public warnings, engineering design, or land-use decisions."
            ),
        }
        if not isinstance(mass_balance, dict) or "error_m3" not in mass_balance:
            raise HTTPException(status_code=500, detail="Simulation report is missing its water-balance summary.")

        manifest_path = run_dir / "manifest.json"
        temporary_manifest = run_dir / "manifest.json.tmp"
        temporary_manifest.write_text(json.dumps(manifest, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        temporary_manifest.replace(manifest_path)
        return manifest
    except HTTPException:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise
    except Exception as exc:
        LOGGER.exception("Unexpected failure while running simulation %s.", run_id)
        shutil.rmtree(run_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail="Unexpected simulation service error.") from exc
    finally:
        try:
            await file.close()
        finally:
            SIMULATION_SEMAPHORE.release()


@router.get("/simulations/{run_id}", tags=["simulations"])
async def get_simulation(run_id: str) -> dict[str, object]:
    _, manifest = read_manifest(run_id)
    return manifest


@router.get("/simulations/{run_id}/artifacts/{artifact_name}", tags=["artifacts"])
async def download_artifact(run_id: str, artifact_name: str) -> FileResponse:
    if artifact_name not in ARTIFACTS:
        raise HTTPException(status_code=404, detail="Artifact was not found.")
    run_dir, _ = read_manifest(run_id)
    filename, media_type = ARTIFACTS[artifact_name]
    artifact_path = run_dir / "results" / filename
    if not artifact_path.is_file():
        raise HTTPException(status_code=404, detail="Artifact was not found.")
    return FileResponse(
        artifact_path,
        media_type=media_type,
        filename=filename,
        headers={"Cache-Control": "no-store"},
    )


app.include_router(router, prefix="/api/v1")
