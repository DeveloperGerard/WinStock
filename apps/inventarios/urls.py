from django.urls import path

from . import views

app_name = "inventarios"

urlpatterns = [
    path("clave-publica/", views.clave_publica, name="clave_publica"),
    path("suscribir/", views.suscribir, name="suscribir"),
    path("desuscribir/", views.desuscribir, name="desuscribir"),
    path("leer/", views.marcar_leidas, name="marcar_leidas"),
    path("eliminar/", views.eliminar_notificacion, name="eliminar_notificacion"),
    path("panel/", views.panel_notificaciones, name="panel_notificaciones"),
]
