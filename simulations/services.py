"""Business logic that connects the database models to the simulator."""
import logging

from django.db import transaction
from django.utils import timezone

from .models import SimulationRun
from .simulator import ScenarioSpec, SimulationError, VehicleSpec, simulate

logger = logging.getLogger(__name__)


@transaction.atomic
def execute_run(run: SimulationRun) -> SimulationRun:
    """Run the simulation for one SimulationRun and persist the outcome.

    The run is locked with SELECT ... FOR UPDATE so two concurrent requests
    cannot execute the same run at the same time.
    """
    run = SimulationRun.objects.select_for_update().select_related("vehicle").get(pk=run.pk)
    vehicle = run.vehicle

    vehicle_spec = VehicleSpec(
        powertrain=vehicle.powertrain,
        mass_kg=float(vehicle.mass_kg),
        drag_coefficient=float(vehicle.drag_coefficient),
        frontal_area_m2=float(vehicle.frontal_area_m2),
        battery_capacity_kwh=(
            float(vehicle.battery_capacity_kwh) if vehicle.battery_capacity_kwh is not None else None
        ),
    )
    scenario_spec = ScenarioSpec(
        scenario=run.scenario,
        distance_km=float(run.distance_km),
        target_speed_kmh=float(run.target_speed_kmh),
        ambient_temp_c=float(run.ambient_temp_c),
    )

    try:
        run.result = simulate(vehicle_spec, scenario_spec)
        run.status = SimulationRun.Status.COMPLETED
        run.error_message = ""
        logger.info("Simulation run %s completed for vehicle '%s'", run.pk, vehicle.name)
    except SimulationError as exc:
        run.result = None
        run.status = SimulationRun.Status.FAILED
        run.error_message = str(exc)
        logger.warning("Simulation run %s failed: %s", run.pk, exc)

    run.completed_at = timezone.now()
    run.save(update_fields=["result", "status", "error_message", "completed_at", "updated_at"])
    return run
