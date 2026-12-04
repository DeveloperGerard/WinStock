from django.urls import path

from . import views

app_name = "inventarios"

urlpatterns = [
    path("clave-publica/", views.clave_publica, name="clave_publica"),
    path("suscribir/", views.suscribir, name="suscribir"),
    path("desuscribir/", views.desuscribir, name="desuscribir"),
]
