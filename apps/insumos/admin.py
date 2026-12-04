from django.contrib import admin
from .models import Insumo, Categoria, MovimientoInsumo

@admin.register(Insumo)
class InsumoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "categoria", "cantidad", "unidad", "activo")
    list_filter = ("activo", "categoria")
    search_fields = ("nombre",)

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Categoria)

@admin.register(MovimientoInsumo)
class MovimientoInsumoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "insumo_nombre", "tipo", "cantidad", "stock_resultante", "responsable", "motivo")
    list_filter = ("tipo", "fecha")
    search_fields = ("insumo_nombre", "motivo", "responsable__first_name", "responsable__last_name", "responsable__rut")
    date_hierarchy = "fecha"
 
    # El historial es un registro de auditoría: se consulta, no se modifica.
    def has_add_permission(self, request):
        return False
 
    def has_change_permission(self, request, obj=None):
        return False
 
    def has_delete_permission(self, request, obj=None):
        return False