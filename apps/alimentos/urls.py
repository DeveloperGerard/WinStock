from django.urls import path

from . import views


app_name = "alimentos"

urlpatterns = [
    path("", views.crearalimentos, name="crearalimentos"),
    path("editar/", views.Editaralimentos, name="editar_alimentos"),
    path("editar/<int:alimento_id>/", views.modificar_alimentos, name="modificar_alimentos"),
    path("deshabilitar/<int:alimento_id>/", views.desabilitar_alimentos, name="deshabilitar_alimentos"),
    path("habilitar/<int:alimento_id>/", views.habilitar_alimentos, name="habilitar_alimentos"),
    path("stock/", views.quedastock, name="quedastock"),
    path("stock/<int:alimento_id>/sumar/", views.sumar_stock, name="sumar_stock"),
]
