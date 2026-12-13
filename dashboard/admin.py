from django.contrib import admin

from .models import Atencion, Delegacion, ItemMeta, Perfil, Rol, SubAtencion, TipoAtencion, Validacion


@admin.register(Validacion)
class ValidacionAdmin(admin.ModelAdmin):
    """El historial se consulta, no se altera."""
    list_display = ('atencion', 'resultado', 'verificador', 'fecha')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register([Delegacion, Rol, Perfil, ItemMeta, TipoAtencion, SubAtencion, Atencion])
