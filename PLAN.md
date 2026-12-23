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
- [x] Confirm the GitHub Actions run for the documentation commit succeeded (run 51227599190). Recheck the progress-record commit after it triggers a new run.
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
- The model is illustrative. It does not estimate clinical outcomes, replace local operational data, or provide patient-level care recommendations.
