import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Vehicle",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=100, unique=True)),
                ("manufacturer", models.CharField(max_length=100)),
                (
                    "powertrain",
                    models.CharField(
                        choices=[("EV", "Battery electric"), ("HEV", "Hybrid electric"), ("ICE", "Internal combustion")],
                        max_length=3,
                    ),
                ),
                (
                    "mass_kg",
                    models.PositiveIntegerField(
                        help_text="Kerb mass including driver, in kg.",
                        validators=[
                            django.core.validators.MinValueValidator(500),
                            django.core.validators.MaxValueValidator(40000),
                        ],
                    ),
                ),
                (
                    "drag_coefficient",
                    models.DecimalField(
                        decimal_places=3,
                        help_text="Aerodynamic drag coefficient (Cd).",
                        max_digits=4,
                        validators=[
                            django.core.validators.MinValueValidator(0.1),
                            django.core.validators.MaxValueValidator(1.5),
                        ],
                    ),
                ),
                (
                    "frontal_area_m2",
                    models.DecimalField(
                        decimal_places=2,
                        help_text="Frontal area in square metres.",
                        max_digits=4,
                        validators=[
                            django.core.validators.MinValueValidator(1.0),
                            django.core.validators.MaxValueValidator(12.0),
                        ],
                    ),
                ),
                (
                    "battery_capacity_kwh",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        help_text="Required for EV and HEV.",
                        max_digits=6,
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(0.5),
                            django.core.validators.MaxValueValidator(1000),
                        ],
                    ),
                ),
            ],
            options={
                "ordering": ["name"],
                "indexes": [models.Index(fields=["powertrain"], name="vehicle_powertrain_idx")],
            },
        ),
        migrations.CreateModel(
            name="SimulationRun",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "scenario",
                    models.CharField(
                        choices=[("CITY", "City (stop-and-go)"), ("MIXED", "Mixed"), ("HIGHWAY", "Highway")],
                        max_length=10,
                    ),
                ),
                (
                    "distance_km",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=7,
                        validators=[
                            django.core.validators.MinValueValidator(0.1),
                            django.core.validators.MaxValueValidator(5000),
                        ],
                    ),
                ),
                (
                    "target_speed_kmh",
                    models.DecimalField(
                        decimal_places=1,
                        max_digits=5,
                        validators=[
                            django.core.validators.MinValueValidator(5),
                            django.core.validators.MaxValueValidator(250),
                        ],
                    ),
                ),
                (
                    "ambient_temp_c",
                    models.DecimalField(
                        decimal_places=1,
                        default=21,
                        max_digits=4,
                        validators=[
                            django.core.validators.MinValueValidator(-40),
                            django.core.validators.MaxValueValidator(60),
                        ],
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("PENDING", "Pending"), ("COMPLETED", "Completed"), ("FAILED", "Failed")],
                        default="PENDING",
                        max_length=10,
                    ),
                ),
                ("result", models.JSONField(blank=True, null=True)),
                ("error_message", models.TextField(blank=True, default="")),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "vehicle",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="runs",
                        to="simulations.vehicle",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["status"], name="run_status_idx"),
                    models.Index(fields=["scenario"], name="run_scenario_idx"),
                ],
            },
        ),
    ]
