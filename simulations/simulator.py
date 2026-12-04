"""
Longitudinal vehicle energy model.

A deliberately simple, physics-based model that estimates how much energy a
vehicle needs to drive a given distance at a steady target speed. It covers:

* aerodynamic drag      F = 0.5 * rho * Cd * A * v^2
* rolling resistance    F = Crr * m * g
* a drive-cycle factor  extra energy for stop-and-go (city) driving
* drivetrain efficiency battery-to-wheel (EV) or fuel-to-wheel (HEV/ICE)
* auxiliary load        HVAC and electronics, rising as the ambient
                        temperature moves away from 21 degrees C

It is pure Python with no Django imports, so it can be unit-tested and reused
on its own (for example in a worker or an AWS Lambda function).
"""
from __future__ import annotations

from dataclasses import dataclass

MODEL_VERSION = "1.0.0"

GRAVITY = 9.81                 # m/s^2
AIR_DENSITY_15C = 1.225        # kg/m^3 at 15 degrees C, sea level
ROLLING_RESISTANCE = 0.010     # typical passenger-car tyre on asphalt
PETROL_KWH_PER_LITRE = 8.9     # lower heating value of petrol
USABLE_BATTERY_FRACTION = 0.90

# Drivetrain efficiency by powertrain and drive cycle. Combustion engines are
# far less efficient at the low, changing loads of city driving; hybrids
# recover braking energy, and electric drives stay efficient everywhere.
DRIVETRAIN_EFFICIENCY = {
    "EV": {"CITY": 0.85, "MIXED": 0.87, "HIGHWAY": 0.88},    # battery -> wheels
    "HEV": {"CITY": 0.32, "MIXED": 0.34, "HIGHWAY": 0.36},   # fuel -> wheels
    "ICE": {"CITY": 0.16, "MIXED": 0.22, "HIGHWAY": 0.28},   # fuel -> wheels
}

# Multiplier on traction energy for acceleration/braking in each drive cycle.
SCENARIO_FACTOR = {
    "CITY": 1.60,
    "MIXED": 1.15,
    "HIGHWAY": 1.05,
}

AUX_BASE_KW = 0.30
AUX_KW_PER_DEGREE = 0.05
COMFORT_TEMP_C = 21.0


class SimulationError(ValueError):
    """Raised when inputs are physically invalid for the model."""


@dataclass(frozen=True)
class VehicleSpec:
    powertrain: str
    mass_kg: float
    drag_coefficient: float
    frontal_area_m2: float
    battery_capacity_kwh: float | None = None


@dataclass(frozen=True)
class ScenarioSpec:
    scenario: str
    distance_km: float
    target_speed_kmh: float
    ambient_temp_c: float


def air_density(ambient_temp_c: float) -> float:
    """Air density corrected for temperature (ideal gas, constant pressure)."""
    return AIR_DENSITY_15C * (273.15 + 15.0) / (273.15 + ambient_temp_c)


def simulate(vehicle: VehicleSpec, scenario: ScenarioSpec) -> dict:
    """Run the energy model and return a JSON-serialisable result."""
    if vehicle.powertrain not in DRIVETRAIN_EFFICIENCY:
        raise SimulationError(f"Unknown powertrain '{vehicle.powertrain}'.")
    if scenario.scenario not in SCENARIO_FACTOR:
        raise SimulationError(f"Unknown scenario '{scenario.scenario}'.")
    if scenario.distance_km <= 0 or scenario.target_speed_kmh <= 0:
        raise SimulationError("Distance and target speed must be greater than zero.")
    if vehicle.mass_kg <= 0 or vehicle.drag_coefficient <= 0 or vehicle.frontal_area_m2 <= 0:
        raise SimulationError("Vehicle mass, drag coefficient and frontal area must be positive.")
    if vehicle.powertrain == "EV" and not vehicle.battery_capacity_kwh:
        raise SimulationError("An EV needs a battery capacity to estimate range.")

    speed_ms = scenario.target_speed_kmh / 3.6
    distance_m = scenario.distance_km * 1000.0
    duration_h = scenario.distance_km / scenario.target_speed_kmh

    rho = air_density(scenario.ambient_temp_c)
    drag_force_n = 0.5 * rho * vehicle.drag_coefficient * vehicle.frontal_area_m2 * speed_ms**2
    rolling_force_n = ROLLING_RESISTANCE * vehicle.mass_kg * GRAVITY

    wheel_energy_kwh = (
        (drag_force_n + rolling_force_n) * distance_m * SCENARIO_FACTOR[scenario.scenario] / 3.6e6
    )
    traction_energy_kwh = (
        wheel_energy_kwh / DRIVETRAIN_EFFICIENCY[vehicle.powertrain][scenario.scenario]
    )

    aux_power_kw = AUX_BASE_KW + AUX_KW_PER_DEGREE * abs(scenario.ambient_temp_c - COMFORT_TEMP_C)
    aux_energy_kwh = aux_power_kw * duration_h

    total_energy_kwh = traction_energy_kwh + aux_energy_kwh
    consumption_wh_per_km = total_energy_kwh * 1000.0 / scenario.distance_km

    result = {
        "model_version": MODEL_VERSION,
        "duration_min": round(duration_h * 60.0, 2),
        "drag_force_n": round(drag_force_n, 2),
        "rolling_force_n": round(rolling_force_n, 2),
        "wheel_energy_kwh": round(wheel_energy_kwh, 3),
        "aux_energy_kwh": round(aux_energy_kwh, 3),
        "total_energy_kwh": round(total_energy_kwh, 3),
        "consumption_wh_per_km": round(consumption_wh_per_km, 1),
    }

    if vehicle.powertrain == "EV":
        usable_kwh = vehicle.battery_capacity_kwh * USABLE_BATTERY_FRACTION
        result["estimated_range_km"] = round(usable_kwh / (total_energy_kwh / scenario.distance_km), 1)
        result["battery_used_percent"] = round(
            100.0 * total_energy_kwh / vehicle.battery_capacity_kwh, 1
        )
    else:
        fuel_litres = total_energy_kwh / PETROL_KWH_PER_LITRE
        result["fuel_litres"] = round(fuel_litres, 3)
        result["fuel_l_per_100km"] = round(100.0 * fuel_litres / scenario.distance_km, 2)

    return result
