#include "flood/simulator.hpp"

#include <charconv>
#include <cmath>
#include <exception>
#include <iostream>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <string>

namespace {

#ifndef FLOOD_VERSION
#error "FLOOD_VERSION must be supplied by the CMake build"
#endif
constexpr const char* kVersion = FLOOD_VERSION;

void print_usage(std::ostream& output) {
    output << R"(FLOOD Flood Propagation Analysis and Simulation Engine

Usage:
  flood_simulator --dem FILE [options]

Required:
  --dem FILE                         Elevation grid CSV (metres; no header)

Options:
  --output-dir DIR                   Output directory (default: output)
  --rainfall-mm-per-hour VALUE       Uniform rainfall intensity (default: 50)
  --duration-hours VALUE             Simulation duration (default: 1)
  --time-step-seconds VALUE          Time step, including a shorter final step (default: 60)
  --cell-size-m VALUE                Square cell width (default: 30)
  --infiltration-mm-per-hour VALUE   Constant infiltration capacity (default: 0)
  --routing-rate-per-second VALUE   Surface-routing coefficient (default: 0.005)
  --edge-drainage-rate-per-second V  Boundary drainage coefficient (default: 0; closed edges)
  --flood-depth-threshold-m VALUE    Threshold for counting flooded cells (default: 0.1)
  --output-interval-steps COUNT      Time-series sampling interval (default: 10)
  --version                          Print version
  --help                             Show this help

Safety limits:
  Up to 1,000,000 cells and steps, 50,000,000 cell-step updates, and
  250,000 total summary records (including the initial state). DEM elevation
  values must be finite and within +/-1,000,000 metres.

Outputs:
  depth_final.csv          Final water depth in metres
  water_surface_final.csv  Final terrain elevation plus water depth, in metres
  summary.json             Water balance, final metrics and sampled time series

The model is a simplified, deterministic grid model. It is intended for
learning, prototyping and exploratory analysis, not operational flood warnings
or engineering design without calibration and independent validation.
)";
}

double parse_double(const std::string& text, const std::string& option) {
    std::istringstream parser(text);
    parser.imbue(std::locale::classic());

    double value = 0.0;
    if (!(parser >> value)) {
        throw std::invalid_argument(option + " requires a finite numeric value");
    }
    parser >> std::ws;
    if (!parser.eof() || !std::isfinite(value)) {
        throw std::invalid_argument(option + " requires a finite numeric value");
    }
    return value;
}

std::size_t parse_size(const std::string& text, const std::string& option) {
    std::size_t value = 0;
    const char* begin = text.data();
    const char* end = begin + text.size();
    const auto parsed = std::from_chars(begin, end, value);
    if (parsed.ec != std::errc{} || parsed.ptr != end) {
        throw std::invalid_argument(option + " requires a positive whole number");
    }
    return value;
}

}  // namespace

int main(int argc, char* argv[]) {
    flood::Config config;

    try {
        for (int i = 1; i < argc; ++i) {
            const std::string option = argv[i];
            if (option == "--help" || option == "-h") {
                print_usage(std::cout);
                return 0;
            }
            if (option == "--version") {
                std::cout << "flood_simulator " << kVersion << '\n';
                return 0;
            }
            if (i + 1 >= argc) {
                throw std::invalid_argument("missing value for " + option);
            }
            const std::string value = argv[++i];

            if (option == "--dem") {
                config.dem_path = value;
            } else if (option == "--output-dir") {
                config.output_dir = value;
            } else if (option == "--rainfall-mm-per-hour") {
                config.rainfall_mm_per_hour = parse_double(value, option);
            } else if (option == "--duration-hours") {
                config.duration_hours = parse_double(value, option);
            } else if (option == "--time-step-seconds") {
                config.time_step_seconds = parse_double(value, option);
            } else if (option == "--cell-size-m") {
                config.cell_size_m = parse_double(value, option);
            } else if (option == "--infiltration-mm-per-hour") {
                config.infiltration_mm_per_hour = parse_double(value, option);
            } else if (option == "--routing-rate-per-second") {
                config.routing_rate_per_second = parse_double(value, option);
            } else if (option == "--edge-drainage-rate-per-second") {
                config.edge_drainage_rate_per_second = parse_double(value, option);
            } else if (option == "--flood-depth-threshold-m") {
                config.flood_depth_threshold_m = parse_double(value, option);
            } else if (option == "--output-interval-steps") {
                config.output_interval_steps = parse_size(value, option);
            } else {
                throw std::invalid_argument("unknown option: " + option);
            }
        }

        if (config.dem_path.empty()) {
            throw std::invalid_argument("--dem is required; use --help for usage");
        }

        const flood::Grid terrain = flood::load_elevation_csv(config.dem_path);
        const flood::Result result = flood::run_simulation(terrain, config);
        flood::write_results(result, config);

        std::cout << "Simulation completed.\n"
                  << "Grid: " << terrain.rows << " x " << terrain.columns << " cells\n"
                  << "Steps: " << result.steps << "\n"
                  << "Maximum water depth: " << result.final_metrics.maximum_depth_m << " m\n"
                  << "Flooded cells: " << result.final_metrics.flooded_cells << "\n"
                  << "Water balance error: " << result.mass_balance_error_m3 << " m^3\n"
                  << "Results: " << config.output_dir.string() << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "Error: " << error.what() << '\n';
        return 2;
    }
}
