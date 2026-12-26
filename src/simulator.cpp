#include "hecs/simulator.hpp"

#include <algorithm>
#include <array>
#include <deque>
#include <cmath>
#include <numeric>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

namespace hecs {
namespace {

struct Patient {
    int id{};
    Acuity acuity{Acuity::Standard};
    int arrival_minute{};
};

struct ActivePatient {
    Patient patient;
    int treatment_end_minute{};
    int nurses_required{};
    int physicians_required{};
};

struct InpatientStay {
    Patient patient;
    int discharge_minute{};
};

int priority(Acuity acuity) {
    return static_cast<int>(acuity);
}

double admission_probability(const SimulationConfig& config, Acuity acuity) {
    switch (acuity) {
        case Acuity::Critical:
            return config.critical_admission_probability;
        case Acuity::Urgent:
            return config.urgent_admission_probability;
        case Acuity::Standard:
            return config.standard_admission_probability;
    }
    return 0.0;
}

Acuity sample_acuity(const SimulationConfig& config, std::mt19937& generator) {
    std::discrete_distribution<int> distribution({
        config.critical_probability,
        config.urgent_probability,
        config.standard_probability,
    });
    return static_cast<Acuity>(distribution(generator));
}

int sample_treatment_minutes(Acuity acuity, std::mt19937& generator) {
    switch (acuity) {
        case Acuity::Critical:
            return std::uniform_int_distribution<int>(45, 120)(generator);
        case Acuity::Urgent:
            return std::uniform_int_distribution<int>(30, 100)(generator);
        case Acuity::Standard:
            return std::uniform_int_distribution<int>(15, 75)(generator);
    }
    return 60;
}

int sample_inpatient_minutes(std::mt19937& generator) {
    return std::uniform_int_distribution<int>(240, 960)(generator);
}

int nurses_required(Acuity acuity) {
    return acuity == Acuity::Critical ? 2 : 1;
}

void validate_probability(double value, const std::string& name) {
    if (!std::isfinite(value) || value < 0.0 || value > 1.0) {
        throw std::invalid_argument(name + " must be between 0 and 1.");
    }
}

}  // namespace

double arrival_rate_multiplier(ArrivalProfile profile, int minute_of_simulation) {
    if (minute_of_simulation < 0) {
        throw std::invalid_argument("Simulation minute must not be negative.");
    }

    switch (profile) {
        case ArrivalProfile::Flat:
            return 1.0;
        case ArrivalProfile::Diurnal: {
            // Illustrative hourly shape. Normalisation keeps the 24-hour mean at 1.0,
            // so selecting this profile redistributes arrivals rather than inflating
            // the expected daily arrival count.
            static constexpr std::array<double, 24> hourly_weights{
                0.55, 0.50, 0.48, 0.46, 0.48, 0.55,
                0.68, 0.82, 0.92, 0.98, 1.02, 1.05,
                1.08, 1.06, 1.04, 1.02, 1.08, 1.18,
                1.30, 1.38, 1.40, 1.30, 1.05, 0.85
            };
            const double total_weight =
                std::accumulate(hourly_weights.begin(), hourly_weights.end(), 0.0);
            const double average_weight = total_weight / static_cast<double>(hourly_weights.size());
            const auto hour = static_cast<std::size_t>((minute_of_simulation / 60) % 24);
            return hourly_weights[hour] / average_weight;
        }
    }

    throw std::invalid_argument("Unsupported arrival profile.");
}

void validate_config(const SimulationConfig& config) {
    if (config.horizon_hours < 1 || config.horizon_hours > 720) {
        throw std::invalid_argument("--hours must be between 1 and 720.");
    }
    if (config.step_minutes < 1 || config.step_minutes > 60) {
        throw std::invalid_argument("--step-minutes must be between 1 and 60.");
    }
    if (!std::isfinite(config.arrivals_per_hour) || config.arrivals_per_hour < 0.0 ||
        config.arrivals_per_hour > 10000.0) {
        throw std::invalid_argument("--arrival-rate must be finite and between 0 and 10000.");
    }
    if (config.ed_bays < 1 || config.ed_bays > 10000) {
        throw std::invalid_argument("--ed-bays must be between 1 and 10000.");
    }
    if (config.nurses < 1 || config.nurses > 10000) {
        throw std::invalid_argument("--nurses must be between 1 and 10000.");
    }
    if (config.physicians < 1 || config.physicians > 10000) {
        throw std::invalid_argument("--physicians must be between 1 and 10000.");
    }
    if (config.inpatient_beds < 0 || config.inpatient_beds > 100000) {
        throw std::invalid_argument("--ward-beds must be between 0 and 100000.");
    }
    if (config.arrival_profile != ArrivalProfile::Flat &&
        config.arrival_profile != ArrivalProfile::Diurnal) {
        throw std::invalid_argument("Unsupported arrival profile.");
    }

    validate_probability(config.critical_probability, "critical_probability");
    validate_probability(config.urgent_probability, "urgent_probability");
    validate_probability(config.standard_probability, "standard_probability");
    const double acuity_total = config.critical_probability + config.urgent_probability +
                                config.standard_probability;
    if (std::abs(acuity_total - 1.0) > 1e-9) {
        throw std::invalid_argument("Acuity probabilities must sum to 1.");
    }

    validate_probability(config.critical_admission_probability, "critical_admission_probability");
    validate_probability(config.urgent_admission_probability, "urgent_admission_probability");
    validate_probability(config.standard_admission_probability, "standard_admission_probability");
}

SimulationResult run_simulation(const SimulationConfig& config) {
    validate_config(config);

    std::mt19937 generator(config.seed);
    std::poisson_distribution<int> arrival_distribution;
    std::bernoulli_distribution admission_distribution;
    std::array<std::deque<Patient>, 3> waiting;
    std::size_t waiting_count = 0;
    std::vector<ActivePatient> active;
    std::vector<Patient> boarding;
    std::vector<InpatientStay> inpatients;
    std::vector<int> wait_times;

    SimulationResult result;
    SimulationSummary& summary = result.summary;
    const int horizon_minutes = config.horizon_hours * 60;
    int next_patient_id = 1;
    int nurses_in_use = 0;
    int physicians_in_use = 0;
    double ed_bay_minutes = 0.0;
    double nurse_minutes = 0.0;
    double physician_minutes = 0.0;
    double inpatient_bed_minutes = 0.0;
    int observed_minutes = 0;

    auto release_expired_inpatients = [&](int now) {
        const std::size_t previous_size = inpatients.size();
        inpatients.erase(
            std::remove_if(inpatients.begin(), inpatients.end(),
                           [now](const InpatientStay& stay) {
                               return stay.discharge_minute <= now;
                           }),
            inpatients.end());
        summary.inpatient_discharges += static_cast<int>(previous_size - inpatients.size());
    };

    auto transfer_boarding_patients = [&](int now) {
        std::stable_sort(boarding.begin(), boarding.end(), [](const Patient& left, const Patient& right) {
            if (priority(left.acuity) != priority(right.acuity)) {
                return priority(left.acuity) < priority(right.acuity);
            }
            if (left.arrival_minute != right.arrival_minute) {
                return left.arrival_minute < right.arrival_minute;
            }
            return left.id < right.id;
        });

        while (!boarding.empty() && static_cast<int>(inpatients.size()) < config.inpatient_beds) {
            const Patient patient = boarding.front();
            boarding.erase(boarding.begin());
            inpatients.push_back({patient, now + sample_inpatient_minutes(generator)});
            ++summary.ward_admissions;
        }
    };

    auto finish_treatment = [&](int now) {
        auto iterator = active.begin();
        while (iterator != active.end()) {
            if (iterator->treatment_end_minute > now) {
                ++iterator;
                continue;
            }

            nurses_in_use -= iterator->nurses_required;
            physicians_in_use -= iterator->physicians_required;
            admission_distribution = std::bernoulli_distribution(
                admission_probability(config, iterator->patient.acuity));
            if (admission_distribution(generator)) {
                ++summary.admission_requests;
                if (static_cast<int>(inpatients.size()) < config.inpatient_beds) {
                    inpatients.push_back({iterator->patient, now + sample_inpatient_minutes(generator)});
                    ++summary.ward_admissions;
                } else {
                    boarding.push_back(iterator->patient);
                }
            } else {
                ++summary.discharges;
            }
            ++summary.completed_ed_encounters;
            iterator = active.erase(iterator);
        }
    };

    auto start_treatment = [&](int now) {
        while (static_cast<int>(active.size() + boarding.size()) < config.ed_bays) {
            // Each acuity queue is FIFO. Checking one head per class preserves the
            // prior priority/arrival ordering without sorting or shifting the full queue.
            std::size_t selected_queue = waiting.size();
            for (std::size_t queue_index = 0; queue_index < waiting.size(); ++queue_index) {
                if (waiting[queue_index].empty()) {
                    continue;
                }

                const int required_nurses =
                    nurses_required(static_cast<Acuity>(queue_index));
                if (nurses_in_use + required_nurses <= config.nurses &&
                    physicians_in_use + 1 <= config.physicians) {
                    selected_queue = queue_index;
                    break;
                }
            }
            if (selected_queue == waiting.size()) {
                break;
            }

            const Patient patient = waiting[selected_queue].front();
            waiting[selected_queue].pop_front();
            --waiting_count;
            const int required_nurses = nurses_required(patient.acuity);
            const int required_physicians = 1;
            nurses_in_use += required_nurses;
            physicians_in_use += required_physicians;
            const int wait = now - patient.arrival_minute;
            wait_times.push_back(wait);
            summary.max_wait_minutes = std::max(summary.max_wait_minutes, wait);
            active.push_back({patient, now + sample_treatment_minutes(patient.acuity, generator),
                              required_nurses, required_physicians});
        }
    };

    for (int now = 0; now < horizon_minutes;) {
        // End each step at an hour boundary so the arrival-rate profile never changes
        // partway through a Poisson interval.
        const int minutes_until_hour_boundary = 60 - (now % 60);
        const int duration = std::min(
            {config.step_minutes, horizon_minutes - now, minutes_until_hour_boundary});
        release_expired_inpatients(now);
        finish_treatment(now);
        transfer_boarding_patients(now);

        const double profile_multiplier =
            arrival_rate_multiplier(config.arrival_profile, now);
        const double effective_arrivals_per_hour =
            config.arrivals_per_hour * profile_multiplier;
        const double expected_arrivals =
            effective_arrivals_per_hour * static_cast<double>(duration) / 60.0;
        int arrivals = 0;
        if (expected_arrivals > 0.0) {
            arrival_distribution = std::poisson_distribution<int>(expected_arrivals);
            arrivals = arrival_distribution(generator);
        }
        for (int index = 0; index < arrivals; ++index) {
            const Patient patient{next_patient_id++, sample_acuity(config, generator), now};
            const std::size_t queue_index =
                static_cast<std::size_t>(priority(patient.acuity));
            waiting[queue_index].push_back(patient);
            ++waiting_count;
        }
        summary.total_arrivals += arrivals;
        start_treatment(now);

        const int ed_occupied = static_cast<int>(active.size() + boarding.size());
        summary.max_waiting_queue = std::max(summary.max_waiting_queue,
                                             static_cast<int>(waiting_count));
        summary.peak_ed_occupancy = std::max(summary.peak_ed_occupancy, ed_occupied);
        result.timeline.push_back({now, effective_arrivals_per_hour,
                                   static_cast<int>(waiting_count), static_cast<int>(active.size()),
                                   static_cast<int>(boarding.size()), static_cast<int>(inpatients.size()),
                                   ed_occupied, nurses_in_use, physicians_in_use});

        ed_bay_minutes += static_cast<double>(ed_occupied * duration);
        nurse_minutes += static_cast<double>(nurses_in_use * duration);
        physician_minutes += static_cast<double>(physicians_in_use * duration);
        inpatient_bed_minutes += static_cast<double>(static_cast<int>(inpatients.size()) * duration);
        observed_minutes += duration;
        now += duration;
    }

    release_expired_inpatients(horizon_minutes);
    finish_treatment(horizon_minutes);
    transfer_boarding_patients(horizon_minutes);

    summary.current_waiting = static_cast<int>(waiting_count);
    summary.current_in_treatment = static_cast<int>(active.size());
    summary.current_boarding = static_cast<int>(boarding.size());
    summary.current_inpatient = static_cast<int>(inpatients.size());

    if (!wait_times.empty()) {
        const double total_wait = std::accumulate(wait_times.begin(), wait_times.end(), 0.0);
        summary.average_wait_minutes = total_wait / static_cast<double>(wait_times.size());
        std::sort(wait_times.begin(), wait_times.end());
        const auto percentile_index = static_cast<std::size_t>(
            std::ceil(0.95 * static_cast<double>(wait_times.size())) - 1.0);
        summary.p95_wait_minutes = static_cast<double>(wait_times[percentile_index]);
    }

    if (observed_minutes > 0) {
        // Convert operands before multiplying to avoid signed integer overflow
        // at the maximum supported horizon and inpatient-bed capacity.
        const double observed = static_cast<double>(observed_minutes);
        const double ed_capacity_minutes = static_cast<double>(config.ed_bays) * observed;
        const double nurse_capacity_minutes = static_cast<double>(config.nurses) * observed;
        const double physician_capacity_minutes = static_cast<double>(config.physicians) * observed;
        const double inpatient_capacity_minutes = static_cast<double>(config.inpatient_beds) * observed;
        summary.ed_bay_utilization_pct = 100.0 * ed_bay_minutes / ed_capacity_minutes;
        summary.nurse_utilization_pct = 100.0 * nurse_minutes / nurse_capacity_minutes;
        summary.physician_utilization_pct = 100.0 * physician_minutes / physician_capacity_minutes;
        if (inpatient_capacity_minutes > 0.0) {
            summary.inpatient_bed_utilization_pct =
                100.0 * inpatient_bed_minutes / inpatient_capacity_minutes;
        }
    }

    return result;
}

}  // namespace hecs
