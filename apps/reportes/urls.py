from django.urls import path

from . import views

app_name = "reportes"

urlpatterns = [
    path("", views.index, name="index"),
    path("movimientos_alimentos/", views.movimientos_alimentos, name="movimientos_alimentos"),
    path("movimientos_insumos/", views.movimientos_insumos, name="movimientos_insumos"),
]