# Simulation model and assumptions

HECS is a discrete-time operational planning model for exploring how emergency arrivals interact with treatment bays, clinical staffing and inpatient bed availability. It is deliberately transparent and uses a seeded pseudo-random generator so the same configuration and seed can be repeated with the same C++ standard-library implementation.

## Patient flow

1. Arrivals are sampled from a Poisson distribution using the configured expected arrival rate and time-step duration.
2. Each arrival is assigned critical, urgent or standard acuity using configurable probabilities in the simulator configuration.
3. Waiting patients are selected by acuity priority, then arrival time. A critical patient requires two nurses; every treatment requires one physician and one emergency bay.
4. Treatment duration is sampled from an acuity-specific range. At treatment completion, a patient is discharged or requests an inpatient admission according to acuity-specific probabilities.
5. Patients admitted to a ward occupy an inpatient bed for a sampled stay. When no inpatient bed is available, the patient boards in the emergency department and continues to occupy an ED bay until transfer.
6. Inpatient beds are released when the sampled stay ends. Boarding patients are transferred in acuity/arrival order when beds become available.

## Outputs

The summary reports total arrivals, completed ED encounters, discharges, admission requests, ward admissions, end-of-horizon queues and occupancy, average and 95th-percentile waits for patients who started treatment, peak ED occupancy, and time-weighted resource utilisation. The optional CSV records queue and resource occupancy at each simulation step.

Utilisation values are time-weighted over the simulated horizon. Ward bed utilisation is reported as zero when the configured ward-bed capacity is zero. Patients still waiting, receiving treatment or boarding at the horizon remain in the corresponding end-of-horizon counts.

## Important limitations

- This model is illustrative and is not clinically validated.
- It does not represent clinical outcomes, diagnostic decisions, treatment effectiveness, mortality, safety events, staffing skill mix, real shift schedules, or detailed ward specialties.
- Acuity, admission probability, treatment duration and inpatient length-of-stay distributions are simplified assumptions, not empirically fitted values.
- Patients who have started treatment but whose treatment end time is beyond the horizon remain in treatment at the end of the run.
- The results should not be used for patient-level triage, diagnosis, treatment, staffing mandates or investment decisions without local validation and expert review.
- Random-number distributions can vary in implementation details across C++ standard-library vendors. Reproducibility is guaranteed for repeated runs with the same implementation, configuration and seed, not necessarily across all platforms.

Use local, approved, aggregated operational data to calibrate assumptions before using the simulator to inform any real-world planning exercise.
