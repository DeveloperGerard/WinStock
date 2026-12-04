from django.contrib import admin
from .models import Alimento, Movimientos_alimentos

@admin.register(Alimento)
class AlimentoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "stock", "estado")
    search_fields = ("nombre",)
    list_filter = ("estado",)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Movimientos_alimentos)
class MovimientoAlimentoAdmin(admin.ModelAdmin):
    list_display = ("fecha_movimiento", "alimento", "cantidad", "usuario", "motivo")
    list_filter = ("fecha_movimiento",)
    search_fields = ("alimento__nombre", "usuario__email", "motivo")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False