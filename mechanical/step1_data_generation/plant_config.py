"""
plant_config.py

Single source of truth for the synthetic plant: the 8 machines, their
cost profiles, their sensor suites, and their degradation "stories".

Every other Step 1 generator reads from MACHINES so the registry, sensor
streams and maintenance logs stay mutually consistent (e.g. the machines
flagged as risky here are the same ones whose maintenance logs show
recent corrective work orders).

Degradation stories (distribution required by the build spec):
    - 2 healthy      (flat noisy baseline, no trend)         -> M001, M003
    - 3 slowly degrading (gentle upward drift)               -> M004, M006, M007
    - 2 accelerating (drift rate itself increases)           -> M002, M005
    - 1 past soft warning threshold (the demo "hero")        -> M008

`end_deg` is the fraction of the machine's failure-threshold deviation
reached by the END of the 180-day window (1.0 = at threshold). The hero
machine ends at 1.15, i.e. visibly past threshold.
"""

GLOBAL_SEED = 42          # every generator derives sub-seeds from this
SENSOR_DAYS = 180         # length of each sensor history window

# Physically plausible hard bounds per sensor unit. Generators clip to
# these; tests assert nothing escapes them. Deliberately generous — they
# are "laws of physics for this sensor", not operating ranges.
PHYS_BOUNDS = {
    "vibration_rms_mm_s":      (0.0, 40.0),
    "bearing_temp_c":          (-10.0, 150.0),
    "acoustic_emission_db":    (30.0, 130.0),
    "motor_current_draw_amps": (0.0, 500.0),
    "oil_particle_count_ppm":  (0.0, 5000.0),
}

# Sampling interval (minutes) per sensor type — mimics how these sensors
# are actually deployed (vibration is high-frequency, oil analysis isn't).
SENSOR_FREQ_MIN = {
    "vibration_rms_mm_s":      15,
    "bearing_temp_c":          60,
    "acoustic_emission_db":    30,
    "motor_current_draw_amps": 60,
    "oil_particle_count_ppm":  360,
}

MACHINES = [
    dict(
        machine_id="M001", machine_type="cnc_lathe",
        manufacturer="Haasner Machine Tools", model="TL-450",
        install_date="2019-03-12", expected_lifespan_years=15,
        last_major_maintenance_date="2025-11-04",
        is_bottleneck=False,
        replacement_cost_usd=320_000, typical_repair_cost_usd=18_000,
        rated_downtime_cost_per_hour_usd=900, typical_failure_downtime_hours=24,
        failure_threshold_deviation=0.45,
        primary_sensor="vibration_rms_mm_s",
        story="healthy", shape="flat", end_deg=0.10,
        sensors={
            "vibration_rms_mm_s": dict(baseline=2.6, noise=0.030, role="primary"),
            "bearing_temp_c":     dict(baseline=57.0, noise=0.015, role="secondary", lag_days=4),
        },
    ),
    dict(
        machine_id="M002", machine_type="hydraulic_stamping_press",
        manufacturer="Schultz Pressen", model="HSP-800",
        install_date="2012-06-20", expected_lifespan_years=20,
        last_major_maintenance_date="2025-02-17",
        is_bottleneck=True,
        replacement_cost_usd=1_250_000, typical_repair_cost_usd=45_000,
        rated_downtime_cost_per_hour_usd=3_200, typical_failure_downtime_hours=72,
        failure_threshold_deviation=0.40,
        primary_sensor="acoustic_emission_db",
        story="accelerating", shape="accel", end_deg=0.80,
        sensors={
            "acoustic_emission_db":   dict(baseline=72.0, noise=0.012, role="primary"),
            "vibration_rms_mm_s":     dict(baseline=4.1, noise=0.035, role="secondary", lag_days=6),
            "oil_particle_count_ppm": dict(baseline=310.0, noise=0.060, role="secondary", lag_days=10),
        },
    ),
    dict(
        machine_id="M003", machine_type="conveyor_system",
        manufacturer="Dornbach Fördertechnik", model="CX-1200",
        install_date="2016-09-05", expected_lifespan_years=25,
        last_major_maintenance_date="2026-01-22",
        is_bottleneck=False,
        replacement_cost_usd=180_000, typical_repair_cost_usd=6_000,
        rated_downtime_cost_per_hour_usd=1_500, typical_failure_downtime_hours=8,
        failure_threshold_deviation=0.55,
        primary_sensor="motor_current_draw_amps",
        story="healthy", shape="flat", end_deg=0.06,
        sensors={
            "motor_current_draw_amps": dict(baseline=38.0, noise=0.020, role="primary"),
            "vibration_rms_mm_s":      dict(baseline=1.9, noise=0.030, role="secondary", lag_days=3),
        },
    ),
    dict(
        machine_id="M004", machine_type="injection_molder",
        manufacturer="Arburgo Kunststofftechnik", model="IM-3500",
        install_date="2014-04-30", expected_lifespan_years=18,
        last_major_maintenance_date="2025-08-11",
        is_bottleneck=True,
        replacement_cost_usd=2_100_000, typical_repair_cost_usd=60_000,
        rated_downtime_cost_per_hour_usd=2_600, typical_failure_downtime_hours=96,
        failure_threshold_deviation=0.42,
        primary_sensor="motor_current_draw_amps",
        story="slow", shape="linear", end_deg=0.42,
        sensors={
            "motor_current_draw_amps": dict(baseline=145.0, noise=0.018, role="primary"),
            "oil_particle_count_ppm":  dict(baseline=420.0, noise=0.055, role="secondary", lag_days=8),
        },
    ),
    dict(
        machine_id="M005", machine_type="industrial_air_compressor",
        manufacturer="Ingersen Air Systems", model="RSX-75",
        install_date="2018-01-16", expected_lifespan_years=12,
        last_major_maintenance_date="2025-05-29",
        is_bottleneck=False,
        replacement_cost_usd=145_000, typical_repair_cost_usd=12_000,
        rated_downtime_cost_per_hour_usd=700, typical_failure_downtime_hours=16,
        failure_threshold_deviation=0.50,
        primary_sensor="vibration_rms_mm_s",
        story="accelerating", shape="accel", end_deg=0.72,
        glitch_sensor="vibration_rms_mm_s",   # deliberate implausible spikes here
        sensors={
            "vibration_rms_mm_s":      dict(baseline=3.4, noise=0.032, role="primary"),
            "bearing_temp_c":          dict(baseline=64.0, noise=0.015, role="secondary", lag_days=5),
            "motor_current_draw_amps": dict(baseline=92.0, noise=0.020, role="secondary", lag_days=7),
        },
    ),
    dict(
        machine_id="M006", machine_type="robotic_welding_cell",
        manufacturer="Kukova Robotics", model="RW-620",
        install_date="2021-05-03", expected_lifespan_years=12,
        last_major_maintenance_date="2026-03-09",
        is_bottleneck=False,
        replacement_cost_usd=480_000, typical_repair_cost_usd=22_000,
        rated_downtime_cost_per_hour_usd=1_800, typical_failure_downtime_hours=36,
        failure_threshold_deviation=0.48,
        primary_sensor="motor_current_draw_amps",
        story="slow", shape="linear", end_deg=0.34,
        sensors={
            "motor_current_draw_amps": dict(baseline=54.0, noise=0.022, role="primary"),
            "acoustic_emission_db":    dict(baseline=68.0, noise=0.010, role="secondary", lag_days=4),
        },
    ),
    dict(
        machine_id="M007", machine_type="boiler",
        manufacturer="Clevemont Thermal", model="FT-900",
        install_date="2011-10-12", expected_lifespan_years=30,
        last_major_maintenance_date="2025-09-30",
        is_bottleneck=False,
        replacement_cost_usd=850_000, typical_repair_cost_usd=55_000,
        rated_downtime_cost_per_hour_usd=2_100, typical_failure_downtime_hours=120,
        failure_threshold_deviation=0.35,
        primary_sensor="acoustic_emission_db",
        # Boiler deliberately gets NO vibration sensor: acoustic emission
        # (steam/tube leaks) + burner-blower motor current instead.
        story="slow", shape="linear", end_deg=0.46,
        sensors={
            "acoustic_emission_db":    dict(baseline=64.0, noise=0.010, role="primary"),
            "motor_current_draw_amps": dict(baseline=27.0, noise=0.020, role="secondary", lag_days=6),
        },
    ),
    dict(
        machine_id="M008", machine_type="centrifugal_pump",
        manufacturer="Fluxor Pump Co.", model="CPX-300",
        install_date="2015-07-21", expected_lifespan_years=15,
        last_major_maintenance_date="2024-12-02",
        is_bottleneck=True,   # single coolant pump feeding the whole line
        replacement_cost_usd=95_000, typical_repair_cost_usd=9_000,
        # High downtime rate: losing process cooling stops the entire line,
        # and a rebuild kit has multi-day lead time -> 60h outage.
        rated_downtime_cost_per_hour_usd=4_000, typical_failure_downtime_hours=60,
        failure_threshold_deviation=0.50,
        primary_sensor="vibration_rms_mm_s",
        story="critical", shape="accel", end_deg=1.15,   # past threshold = demo hero
        glitch_sensor="bearing_temp_c",   # deliberate implausible spikes here
        sensors={
            "vibration_rms_mm_s": dict(baseline=3.1, noise=0.034, role="primary"),
            "bearing_temp_c":     dict(baseline=61.0, noise=0.016, role="secondary", lag_days=5),
        },
    ),
]

MACHINE_IDS = [m["machine_id"] for m in MACHINES]
