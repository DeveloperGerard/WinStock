from django.conf import settings
from django.db import models


class Inventario(models.Model):
    clave = models.CharField(max_length=20, unique=True)  # alimentos, insumos, lotes
    nombre = models.CharField(max_length=50)
    usuarios = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name="inventarios", blank=True
    )

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

class PushSubscription(models.Model):
    """Suscripción Web Push asociada a un usuario y a un dispositivo."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="suscripciones_push",
    )
    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    agente_usuario = models.CharField(max_length=500, blank=True)
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-actualizada"]
        verbose_name = "Suscripción de notificaciones"
        verbose_name_plural = "Suscripciones de notificaciones"

    def __str__(self):
        return f"Notificaciones de {self.usuario}"
