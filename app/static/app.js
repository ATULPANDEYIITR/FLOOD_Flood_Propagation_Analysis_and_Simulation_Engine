"use strict";

const form = document.getElementById("simulation-form");
const fileInput = document.getElementById("dem-file");
const uploadZone = document.getElementById("upload-zone");
const fileName = document.getElementById("file-name");
const fileMeta = document.getElementById("file-meta");
const runButton = document.getElementById("run-button");
const statusMessage = document.getElementById("status-message");
const resultState = document.getElementById("result-state");
const emptyState = document.getElementById("empty-state");
const resultsContent = document.getElementById("results-content");
const apiKeyInput = document.getElementById("api-key");
let activeRunId = null;
let activeManifest = null;

const byId = (id) => document.getElementById(id);
const formatNumber = (value, maximumFractionDigits = 3) => {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return new Intl.NumberFormat(undefined, { maximumFractionDigits }).format(number);
};
const apiHeaders = () => {
  const key = apiKeyInput.value.trim();
  return key ? { "X-API-Key": key } : {};
};
const setStatus = (message, type = "") => {
  statusMessage.textContent = message;
  statusMessage.className = "status-message" + (type ? " " + type : "");
};
const setBusy = (busy) => {
  runButton.disabled = busy;
  runButton.querySelector(".run-button-label").textContent = busy ? "Running simulation…" : "Run flood simulation";
  if (busy) {
    resultState.textContent = "PROCESSING";
  } else if (resultState.textContent === "PROCESSING") {
    resultState.textContent = activeRunId ? "COMPLETED" : "AWAITING INPUT";
  }
};
const showError = async (response) => {
  let message = "Request failed. Check the supplied DEM and simulation settings.";
  try {
    const payload = await response.json();
    if (typeof payload.detail === "string") message = payload.detail;
  } catch {
    // Keep the safe generic message if the server did not return JSON.
  }
  throw new Error(message);
};

fileInput.addEventListener("change", () => {
  const file = fileInput.files && fileInput.files[0];
  fileName.textContent = file ? file.name : "Choose a DEM CSV";
  fileMeta.textContent = file ? formatNumber(file.size / 1024, 1) + " KB · CSV upload" : "Headerless rectangular grid · elevations in metres";
});

["dragenter", "dragover"].forEach((eventName) => {
  uploadZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    uploadZone.classList.add("dragover");
  });
});
["dragleave", "drop"].forEach((eventName) => {
  uploadZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    uploadZone.classList.remove("dragover");
  });
});
uploadZone.addEventListener("drop", (event) => {
  const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".csv")) {
    setStatus("Select a .csv elevation grid.", "error");
    return;
  }
  const transfer = new DataTransfer();
  transfer.items.add(file);
  fileInput.files = transfer.files;
  fileInput.dispatchEvent(new Event("change"));
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = fileInput.files && fileInput.files[0];
  if (!file) {
    setStatus("Choose a DEM CSV file before running the simulation.", "error");
    fileInput.focus();
    return;
  }
  const formData = new FormData(form);
  setBusy(true);
  setStatus("Validating the elevation grid and running the C++ simulation…");
  try {
    const response = await fetch("/api/v1/simulations", {
      method: "POST",
      headers: apiHeaders(),
      body: formData
    });
    if (!response.ok) await showError(response);
    const manifest = await response.json();
    activeRunId = manifest.run_id;
    activeManifest = manifest;
    renderResults(manifest);
    setStatus("Simulation completed. Full-resolution results are ready to download.", "success");
  } catch (error) {
    setStatus(error instanceof Error ? error.message : "Unexpected request error.", "error");
    resultState.textContent = "RUN FAILED";
  } finally {
    setBusy(false);
  }
});

function renderResults(manifest) {
  const summary = manifest.summary || {};
  const finalState = summary.final_state || {};
  const balance = summary.mass_balance || {};
  const grid = manifest.grid || {};
  const cells = Number(grid.rows || 0) * Number(grid.columns || 0);

  emptyState.hidden = true;
  resultsContent.hidden = false;
  resultState.textContent = "COMPLETED";
  byId("run-id").textContent = "RUN " + manifest.run_id.slice(0, 12).toUpperCase();
  byId("grid-size").textContent = formatNumber(grid.rows, 0) + " × " + formatNumber(grid.columns, 0) + " CELLS";
  byId("run-time").textContent = new Date(manifest.created_at).toLocaleString();

  byId("metric-max-depth").textContent = formatNumber(finalState.maximum_depth_m, 4);
  byId("metric-flooded").textContent = formatNumber(finalState.flooded_cells, 0);
  byId("metric-flooded-share").textContent = (cells ? formatNumber((100 * finalState.flooded_cells) / cells, 1) : "—") + "% of grid";
  byId("metric-stored").textContent = formatNumber(balance.stored_water_m3, 2);
  byId("metric-balance").textContent = formatNumber(balance.error_m3, 7);

  byId("balance-rain").textContent = formatNumber(balance.precipitation_m3, 3);
  byId("balance-infiltration").textContent = formatNumber(balance.infiltration_m3, 3);
  byId("balance-outflow").textContent = formatNumber(balance.boundary_outflow_m3, 3);
  byId("balance-stored").textContent = formatNumber(balance.stored_water_m3, 3);

  const error = Math.abs(Number(balance.error_m3));
  const scale = Math.max(1, Number(balance.precipitation_m3));
  const balanced = Number.isFinite(error) && error <= 1e-8 * scale;
  byId("balance-status").textContent = balanced ? "WITHIN NUMERICAL TOLERANCE" : "INVESTIGATE RESIDUAL";
  byId("balance-status").style.color = balanced ? "#62d6a8" : "#f2bd69";

  const preview = manifest.depth_preview || {};
  byId("depth-legend-max").textContent = formatNumber(maximum(preview.depth_m), 4) + " m";
  byId("preview-note").textContent = preview.rows + " × " + preview.columns + " preview. For large grids, each preview cell shows the maximum depth in its corresponding source region. Download the CSV for full-resolution values.";
  drawHeatmap(preview.depth_m || []);
  drawSeries(summary.time_series || []);
}

function maximum(grid) {
  let max = 0;
  for (const row of grid) for (const value of row) max = Math.max(max, Number(value) || 0);
  return max;
}
function depthColor(value, max) {
  const stops = [
    [0.00, [19, 46, 98]],
    [0.25, [30, 137, 173]],
    [0.50, [97, 207, 170]],
    [0.75, [244, 212, 108]],
    [1.00, [240, 108, 77]]
  ];
  const position = max > 0 ? Math.min(1, Math.max(0, value / max)) : 0;
  for (let index = 1; index < stops.length; index += 1) {
    if (position <= stops[index][0]) {
      const left = stops[index - 1];
      const right = stops[index];
      const fraction = (position - left[0]) / (right[0] - left[0]);
      const rgb = left[1].map((channel, channelIndex) => Math.round(channel + (right[1][channelIndex] - channel) * fraction));
      return "rgb(" + rgb.join(",") + ")";
    }
  }
  return "rgb(240,108,77)";
}
function fitCanvas(canvas, cssHeight) {
  const width = Math.max(300, canvas.clientWidth || 300);
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.floor(width * ratio);
  canvas.height = Math.floor(cssHeight * ratio);
  const context = canvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  return { context, width, height: cssHeight };
}
function drawHeatmap(grid) {
  const canvas = byId("depth-canvas");
  const { context, width, height } = fitCanvas(canvas, 260);
  context.fillStyle = "#08121d";
  context.fillRect(0, 0, width, height);
  if (!grid.length || !grid[0].length) return;
  const rows = grid.length;
  const columns = grid[0].length;
  const max = maximum(grid);
  const cell = Math.min((width - 8) / columns, (height - 8) / rows);
  const drawWidth = cell * columns;
  const drawHeight = cell * rows;
  const offsetX = (width - drawWidth) / 2;
  const offsetY = (height - drawHeight) / 2;
  for (let row = 0; row < rows; row += 1) {
    for (let column = 0; column < columns; column += 1) {
      context.fillStyle = depthColor(Number(grid[row][column]), max);
      context.fillRect(offsetX + column * cell, offsetY + row * cell, Math.ceil(cell), Math.ceil(cell));
    }
  }
}
function drawSeries(series) {
  const canvas = byId("series-canvas");
  const { context, width, height } = fitCanvas(canvas, 190);
  context.clearRect(0, 0, width, height);
  if (!series.length) return;
  const maxPoints = 800;
  const stride = Math.max(1, Math.ceil(series.length / maxPoints));
  const points = series.filter((_, index) => index % stride === 0 || index === series.length - 1);
  const keys = [
    ["precipitation_m3", "#56d5df"],
    ["stored_water_m3", "#4f8fec"],
    ["infiltration_m3", "#f2bd69"],
    ["boundary_outflow_m3", "#ff756d"]
  ];
  const maxValue = Math.max(1, ...points.flatMap((point) => keys.map(([key]) => Number(point[key]) || 0)));
  const left = 37, right = width - 10, top = 10, bottom = height - 27;
  context.strokeStyle = "rgba(145,165,184,.18)";
  context.lineWidth = 1;
  context.font = "9px system-ui";
  context.fillStyle = "#8195a8";
  for (let tick = 0; tick <= 4; tick += 1) {
    const y = bottom - ((bottom - top) * tick / 4);
    context.beginPath(); context.moveTo(left, y); context.lineTo(right, y); context.stroke();
    context.fillText(formatNumber(maxValue * tick / 4, 1), 1, y + 3);
  }
  for (const [key, color] of keys) {
    context.strokeStyle = color;
    context.lineWidth = 1.8;
    context.beginPath();
    points.forEach((point, index) => {
      const x = left + ((right - left) * index / Math.max(1, points.length - 1));
      const y = bottom - ((bottom - top) * (Number(point[key]) || 0) / maxValue);
      if (index === 0) context.moveTo(x, y); else context.lineTo(x, y);
    });
    context.stroke();
  }
  context.fillStyle = "#8195a8";
  context.fillText("0", left, height - 7);
  const elapsed = Number(series[series.length - 1].elapsed_seconds) || 0;
  const label = formatNumber(elapsed, 1) + " s";
  context.fillText(label, Math.max(left + 4, right - context.measureText(label).width), height - 7);
}
async function downloadArtifact(artifactName) {
  if (!activeRunId) return;
  const button = document.querySelector('[data-artifact="' + artifactName + '"]');
  const originalText = button.textContent;
  button.disabled = true;
  button.textContent = "Preparing…";
  try {
    const response = await fetch("/api/v1/simulations/" + activeRunId + "/artifacts/" + encodeURIComponent(artifactName), {
      headers: apiHeaders()
    });
    if (!response.ok) await showError(response);
    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = artifactName;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(objectUrl);
  } catch (error) {
    setStatus(error instanceof Error ? error.message : "Artifact download failed.", "error");
  } finally {
    button.disabled = false;
    button.textContent = originalText;
  }
}
document.querySelectorAll("[data-artifact]").forEach((button) => {
  button.addEventListener("click", () => downloadArtifact(button.dataset.artifact));
});
window.addEventListener("resize", () => {
  if (!activeManifest) return;
  drawHeatmap(activeManifest.depth_preview.depth_m);
  drawSeries(activeManifest.summary.time_series || []);
});
fetch("/healthz")
  .then((response) => response.json())
  .then((health) => {
    byId("app-version").textContent = "v" + (health.version || "unknown");
    if (health.status !== "ok") {
      setStatus("The C++ engine is unavailable. Build the engine and restart the web service.", "error");
      document.querySelector(".engine-status").textContent = "ENGINE UNAVAILABLE";
      document.querySelector(".status-dot").style.background = "#ff756d";
    }
  })
  .catch(() => {
    setStatus("Could not contact the application health endpoint.", "error");
  });
