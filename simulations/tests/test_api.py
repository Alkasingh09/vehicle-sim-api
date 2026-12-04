"""API tests: CRUD, validation, filtering, simulation execution and error format."""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from simulations.models import SimulationRun, Vehicle

EV_PAYLOAD = {
    "name": "Virtual EV Sedan",
    "manufacturer": "Demo Motors",
    "powertrain": "EV",
    "mass_kg": 1800,
    "drag_coefficient": "0.230",
    "frontal_area_m2": "2.20",
    "battery_capacity_kwh": "75.00",
}


class HealthCheckTests(APITestCase):
    def test_health_reports_database_ok(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {"status": "ok", "database": "ok"})


class VehicleApiTests(APITestCase):
    def setUp(self):
        self.list_url = reverse("vehicle-list")

    def create_vehicle(self, **overrides):
        payload = {**EV_PAYLOAD, **overrides}
        return self.client.post(self.list_url, payload, format="json")

    def test_create_and_retrieve_vehicle(self):
        response = self.create_vehicle()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["run_count"], 0)

        detail = self.client.get(reverse("vehicle-detail", args=[response.data["id"]]))
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["name"], "Virtual EV Sedan")

    def test_list_is_paginated(self):
        self.create_vehicle()
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertIn("results", response.data)

    def test_full_and_partial_update(self):
        vehicle_id = self.create_vehicle().data["id"]
        url = reverse("vehicle-detail", args=[vehicle_id])

        put = self.client.put(url, {**EV_PAYLOAD, "mass_kg": 1900}, format="json")
        self.assertEqual(put.status_code, status.HTTP_200_OK)
        self.assertEqual(put.data["mass_kg"], 1900)

        patch = self.client.patch(url, {"manufacturer": "Updated Motors"}, format="json")
        self.assertEqual(patch.status_code, status.HTTP_200_OK)
        self.assertEqual(patch.data["manufacturer"], "Updated Motors")

    def test_delete_vehicle(self):
        vehicle_id = self.create_vehicle().data["id"]
        response = self.client.delete(reverse("vehicle-detail", args=[vehicle_id]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Vehicle.objects.filter(pk=vehicle_id).exists())

    def test_ev_requires_battery_capacity(self):
        response = self.create_vehicle(battery_capacity_kwh=None)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "validation_error")
        self.assertIn("battery_capacity_kwh", response.data["error"]["details"])

    def test_ice_must_not_have_battery(self):
        response = self.create_vehicle(name="Virtual ICE", powertrain="ICE")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_out_of_range_mass_is_rejected(self):
        response = self.create_vehicle(mass_kg=100)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("mass_kg", response.data["error"]["details"])

    def test_duplicate_name_is_rejected(self):
        self.create_vehicle()
        response = self.create_vehicle()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_filter_by_powertrain(self):
        self.create_vehicle()
        self.create_vehicle(name="Virtual ICE", powertrain="ICE", battery_capacity_kwh=None)
        response = self.client.get(self.list_url, {"powertrain": "ice"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["powertrain"], "ICE")

    def test_invalid_filter_value_returns_400(self):
        response = self.client.get(self.list_url, {"powertrain": "STEAM"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_missing_vehicle_returns_404_envelope(self):
        response = self.client.get(reverse("vehicle-detail", args=[9999]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["error"]["status_code"], 404)


class SimulationRunApiTests(APITestCase):
    def setUp(self):
        self.vehicle = Vehicle.objects.create(
            name="Virtual EV", manufacturer="Demo Motors", powertrain="EV", mass_kg=1800,
            drag_coefficient="0.230", frontal_area_m2="2.20", battery_capacity_kwh="75.00",
        )
        self.list_url = reverse("run-list")
        self.run_payload = {
            "vehicle": self.vehicle.pk,
            "scenario": "HIGHWAY",
            "distance_km": "100.00",
            "target_speed_kmh": "100.0",
            "ambient_temp_c": "21.0",
        }

    def test_create_run_starts_pending(self):
        response = self.client.post(self.list_url, self.run_payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "PENDING")
        self.assertIsNone(response.data["result"])
        self.assertEqual(response.data["vehicle_name"], "Virtual EV")

    def test_execute_run_stores_result(self):
        run_id = self.client.post(self.list_url, self.run_payload, format="json").data["id"]
        response = self.client.post(reverse("run-execute", args=[run_id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "COMPLETED")
        self.assertIn("estimated_range_km", response.data["result"])
        self.assertIsNotNone(response.data["completed_at"])

    def test_editing_a_completed_run_resets_it(self):
        run_id = self.client.post(self.list_url, self.run_payload, format="json").data["id"]
        self.client.post(reverse("run-execute", args=[run_id]))
        response = self.client.patch(
            reverse("run-detail", args=[run_id]), {"distance_km": "50.00"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "PENDING")
        self.assertIsNone(response.data["result"])

    def test_status_is_read_only(self):
        payload = {**self.run_payload, "status": "COMPLETED"}
        response = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(response.data["status"], "PENDING")

    def test_city_speed_limit_validation(self):
        payload = {**self.run_payload, "scenario": "CITY", "target_speed_kmh": "120.0"}
        response = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("target_speed_kmh", response.data["error"]["details"])

    def test_unknown_vehicle_is_rejected(self):
        payload = {**self.run_payload, "vehicle": 9999}
        response = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_filter_runs_by_status_and_vehicle(self):
        run_id = self.client.post(self.list_url, self.run_payload, format="json").data["id"]
        self.client.post(self.list_url, self.run_payload, format="json")
        self.client.post(reverse("run-execute", args=[run_id]))

        completed = self.client.get(self.list_url, {"status": "COMPLETED"})
        self.assertEqual(completed.data["count"], 1)
        by_vehicle = self.client.get(self.list_url, {"vehicle": self.vehicle.pk})
        self.assertEqual(by_vehicle.data["count"], 2)

    def test_deleting_vehicle_cascades_to_runs(self):
        self.client.post(self.list_url, self.run_payload, format="json")
        self.client.delete(reverse("vehicle-detail", args=[self.vehicle.pk]))
        self.assertEqual(SimulationRun.objects.count(), 0)
