#pragma once

#include <cstddef>
#include <filesystem>
#include <vector>

namespace flood {

struct Config {
    std::filesystem::path dem_path;
    std::filesystem::path output_dir{"output"};
    double rainfall_mm_per_hour{50.0};
    double duration_hours{1.0};
    double time_step_seconds{60.0};
    double cell_size_m{30.0};
    double infiltration_mm_per_hour{0.0};
    double routing_rate_per_second{0.005};
    double edge_drainage_rate_per_second{0.0};
    double flood_depth_threshold_m{0.1};
    std::size_t output_interval_steps{10};
};

struct Grid {
    std::size_t rows{};
    std::size_t columns{};
    std::vector<double> elevation_m;
};

struct Metrics {
    double elapsed_seconds{};
    double precipitation_m3{};
    double infiltration_m3{};
    double boundary_outflow_m3{};
    double stored_water_m3{};
    double maximum_depth_m{};
    std::size_t flooded_cells{};
};

struct Result {
    Grid terrain;
    std::vector<double> final_depth_m;
    std::vector<Metrics> time_series;
    Metrics final_metrics;
    double mass_balance_error_m3{};
    std::size_t steps{};
};

Grid load_elevation_csv(const std::filesystem::path& path);
void validate_config(const Config& config, const Grid& terrain);
Result run_simulation(const Grid& terrain, const Config& config);
void write_results(const Result& result, const Config& config);

}  // namespace flood
