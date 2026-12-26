#include "hecs/simulator.hpp"

#include <charconv>
#include <cstdlib>
#include <cmath>
#include <cstdint>
#include <exception>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {

int parse_integer(std::string_view value, const std::string& option) {
    int parsed{};
    const char* begin = value.data();
    const char* end = begin + value.size();
    const auto result = std::from_chars(begin, end, parsed);
    if (result.ec != std::errc{} || result.ptr != end) {
        throw std::invalid_argument(option + " expects an integer value.");
    }
    return parsed;
}

std::uint32_t parse_seed(const std::string& value) {
    std::uint32_t parsed{};
    const char* begin = value.data();
    const char* end = begin + value.size();
    const auto result = std::from_chars(begin, end, parsed);
    if (result.ec != std::errc{} || result.ptr != end) {
        throw std::invalid_argument("--seed expects an unsigned 32-bit integer.");
    }
    return parsed;
}

double parse_number(const std::string& value, const std::string& option) {
    std::size_t parsed_chars = 0;
    double parsed = 0.0;
    try {
        parsed = std::stod(value, &parsed_chars);
    } catch (const std::exception&) {
        throw std::invalid_argument(option + " expects a numeric value.");
    }
    if (parsed_chars != value.size() || !std::isfinite(parsed)) {
        throw std::invalid_argument(option + " expects a finite numeric value.");
    }
    return parsed;
}

const char* arrival_profile_name(hecs::ArrivalProfile profile) {
    switch (profile) {
        case hecs::ArrivalProfile::Flat:
            return "flat";
        case hecs::ArrivalProfile::Diurnal:
            return "diurnal";
    }
    return "unknown";
}

void print_help(std::ostream& output) {
    output << "HECS - Hospital Emergency Capacity Simulation Environment\n\n"
           << "Usage: hecs_sim [options]\n\n"
           << "Options:\n"
           << "  --hours N           Simulation horizon in hours (1-720; default 24)\n"
           << "  --step-minutes N    Simulation time step in minutes (1-60; default 5)\n"
           << "  --arrival-rate N    Expected arrivals per hour (0-10000; default 8)\n"
           << "  --arrival-profile P Arrival pattern: flat or diurnal (default flat)\n"
           << "  --ed-bays N         Emergency treatment bays (1-10000; default 12)\n"
           << "  --nurses N          Available nurses (1-10000; default 8)\n"
           << "  --physicians N      Available physicians (1-10000; default 4)\n"
           << "  --ward-beds N       Inpatient beds (0-100000; default 30)\n"
           << "  --critical-share N  Critical patient share (0-1; default 0.10)\n"
           << "  --urgent-share N    Urgent patient share (0-1; default 0.30)\n"
           << "  --standard-share N  Standard patient share (0-1; default 0.60)\n"
           << "  --critical-admission-probability N  Critical admission probability (0-1; default 0.75)\n"
           << "  --urgent-admission-probability N    Urgent admission probability (0-1; default 0.35)\n"
           << "  --standard-admission-probability N  Standard admission probability (0-1; default 0.10)\n"
           << "  Acuity shares must sum to 1.0.\n"
           << "  --seed N            First reproducible random seed (default 42)\n"
           << "  --replications N    Independent runs (1-1000; default 1; use 2+ for Monte Carlo)\n"
           << "  --csv PATH          Write one run's time series to PATH\n"
           << "  --summary-csv PATH  Write Monte Carlo metric estimates to PATH (requires 2+ replications)\n"
           << "  --json PATH         Write structured JSON scenario, metrics and timeline output\n"
           << "  --help              Show this help text\n\n"
           << "The model is for operational planning and education, not clinical decisions.\n";
}

struct CommandLineOptions {
    hecs::SimulationConfig config;
    std::string csv_path;
    std::string summary_csv_path;
    std::string json_path;
    int replications{1};
};

CommandLineOptions parse_arguments(int argc, char* argv[]) {
    CommandLineOptions options;
    for (int index = 1; index < argc; ++index) {
        const std::string option = argv[index];
        if (option == "--help" || option == "-h") {
            print_help(std::cout);
            std::exit(0);
        }
        if (index + 1 >= argc) {
            throw std::invalid_argument("Missing value for " + option + ".");
        }
        const std::string value = argv[++index];
        if (option == "--hours") {
            options.config.horizon_hours = parse_integer(value, option);
        } else if (option == "--step-minutes") {
            options.config.step_minutes = parse_integer(value, option);
        } else if (option == "--arrival-rate") {
            options.config.arrivals_per_hour = parse_number(value, option);
        } else if (option == "--arrival-profile") {
            if (value == "flat") {
                options.config.arrival_profile = hecs::ArrivalProfile::Flat;
            } else if (value == "diurnal") {
                options.config.arrival_profile = hecs::ArrivalProfile::Diurnal;
            } else {
                throw std::invalid_argument("--arrival-profile must be flat or diurnal.");
            }
        } else if (option == "--ed-bays") {
            options.config.ed_bays = parse_integer(value, option);
        } else if (option == "--nurses") {
            options.config.nurses = parse_integer(value, option);
        } else if (option == "--physicians") {
            options.config.physicians = parse_integer(value, option);
        } else if (option == "--ward-beds") {
            options.config.inpatient_beds = parse_integer(value, option);
        } else if (option == "--critical-share") {
            options.config.critical_probability = parse_number(value, option);
        } else if (option == "--urgent-share") {
            options.config.urgent_probability = parse_number(value, option);
        } else if (option == "--standard-share") {
            options.config.standard_probability = parse_number(value, option);
        } else if (option == "--critical-admission-probability") {
            options.config.critical_admission_probability = parse_number(value, option);
        } else if (option == "--urgent-admission-probability") {
            options.config.urgent_admission_probability = parse_number(value, option);
        } else if (option == "--standard-admission-probability") {
            options.config.standard_admission_probability = parse_number(value, option);
        } else if (option == "--seed") {
            options.config.seed = parse_seed(value);
        } else if (option == "--replications") {
            options.replications = parse_integer(value, option);
        } else if (option == "--csv") {
            options.csv_path = value;
            if (options.csv_path.empty()) {
                throw std::invalid_argument("--csv path must not be empty.");
            }
        } else if (option == "--summary-csv") {
            options.summary_csv_path = value;
            if (options.summary_csv_path.empty()) {
                throw std::invalid_argument("--summary-csv path must not be empty.");
            }
        } else if (option == "--json") {
            options.json_path = value;
            if (options.json_path.empty()) {
                throw std::invalid_argument("--json path must not be empty.");
            }
        } else {
            throw std::invalid_argument("Unknown option: " + option + ". Use --help for usage.");
        }
    }
    if (options.replications < 1 || options.replications > 1000) {
        throw std::invalid_argument("--replications must be between 1 and 1000.");
    }
    if (!options.summary_csv_path.empty() && options.replications < 2) {
        throw std::invalid_argument("--summary-csv requires --replications between 2 and 1000.");
    }
    hecs::validate_config(options.config);
    return options;
}

void write_csv(const std::string& path, const hecs::SimulationResult& result) {
    std::ofstream output(path);
    if (!output) {
        throw std::runtime_error("Could not open CSV output file: " + path);
    }
    output << std::setprecision(12);
    output << "minute,expected_arrivals_per_hour,waiting,in_treatment,boarding,inpatient,ed_occupied,nurses_in_use,physicians_in_use\n";
    for (const auto& point : result.timeline) {
        output << point.minute << ',' << point.expected_arrivals_per_hour << ','
               << point.waiting << ',' << point.in_treatment << ','
               << point.boarding << ',' << point.inpatient << ',' << point.ed_occupied << ','
               << point.nurses_in_use << ',' << point.physicians_in_use << '\n';
    }
    if (!output) {
        throw std::runtime_error("Failed while writing CSV output file: " + path);
    }
}

void write_json_metric(std::ostream& output, const hecs::MetricEstimate& metric) {
    output << "{\"mean\":" << metric.mean
           << ",\"standard_deviation\":" << metric.standard_deviation
           << ",\"confidence_interval_95_lower\":" << metric.confidence_interval_95_lower
           << ",\"confidence_interval_95_upper\":" << metric.confidence_interval_95_upper << '}';
}

void write_json(const std::string& path,
                const hecs::SimulationConfig& config,
                const hecs::SimulationResult& first_run,
                const hecs::MonteCarloSummary* monte_carlo,
                int replications) {
    std::ofstream output(path);
    if (!output) {
        throw std::runtime_error("Could not open JSON output file: " + path);
    }
    output << std::setprecision(17);
    output << "{\n  \"schema_version\":1,\n"
           << "  \"mode\":\"" << (monte_carlo == nullptr ? "single" : "monte_carlo") << "\",\n"
           << "  \"scenario\":{"
           << "\"horizon_hours\":" << config.horizon_hours
           << ",\"step_minutes\":" << config.step_minutes
           << ",\"arrivals_per_hour\":" << config.arrivals_per_hour
           << ",\"arrival_profile\":\"" << arrival_profile_name(config.arrival_profile) << "\""
           << ",\"ed_bays\":" << config.ed_bays
           << ",\"nurses\":" << config.nurses
           << ",\"physicians\":" << config.physicians
           << ",\"inpatient_beds\":" << config.inpatient_beds
           << ",\"seed\":" << config.seed
           << ",\"replications\":" << replications
           << ",\"critical_share\":" << config.critical_probability
           << ",\"urgent_share\":" << config.urgent_probability
           << ",\"standard_share\":" << config.standard_probability
           << ",\"critical_admission_probability\":" << config.critical_admission_probability
           << ",\"urgent_admission_probability\":" << config.urgent_admission_probability
           << ",\"standard_admission_probability\":" << config.standard_admission_probability << "},\n";

    if (monte_carlo == nullptr) {
        const auto& summary = first_run.summary;
        output << "  \"summary\":{"
               << "\"total_arrivals\":" << summary.total_arrivals
               << ",\"completed_ed_encounters\":" << summary.completed_ed_encounters
               << ",\"discharges\":" << summary.discharges
               << ",\"inpatient_discharges\":" << summary.inpatient_discharges
               << ",\"admission_requests\":" << summary.admission_requests
               << ",\"ward_admissions\":" << summary.ward_admissions
               << ",\"current_waiting\":" << summary.current_waiting
               << ",\"current_in_treatment\":" << summary.current_in_treatment
               << ",\"current_boarding\":" << summary.current_boarding
               << ",\"current_inpatient\":" << summary.current_inpatient
               << ",\"max_waiting_queue\":" << summary.max_waiting_queue
               << ",\"peak_ed_occupancy\":" << summary.peak_ed_occupancy
               << ",\"max_wait_minutes\":" << summary.max_wait_minutes
               << ",\"average_wait_minutes\":" << summary.average_wait_minutes
               << ",\"p95_wait_minutes\":" << summary.p95_wait_minutes
               << ",\"ed_bay_utilization_pct\":" << summary.ed_bay_utilization_pct
               << ",\"nurse_utilization_pct\":" << summary.nurse_utilization_pct
               << ",\"physician_utilization_pct\":" << summary.physician_utilization_pct
               << ",\"inpatient_bed_utilization_pct\":" << summary.inpatient_bed_utilization_pct
               << "},\n  \"monte_carlo\":null,\n";
    } else {
        output << "  \"summary\":null,\n  \"monte_carlo\":{"
               << "\"replications\":" << monte_carlo->replications
               << ",\"first_seed\":" << monte_carlo->first_seed
               << ",\"last_seed\":" << monte_carlo->last_seed
               << ",\"metrics\":{";
        const auto metric = [&output](const char* name, const hecs::MetricEstimate& estimate) {
            output << "\"" << name << "\":";
            write_json_metric(output, estimate);
        };
        metric("total_arrivals", monte_carlo->total_arrivals); output << ',';
        metric("completed_ed_encounters", monte_carlo->completed_ed_encounters); output << ',';
        metric("admission_requests", monte_carlo->admission_requests); output << ',';
        metric("ward_admissions", monte_carlo->ward_admissions); output << ',';
        metric("current_waiting", monte_carlo->current_waiting); output << ',';
        metric("current_boarding", monte_carlo->current_boarding); output << ',';
        metric("average_wait_minutes", monte_carlo->average_wait_minutes); output << ',';
        metric("p95_wait_minutes", monte_carlo->p95_wait_minutes); output << ',';
        metric("peak_ed_occupancy", monte_carlo->peak_ed_occupancy); output << ',';
        metric("ed_bay_utilization_pct", monte_carlo->ed_bay_utilization_pct); output << ',';
        metric("nurse_utilization_pct", monte_carlo->nurse_utilization_pct); output << ',';
        metric("physician_utilization_pct", monte_carlo->physician_utilization_pct); output << ',';
        metric("inpatient_bed_utilization_pct", monte_carlo->inpatient_bed_utilization_pct);
        output << "}},\n";
    }

    output << "  \"timeline\":[";
    for (std::size_t index = 0; index < first_run.timeline.size(); ++index) {
        const auto& point = first_run.timeline[index];
        if (index > 0) output << ',';
        output << "\n    {\"minute\":" << point.minute
               << ",\"expected_arrivals_per_hour\":" << point.expected_arrivals_per_hour
               << ",\"waiting\":" << point.waiting
               << ",\"in_treatment\":" << point.in_treatment
               << ",\"boarding\":" << point.boarding
               << ",\"inpatient\":" << point.inpatient
               << ",\"ed_occupied\":" << point.ed_occupied
               << ",\"nurses_in_use\":" << point.nurses_in_use
               << ",\"physicians_in_use\":" << point.physicians_in_use << '}';
    }
    if (!first_run.timeline.empty()) output << '\n';
    output << "  ],\n  \"limitations\":["
           << "\"Illustrative operational model; not clinically validated.\","
           << "\"Do not use for patient-level triage, diagnosis or treatment decisions.\","
           << "\"Monte Carlo intervals describe sampling variation under selected assumptions only.\"]\n}\n";
    if (!output) {
        throw std::runtime_error("Failed while writing JSON output file: " + path);
    }
}

void write_monte_carlo_csv(const std::string& path, const hecs::MonteCarloSummary& summary) {
    std::ofstream output(path);
    if (!output) {
        throw std::runtime_error("Could not open Monte Carlo CSV output file: " + path);
    }
    output << std::setprecision(17);
    output << "metric,replications,first_seed,last_seed,mean,standard_deviation,confidence_interval_95_lower,confidence_interval_95_upper\n";
    const auto write_row = [&output, &summary](const char* metric, const hecs::MetricEstimate& estimate) {
        output << metric << ',' << summary.replications << ',' << summary.first_seed << ','
               << summary.last_seed << ',' << estimate.mean << ',' << estimate.standard_deviation << ','
               << estimate.confidence_interval_95_lower << ','
               << estimate.confidence_interval_95_upper << '\n';
    };
    write_row("Total arrivals", summary.total_arrivals);
    write_row("Completed ED encounters", summary.completed_ed_encounters);
    write_row("Admission requests", summary.admission_requests);
    write_row("Ward admissions", summary.ward_admissions);
    write_row("Waiting at horizon", summary.current_waiting);
    write_row("Boarding at horizon", summary.current_boarding);
    write_row("Average wait", summary.average_wait_minutes);
    write_row("95th percentile wait", summary.p95_wait_minutes);
    write_row("Peak ED occupancy", summary.peak_ed_occupancy);
    write_row("ED bay utilisation", summary.ed_bay_utilization_pct);
    write_row("Nurse utilisation", summary.nurse_utilization_pct);
    write_row("Physician utilisation", summary.physician_utilization_pct);
    write_row("Ward bed utilisation", summary.inpatient_bed_utilization_pct);
    if (!output) {
        throw std::runtime_error("Failed while writing Monte Carlo CSV output file: " + path);
    }
}

void print_scenario(const hecs::SimulationConfig& config) {
    std::cout << std::fixed << std::setprecision(1)
              << "Horizon:                  " << config.horizon_hours << " hours\n"
              << "Average arrival rate:    " << config.arrivals_per_hour << " patients/hour\n"
              << "Arrival profile:         " << arrival_profile_name(config.arrival_profile) << "\n"
              << "ED bays / nurses / MDs:   " << config.ed_bays << " / " << config.nurses
              << " / " << config.physicians << "\n"
              << "Inpatient beds:           " << config.inpatient_beds << "\n"
              << "Acuity shares (C/U/S):    " << config.critical_probability * 100.0 << "% / "
              << config.urgent_probability * 100.0 << "% / "
              << config.standard_probability * 100.0 << "%\n"
              << "Admission probabilities: " << config.critical_admission_probability * 100.0 << "% / "
              << config.urgent_admission_probability * 100.0 << "% / "
              << config.standard_admission_probability * 100.0 << "%\n";
}

void print_summary(const hecs::SimulationConfig& config, const hecs::SimulationSummary& summary) {
    std::cout << std::fixed << std::setprecision(1)
              << "HECS simulation completed\n"
              << "-------------------------\n";
    print_scenario(config);
    std::cout << "Random seed:              " << config.seed << "\n"
              << "Total arrivals:           " << summary.total_arrivals << "\n"
              << "Completed ED encounters:  " << summary.completed_ed_encounters << "\n"
              << "ED discharges:            " << summary.discharges << "\n"
              << "Inpatient discharges:      " << summary.inpatient_discharges << "\n"
              << "Admission requests:       " << summary.admission_requests << "\n"
              << "Ward admissions:          " << summary.ward_admissions << "\n"
              << "Waiting at horizon:       " << summary.current_waiting << "\n"
              << "In treatment at horizon:  " << summary.current_in_treatment << "\n"
              << "Boarding at horizon:      " << summary.current_boarding << "\n"
              << "Inpatients at horizon:    " << summary.current_inpatient << "\n"
              << "Average wait:             " << summary.average_wait_minutes << " minutes\n"
              << "95th percentile wait:     " << summary.p95_wait_minutes << " minutes\n"
              << "Peak ED occupancy:        " << summary.peak_ed_occupancy << '/' << config.ed_bays << "\n"
              << "ED bay utilisation:       " << summary.ed_bay_utilization_pct << "%\n"
              << "Nurse utilisation:        " << summary.nurse_utilization_pct << "%\n"
              << "Physician utilisation:    " << summary.physician_utilization_pct << "%\n"
              << "Ward bed utilisation:     " << summary.inpatient_bed_utilization_pct << "%\n";
}

void print_estimate(const char* label, const hecs::MetricEstimate& metric, const char* unit) {
    std::cout << std::left << std::setw(27) << label
              << " mean " << std::setw(10) << metric.mean
              << " SD " << std::setw(10) << metric.standard_deviation
              << " 95% t CI [" << metric.confidence_interval_95_lower
              << ", " << metric.confidence_interval_95_upper << "]" << unit << '\n';
}

void print_monte_carlo_summary(
    const hecs::SimulationConfig& config,
    const hecs::MonteCarloSummary& summary) {
    std::cout << std::fixed << std::setprecision(2)
              << "HECS Monte Carlo simulation completed\n"
              << "--------------------------------------\n";
    print_scenario(config);
    std::cout << "Replications:             " << summary.replications << "\n"
              << "Seed range:               " << summary.first_seed << " to " << summary.last_seed << "\n\n"
              << "Metric estimates across independent runs\n"
              << "(mean, sample SD, approximate two-sided 95% Student-t interval)\n";
    print_estimate("Total arrivals", summary.total_arrivals, " patients");
    print_estimate("Completed ED encounters", summary.completed_ed_encounters, " patients");
    print_estimate("Admission requests", summary.admission_requests, " patients");
    print_estimate("Ward admissions", summary.ward_admissions, " patients");
    print_estimate("Waiting at horizon", summary.current_waiting, " patients");
    print_estimate("Boarding at horizon", summary.current_boarding, " patients");
    print_estimate("Average wait", summary.average_wait_minutes, " minutes");
    print_estimate("95th percentile wait", summary.p95_wait_minutes, " minutes");
    print_estimate("Peak ED occupancy", summary.peak_ed_occupancy, " bays");
    print_estimate("ED bay utilisation", summary.ed_bay_utilization_pct, "%");
    print_estimate("Nurse utilisation", summary.nurse_utilization_pct, "%");
    print_estimate("Physician utilisation", summary.physician_utilization_pct, "%");
    print_estimate("Ward bed utilisation", summary.inpatient_bed_utilization_pct, "%");
}

}  // namespace

int main(int argc, char* argv[]) {
    try {
        const CommandLineOptions options = parse_arguments(argc, argv);
        if (options.replications == 1) {
            const hecs::SimulationResult result = hecs::run_simulation(options.config);
            print_summary(options.config, result.summary);
            if (!options.csv_path.empty()) {
                write_csv(options.csv_path, result);
                std::cout << "CSV time series:          " << options.csv_path << '\n';
            }
            if (!options.json_path.empty()) {
                write_json(options.json_path, options.config, result, nullptr, 1);
                std::cout << "JSON result:              " << options.json_path << '\n';
            }
        } else {
            hecs::SimulationResult first_run;
            const hecs::MonteCarloSummary summary = hecs::run_monte_carlo(
                options.config,
                options.replications,
                (options.csv_path.empty() && options.json_path.empty()) ? nullptr : &first_run);
            print_monte_carlo_summary(options.config, summary);
            if (!options.summary_csv_path.empty()) {
                write_monte_carlo_csv(options.summary_csv_path, summary);
                std::cout << "Monte Carlo summary CSV:  " << options.summary_csv_path << '\n';
            }
            if (!options.csv_path.empty()) {
                write_csv(options.csv_path, first_run);
                std::cout << "CSV time series:          " << options.csv_path
                          << " (first replication only; seed " << options.config.seed << ")\n";
            }
            if (!options.json_path.empty()) {
                write_json(options.json_path, options.config, first_run, &summary, options.replications);
                std::cout << "JSON result:              " << options.json_path
                          << " (first replication timeline; seed " << options.config.seed << ")\n";
            }
        }
        std::cout << "\nPlanning model only; results are not clinical guidance.\n";
        return 0;
    } catch (const std::invalid_argument& error) {
        std::cerr << "Input error: " << error.what() << "\nUse --help for valid options.\n";
        return 2;
    } catch (const std::exception& error) {
        std::cerr << "Runtime error: " << error.what() << '\n';
        return 1;
    }
}
