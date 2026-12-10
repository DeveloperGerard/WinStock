from django.urls import path,include
from . import views

app_name = "insumos"

urlpatterns = [
    path('', views.lista_insumos, name='lista'),
    path('crear/', views.crear_insumo, name='crear'),
    path('<uuid:uuid>/editar/', views.InsumoUpdateView.as_view(), name='editar'),
    path('<uuid:uuid>/estado/', views.cambiar_estado_insumo, name='cambiar_estado'),
    path("<uuid:uuid>/usar/", views.usar_insumo, name="usar"),
    path("<uuid:uuid>/sumar/", views.sumar_insumo, name="sumar"),
    path("movimientos/", views.movimientos_insumo, name="movimientos"),
]

