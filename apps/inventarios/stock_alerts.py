import json
import logging
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db.models import F, Q

from .models import PushSubscription

logger = logging.getLogger(__name__)


def _private_key():
    """Obtiene la clave privada VAPID desde una variable o archivo seguro."""
    if settings.VAPID_PRIVATE_KEY:
        return settings.VAPID_PRIVATE_KEY

    key_file = settings.VAPID_PRIVATE_KEY_FILE
    if not key_file:
        return None

    path = Path(key_file)
    if not path.is_absolute():
        path = settings.BASE_DIR / path
    return str(path) if path.is_file() else None


def push_configurado():
    return bool(
        settings.VAPID_PUBLIC_KEY
        and _private_key()
        and settings.VAPID_ADMIN_EMAIL
    )


def email_configurado():
    """Indica si hay un backend SMTP listo para enviar correos reales."""
    return bool(
        settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
        and settings.EMAIL_HOST
        and settings.EMAIL_HOST_USER
        and settings.EMAIL_HOST_PASSWORD
        and settings.DEFAULT_FROM_EMAIL
    )


def _enviar_email_stock_bajo(usuario, *, nombre, cantidad, minimo, unidad, url):
    """Envía un aviso al correo del usuario autorizado para el inventario."""
    destinatario = (getattr(usuario, "email", "") or "").strip()
    if not destinatario:
        logger.info("Se omitió correo de stock bajo: el usuario %s no tiene email.", usuario.pk)
        return False

    if not email_configurado():
        logger.warning(
            "SMTP no está configurado; no se envió el correo de stock bajo a %s.",
            destinatario,
        )
        return False

    base_url = (getattr(settings, "WINSTOCK_BASE_URL", "") or "").rstrip("/")
    enlace = f"{base_url}{url}" if base_url else url
    asunto = f"WinStock | Stock bajo: {nombre}"
    mensaje = (
        f"Hola {usuario.get_full_name() or usuario.get_username()},\n\n"
        f"El inventario de {nombre} ha llegado a su stock mínimo o está por debajo.\n\n"
        f"Stock disponible: {cantidad} {unidad}\n"
        f"Stock mínimo: {minimo} {unidad}\n\n"
        f"Revisa el inventario en WinStock: {enlace}\n\n"
        "Este es un aviso automático de WinStock."
    )
    try:
        return bool(send_mail(
            subject=asunto,
            message=mensaje,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[destinatario],
            fail_silently=False,
        ))
    except Exception:
        logger.exception("No se pudo enviar el correo de stock bajo a %s.", destinatario)
        return False


def _enviar_a_suscripcion(suscripcion, payload):
    """Envía una notificación; elimina endpoints que el navegador dio de baja."""
    if not push_configurado():
        logger.warning("Web Push no está configurado; se omitió una alerta de stock.")
        return False

    try:
        from pywebpush import webpush

        webpush(
            subscription_info={
                "endpoint": suscripcion.endpoint,
                "keys": {
                    "p256dh": suscripcion.p256dh,
                    "auth": suscripcion.auth,
                },
            },
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=_private_key(),
            vapid_claims={"sub": f"mailto:{settings.VAPID_ADMIN_EMAIL}"},
            ttl=60 * 60 * 12,
            timeout=8,
        )
        return True
    except Exception as error:
        # Una suscripción 404/410 dejó de existir en el navegador.
        status_code = getattr(error, "response", None)
        status_code = getattr(status_code, "status_code", None) or getattr(error, "status_code", None)
        if status_code in (404, 410):
            suscripcion.delete()
            logger.info("Se eliminó una suscripción push vencida.")
        else:
            logger.exception("No se pudo enviar una notificación Web Push.")
        return False


def _usuarios_con_acceso(clave_inventario):
    Usuario = get_user_model()
    return Usuario.objects.filter(is_active=True).filter(
        Q(rol__nombre="adm") | Q(inventarios__clave=clave_inventario)
    ).distinct()


def notificar_stock_bajo(*, clave_inventario, nombre, cantidad, minimo, unidad, url):
    """Notifica por push y correo a usuarios autorizados para el inventario afectado."""
    usuarios = list(_usuarios_con_acceso(clave_inventario))
    correos_enviados = 0
    for usuario in usuarios:
        correos_enviados += int(_enviar_email_stock_bajo(
            usuario,
            nombre=nombre,
            cantidad=cantidad,
            minimo=minimo,
            unidad=unidad,
            url=url,
        ))

    payload = {
        "title": f"Stock bajo: {nombre}",
        "body": f"Quedan {cantidad} {unidad}. Mínimo configurado: {minimo} {unidad}.",
        "url": url,
        "tag": f"stock-bajo-{clave_inventario}-{nombre}",
    }

    total = 0
    suscripciones = PushSubscription.objects.filter(usuario__in=usuarios)
    for suscripcion in suscripciones.iterator():
        total += int(_enviar_a_suscripcion(suscripcion, payload))
    logger.info(
        "Alerta de stock bajo para %s: %s correo(s) enviados y %s notificación(es) push enviadas.",
        nombre,
        correos_enviados,
        total,
    )
    return total


def enviar_resumen_inicial(usuario, endpoint):
    """Al activar un dispositivo, avisa si ya hay productos bajo su mínimo."""
    from apps.alimentos.models import Alimento
    from apps.insumos.models import Insumo

    claves = set()
    if usuario.rol and usuario.rol.nombre == "adm":
        claves = {"alimentos", "insumos"}
    else:
        claves = set(usuario.inventarios.values_list("clave", flat=True))

    cantidades = []
    urls = []
    if "alimentos" in claves:
        cantidad_alimentos = Alimento.objects.filter(
            estado=True, stock__lte=F("stock_minimo")
        ).count()
        if cantidad_alimentos:
            cantidades.append(f"{cantidad_alimentos} alimento(s)")
            urls.append("/alimentos/stock/")

    if "insumos" in claves:
        cantidad_insumos = Insumo.objects.filter(
            cantidad__lte=F("stock_minimo")
        ).count()
        if cantidad_insumos:
            cantidades.append(f"{cantidad_insumos} insumo(s)")
            urls.append("/insumos/")

    if cantidades:
        cuerpo = " y ".join(cantidades) + " están en su mínimo o por debajo."
        url = urls[0] if len(urls) == 1 else "/"
        title = "WinStock: inventario con stock bajo"
    else:
        cuerpo = "Este dispositivo recibirá avisos cuando un producto llegue a su stock mínimo."
        url = "/"
        title = "Alertas de stock activadas"

    suscripcion = PushSubscription.objects.filter(
        usuario=usuario, endpoint=endpoint
    ).first()
    if suscripcion:
        _enviar_a_suscripcion(suscripcion, {
            "title": title,
            "body": cuerpo,
            "url": url,
            "tag": "winstock-alertas-activadas",
        })

