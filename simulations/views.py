"""API views: CRUD viewsets for vehicles and simulation runs, plus a health check."""
import logging

from django.db import connection
from django.db.models import Count
from django.db.utils import OperationalError
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import SimulationRun, Vehicle
from .serializers import SimulationRunSerializer, VehicleSerializer
from .services import execute_run

logger = logging.getLogger(__name__)


def _choice_filter(params, name: str, choices) -> str | None:
    """Read an optional ?name= query parameter and check it against allowed choices."""
    value = params.get(name)
    if value is None:
        return None
    value = value.upper()
    if value not in choices.values:
        raise ValidationError({name: f"Must be one of: {', '.join(choices.values)}."})
    return value


class VehicleViewSet(viewsets.ModelViewSet):
    """
    CRUD for virtual vehicles.

    Filters: ?powertrain=EV|HEV|ICE  Search: ?search=<name or manufacturer>
    Ordering: ?ordering=name|-mass_kg|created_at
    """

    serializer_class = VehicleSerializer
    search_fields = ["name", "manufacturer"]
    ordering_fields = ["name", "mass_kg", "created_at"]

    def get_queryset(self):
        queryset = Vehicle.objects.annotate(run_count=Count("runs"))
        powertrain = _choice_filter(self.request.query_params, "powertrain", Vehicle.Powertrain)
        if powertrain:
            queryset = queryset.filter(powertrain=powertrain)
        return queryset

    def perform_create(self, serializer):
        vehicle = serializer.save()
        logger.info("Vehicle created: id=%s name='%s'", vehicle.pk, vehicle.name)

    def perform_destroy(self, instance):
        logger.info("Vehicle deleted: id=%s name='%s'", instance.pk, instance.name)
        instance.delete()


class SimulationRunViewSet(viewsets.ModelViewSet):
    """
    CRUD for simulation runs, plus POST /runs/{id}/execute/ to run the model.

    Filters: ?status=PENDING|COMPLETED|FAILED  ?scenario=CITY|MIXED|HIGHWAY  ?vehicle=<id>
    """

    serializer_class = SimulationRunSerializer
    ordering_fields = ["created_at", "completed_at", "distance_km"]

    def get_queryset(self):
        queryset = SimulationRun.objects.select_related("vehicle")
        params = self.request.query_params

        run_status = _choice_filter(params, "status", SimulationRun.Status)
        if run_status:
            queryset = queryset.filter(status=run_status)

        scenario = _choice_filter(params, "scenario", SimulationRun.Scenario)
        if scenario:
            queryset = queryset.filter(scenario=scenario)

        vehicle_id = params.get("vehicle")
        if vehicle_id is not None:
            if not vehicle_id.isdigit():
                raise ValidationError({"vehicle": "Must be a numeric vehicle id."})
            queryset = queryset.filter(vehicle_id=int(vehicle_id))
        return queryset

    def perform_create(self, serializer):
        run = serializer.save()
        logger.info("Simulation run created: id=%s vehicle=%s", run.pk, run.vehicle_id)

    @action(detail=True, methods=["post"])
    def execute(self, request, pk=None):
        """Execute the simulation for this run and return the updated run."""
        run = execute_run(self.get_object())
        response_status = (
            status.HTTP_200_OK
            if run.status == SimulationRun.Status.COMPLETED
            else status.HTTP_422_UNPROCESSABLE_ENTITY
        )
        return Response(self.get_serializer(run).data, status=response_status)


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([])
def health_check(request):
    """Liveness/readiness probe used by Docker healthchecks and load balancers."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        db_status = "ok"
    except OperationalError:
        logger.exception("Health check: database unreachable")
        db_status = "unavailable"

    healthy = db_status == "ok"
    return Response(
        {"status": "ok" if healthy else "degraded", "database": db_status},
        status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
    )
