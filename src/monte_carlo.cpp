#include "hecs/simulator.hpp"

#include <array>
#include <cmath>
#include <stdexcept>
#include <utility>

namespace hecs {
namespace {

class RunningStatistics {
public:
    void add(double value) {
        ++count_;
        const long double delta = static_cast<long double>(value) - mean_;
        mean_ += delta / static_cast<long double>(count_);
        const long double delta_after_update = static_cast<long double>(value) - mean_;
        sum_of_squares_ += delta * delta_after_update;
    }

    MetricEstimate estimate(int replications) const {
        const long double variance =
            sum_of_squares_ / static_cast<long double>(count_ - 1);
        const double standard_deviation = std::sqrt(static_cast<double>(variance));
        const double critical_value = student_t_critical_975(replications - 1);
        const double half_width =
            critical_value * standard_deviation / std::sqrt(static_cast<double>(replications));
        const double mean = static_cast<double>(mean_);
        return {
            mean,
            standard_deviation,
            mean - half_width,
            mean + half_width
        };
    }

private:
    static double student_t_critical_975(int degrees_of_freedom) {
        static constexpr std::array<double, 30> exact_table{
            12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
            2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
            2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042
        };
        if (degrees_of_freedom <= 30) {
            return exact_table[static_cast<std::size_t>(degrees_of_freedom - 1)];
        }

        // Cornish-Fisher expansion for the two-sided 95% Student-t quantile.
        constexpr double z = 1.959963984540054;
        const double df = static_cast<double>(degrees_of_freedom);
        const double z2 = z * z;
        const double z3 = z2 * z;
        const double z5 = z3 * z2;
        const double z7 = z5 * z2;
        const double first = (z3 + z) / (4.0 * df);
        const double second = (5.0 * z5 + 16.0 * z3 + 3.0 * z) /
                              (96.0 * df * df);
        const double third = (3.0 * z7 + 19.0 * z5 + 17.0 * z3 - 15.0 * z) /
                             (384.0 * df * df * df);
        return z + first + second + third;
    }

    int count_{};
    long double mean_{};
    long double sum_of_squares_{};
};

enum MetricIndex : std::size_t {
    TotalArrivals = 0,
    CompletedEdEncounters,
    AdmissionRequests,
    WardAdmissions,
    CurrentWaiting,
    CurrentBoarding,
    AverageWait,
    P95Wait,
    PeakEdOccupancy,
    EdBayUtilization,
    NurseUtilization,
    PhysicianUtilization,
    InpatientBedUtilization,
    MetricCount
};

}  // namespace

MonteCarloSummary run_monte_carlo(
    const SimulationConfig& config,
    int replications,
    SimulationResult* first_replication_result) {
    validate_config(config);
    if (replications < 2 || replications > 1000) {
        throw std::invalid_argument("--replications must be between 2 and 1000 for Monte Carlo runs.");
    }

    std::array<RunningStatistics, MetricCount> statistics;
    for (int replication = 0; replication < replications; ++replication) {
        SimulationConfig replication_config = config;
        replication_config.seed =
            config.seed + static_cast<std::uint32_t>(replication);
        SimulationResult replication_result = run_simulation(replication_config);
        const SimulationSummary& summary = replication_result.summary;

        statistics[TotalArrivals].add(static_cast<double>(summary.total_arrivals));
        statistics[CompletedEdEncounters].add(static_cast<double>(summary.completed_ed_encounters));
        statistics[AdmissionRequests].add(static_cast<double>(summary.admission_requests));
        statistics[WardAdmissions].add(static_cast<double>(summary.ward_admissions));
        statistics[CurrentWaiting].add(static_cast<double>(summary.current_waiting));
        statistics[CurrentBoarding].add(static_cast<double>(summary.current_boarding));
        statistics[AverageWait].add(summary.average_wait_minutes);
        statistics[P95Wait].add(summary.p95_wait_minutes);
        statistics[PeakEdOccupancy].add(static_cast<double>(summary.peak_ed_occupancy));
        statistics[EdBayUtilization].add(summary.ed_bay_utilization_pct);
        statistics[NurseUtilization].add(summary.nurse_utilization_pct);
        statistics[PhysicianUtilization].add(summary.physician_utilization_pct);
        statistics[InpatientBedUtilization].add(summary.inpatient_bed_utilization_pct);
        if (replication == 0 && first_replication_result != nullptr) {
            *first_replication_result = std::move(replication_result);
        }
    }

    const auto estimate = [&statistics, replications](MetricIndex index) {
        return statistics[index].estimate(replications);
    };

    return {
        replications,
        config.seed,
        config.seed + static_cast<std::uint32_t>(replications - 1),
        estimate(TotalArrivals),
        estimate(CompletedEdEncounters),
        estimate(AdmissionRequests),
        estimate(WardAdmissions),
        estimate(CurrentWaiting),
        estimate(CurrentBoarding),
        estimate(AverageWait),
        estimate(P95Wait),
        estimate(PeakEdOccupancy),
        estimate(EdBayUtilization),
        estimate(NurseUtilization),
        estimate(PhysicianUtilization),
        estimate(InpatientBedUtilization)
    };
}

}  // namespace hecs
