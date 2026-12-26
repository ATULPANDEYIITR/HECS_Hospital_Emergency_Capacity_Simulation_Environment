#ifndef HECS_SIMULATOR_HPP
#define HECS_SIMULATOR_HPP

#include <cstdint>
#include <vector>

namespace hecs {

enum class Acuity : int {
    Critical = 0,
    Urgent = 1,
    Standard = 2
};

enum class ArrivalProfile : int {
    Flat = 0,
    Diurnal = 1
};

struct SimulationConfig {
    int horizon_hours{24};
    int step_minutes{5};
    double arrivals_per_hour{8.0};
    int ed_bays{12};
    int nurses{8};
    int physicians{4};
    int inpatient_beds{30};
    ArrivalProfile arrival_profile{ArrivalProfile::Flat};
    std::uint32_t seed{42};

    double critical_probability{0.10};
    double urgent_probability{0.30};
    double standard_probability{0.60};

    double critical_admission_probability{0.75};
    double urgent_admission_probability{0.35};
    double standard_admission_probability{0.10};
};

struct TimePoint {
    int minute{};
    double expected_arrivals_per_hour{};
    int waiting{};
    int in_treatment{};
    int boarding{};
    int inpatient{};
    int ed_occupied{};
    int nurses_in_use{};
    int physicians_in_use{};
};

struct SimulationSummary {
    int total_arrivals{};
    int completed_ed_encounters{};
    int discharges{};
    int inpatient_discharges{};
    int admission_requests{};
    int ward_admissions{};
    int current_waiting{};
    int current_in_treatment{};
    int current_boarding{};
    int current_inpatient{};
    int max_waiting_queue{};
    int peak_ed_occupancy{};
    int max_wait_minutes{};
    double average_wait_minutes{};
    double p95_wait_minutes{};
    double ed_bay_utilization_pct{};
    double nurse_utilization_pct{};
    double physician_utilization_pct{};
    double inpatient_bed_utilization_pct{};
};

struct SimulationResult {
    SimulationSummary summary;
    std::vector<TimePoint> timeline;
};

struct MetricEstimate {
    double mean{};
    double standard_deviation{};
    double confidence_interval_95_lower{};
    double confidence_interval_95_upper{};
};

struct MonteCarloSummary {
    int replications{};
    std::uint32_t first_seed{};
    std::uint32_t last_seed{};
    MetricEstimate total_arrivals;
    MetricEstimate completed_ed_encounters;
    MetricEstimate admission_requests;
    MetricEstimate ward_admissions;
    MetricEstimate current_waiting;
    MetricEstimate current_boarding;
    MetricEstimate average_wait_minutes;
    MetricEstimate p95_wait_minutes;
    MetricEstimate peak_ed_occupancy;
    MetricEstimate ed_bay_utilization_pct;
    MetricEstimate nurse_utilization_pct;
    MetricEstimate physician_utilization_pct;
    MetricEstimate inpatient_bed_utilization_pct;
};

// Returns the hourly multiplier for the selected arrival profile. Minutes repeat every 24 hours.
double arrival_rate_multiplier(ArrivalProfile profile, int minute_of_simulation);

// Throws std::invalid_argument when a configuration is outside supported bounds.
void validate_config(const SimulationConfig& config);

// Runs a reproducible, seeded operational simulation.
SimulationResult run_simulation(const SimulationConfig& config);

// Runs 2-1000 independent simulations using consecutive 32-bit seeds, beginning at config.seed.
// Reported intervals are approximate two-sided 95% Student-t intervals for the replication means.
// When non-null, first_replication_result receives the first run without executing it again.
MonteCarloSummary run_monte_carlo(
    const SimulationConfig& config,
    int replications,
    SimulationResult* first_replication_result = nullptr);

}  // namespace hecs

#endif  // HECS_SIMULATOR_HPP
