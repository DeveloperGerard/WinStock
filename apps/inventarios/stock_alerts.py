import json
import logging
from contextlib import contextmanager
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import get_connection, send_mail
from django.db.models import F, Q

from .models import Notificacion, PermisoInventario, PushSubscription
from .formato import cantidad as fmt_cantidad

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


@contextmanager
def _conexion_correo():
    """Abre UNA sola conexión SMTP para todos los correos de un mismo aviso.

    Antes cada correo abría su propia conexión (iniciar sesión y cifrar cada
    vez), lo que hacía lento guardar cuando había varios destinatarios.
    Entrega:
      - None  si SMTP no está configurado (cada envío solo deja el aviso en el log);
      - False si el servidor no respondió (se omiten los correos de este aviso);
      - la conexión abierta, que se cierra sola al terminar.
    El tiempo máximo de espera lo define EMAIL_TIMEOUT en settings.
    """
    if not email_configurado():
        yield None
        return
    conexion = get_connection(fail_silently=False)
    try:
        conexion.open()
    except Exception:
        logger.exception("No se pudo conectar con el servidor de correo; se omiten los correos de este aviso.")
        yield False
        return
    try:
        yield conexion
    finally:
        try:
            conexion.close()
        except Exception:
            logger.warning("No se pudo cerrar la conexión con el servidor de correo.")


def _con_conexion(conexion):
    """Argumento extra para reutilizar la conexión abierta, si la hay."""
    return {"connection": conexion} if conexion else {}


def _enviar_email_stock(usuario, *, nombre, cantidad, minimo, unidad, url, agotado=False, connection=None):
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
    asunto = f"WinStock | {'Stock agotado' if agotado else 'Stock bajo'}: {nombre}"
    detalle = (
        f"El inventario de {nombre} se ha agotado."
        if agotado
        else f"El inventario de {nombre} ha llegado a su stock mínimo o está por debajo."
    )
    detalle_stock = f"Stock disponible: {fmt_cantidad(cantidad)} {unidad}"
    if not agotado:
        detalle_stock += f"\nStock mínimo: {fmt_cantidad(minimo)} {unidad}"
    mensaje = f"""Hola {usuario.get_full_name() or usuario.get_username()},

{detalle}

{detalle_stock}
Revisa el inventario en WinStock: {enlace}

Este es un aviso automático de WinStock."""
    try:
        return bool(send_mail(
            subject=asunto,
            message=mensaje,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[destinatario],
            fail_silently=False,
            connection=connection,
        ))
    except Exception:
        logger.exception("No se pudo enviar el correo de stock bajo a %s.", destinatario)
        return False


def _enviar_email_alerta(usuario, *, asunto, mensaje, url, connection=None):
    destinatario = (getattr(usuario, "email", "") or "").strip()
    if not destinatario:
        logger.info("Se omitió correo de alerta: el usuario %s no tiene email.", usuario.pk)
        return False
    if not email_configurado():
        logger.warning("SMTP no está configurado; no se envió el correo de alerta a %s.", destinatario)
        return False

    base_url = (getattr(settings, "WINSTOCK_BASE_URL", "") or "").rstrip("/")
    enlace = f"{base_url}{url}" if base_url else url
    cuerpo = f"""Hola {usuario.get_full_name() or usuario.get_username()},

{mensaje}

Revisa el inventario en WinStock: {enlace}

Este es un aviso automático de WinStock."""
    try:
        return bool(send_mail(
            subject=f"WinStock | {asunto}",
            message=cuerpo,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[destinatario],
            fail_silently=False,
            connection=connection,
        ))
    except Exception:
        logger.exception("No se pudo enviar el correo de alerta a %s.", destinatario)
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
            # Prioridad alta: Android entrega el aviso aunque el teléfono esté
            # en reposo o la aplicación cerrada (sin ella puede retrasarlo).
            headers={"Urgency": "high"},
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
    permisos_sin_lectura = PermisoInventario.objects.filter(
        inventario__clave=clave_inventario,
        puede_leer=False,
    ).values("usuario_id")
    return (
        Usuario.objects.filter(is_active=True)
        .filter(
            Q(rol__nombre="adm")
            | (
                Q(inventarios__clave=clave_inventario)
                & ~Q(pk__in=permisos_sin_lectura)
            )
        )
        .distinct()
    )


def notificar_stock_bajo(*, clave_inventario, nombre, cantidad, minimo, unidad, url):
    """Notifica a los usuarios autorizados para el inventario afectado.

    Orden: campana (interna) y push primero, porque son inmediatos; el correo al
    final, porque es el más lento y no debe retrasar los otros avisos.
    """
    usuarios = list(_usuarios_con_acceso(clave_inventario))
    payload = {
        "title": f"Stock bajo: {nombre}",
        "body": f"Quedan {fmt_cantidad(cantidad)} {unidad}. Mínimo configurado: {fmt_cantidad(minimo)} {unidad}.",
        "url": url,
        "tag": f"stock-bajo-{clave_inventario}-{nombre}",
    }

    if usuarios:
        Notificacion.objects.bulk_create([
            Notificacion(
                usuario=usuario,
                titulo=payload["title"],
                mensaje=payload["body"],
                url=url,
            )
            for usuario in usuarios
        ])

    total = 0
    suscripciones = PushSubscription.objects.filter(usuario__in=usuarios)
    for suscripcion in suscripciones.iterator():
        total += int(_enviar_a_suscripcion(suscripcion, payload))

    # El correo va al final: es el envío más lento.
    correos_enviados = 0
    with _conexion_correo() as conexion:
        if conexion is not False:
            for usuario in usuarios:
                correos_enviados += int(_enviar_email_stock(
                    usuario,
                    nombre=nombre,
                    cantidad=cantidad,
                    minimo=minimo,
                    unidad=unidad,
                    url=url,
                    **_con_conexion(conexion),
                ))

    logger.info(
        "Alerta de stock bajo para %s: %s correo(s) enviados y %s notificación(es) push enviadas.",
        nombre,
        correos_enviados,
        total,
    )
    return total


def notificar_stock_agotado(*, clave_inventario, nombre, cantidad, unidad, url):
    """Notifica cuando un producto llega a stock cero (campana, push y al final correo)."""
    usuarios = list(_usuarios_con_acceso(clave_inventario))
    payload = {
        "title": f"Stock agotado: {nombre}",
        "body": f"{nombre} llegó a 0 {unidad}.",
        "url": url,
        "tag": f"stock-agotado-{clave_inventario}-{nombre}",
    }
    if usuarios:
        Notificacion.objects.bulk_create([
            Notificacion(
                usuario=usuario,
                titulo=payload["title"],
                mensaje=payload["body"],
                url=url,
            )
            for usuario in usuarios
        ])

    total = 0
    suscripciones = PushSubscription.objects.filter(usuario__in=usuarios)
    for suscripcion in suscripciones.iterator():
        total += int(_enviar_a_suscripcion(suscripcion, payload))

    # El correo va al final: es el envío más lento.
    correos_enviados = 0
    with _conexion_correo() as conexion:
        if conexion is not False:
            for usuario in usuarios:
                correos_enviados += int(_enviar_email_stock(
                    usuario,
                    nombre=nombre,
                    cantidad=cantidad,
                    minimo=0,
                    unidad=unidad,
                    url=url,
                    agotado=True,
                    **_con_conexion(conexion),
                ))

    logger.info(
        "Alerta de stock agotado para %s: %s correo(s) enviados y %s notificación(es) push enviadas.",
        nombre,
        correos_enviados,
        total,
    )
    return total


def notificar_deshabilitacion(*, clave_inventario, tipo, nombre, objeto_id, url):
    """Notifica cuando se deshabilita un elemento (campana, push y al final correo)."""
    titulo = f"{tipo} deshabilitado: {nombre}"
    mensaje = f"El {tipo.lower()} {nombre} fue deshabilitado."
    usuarios = list(_usuarios_con_acceso(clave_inventario))

    if usuarios:
        Notificacion.objects.bulk_create([
            Notificacion(
                usuario=usuario,
                titulo=titulo,
                mensaje=mensaje,
                url=url,
            )
            for usuario in usuarios
        ])

    payload = {
        "title": titulo,
        "body": mensaje,
        "url": url,
        "tag": f"inventario-deshabilitado-{clave_inventario}-{objeto_id}",
    }
    total_push = sum(
        int(_enviar_a_suscripcion(suscripcion, payload))
        for suscripcion in PushSubscription.objects.filter(usuario__in=usuarios).iterator()
    )
    correos_enviados = 0
    with _conexion_correo() as conexion:
        if conexion is not False:
            correos_enviados = sum(
                int(_enviar_email_alerta(
                    usuario, asunto=titulo, mensaje=mensaje, url=url,
                    **_con_conexion(conexion),
                ))
                for usuario in usuarios
            )
    logger.info(
        "Aviso de deshabilitación de %s: %s correo(s) y %s push enviados.",
        nombre,
        correos_enviados,
        total_push,
    )
    return {"correos": correos_enviados, "push": total_push}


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
            activo=True, cantidad__lte=F("stock_minimo")
        ).count()
        if cantidad_insumos:
            cantidades.append(f"{cantidad_insumos} insumo(s)")
            urls.append("/insumos/")

    if cantidades:
        cuerpo = " y ".join(cantidades) + " están en su mínimo o por debajo."
        url = urls[0]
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

