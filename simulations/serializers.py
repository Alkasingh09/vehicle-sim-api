"""DRF serializers: convert models to/from JSON and enforce API validation rules."""
from rest_framework import serializers

from .models import SimulationRun, Vehicle

CITY_MAX_SPEED_KMH = 70


class VehicleSerializer(serializers.ModelSerializer):
    run_count = serializers.SerializerMethodField()

    class Meta:
        model = Vehicle
        fields = [
            "id",
            "name",
            "manufacturer",
            "powertrain",
            "mass_kg",
            "drag_coefficient",
            "frontal_area_m2",
            "battery_capacity_kwh",
            "run_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_run_count(self, obj) -> int:
        # List/detail queries annotate run_count; a freshly created object does not.
        annotated = getattr(obj, "run_count", None)
        return annotated if annotated is not None else obj.runs.count()

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Name must be at least 2 characters long.")
        return value

    def validate(self, attrs):
        # On PATCH only some fields arrive, so fall back to the stored values.
        instance = self.instance
        powertrain = attrs.get("powertrain", getattr(instance, "powertrain", None))
        battery = attrs.get("battery_capacity_kwh", getattr(instance, "battery_capacity_kwh", None))

        if powertrain in (Vehicle.Powertrain.EV, Vehicle.Powertrain.HEV) and battery is None:
            raise serializers.ValidationError(
                {"battery_capacity_kwh": "This field is required for EV and HEV vehicles."}
            )
        if powertrain == Vehicle.Powertrain.ICE and battery is not None:
            raise serializers.ValidationError(
                {"battery_capacity_kwh": "ICE vehicles must not have a battery capacity."}
            )
        return attrs


class SimulationRunSerializer(serializers.ModelSerializer):
    vehicle_name = serializers.CharField(source="vehicle.name", read_only=True)

    class Meta:
        model = SimulationRun
        fields = [
            "id",
            "vehicle",
            "vehicle_name",
            "scenario",
            "distance_km",
            "target_speed_kmh",
            "ambient_temp_c",
            "status",
            "result",
            "error_message",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "vehicle_name",
            "status",
            "result",
            "error_message",
            "completed_at",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        instance = self.instance
        scenario = attrs.get("scenario", getattr(instance, "scenario", None))
        speed = attrs.get("target_speed_kmh", getattr(instance, "target_speed_kmh", None))
        if scenario == SimulationRun.Scenario.CITY and speed is not None and speed > CITY_MAX_SPEED_KMH:
            raise serializers.ValidationError(
                {"target_speed_kmh": f"City scenarios cannot exceed {CITY_MAX_SPEED_KMH} km/h."}
            )
        return attrs

    def update(self, instance, validated_data):
        # Changing any input makes the old result stale: reset the run.
        instance = super().update(instance, validated_data)
        if validated_data and instance.status != SimulationRun.Status.PENDING:
            instance.status = SimulationRun.Status.PENDING
            instance.result = None
            instance.error_message = ""
            instance.completed_at = None
            instance.save(
                update_fields=["status", "result", "error_message", "completed_at", "updated_at"]
            )
        return instance
