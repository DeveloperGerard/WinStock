from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.alimentos.models import Alimento
from apps.insumos.models import Insumo
from .stock_alerts import notificar_stock_agotado, notificar_stock_bajo


def _comprobar_stock(
    instance, *, modelo, campo_stock, unidad, inventario, url
):
    stock = instance._meta.get_field(campo_stock).to_python(
        getattr(instance, campo_stock)
    )
    minimo = instance._meta.get_field("stock_minimo").to_python(instance.stock_minimo)
    esta_bajo = 0 < stock <= minimo

    if esta_bajo and not instance.stock_bajo_notificado:
        # update() evita volver a ejecutar post_save y mantiene la alerta idempotente.
        modelo.objects.filter(pk=instance.pk).update(stock_bajo_notificado=True)
        instance.stock_bajo_notificado = True

        nombre = instance.nombre
        stock_texto = str(stock)
        minimo_texto = str(minimo)
        transaction.on_commit(lambda: notificar_stock_bajo(
            clave_inventario=inventario,
            nombre=nombre,
            cantidad=stock_texto,
            minimo=minimo_texto,
            unidad=unidad,
            url=url,
        ))
    elif not esta_bajo and instance.stock_bajo_notificado:
        modelo.objects.filter(pk=instance.pk).update(stock_bajo_notificado=False)
        instance.stock_bajo_notificado = False

    esta_agotado = stock == 0
    if esta_agotado and not instance.stock_agotado_notificado:
        modelo.objects.filter(pk=instance.pk).update(stock_agotado_notificado=True)
        instance.stock_agotado_notificado = True

        nombre = instance.nombre
        stock_texto = str(stock)
        transaction.on_commit(lambda: notificar_stock_agotado(
            clave_inventario=inventario,
            nombre=nombre,
            cantidad=stock_texto,
            unidad=unidad,
            url=url,
        ))
    elif not esta_agotado and instance.stock_agotado_notificado:
        modelo.objects.filter(pk=instance.pk).update(stock_agotado_notificado=False)
        instance.stock_agotado_notificado = False


@receiver(post_save, sender=Alimento)
def comprobar_stock_alimento(sender, instance, **kwargs):
    if instance.estado:
        _comprobar_stock(
            instance,
            modelo=Alimento,
            campo_stock="stock",
            unidad="kg",
            inventario="alimentos",
            url="/alimentos/stock/",
        )
    else:
        Alimento.objects.filter(pk=instance.pk).update(
            stock_bajo_notificado=False,
            stock_agotado_notificado=False,
        )
        instance.stock_bajo_notificado = False
        instance.stock_agotado_notificado = False


@receiver(post_save, sender=Insumo)
def comprobar_stock_insumo(sender, instance, **kwargs):
    if instance.activo:
        _comprobar_stock(
            instance,
            modelo=Insumo,
            campo_stock="cantidad",
            unidad=instance.unidad.lower(),
            inventario="insumos",
            url="/insumos/",
        )
    else:
        Insumo.objects.filter(pk=instance.pk).update(
            stock_bajo_notificado=False,
            stock_agotado_notificado=False,
        )
        instance.stock_bajo_notificado = False
        instance.stock_agotado_notificado = False
