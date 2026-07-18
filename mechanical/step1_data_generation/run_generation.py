"""
run_generation.py — runs all of Step 1 and writes everything to data/raw/.

Usage: python src/step1_data_generation/run_generation.py
"""
try:
    from . import (generate_machine_registry, generate_sensor_streams,
                   generate_maintenance_logs, generate_financials)
except ImportError:
    import generate_machine_registry
    import generate_sensor_streams
    import generate_maintenance_logs
    import generate_financials


def run_all() -> None:
    generate_machine_registry.generate()
    generate_sensor_streams.generate()
    generate_maintenance_logs.generate()
    generate_financials.generate()
    print("[step1] generation complete.")


if __name__ == "__main__":
    run_all()
