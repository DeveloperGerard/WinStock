from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied

from .models import Inventario, PermisoInventario


def es_admin(user):
    return bool(user.is_authenticated and user.rol and user.rol.nombre == "adm")


def claves_permitidas(user):
    """Set de claves a las que el usuario accede. Se calcula una vez por request."""
    if not user.is_authenticated:
        return set()
    if not hasattr(user, "_claves_inventario"):
        if es_admin(user):
            claves = set(Inventario.objects.values_list("clave", flat=True))
        else:
            permisos = {
                permiso.inventario.clave: permiso.puede_leer
                for permiso in PermisoInventario.objects.filter(usuario=user).select_related("inventario")
            }
            claves = {
                clave
                for clave in user.inventarios.values_list("clave", flat=True)
                if permisos.get(clave, True)
            }
        user._claves_inventario = claves
    return user._claves_inventario


def puede_accion(user, clave, accion):
    if es_admin(user):
        return True
    atributo = {
        "agregar": "puede_agregar",
        "modificar": "puede_modificar",
        "eliminar": "puede_eliminar",
    }.get(accion)
    if not atributo:
        return False
    permiso = PermisoInventario.objects.filter(
        usuario=user, inventario__clave=clave
    ).first()
    if permiso:
        return getattr(permiso, atributo)
    return user.inventarios.filter(clave=clave).exists()


def inventario_requerido(*claves):
    """Exige TODAS las claves indicadas. Sin sesión redirige al login; sin permiso, 403."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not set(claves) <= claves_permitidas(request.user):
                raise PermissionDenied("No tienes acceso a este módulo.")
            return vista(request, *args, **kwargs)
        return login_required(envoltura)
    return decorador


def inventario_permiso(clave, accion):
    """Exige acceso de lectura al módulo y el permiso indicado para POST."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if clave not in claves_permitidas(request.user):
                raise PermissionDenied("No tienes acceso a este módulo.")
            if request.method == "POST" and not puede_accion(request.user, clave, accion):
                raise PermissionDenied("No tienes permiso para realizar esta acción.")
            return vista(request, *args, **kwargs)
        return login_required(envoltura)
    return decorador


class InventarioRequeridoMixin(LoginRequiredMixin):
    """Exige que el usuario autenticado posea todas las claves en `claves_requeridas`."""

    claves_requeridas = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not set(self.claves_requeridas) <= claves_permitidas(request.user):
            raise PermissionDenied("No tienes acceso a este módulo.")
        return super().dispatch(request, *args, **kwargs)