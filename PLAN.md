# HECS implementation plan

## Definition of done

- [x] Preserve the original repository state before implementation.
- [x] Define a bounded, reproducible hospital emergency capacity model.
- [x] Implement emergency arrivals, acuity-prioritised queues, ED resources, admissions and boarding.
- [x] Validate all user-configurable inputs and handle command-line/file errors clearly.
- [x] Expose summary metrics and an optional CSV time series.
- [x] Add unit tests for validation, determinism, zero-arrival behaviour, boarding and utilisation bounds.
- [x] Configure a CI workflow for build, tests and a CLI smoke run.
- [x] Document assumptions, limitations, setup, operation and deployment/build steps.
- [ ] Verify a fresh Git clone using only the README instructions. A clean source-copy build passed, but a network clone failed because this execution environment could not resolve github.com.
- [x] Confirm GitHub Actions succeeded for the documentation and final status commits (runs 51227599190 and 51227778872).
- [x] Fix maximum-capacity inpatient utilisation integer overflow and add a boundary regression test.
- [x] Expose acuity shares and acuity-specific admission probabilities as validated CLI options.
- [x] Print the effective scenario assumptions in every run summary.
- [x] Add timeline invariants and CLI tests for custom/invalid acuity configurations.
- [x] Track inpatient discharges and test that every arrival is accounted for at the simulation horizon.
- [x] Expand automated CI to build and test with GCC and Clang.
- [x] Add flat and synthetic diurnal arrival profiles with a normalised 24-hour average.
- [x] Split simulation steps at hourly boundaries and export effective expected arrival rates.
- [x] Add automated tests for arrival profile normalisation, periodicity, reproducibility, invalid values and expected-volume conservation.
- [x] Preserve precision in exported effective arrival rates.
- [x] Upgrade the GitHub Actions checkout step to the current Node.js 24-compatible major version.
- [x] Add repeatable Monte Carlo replications with independent seeds and summary statistics.
- [x] Report sample standard deviations and approximate 95% Student-t intervals for run-level metrics.
- [x] Test Monte Carlo reproducibility, seed wraparound, interval bounds and invalid replication counts.
- [x] Export Monte Carlo estimates separately from the first replication time series and validate the CSV structure in CTest.
- [ ] Create a version tag after all checks pass (tag creation is unavailable through the connected GitHub actions in this session).

## Milestones

1. **Baseline and safety:** verify permissions and preserve the starting commit.
2. **Core simulation:** implement a seeded, discrete-time flow model and command-line interface.
3. **Quality:** add validation, tests, compiler warnings and CI.
4. **Documentation:** explain use, parameters, model assumptions and known limitations.
5. **Release checks:** validate a clean checkout, inspect CI and record anything that cannot be completed through the available GitHub connection.

## Design decisions

- C++17 remains the implementation language because the initial repository is a CMake/C++ project.
- The simulator uses only the C++ standard library; this avoids new runtime dependencies.
- A fixed time-step model is used so users can inspect operational trends as a CSV time series.
- Emergency bay occupancy includes active treatment and patients boarding while waiting for an inpatient bed.
- Critical patients receive queue priority and require two nurses; every active treatment uses one physician.
- The built-in diurnal arrival curve is synthetic and must be calibrated against approved local aggregate data before operational use.
- Monte Carlo replications use a consecutive seed sequence and report variability between runs; confidence intervals do not account for uncertainty in the model assumptions.
- The model is illustrative. It does not estimate clinical outcomes, replace local operational data, or provide patient-level care recommendations.
