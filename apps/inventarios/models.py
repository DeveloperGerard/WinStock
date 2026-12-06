from django.conf import settings
from django.db import models


class Inventario(models.Model):
    clave = models.CharField(max_length=20, unique=True)  # alimentos, insumos, lotes, raciones, reportes
    nombre = models.CharField(max_length=50)
    usuarios = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name="inventarios", blank=True
    )

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class PermisoInventario(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="permisos_inventario",
    )
    inventario = models.ForeignKey(
        Inventario,
        on_delete=models.CASCADE,
        related_name="permisos_usuario",
    )
    puede_leer = models.BooleanField(default=True)
    puede_agregar = models.BooleanField(default=False)
    puede_modificar = models.BooleanField(default=False)
    puede_eliminar = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("usuario", "inventario"),
                name="unique_permiso_usuario_inventario",
            )
        ]

    def __str__(self):
        return f"Permisos de {self.usuario} en {self.inventario}"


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


class Notificacion(models.Model):
    """Notificación interna (banco de notificaciones) para un usuario."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notificaciones",
    )
    titulo = models.CharField(max_length=120)
    mensaje = models.CharField(max_length=255)
    url = models.CharField(max_length=200, default="/")
    leida = models.BooleanField(default=False)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creada", "-id"]

    def __str__(self):
        return f"{self.titulo} ({self.usuario})"
