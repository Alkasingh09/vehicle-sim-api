"""Database models: a virtual Vehicle and the SimulationRuns executed against it."""
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Vehicle(TimeStampedModel):
    """A virtual vehicle definition (a lightweight digital-twin parameter set)."""

    class Powertrain(models.TextChoices):
        EV = "EV", "Battery electric"
        HEV = "HEV", "Hybrid electric"
        ICE = "ICE", "Internal combustion"

    name = models.CharField(max_length=100, unique=True)
    manufacturer = models.CharField(max_length=100)
    powertrain = models.CharField(max_length=3, choices=Powertrain.choices)
    mass_kg = models.PositiveIntegerField(
        validators=[MinValueValidator(500), MaxValueValidator(40000)],
        help_text="Kerb mass including driver, in kg.",
    )
    drag_coefficient = models.DecimalField(
        max_digits=4,
        decimal_places=3,
        validators=[MinValueValidator(0.1), MaxValueValidator(1.5)],
        help_text="Aerodynamic drag coefficient (Cd).",
    )
    frontal_area_m2 = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        validators=[MinValueValidator(1.0), MaxValueValidator(12.0)],
        help_text="Frontal area in square metres.",
    )
    battery_capacity_kwh = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0.5), MaxValueValidator(1000)],
        help_text="Required for EV and HEV.",
    )

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["powertrain"], name="vehicle_powertrain_idx")]

    def __str__(self) -> str:
        return f"{self.name} ({self.powertrain})"


class SimulationRun(TimeStampedModel):
    """One simulation of a vehicle over a drive scenario."""

    class Scenario(models.TextChoices):
        CITY = "CITY", "City (stop-and-go)"
        MIXED = "MIXED", "Mixed"
        HIGHWAY = "HIGHWAY", "Highway"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="runs")
    scenario = models.CharField(max_length=10, choices=Scenario.choices)
    distance_km = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        validators=[MinValueValidator(0.1), MaxValueValidator(5000)],
    )
    target_speed_kmh = models.DecimalField(
        max_digits=5,
        decimal_places=1,
        validators=[MinValueValidator(5), MaxValueValidator(250)],
    )
    ambient_temp_c = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        default=21,
        validators=[MinValueValidator(-40), MaxValueValidator(60)],
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    result = models.JSONField(null=True, blank=True)
    error_message = models.TextField(blank=True, default="")
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"], name="run_status_idx"),
            models.Index(fields=["scenario"], name="run_scenario_idx"),
        ]

    def __str__(self) -> str:
        return f"Run #{self.pk} - {self.vehicle.name} / {self.scenario} [{self.status}]"
