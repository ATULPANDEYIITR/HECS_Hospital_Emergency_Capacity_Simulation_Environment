# Simulation model and assumptions

HECS is a discrete-time operational planning model for exploring how emergency arrivals interact with treatment bays, clinical staffing and inpatient bed availability. It is deliberately transparent and uses a seeded pseudo-random generator so the same configuration and seed can be repeated with the same C++ standard-library implementation.

## Patient flow

1. Arrivals are sampled from a Poisson distribution using the configured expected arrival rate, selected arrival-profile multiplier and time-step duration.
2. Each arrival is assigned critical, urgent or standard acuity using configurable probabilities in the simulator configuration.
3. Waiting patients are selected by acuity priority, then arrival time. A critical patient requires two nurses; every treatment requires one physician and one emergency bay.
4. Treatment duration is sampled from an acuity-specific range. At treatment completion, a patient is discharged or requests an inpatient admission according to acuity-specific probabilities.
5. Patients admitted to a ward occupy an inpatient bed for a sampled stay. When no inpatient bed is available, the patient boards in the emergency department and continues to occupy an ED bay until transfer.
6. Inpatient beds are released when the sampled stay ends. Each completed stay increments the inpatient discharge count. Boarding patients are transferred in acuity/arrival order when beds become available.

## Arrival profiles

The default `flat` profile applies the configured average arrival rate uniformly through the simulated day. The optional `diurnal` profile applies a synthetic hourly curve with lower overnight demand and higher late-afternoon/evening demand. The 24 hourly weights are normalised so their arithmetic mean is exactly 1.0; the expected total arrivals across a complete day therefore remain equal to the configured average arrival rate multiplied by 24 hours.

The simulation splits time steps at hour boundaries before sampling arrivals. This prevents a single Poisson interval from spanning two different hourly arrival rates, including when the configured step size does not divide 60 evenly. The weighted sum of effective hourly rates over a complete 24-hour day equals the configured daily expected arrival total. The CSV records the effective expected arrivals per hour at each time point with 12 significant digits.

The built-in shape is an illustrative assumption only. It is not based on a specific hospital, region or published dataset. Replace it with a locally calibrated pattern before using HECS for real operational planning.

## Scenario parameters

The command line can configure the patient acuity mix with `--critical-share`, `--urgent-share` and `--standard-share`. Each value must be between 0 and 1, and the three values must sum to 1.0. Admission decisions after treatment can be configured with `--critical-admission-probability`, `--urgent-admission-probability` and `--standard-admission-probability`, each between 0 and 1.

The run summary prints average arrival rate, selected arrival profile, ED/staff/ward capacity, acuity shares, admission probabilities and random seed so exported results can be interpreted alongside the scenario assumptions. The treatment-duration and inpatient-stay ranges remain fixed illustrative assumptions in the source code.

## Outputs

The summary reports total arrivals, completed ED encounters, ED discharges, inpatient discharges, admission requests, ward admissions, end-of-horizon queues and occupancy, average and 95th-percentile waits for patients who started treatment, peak ED occupancy, and step-weighted resource utilisation. Patient-flow counts reconcile arrivals to the current waiting, treatment, boarding and inpatient populations plus completed ED and inpatient discharges. Average wait excludes patients who have not started treatment by the end of the simulation. The optional CSV records queue and resource occupancy at each simulation step.

Utilisation is accumulated by multiplying each step's observed occupancy by the duration of that step. Ward bed utilisation is reported as zero when the configured ward-bed capacity is zero. Patients still waiting, receiving treatment or boarding at the horizon remain in the corresponding end-of-horizon counts.

## Important limitations

- This model is illustrative and is not clinically validated.
- It does not represent clinical outcomes, diagnostic decisions, treatment effectiveness, mortality, safety events, staffing skill mix, real shift schedules, or detailed ward specialties.
- Acuity, admission probability, treatment duration, inpatient length-of-stay distributions and the built-in diurnal arrival curve are simplified assumptions, not empirically fitted values.
- The model advances in fixed time steps. Treatment completions and inpatient discharges are applied at the first step boundary at or after their sampled end time. Smaller steps improve time resolution but increase the number of simulation iterations. Steps are shortened where needed to end at the next arrival-profile hour boundary.
- Average waiting time is calculated only for patients who entered treatment during the horizon; people still waiting at the end are reported separately and are not included in that average.
- Patients who have started treatment but whose treatment end time is beyond the horizon remain in treatment at the end of the run.
- The results should not be used for patient-level triage, diagnosis, treatment, staffing mandates or investment decisions without local validation and expert review.
- Random-number distributions can vary in implementation details across C++ standard-library vendors. Reproducibility is guaranteed for repeated runs with the same implementation, configuration and seed, not necessarily across all platforms.

Use local, approved, aggregated operational data to calibrate assumptions before using the simulator to inform any real-world planning exercise.
