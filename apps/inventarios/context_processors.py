from .acceso import claves_permitidas
from .models import Inventario, PermisoInventario


def inventarios_permitidos(request):
    claves = claves_permitidas(request.user)
    permisos = {}
    if request.user.is_authenticated:
        claves_existentes = list(Inventario.objects.values_list("clave", flat=True))
        permisos = {
            clave: {
                "leer": False,
                "agregar": False,
                "modificar": False,
                "eliminar": False,
            }
            for clave in claves_existentes
        }
        if request.user.rol and request.user.rol.nombre == "adm":
            permisos = {
                clave: {accion: True for accion in ("leer", "agregar", "modificar", "eliminar")}
                for clave in claves_existentes
            }
        else:
            asignados = set(request.user.inventarios.values_list("clave", flat=True))
            permisos_guardados = {
                permiso.inventario.clave: permiso
                for permiso in PermisoInventario.objects.filter(usuario=request.user).select_related("inventario")
            }
            for clave in claves_existentes:
                if clave not in claves:
                    continue
                permiso = permisos_guardados.get(clave)
                if permiso is None and clave in asignados:
                    permisos[clave] = {
                        "leer": True,
                        "agregar": True,
                        "modificar": True,
                        "eliminar": True,
                    }
                elif permiso:
                    permisos[clave] = {
                        "leer": permiso.puede_leer,
                        "agregar": permiso.puede_agregar,
                        "modificar": permiso.puede_modificar,
                        "eliminar": permiso.puede_eliminar,
                    }
        from .views import contexto_panel_notificaciones

        panel = contexto_panel_notificaciones(request.user)
        recientes = panel["notificaciones_recientes"]
        no_leidas = panel["notificaciones_no_leidas_count"]
    else:
        recientes = []
        no_leidas = 0
    return {
        "inventarios_permitidos": claves,
        "permisos_inventario": permisos,
        "notificaciones_recientes": recientes,
        "notificaciones_no_leidas_count": no_leidas,
    }