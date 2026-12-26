#include "flood/simulator.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>

namespace flood {
namespace {

constexpr std::size_t kMaximumCells = 1'000'000;
constexpr double kMaximumAbsoluteElevationM = 1'000'000.0;
constexpr double kMaximumParameterValue = 1'000'000.0;
constexpr double kMaximumSteps = 1'000'000.0;
constexpr double kMaximumTimeSeriesPoints = 250'000.0;
constexpr double kMaximumCellSteps = 50'000'000.0;
#ifndef FLOOD_VERSION
#error "FLOOD_VERSION must be supplied by the CMake build"
#endif
constexpr const char* kModelVersion = FLOOD_VERSION;

std::string trim(std::string value) {
    const auto first = value.find_first_not_of(" \t\r\n");
    if (first == std::string::npos) {
        return {};
    }
    const auto last = value.find_last_not_of(" \t\r\n");
    return value.substr(first, last - first + 1);
}

double parse_csv_number(const std::string& token, const std::size_t line, const std::size_t column) {
    const std::string value = trim(token);
    if (value.empty()) {
        throw std::runtime_error("empty elevation value at line " + std::to_string(line) +
                                 ", column " + std::to_string(column));
    }

    std::istringstream parser(value);
    parser.imbue(std::locale::classic());
    double parsed = 0.0;
    if (!(parser >> parsed)) {
        throw std::runtime_error("invalid elevation value at line " + std::to_string(line) +
                                 ", column " + std::to_string(column));
    }
    parser >> std::ws;
    if (!parser.eof()) {
        throw std::runtime_error("invalid elevation value at line " + std::to_string(line) +
                                 ", column " + std::to_string(column));
    }
    if (!std::isfinite(parsed) || std::abs(parsed) > kMaximumAbsoluteElevationM) {
        throw std::runtime_error("elevation must be finite and within +/-1,000,000 metres at line " +
                                 std::to_string(line) + ", column " + std::to_string(column));
    }
    return parsed;
}

void validate_non_negative(const double value, const std::string& name) {
    if (!std::isfinite(value) || value < 0.0) {
        throw std::invalid_argument(name + " must be a finite, non-negative number");
    }
}

void validate_positive(const double value, const std::string& name) {
    if (!std::isfinite(value) || value <= 0.0) {
        throw std::invalid_argument(name + " must be a finite number greater than zero");
    }
}

Metrics calculate_metrics(const std::vector<double>& depth,
                          const double elapsed_seconds,
                          const double precipitation_m3,
                          const double infiltration_m3,
                          const double boundary_outflow_m3,
                          const double cell_area_m2,
                          const double flood_threshold_m) {
    Metrics metrics;
    metrics.elapsed_seconds = elapsed_seconds;
    metrics.precipitation_m3 = precipitation_m3;
    metrics.infiltration_m3 = infiltration_m3;
    metrics.boundary_outflow_m3 = boundary_outflow_m3;

    for (const double value : depth) {
        metrics.stored_water_m3 += value * cell_area_m2;
        metrics.maximum_depth_m = std::max(metrics.maximum_depth_m, value);
        if (value >= flood_threshold_m) {
            ++metrics.flooded_cells;
        }
    }
    return metrics;
}

void write_grid_csv(const std::filesystem::path& path,
                    const std::vector<double>& values,
                    const std::size_t rows,
                    const std::size_t columns) {
    std::ofstream output(path);
    if (!output) {
        throw std::runtime_error("unable to write output file: " + path.string());
    }
    output.imbue(std::locale::classic());
    output << std::setprecision(10);
    for (std::size_t row = 0; row < rows; ++row) {
        for (std::size_t column = 0; column < columns; ++column) {
            if (column != 0) {
                output << ',';
            }
            output << values[row * columns + column];
        }
        output << '\n';
    }
    if (!output) {
        throw std::runtime_error("failed while writing output file: " + path.string());
    }
}

}  // namespace

Grid load_elevation_csv(const std::filesystem::path& path) {
    std::ifstream input(path);
    if (!input) {
        throw std::runtime_error("unable to open elevation CSV: " + path.string());
    }

    Grid grid;
    std::string line_text;
    std::size_t line_number = 0;
    while (std::getline(input, line_text)) {
        ++line_number;
        line_text = trim(std::move(line_text));
        if (line_text.empty()) {
            continue;
        }

        std::vector<double> row_values;
        std::stringstream line_stream(line_text);
        std::string token;
        while (std::getline(line_stream, token, ',')) {
            row_values.push_back(parse_csv_number(token, line_number, row_values.size() + 1));
        }
        if (!line_text.empty() && line_text.back() == ',') {
            throw std::runtime_error("trailing comma at line " + std::to_string(line_number));
        }
        if (row_values.empty()) {
            throw std::runtime_error("no elevation values at line " + std::to_string(line_number));
        }
        if (grid.columns == 0) {
            grid.columns = row_values.size();
        } else if (row_values.size() != grid.columns) {
            throw std::runtime_error("inconsistent row width at line " + std::to_string(line_number));
        }
        if (grid.rows >= kMaximumCells || row_values.size() > kMaximumCells ||
            grid.rows + 1 > kMaximumCells / row_values.size()) {
            throw std::runtime_error("terrain grid exceeds the maximum supported size of 1,000,000 cells");
        }
        grid.elevation_m.insert(grid.elevation_m.end(), row_values.begin(), row_values.end());
        ++grid.rows;
    }

    if (!input.eof() && input.fail()) {
        throw std::runtime_error("error while reading elevation CSV: " + path.string());
    }
    if (grid.rows == 0 || grid.columns == 0) {
        throw std::runtime_error("elevation CSV contains no data rows");
    }
    return grid;
}

void validate_config(const Config& config, const Grid& terrain) {
    if (config.dem_path.empty()) {
        throw std::invalid_argument("--dem is required");
    }
    if (config.output_dir.empty()) {
        throw std::invalid_argument("output directory must not be empty");
    }
    validate_non_negative(config.rainfall_mm_per_hour, "rainfall intensity");
    validate_positive(config.duration_hours, "duration");
    validate_positive(config.time_step_seconds, "time step");
    validate_positive(config.cell_size_m, "cell size");
    validate_non_negative(config.infiltration_mm_per_hour, "infiltration rate");
    validate_non_negative(config.routing_rate_per_second, "routing rate");
    validate_non_negative(config.edge_drainage_rate_per_second, "edge drainage rate");
    validate_positive(config.flood_depth_threshold_m, "flood depth threshold");

    if (config.rainfall_mm_per_hour > kMaximumParameterValue ||
        config.infiltration_mm_per_hour > kMaximumParameterValue ||
        config.duration_hours > kMaximumParameterValue ||
        config.cell_size_m > kMaximumParameterValue ||
        config.routing_rate_per_second > kMaximumParameterValue ||
        config.edge_drainage_rate_per_second > kMaximumParameterValue) {
        throw std::invalid_argument("rainfall, infiltration, duration, cell size, and routing parameters must not exceed 1,000,000 in their respective units");
    }
    if (config.output_interval_steps == 0) {
        throw std::invalid_argument("output interval must be at least one step");
    }
    if (terrain.rows == 0 || terrain.columns == 0 ||
        terrain.rows > kMaximumCells / terrain.columns ||
        terrain.elevation_m.size() != terrain.rows * terrain.columns) {
        throw std::invalid_argument("terrain grid dimensions are invalid or exceed the supported size");
    }

    const double duration_seconds = config.duration_hours * 3600.0;
    if (!std::isfinite(duration_seconds) || duration_seconds <= 0.0) {
        throw std::invalid_argument("duration is too large or invalid");
    }
    const double estimated_steps = std::ceil(duration_seconds / config.time_step_seconds);
    if (!std::isfinite(estimated_steps) || estimated_steps > kMaximumSteps) {
        throw std::invalid_argument("simulation exceeds 1,000,000 time steps; increase the time step or reduce duration");
    }
    const double estimated_output_points =
        std::ceil(estimated_steps / static_cast<double>(config.output_interval_steps)) + 1.0;
    if (!std::isfinite(estimated_output_points) || estimated_output_points > kMaximumTimeSeriesPoints) {
        throw std::invalid_argument("requested time series exceeds 250,000 records; increase the output interval");
    }
    const double estimated_cell_steps = estimated_steps * static_cast<double>(terrain.elevation_m.size());
    if (!std::isfinite(estimated_cell_steps) || estimated_cell_steps > kMaximumCellSteps) {
        throw std::invalid_argument("simulation exceeds the 50,000,000 cell-step computation budget; use a smaller grid or fewer time steps");
    }
    const double cell_area = config.cell_size_m * config.cell_size_m;
    if (!std::isfinite(cell_area)) {
        throw std::invalid_argument("cell size is too large");
    }
}

Result run_simulation(const Grid& terrain, const Config& config) {
    validate_config(config, terrain);

    const std::size_t cell_count = terrain.elevation_m.size();
    const double cell_area_m2 = config.cell_size_m * config.cell_size_m;
    const double duration_seconds = config.duration_hours * 3600.0;
    const double rainfall_m_per_second = config.rainfall_mm_per_hour / 3'600'000.0;
    const double infiltration_m_per_second = config.infiltration_mm_per_hour / 3'600'000.0;

    std::vector<double> depth(cell_count, 0.0);
    std::vector<double> head(cell_count, 0.0);
    std::vector<double> outgoing(cell_count, 0.0);
    std::vector<double> scale(cell_count, 1.0);
    std::vector<double> delta(cell_count, 0.0);

    struct Transfer {
        std::size_t from;
        std::size_t to;
        double amount_m;
        bool leaves_domain;
    };
    std::vector<Transfer> transfers;
    transfers.reserve(cell_count * 2);

    Result result;
    result.terrain = terrain;
    result.final_depth_m = depth;
    const double estimated_steps = std::ceil(duration_seconds / config.time_step_seconds);
    const auto output_points = static_cast<std::size_t>(
        std::ceil(estimated_steps / static_cast<double>(config.output_interval_steps))) + 1;
    result.time_series.reserve(output_points);

    double elapsed_seconds = 0.0;
    double precipitation_m3 = 0.0;
    double infiltration_m3 = 0.0;
    double boundary_outflow_m3 = 0.0;
    result.time_series.push_back(calculate_metrics(depth, 0.0, 0.0, 0.0, 0.0,
                                                    cell_area_m2, config.flood_depth_threshold_m));

    std::size_t step = 0;
    while (elapsed_seconds < duration_seconds) {
        const double dt = std::min(config.time_step_seconds, duration_seconds - elapsed_seconds);
        ++step;

        const double rainfall_depth = rainfall_m_per_second * dt;
        const double infiltration_limit = infiltration_m_per_second * dt;
        double infiltrated_this_step_m3 = 0.0;
        for (std::size_t i = 0; i < cell_count; ++i) {
            depth[i] += rainfall_depth;
            const double infiltrated = std::min(depth[i], infiltration_limit);
            depth[i] -= infiltrated;
            infiltrated_this_step_m3 += infiltrated * cell_area_m2;
        }
        precipitation_m3 += rainfall_depth * static_cast<double>(cell_count) * cell_area_m2;
        infiltration_m3 += infiltrated_this_step_m3;

        std::fill(outgoing.begin(), outgoing.end(), 0.0);
        std::fill(delta.begin(), delta.end(), 0.0);
        transfers.clear();
        for (std::size_t i = 0; i < cell_count; ++i) {
            head[i] = terrain.elevation_m[i] + depth[i];
        }

        const double routing_fraction = std::min(1.0,
            config.routing_rate_per_second * dt);
        const double routing_share = 0.25 * routing_fraction;
        auto propose_pair = [&](const std::size_t first, const std::size_t second) {
            const double difference = head[first] - head[second];
            if (difference == 0.0 || routing_share == 0.0) {
                return;
            }
            const std::size_t from = difference > 0.0 ? first : second;
            const std::size_t to = difference > 0.0 ? second : first;
            const double amount = routing_share * std::abs(difference);
            if (amount > 0.0) {
                transfers.push_back({from, to, amount, false});
                outgoing[from] += amount;
            }
        };

        for (std::size_t row = 0; row < terrain.rows; ++row) {
            for (std::size_t column = 0; column < terrain.columns; ++column) {
                const std::size_t index = row * terrain.columns + column;
                if (column + 1 < terrain.columns) {
                    propose_pair(index, index + 1);
                }
                if (row + 1 < terrain.rows) {
                    propose_pair(index, index + terrain.columns);
                }
            }
        }

        const double drainage_fraction = std::min(1.0,
            config.edge_drainage_rate_per_second * dt);
        if (drainage_fraction > 0.0) {
            for (std::size_t row = 0; row < terrain.rows; ++row) {
                for (std::size_t column = 0; column < terrain.columns; ++column) {
                    if (row != 0 && column != 0 && row + 1 != terrain.rows &&
                        column + 1 != terrain.columns) {
                        continue;
                    }
                    const std::size_t index = row * terrain.columns + column;
                    const double amount = depth[index] * drainage_fraction;
                    if (amount > 0.0) {
                        transfers.push_back({index, 0, amount, true});
                        outgoing[index] += amount;
                    }
                }
            }
        }

        for (std::size_t i = 0; i < cell_count; ++i) {
            scale[i] = (outgoing[i] > depth[i] && outgoing[i] > 0.0)
                ? depth[i] / outgoing[i]
                : 1.0;
        }

        double outflow_this_step_m3 = 0.0;
        for (const Transfer& transfer : transfers) {
            const double amount = transfer.amount_m * scale[transfer.from];
            delta[transfer.from] -= amount;
            if (transfer.leaves_domain) {
                outflow_this_step_m3 += amount * cell_area_m2;
            } else {
                delta[transfer.to] += amount;
            }
        }
        boundary_outflow_m3 += outflow_this_step_m3;

        for (std::size_t i = 0; i < cell_count; ++i) {
            depth[i] += delta[i];
            if (depth[i] < 0.0 && depth[i] > -1e-12) {
                depth[i] = 0.0;
            }
            if (!std::isfinite(depth[i]) || depth[i] < 0.0) {
                throw std::runtime_error("simulation produced an invalid water depth; check input values and time step");
            }
        }

        elapsed_seconds += dt;
        if (step % config.output_interval_steps == 0 || elapsed_seconds >= duration_seconds) {
            result.time_series.push_back(calculate_metrics(depth, elapsed_seconds,
                precipitation_m3, infiltration_m3, boundary_outflow_m3,
                cell_area_m2, config.flood_depth_threshold_m));
        }
    }

    result.steps = step;
    result.final_depth_m = std::move(depth);
    result.final_metrics = calculate_metrics(result.final_depth_m, elapsed_seconds,
        precipitation_m3, infiltration_m3, boundary_outflow_m3,
        cell_area_m2, config.flood_depth_threshold_m);
    result.mass_balance_error_m3 = precipitation_m3 - infiltration_m3 -
                                   boundary_outflow_m3 - result.final_metrics.stored_water_m3;
    return result;
}

void write_results(const Result& result, const Config& config) {
    std::filesystem::create_directories(config.output_dir);
    const std::size_t rows = result.terrain.rows;
    const std::size_t columns = result.terrain.columns;
    std::vector<double> water_surface(result.final_depth_m.size(), 0.0);
    for (std::size_t i = 0; i < water_surface.size(); ++i) {
        water_surface[i] = result.terrain.elevation_m[i] + result.final_depth_m[i];
    }

    write_grid_csv(config.output_dir / "depth_final.csv", result.final_depth_m, rows, columns);
    write_grid_csv(config.output_dir / "water_surface_final.csv", water_surface, rows, columns);

    std::ofstream summary(config.output_dir / "summary.json");
    if (!summary) {
        throw std::runtime_error("unable to write summary.json in " + config.output_dir.string());
    }
    summary.imbue(std::locale::classic());
    summary << std::setprecision(12);
    summary << "{\n"
            << "  \"model\": \"FLOOD Flood Propagation Analysis and Simulation Engine\",\n"
            << "  \"model_version\": \"" << kModelVersion << "\",\n"
            << "  \"summary_schema_version\": 1,\n"
            << "  \"model_scope\": \"simplified grid-based rainfall, infiltration and surface-routing model\",\n"
            << "  \"elevation_units\": \"m\",\n"
            << "  \"water_depth_units\": \"m\",\n"
            << "  \"volume_units\": \"m^3\",\n"
            << "  \"rows\": " << rows << ",\n"
            << "  \"columns\": " << columns << ",\n"
            << "  \"cell_size_m\": " << config.cell_size_m << ",\n"
            << "  \"configuration\": {\n"
            << "    \"rainfall_mm_per_hour\": " << config.rainfall_mm_per_hour << ",\n"
            << "    \"duration_hours\": " << config.duration_hours << ",\n"
            << "    \"time_step_seconds\": " << config.time_step_seconds << ",\n"
            << "    \"cell_size_m\": " << config.cell_size_m << ",\n"
            << "    \"infiltration_mm_per_hour\": " << config.infiltration_mm_per_hour << ",\n"
            << "    \"routing_rate_per_second\": " << config.routing_rate_per_second << ",\n"
            << "    \"edge_drainage_rate_per_second\": " << config.edge_drainage_rate_per_second << ",\n"
            << "    \"flood_depth_threshold_m\": " << config.flood_depth_threshold_m << ",\n"
            << "    \"output_interval_steps\": " << config.output_interval_steps << "\n"
            << "  },\n"
            << "  \"duration_seconds\": " << result.final_metrics.elapsed_seconds << ",\n"
            << "  \"steps\": " << result.steps << ",\n"
            << "  \"rainfall_mm_per_hour\": " << config.rainfall_mm_per_hour << ",\n"
            << "  \"infiltration_mm_per_hour\": " << config.infiltration_mm_per_hour << ",\n"
            << "  \"flood_depth_threshold_m\": " << config.flood_depth_threshold_m << ",\n"
            << "  \"mass_balance\": {\n"
            << "    \"precipitation_m3\": " << result.final_metrics.precipitation_m3 << ",\n"
            << "    \"infiltration_m3\": " << result.final_metrics.infiltration_m3 << ",\n"
            << "    \"boundary_outflow_m3\": " << result.final_metrics.boundary_outflow_m3 << ",\n"
            << "    \"stored_water_m3\": " << result.final_metrics.stored_water_m3 << ",\n"
            << "    \"error_m3\": " << result.mass_balance_error_m3 << "\n"
            << "  },\n"
            << "  \"final_state\": {\n"
            << "    \"maximum_depth_m\": " << result.final_metrics.maximum_depth_m << ",\n"
            << "    \"flooded_cells\": " << result.final_metrics.flooded_cells << "\n"
            << "  },\n"
            << "  \"time_series\": [\n";

    for (std::size_t i = 0; i < result.time_series.size(); ++i) {
        const Metrics& metrics = result.time_series[i];
        summary << "    {\"elapsed_seconds\": " << metrics.elapsed_seconds
                << ", \"precipitation_m3\": " << metrics.precipitation_m3
                << ", \"infiltration_m3\": " << metrics.infiltration_m3
                << ", \"boundary_outflow_m3\": " << metrics.boundary_outflow_m3
                << ", \"stored_water_m3\": " << metrics.stored_water_m3
                << ", \"maximum_depth_m\": " << metrics.maximum_depth_m
                << ", \"flooded_cells\": " << metrics.flooded_cells << "}";
        summary << (i + 1 == result.time_series.size() ? "\n" : ",\n");
    }
    summary << "  ]\n}\n";
    if (!summary) {
        throw std::runtime_error("failed while writing summary.json");
    }
}

}  // namespace flood
