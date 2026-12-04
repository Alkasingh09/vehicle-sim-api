"""Unit tests for the pure-Python energy model (no database needed)."""
import unittest

from simulations.simulator import ScenarioSpec, SimulationError, VehicleSpec, air_density, simulate

EV = VehicleSpec(powertrain="EV", mass_kg=1800, drag_coefficient=0.23, frontal_area_m2=2.2,
                 battery_capacity_kwh=75)
ICE = VehicleSpec(powertrain="ICE", mass_kg=1300, drag_coefficient=0.30, frontal_area_m2=2.1)
HIGHWAY = ScenarioSpec(scenario="HIGHWAY", distance_km=100, target_speed_kmh=100, ambient_temp_c=21)


class SimulatorTests(unittest.TestCase):
    def test_ev_highway_consumption_is_realistic(self):
        result = simulate(EV, HIGHWAY)
        # Real mid-size EVs use roughly 120-220 Wh/km at highway speed.
        self.assertGreater(result["consumption_wh_per_km"], 120)
        self.assertLess(result["consumption_wh_per_km"], 220)
        self.assertIn("estimated_range_km", result)
        self.assertNotIn("fuel_litres", result)

    def test_ice_reports_fuel_not_range(self):
        result = simulate(ICE, HIGHWAY)
        self.assertIn("fuel_l_per_100km", result)
        self.assertNotIn("estimated_range_km", result)
        self.assertGreater(result["fuel_l_per_100km"], 3)
        self.assertLess(result["fuel_l_per_100km"], 12)

    def test_city_uses_more_energy_per_km_than_highway_at_same_speed(self):
        city = ScenarioSpec("CITY", 50, 50, 21)
        highway = ScenarioSpec("HIGHWAY", 50, 50, 21)
        self.assertGreater(
            simulate(EV, city)["consumption_wh_per_km"],
            simulate(EV, highway)["consumption_wh_per_km"],
        )

    def test_higher_speed_increases_drag(self):
        slow = simulate(EV, ScenarioSpec("HIGHWAY", 100, 80, 21))
        fast = simulate(EV, ScenarioSpec("HIGHWAY", 100, 120, 21))
        self.assertGreater(fast["drag_force_n"], slow["drag_force_n"])
        self.assertLess(fast["estimated_range_km"], slow["estimated_range_km"])

    def test_cold_weather_increases_auxiliary_energy(self):
        mild = simulate(EV, ScenarioSpec("MIXED", 60, 60, 21))
        cold = simulate(EV, ScenarioSpec("MIXED", 60, 60, -10))
        self.assertGreater(cold["aux_energy_kwh"], mild["aux_energy_kwh"])

    def test_ice_city_fuel_use_is_realistic(self):
        result = simulate(ICE, ScenarioSpec("CITY", 30, 40, 21))
        # Small petrol cars typically use about 5-10 L/100 km in city traffic.
        self.assertGreater(result["fuel_l_per_100km"], 4.5)
        self.assertLess(result["fuel_l_per_100km"], 11)

    def test_air_density_falls_as_temperature_rises(self):
        self.assertGreater(air_density(0), air_density(30))

    def test_ev_without_battery_is_rejected(self):
        bad = VehicleSpec("EV", 1500, 0.25, 2.2, None)
        with self.assertRaises(SimulationError):
            simulate(bad, HIGHWAY)

    def test_unknown_scenario_is_rejected(self):
        with self.assertRaises(SimulationError):
            simulate(EV, ScenarioSpec("OFFROAD", 10, 30, 21))

    def test_non_positive_distance_is_rejected(self):
        with self.assertRaises(SimulationError):
            simulate(EV, ScenarioSpec("CITY", 0, 30, 21))


if __name__ == "__main__":
    unittest.main()
