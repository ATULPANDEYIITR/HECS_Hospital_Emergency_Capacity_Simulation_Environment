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
           << "  --seed N            Reproducible random seed (default 42)\n"
           << "  --csv PATH          Write the simulation time series to PATH\n"
           << "  --help              Show this help text\n\n"
           << "The model is for operational planning and education, not clinical decisions.\n";
}

struct CommandLineOptions {
    hecs::SimulationConfig config;
    std::string csv_path;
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
        } else if (option == "--csv") {
            options.csv_path = value;
            if (options.csv_path.empty()) {
                throw std::invalid_argument("--csv path must not be empty.");
            }
        } else {
            throw std::invalid_argument("Unknown option: " + option + ". Use --help for usage.");
        }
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

void print_summary(const hecs::SimulationConfig& config, const hecs::SimulationSummary& summary) {
    std::cout << std::fixed << std::setprecision(1)
              << "HECS simulation completed\n"
              << "-------------------------\n"
              << "Horizon:                 " << config.horizon_hours << " hours\n"
              << "Average arrival rate:   " << config.arrivals_per_hour << " patients/hour\n"
              << "Arrival profile:        " << arrival_profile_name(config.arrival_profile) << "\n"
              << "ED bays / nurses / MDs:  " << config.ed_bays << " / " << config.nurses
              << " / " << config.physicians << "\n"
              << "Inpatient beds:          " << config.inpatient_beds << "\n"
              << "Acuity shares (C/U/S):   " << config.critical_probability * 100.0 << "% / "
              << config.urgent_probability * 100.0 << "% / "
              << config.standard_probability * 100.0 << "%\n"
              << "Admission probabilities: " << config.critical_admission_probability * 100.0 << "% / "
              << config.urgent_admission_probability * 100.0 << "% / "
              << config.standard_admission_probability * 100.0 << "%\n"
              << "Random seed:             " << config.seed << "\n"
              << "Total arrivals:          " << summary.total_arrivals << "\n"
              << "Completed ED encounters:" << ' ' << summary.completed_ed_encounters << "\n"
              << "ED discharges:           " << summary.discharges << "\n"
              << "Inpatient discharges:     " << summary.inpatient_discharges << "\n"
              << "Admission requests:      " << summary.admission_requests << "\n"
              << "Ward admissions:         " << summary.ward_admissions << "\n"
              << "Waiting at horizon:      " << summary.current_waiting << "\n"
              << "In treatment at horizon: " << summary.current_in_treatment << "\n"
              << "Boarding at horizon:     " << summary.current_boarding << "\n"
              << "Inpatients at horizon:   " << summary.current_inpatient << "\n"
              << "Average wait:            " << summary.average_wait_minutes << " minutes\n"
              << "95th percentile wait:    " << summary.p95_wait_minutes << " minutes\n"
              << "Peak ED occupancy:       " << summary.peak_ed_occupancy << '/' << config.ed_bays << "\n"
              << "ED bay utilisation:      " << summary.ed_bay_utilization_pct << "%\n"
              << "Nurse utilisation:       " << summary.nurse_utilization_pct << "%\n"
              << "Physician utilisation:   " << summary.physician_utilization_pct << "%\n"
              << "Ward bed utilisation:    " << summary.inpatient_bed_utilization_pct << "%\n";
}

}  // namespace

int main(int argc, char* argv[]) {
    try {
        const CommandLineOptions options = parse_arguments(argc, argv);
        const hecs::SimulationResult result = hecs::run_simulation(options.config);
        print_summary(options.config, result.summary);
        if (!options.csv_path.empty()) {
            write_csv(options.csv_path, result);
            std::cout << "CSV time series:          " << options.csv_path << '\n';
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
