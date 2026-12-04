"""App URL routing. A DRF router generates the CRUD routes for each viewset."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import SimulationRunViewSet, VehicleViewSet, health_check

router = DefaultRouter()
router.register("vehicles", VehicleViewSet, basename="vehicle")
router.register("runs", SimulationRunViewSet, basename="run")

urlpatterns = [
    path("health/", health_check, name="health"),
    path("", include(router.urls)),
]
