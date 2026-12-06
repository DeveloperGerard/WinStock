import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class Categoria(models.Model):
    categoria_id = models.BigAutoField(primary_key=True)
    nombre = models.CharField(max_length=50, unique=True)
    descripcion = models.TextField(blank=True)
    unidades_permitidas = models.JSONField(
        default=list,
        blank=True,
        help_text="Unidades permitidas para esta categoría. Si está vacío, se permiten todas.",
    )

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

    def obtener_unidades_permitidas(self):
        """Retorna las claves de unidad válidas; si no hay restricción, todas."""
        if not self.unidades_permitidas:
            return [clave for clave, _ in Insumo.UNIDADES]
        return [u for u in self.unidades_permitidas if u in Insumo.UNIDADES_DICT]


class Insumo(models.Model):
    UNIDADES = [
        ("Litros", "Litros"),
        ("Kilogramos", "Kilogramos"),
        ("Metros", "Metros"),
        ("Unidades", "Unidades"),
        ("Tambor", "Tambor"),
        ("Bidón", "Bidón"),
        ("Caja", "Caja"),
    ]
    UNIDADES_DICT = dict(UNIDADES)

    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    nombre = models.CharField(max_length=40, unique=True)
    cantidad = models.IntegerField(validators=[MinValueValidator(0)])
    stock_minimo = models.PositiveIntegerField(
        default=0,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Se enviará una alerta cuando la cantidad llegue a este nivel o baje de él.",
    )
    stock_bajo_notificado = models.BooleanField(default=False, editable=False)
    stock_agotado_notificado = models.BooleanField(default=False, editable=False)
    unidad = models.CharField(
        max_length=20,
        choices=UNIDADES,
    )
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.PROTECT,
        db_column="categoria_id",
        null=True,
        blank=True,
    )
    activo = models.BooleanField(default=True)

    class Meta:  # instrucciones adicionales para este modelo
        constraints = [  # restricciones
            models.CheckConstraint(
                condition=Q(cantidad__gte=0),
                name="cantidad_no_negativa",
            )
        ]

    def __str__(self):
        return self.nombre

    def clean(self):
        super().clean()
        if self.categoria_id and self.unidad:
            permitidas = self.categoria.obtener_unidades_permitidas()
            if self.unidad not in permitidas:
                etiquetas = ", ".join(permitidas)
                raise ValidationError({
                    "unidad": (
                        f'La unidad "{self.unidad}" no está permitida para la categoría '
                        f'"{self.categoria.nombre}". Opciones válidas: {etiquetas}.'
                    )
                })


class MovimientoInsumo(models.Model):
    """Historial de entradas y salidas de stock de un insumo (no se edita)."""

    class Tipo(models.TextChoices):
        INGRESO = "ingreso", "Ingreso"
        USO = "uso", "Uso"

    # Si se elimina el insumo, el historial se conserva (SET_NULL) gracias a
    # las copias del nombre y de la unidad que se guardan en cada movimiento.
    insumo = models.ForeignKey(
        Insumo,
        on_delete=models.SET_NULL,
        null=True,
        related_name="movimientos",
    )
    insumo_nombre = models.CharField(max_length=40)
    unidad = models.CharField(max_length=20)

    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    # Siempre positiva: el tipo (ingreso o uso) define si suma o resta.
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    stock_anterior = models.PositiveIntegerField()
    stock_resultante = models.PositiveIntegerField()

    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="movimientos_insumo",
    )
    motivo = models.CharField(max_length=100, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        indexes = [models.Index(fields=["insumo", "-fecha"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(cantidad__gt=0),
                name="movimiento_cantidad_positiva",
            )
        ]

    def __str__(self):
        signo = "-" if self.tipo == self.Tipo.USO else "+"
        return f"{self.fecha:%d/%m/%Y %H:%M} · {self.insumo_nombre} {signo}{self.cantidad}"