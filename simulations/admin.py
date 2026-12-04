from django.contrib import admin

from .models import SimulationRun, Vehicle


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("name", "manufacturer", "powertrain", "mass_kg", "battery_capacity_kwh")
    list_filter = ("powertrain",)
    search_fields = ("name", "manufacturer")


@admin.register(SimulationRun)
class SimulationRunAdmin(admin.ModelAdmin):
    list_display = ("id", "vehicle", "scenario", "distance_km", "status", "completed_at")
    list_filter = ("status", "scenario")
    readonly_fields = ("result", "error_message", "completed_at", "created_at", "updated_at")
