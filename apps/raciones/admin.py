from django.contrib import admin
from .models import Detalle_racion, Racion_diaria
# Register your models here.

class RegistroHistoricoAdmin(admin.ModelAdmin):
	def has_add_permission(self, request):
		return False

	def has_change_permission(self, request, obj=None):
		return False

	def has_delete_permission(self, request, obj=None):
		return False


admin.site.register(Detalle_racion, RegistroHistoricoAdmin)
admin.site.register(Racion_diaria, RegistroHistoricoAdmin)