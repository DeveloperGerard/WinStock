import ipaddress
import json
from urllib.parse import urlsplit

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.views.decorators.http import require_GET, require_POST

from .models import Notificacion, PushSubscription
from .stock_alerts import enviar_resumen_inicial, push_configurado


@login_required
@require_GET
def clave_publica(request):
    """Entrega al navegador solo la clave pública VAPID."""
    if not push_configurado():
        return JsonResponse(
            {"ok": False, "error": "Las notificaciones push aún no están configuradas en el servidor."},
            status=503,
        )
    from django.conf import settings
    return JsonResponse({"ok": True, "publicKey": settings.VAPID_PUBLIC_KEY})


@login_required
@require_POST
def suscribir(request):
    """Guarda la suscripción push del dispositivo actual para el usuario activo."""
    if not push_configurado():
        return JsonResponse(
            {"ok": False, "error": "Las notificaciones push aún no están configuradas en el servidor."},
            status=503,
        )

    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Datos de suscripción inválidos."}, status=400)

    if not isinstance(data, dict):
        return JsonResponse({"ok": False, "error": "Datos de suscripción inválidos."}, status=400)

    endpoint = data.get("endpoint", "")
    keys = data.get("keys")
    if not isinstance(keys, dict):
        return JsonResponse({"ok": False, "error": "La suscripción no contiene claves válidas."}, status=400)
    p256dh = keys.get("p256dh", "")
    auth = keys.get("auth", "")

    if not all(isinstance(value, str) and value for value in (endpoint, p256dh, auth)):
        return JsonResponse({"ok": False, "error": "La suscripción no contiene las claves necesarias."}, status=400)
    if len(endpoint) > 1000 or len(p256dh) > 200 or len(auth) > 100:
        return JsonResponse({"ok": False, "error": "La suscripción supera el tamaño permitido."}, status=400)

    # Primero analiza la URL. Un endpoint Web Push suele usar un dominio
    # (por ejemplo, fcm.googleapis.com), no una dirección IP literal.
    try:
        parsed_endpoint = urlsplit(endpoint)
        hostname = (parsed_endpoint.hostname or "").rstrip(".").lower()
        port = parsed_endpoint.port
    except ValueError:
        return JsonResponse({"ok": False, "error": "El endpoint push no es válido."}, status=400)

    # Solo intenta analizar como IP si el hostname realmente tiene formato IP.
    # ipaddress.ip_address() lanza ValueError con dominios normales; eso no debe
    # provocar que se rechacen endpoints legítimos de FCM, Mozilla, etc.
    try:
        ip_address = ipaddress.ip_address(hostname) if hostname else None
    except ValueError:
        ip_address = None

    if (
        parsed_endpoint.scheme != "https"
        or not hostname
        or parsed_endpoint.username
        or parsed_endpoint.password
        or parsed_endpoint.fragment
        or port not in (None, 443)
    ):
        return JsonResponse({"ok": False, "error": "El endpoint push debe ser una dirección HTTPS válida."}, status=400)
    if hostname == "localhost" or hostname.endswith((".localhost", ".local", ".internal", ".lan")):
        return JsonResponse({"ok": False, "error": "El endpoint push no es válido."}, status=400)
    if ip_address is not None and not ip_address.is_global:
        return JsonResponse({"ok": False, "error": "El endpoint push no es válido."}, status=400)

    suscripcion_anterior = PushSubscription.objects.filter(endpoint=endpoint).only(
        "id", "usuario_id"
    ).first()
    debe_enviar_resumen = (
        suscripcion_anterior is None
        or suscripcion_anterior.usuario_id != request.user.pk
    )
    suscripcion, _ = PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            "usuario": request.user,
            "p256dh": p256dh,
            "auth": auth,
            "agente_usuario": request.META.get("HTTP_USER_AGENT", "")[:500],
        },
    )
    if debe_enviar_resumen:
        enviar_resumen_inicial(request.user, suscripcion.endpoint)
    return JsonResponse({"ok": True, "message": "Este dispositivo quedó registrado para recibir alertas."})


@login_required
@require_POST
def desuscribir(request):
    """Desvincula el endpoint de la cuenta antes de cerrar sesión."""
    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Datos inválidos."}, status=400)

    if not isinstance(data, dict):
        return JsonResponse({"ok": False, "error": "Datos inválidos."}, status=400)

    endpoint = data.get("endpoint", "")
    if not isinstance(endpoint, str) or not endpoint:
        return JsonResponse({"ok": False, "error": "No se indicó el dispositivo."}, status=400)

    PushSubscription.objects.filter(usuario=request.user, endpoint=endpoint).delete()
    return JsonResponse({"ok": True})


@login_required
@require_POST
def marcar_leidas(request):
    """Marca como leídas una notificación específica o todas las del usuario."""
    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        data = {}

    qs = Notificacion.objects.filter(usuario=request.user, leida=False)
    notif_id = data.get("id") if isinstance(data, dict) else None
    if isinstance(notif_id, int):
        qs = qs.filter(pk=notif_id)

    actualizadas = qs.update(leida=True)
    restantes = Notificacion.objects.filter(usuario=request.user, leida=False).count()
    return JsonResponse({"ok": True, "actualizadas": actualizadas, "restantes": restantes})


@login_required
@require_POST
def eliminar_notificacion(request):
    """Elimina una notificación del banco propio del usuario autenticado."""
    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Datos inválidos."}, status=400)

    notif_id = data.get("id") if isinstance(data, dict) else None
    if not isinstance(notif_id, int) or isinstance(notif_id, bool):
        return JsonResponse({"ok": False, "error": "Notificación inválida."}, status=400)

    eliminadas, _ = Notificacion.objects.filter(
        pk=notif_id,
        usuario=request.user,
    ).delete()
    restantes = Notificacion.objects.filter(usuario=request.user, leida=False).count()
    return JsonResponse({"ok": True, "eliminada": bool(eliminadas), "restantes": restantes})


NOTIFICACIONES_EN_PANEL = 5


def contexto_panel_notificaciones(usuario):
    """Datos del banco de notificaciones (campana) de un usuario."""
    qs = Notificacion.objects.filter(usuario=usuario)
    return {
        "notificaciones_recientes": list(qs[:NOTIFICACIONES_EN_PANEL]),
        "notificaciones_no_leidas_count": qs.filter(leida=False).count(),
    }


@login_required
@require_GET
def panel_notificaciones(request):
    """Devuelve el panel de la campana ya armado, para actualizarlo sin recargar."""
    contexto = contexto_panel_notificaciones(request.user)
    html = render_to_string("includes/_notificaciones_panel.html", contexto)
    respuesta = JsonResponse({
        "no_leidas": contexto["notificaciones_no_leidas_count"],
        "html": html,
    })
    respuesta["Cache-Control"] = "no-store"
    return respuesta
