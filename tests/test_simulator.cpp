#include "hecs/simulator.hpp"

#include <cmath>
#include <exception>
#include <iostream>
#include <stdexcept>
#include <string>

namespace {

void require(bool condition, const std::string& message) {
    if (!condition) {
        throw std::runtime_error(message);
    }
}

void test_default_configuration_is_valid() {
    hecs::validate_config(hecs::SimulationConfig{});
}

void test_invalid_configuration_is_rejected() {
    hecs::SimulationConfig config;
    config.arrivals_per_hour = -1.0;
    bool rejected = false;
    try {
        hecs::validate_config(config);
    } catch (const std::invalid_argument&) {
        rejected = true;
    }
    require(rejected, "negative arrival rates must be rejected");

    config = hecs::SimulationConfig{};
    config.critical_probability = 0.5;
    rejected = false;
    try {
        hecs::validate_config(config);
    } catch (const std::invalid_argument&) {
        rejected = true;
    }
    require(rejected, "acuity probabilities that do not sum to one must be rejected");
}

void test_zero_arrivals_produce_empty_simulation() {
    hecs::SimulationConfig config;
    config.arrivals_per_hour = 0.0;
    const auto result = hecs::run_simulation(config);
    require(result.summary.total_arrivals == 0, "zero arrival rate must produce no arrivals");
    require(result.summary.completed_ed_encounters == 0, "empty simulation must have no completions");
    require(result.summary.current_waiting == 0, "empty simulation must have no waiting patients");
    require(result.summary.ed_bay_utilization_pct == 0.0, "empty simulation must have zero ED utilisation");
}

void test_seed_makes_simulation_reproducible() {
    hecs::SimulationConfig config;
    config.seed = 2026;
    const auto first = hecs::run_simulation(config);
    const auto second = hecs::run_simulation(config);
    require(first.summary.total_arrivals == second.summary.total_arrivals,
            "same seed must reproduce arrivals");
    require(first.summary.completed_ed_encounters == second.summary.completed_ed_encounters,
            "same seed must reproduce completions");
    require(std::abs(first.summary.average_wait_minutes - second.summary.average_wait_minutes) < 1e-9,
            "same seed must reproduce wait metrics");
    require(first.timeline.size() == second.timeline.size(), "same seed must reproduce the timeline length");
}

void test_zero_ward_beds_can_create_boarding() {
    hecs::SimulationConfig config;
    config.horizon_hours = 48;
    config.arrivals_per_hour = 40.0;
    config.ed_bays = 8;
    config.nurses = 12;
    config.physicians = 8;
    config.inpatient_beds = 0;
    config.critical_probability = 1.0;
    config.urgent_probability = 0.0;
    config.standard_probability = 0.0;
    config.critical_admission_probability = 1.0;
    config.urgent_admission_probability = 1.0;
    config.standard_admission_probability = 1.0;
    const auto result = hecs::run_simulation(config);
    require(result.summary.admission_requests > 0, "critical patients should generate admission requests");
    require(result.summary.current_boarding > 0, "no ward beds should leave patients boarding in the ED");
    require(result.summary.peak_ed_occupancy <= config.ed_bays, "ED occupancy must not exceed bay capacity");
}

void test_resource_utilisation_is_bounded() {
    hecs::SimulationConfig config;
    config.horizon_hours = 72;
    config.arrivals_per_hour = 25.0;
    const auto result = hecs::run_simulation(config);
    const auto& summary = result.summary;
    require(summary.ed_bay_utilization_pct >= 0.0 && summary.ed_bay_utilization_pct <= 100.0,
            "ED utilisation must remain in [0, 100]");
    require(summary.nurse_utilization_pct >= 0.0 && summary.nurse_utilization_pct <= 100.0,
            "nurse utilisation must remain in [0, 100]");
    require(summary.physician_utilization_pct >= 0.0 && summary.physician_utilization_pct <= 100.0,
            "physician utilisation must remain in [0, 100]");
    require(summary.inpatient_bed_utilization_pct >= 0.0 && summary.inpatient_bed_utilization_pct <= 100.0,
            "ward utilisation must remain in [0, 100]");

    for (const auto& point : result.timeline) {
        require(point.ed_occupied <= config.ed_bays, "ED occupancy must not exceed bay capacity");
        require(point.nurses_in_use <= config.nurses, "nurse usage must not exceed available staff");
        require(point.physicians_in_use <= config.physicians,
                "physician usage must not exceed available staff");
        require(point.inpatient <= config.inpatient_beds, "inpatient census must not exceed bed capacity");
    }
}

void test_maximum_ward_capacity_does_not_overflow() {
    hecs::SimulationConfig config;
    config.horizon_hours = 720;
    config.arrivals_per_hour = 2.0;
    config.ed_bays = 16;
    config.nurses = 32;
    config.physicians = 16;
    config.inpatient_beds = 100000;
    config.seed = 1234;
    config.critical_probability = 1.0;
    config.urgent_probability = 0.0;
    config.standard_probability = 0.0;
    config.critical_admission_probability = 1.0;
    config.urgent_admission_probability = 1.0;
    config.standard_admission_probability = 1.0;

    const auto result = hecs::run_simulation(config);
    require(result.summary.admission_requests > 0, "boundary scenario must include admission requests");
    require(result.summary.ward_admissions > 0, "boundary scenario must include ward admissions");
    require(std::isfinite(result.summary.inpatient_bed_utilization_pct),
            "ward utilisation must remain finite at maximum capacity and horizon");
    require(result.summary.inpatient_bed_utilization_pct > 0.0 &&
                result.summary.inpatient_bed_utilization_pct <= 100.0,
            "ward utilisation must be positive and bounded for occupied high-capacity wards");
}

void test_flat_arrival_profile_is_constant() {
    for (int minute = 0; minute < 4 * 24 * 60; minute += 37) {
        require(std::abs(hecs::arrival_rate_multiplier(hecs::ArrivalProfile::Flat, minute) - 1.0) < 1e-12,
                "flat profile must use a constant multiplier of one");
    }
}

void test_diurnal_profile_is_normalized_and_periodic() {
    double multiplier_sum = 0.0;
    for (int hour = 0; hour < 24; ++hour) {
        multiplier_sum += hecs::arrival_rate_multiplier(hecs::ArrivalProfile::Diurnal, hour * 60);
    }
    require(std::abs(multiplier_sum / 24.0 - 1.0) < 1e-12,
            "diurnal profile must preserve the configured daily mean");
    require(hecs::arrival_rate_multiplier(hecs::ArrivalProfile::Diurnal, 18 * 60) >
                hecs::arrival_rate_multiplier(hecs::ArrivalProfile::Diurnal, 3 * 60),
            "illustrative evening arrivals must exceed the overnight trough");
    require(std::abs(hecs::arrival_rate_multiplier(hecs::ArrivalProfile::Diurnal, 180) -
                     hecs::arrival_rate_multiplier(hecs::ArrivalProfile::Diurnal, 1620)) < 1e-12,
            "diurnal profile must repeat every 24 hours");

    bool rejected_negative_minute = false;
    try {
        static_cast<void>(hecs::arrival_rate_multiplier(hecs::ArrivalProfile::Diurnal, -1));
    } catch (const std::invalid_argument&) {
        rejected_negative_minute = true;
    }
    require(rejected_negative_minute, "negative simulation minutes must be rejected");
}

void test_diurnal_simulation_is_reproducible_and_records_effective_rate() {
    hecs::SimulationConfig config;
    config.horizon_hours = 48;
    config.step_minutes = 17;
    config.arrival_profile = hecs::ArrivalProfile::Diurnal;
    config.seed = 4401;
    const auto first = hecs::run_simulation(config);
    const auto second = hecs::run_simulation(config);

    require(first.summary.total_arrivals == second.summary.total_arrivals,
            "diurnal simulation must be repeatable with the same seed");
    require(first.timeline.size() == second.timeline.size(),
            "diurnal timeline must be repeatable");
    require(first.timeline.size() >= 48,
            "diurnal simulation must preserve hour boundaries in its timeline");

    bool saw_different_rates = false;
    const double first_rate = first.timeline.front().expected_arrivals_per_hour;
    for (std::size_t index = 0; index < first.timeline.size(); ++index) {
        require(std::abs(first.timeline[index].expected_arrivals_per_hour -
                         second.timeline[index].expected_arrivals_per_hour) < 1e-12,
                "same profile and seed must produce the same effective arrival rates");
        if (std::abs(first.timeline[index].expected_arrivals_per_hour - first_rate) > 1e-9) {
            saw_different_rates = true;
        }
    }
    require(saw_different_rates, "diurnal timeline must contain time-varying expected arrival rates");
}

void test_diurnal_profile_preserves_expected_daily_volume() {
    hecs::SimulationConfig config;
    config.horizon_hours = 48;
    config.step_minutes = 17;
    config.arrivals_per_hour = 9.25;
    config.arrival_profile = hecs::ArrivalProfile::Diurnal;
    config.seed = 8812;

    const auto result = hecs::run_simulation(config);
    double integrated_expected_arrivals = 0.0;
    for (std::size_t index = 0; index < result.timeline.size(); ++index) {
        const int end_minute = index + 1 < result.timeline.size()
            ? result.timeline[index + 1].minute
            : config.horizon_hours * 60;
        const int duration_minutes = end_minute - result.timeline[index].minute;
        require(duration_minutes > 0, "timeline intervals must have positive duration");
        integrated_expected_arrivals +=
            result.timeline[index].expected_arrivals_per_hour *
            static_cast<double>(duration_minutes) / 60.0;
    }

    const double configured_expected_arrivals =
        config.arrivals_per_hour * static_cast<double>(config.horizon_hours);
    require(std::abs(integrated_expected_arrivals - configured_expected_arrivals) < 1e-8,
            "diurnal profile must preserve expected arrivals over complete 24-hour days");
}

void test_patient_flow_is_conserved() {
    hecs::SimulationConfig config;
    config.horizon_hours = 72;
    config.arrivals_per_hour = 20.0;
    config.ed_bays = 8;
    config.nurses = 10;
    config.physicians = 4;
    config.inpatient_beds = 12;
    config.seed = 991;

    const auto result = hecs::run_simulation(config);
    const auto& summary = result.summary;
    const long long accounted_for =
        static_cast<long long>(summary.current_waiting) +
        static_cast<long long>(summary.current_in_treatment) +
        static_cast<long long>(summary.current_boarding) +
        static_cast<long long>(summary.current_inpatient) +
        static_cast<long long>(summary.discharges) +
        static_cast<long long>(summary.inpatient_discharges);

    require(accounted_for == static_cast<long long>(summary.total_arrivals),
            "every arrival must be present in one current state or an exit count");
    require(summary.completed_ed_encounters == summary.discharges + summary.admission_requests,
            "every completed ED encounter must be a discharge or an admission request");
    require(summary.ward_admissions ==
                summary.current_inpatient + summary.inpatient_discharges,
            "every ward admission must be current or have completed an inpatient stay");
}

void test_priority_scheduler_skips_resource_infeasible_critical_queue() {
    hecs::SimulationConfig config;
    config.horizon_hours = 24;
    config.arrivals_per_hour = 30.0;
    config.ed_bays = 1;
    config.nurses = 1;
    config.physicians = 1;
    config.inpatient_beds = 0;
    config.critical_probability = 0.5;
    config.urgent_probability = 0.5;
    config.standard_probability = 0.0;
    config.critical_admission_probability = 0.0;
    config.urgent_admission_probability = 0.0;
    config.standard_admission_probability = 0.0;
    config.seed = 42;

    const auto result = hecs::run_simulation(config);
    require(result.summary.completed_ed_encounters > 0,
            "urgent patients must be treated even when critical patients need unavailable second nurses");
    require(result.summary.current_waiting > 0,
            "critical patients must remain waiting when the configured nurse capacity cannot serve them");
    require(result.summary.peak_ed_occupancy <= config.ed_bays,
            "priority scheduling must preserve ED bay capacity");
}

void test_monte_carlo_captures_first_replication_without_changing_results() {
    hecs::SimulationConfig config;
    config.horizon_hours = 8;
    config.arrivals_per_hour = 7.0;
    config.arrival_profile = hecs::ArrivalProfile::Diurnal;
    config.seed = 9983;

    hecs::SimulationResult captured;
    const auto monte_carlo = hecs::run_monte_carlo(config, 4, &captured);
    const auto expected = hecs::run_simulation(config);

    require(captured.summary.total_arrivals == expected.summary.total_arrivals,
            "captured time series must belong to the first replication seed");
    require(captured.summary.completed_ed_encounters == expected.summary.completed_ed_encounters,
            "captured summary must match an independent first-seed run");
    require(captured.timeline.size() == expected.timeline.size(),
            "captured first replication must include the complete timeline");
    require(!captured.timeline.empty() && !expected.timeline.empty(),
            "captured first replication must include timeline samples");
    require(captured.timeline.front().minute == expected.timeline.front().minute &&
                std::abs(captured.timeline.front().expected_arrivals_per_hour -
                         expected.timeline.front().expected_arrivals_per_hour) < 1e-12,
            "captured first replication must preserve the first timeline sample");
    require(monte_carlo.first_seed == config.seed,
            "Monte Carlo provenance must continue to identify the first replication seed");
}

void test_monte_carlo_rejects_invalid_replication_counts() {
    hecs::SimulationConfig config;
    bool rejected_low = false;
    bool rejected_high = false;
    try {
        static_cast<void>(hecs::run_monte_carlo(config, 1));
    } catch (const std::invalid_argument&) {
        rejected_low = true;
    }
    try {
        static_cast<void>(hecs::run_monte_carlo(config, 1001));
    } catch (const std::invalid_argument&) {
        rejected_high = true;
    }
    require(rejected_low, "Monte Carlo API must reject fewer than two replications");
    require(rejected_high, "Monte Carlo API must reject more than 1000 replications");
}

void test_monte_carlo_estimates_are_reproducible_and_bounded() {
    hecs::SimulationConfig config;
    config.horizon_hours = 12;
    config.arrivals_per_hour = 6.0;
    config.arrival_profile = hecs::ArrivalProfile::Diurnal;
    config.seed = 4294967290U;

    const auto first = hecs::run_monte_carlo(config, 20);
    const auto second = hecs::run_monte_carlo(config, 20);
    require(first.replications == 20, "Monte Carlo result must report its replication count");
    require(first.first_seed == config.seed, "first replication must use the configured seed");
    require(first.last_seed == 13U, "seed sequence must wrap safely at the 32-bit boundary");
    require(std::abs(first.total_arrivals.mean - second.total_arrivals.mean) < 1e-12,
            "same seed range must reproduce the Monte Carlo mean");
    require(std::abs(first.total_arrivals.standard_deviation -
                     second.total_arrivals.standard_deviation) < 1e-12,
            "same seed range must reproduce the Monte Carlo standard deviation");
    require(std::abs(first.average_wait_minutes.confidence_interval_95_lower -
                     second.average_wait_minutes.confidence_interval_95_lower) < 1e-12,
            "same seed range must reproduce the confidence interval");
    require(first.total_arrivals.standard_deviation > 0.0,
            "independent seeds should produce measurable arrival variation");
    require(first.average_wait_minutes.confidence_interval_95_lower <=
                first.average_wait_minutes.mean &&
                first.average_wait_minutes.mean <=
                first.average_wait_minutes.confidence_interval_95_upper,
            "confidence interval must contain its estimated mean");
    require(first.ed_bay_utilization_pct.confidence_interval_95_lower <=
                first.ed_bay_utilization_pct.mean &&
                first.ed_bay_utilization_pct.mean <=
                first.ed_bay_utilization_pct.confidence_interval_95_upper,
            "resource utilisation interval must contain its estimated mean");
}

}  // namespace

int main() {
    const struct TestCase {
        const char* name;
        void (*run)();
    } tests[] = {
        {"default configuration", test_default_configuration_is_valid},
        {"invalid configuration", test_invalid_configuration_is_rejected},
        {"zero arrivals", test_zero_arrivals_produce_empty_simulation},
        {"reproducible seed", test_seed_makes_simulation_reproducible},
        {"boarding without ward beds", test_zero_ward_beds_can_create_boarding},
        {"bounded resource utilisation", test_resource_utilisation_is_bounded},
        {"maximum ward capacity does not overflow", test_maximum_ward_capacity_does_not_overflow},
        {"patient flow is conserved", test_patient_flow_is_conserved},
        {"resource-infeasible critical queue does not block urgent patients",
         test_priority_scheduler_skips_resource_infeasible_critical_queue},
        {"Monte Carlo first replication capture",
         test_monte_carlo_captures_first_replication_without_changing_results},
        {"flat arrival profile", test_flat_arrival_profile_is_constant},
        {"diurnal arrival profile", test_diurnal_profile_is_normalized_and_periodic},
        {"diurnal simulation timeline", test_diurnal_simulation_is_reproducible_and_records_effective_rate},
        {"diurnal expected daily volume", test_diurnal_profile_preserves_expected_daily_volume},
        {"Monte Carlo rejects invalid replication counts", test_monte_carlo_rejects_invalid_replication_counts},
        {"Monte Carlo statistics and reproducibility", test_monte_carlo_estimates_are_reproducible_and_bounded}
    };

    int failures = 0;
    for (const auto& test : tests) {
        try {
            test.run();
            std::cout << "[PASS] " << test.name << '\n';
        } catch (const std::exception& error) {
            ++failures;
            std::cerr << "[FAIL] " << test.name << ": " << error.what() << '\n';
        }
    }
    std::cout << (sizeof(tests) / sizeof(tests[0]) - static_cast<std::size_t>(failures))
              << '/' << sizeof(tests) / sizeof(tests[0]) << " tests passed\n";
    return failures == 0 ? 0 : 1;
}
