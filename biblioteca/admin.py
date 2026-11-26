from django.contrib import admin

from .models import Autor, Libro, PerfilLector, Prestamo, Reserva, Revista, SolicitudAdquisicion


@admin.register(Autor)
class AutorAdmin(admin.ModelAdmin):
    list_display = ("nombre", "nacionalidad")
    search_fields = ("nombre",)


@admin.register(Libro)
class LibroAdmin(admin.ModelAdmin):
    list_display = ("titulo", "autor", "isbn", "anio", "categoria", "stock", "piso", "estante")
    list_filter = ("categoria", "piso")
    search_fields = ("titulo", "isbn", "autor__nombre")
    list_select_related = ("autor",)


@admin.register(Revista)
class RevistaAdmin(admin.ModelAdmin):
    list_display = ("titulo", "issn", "volumen", "numero", "anio", "area", "indexada_en")
    list_filter = ("area",)


@admin.register(PerfilLector)
class PerfilLectorAdmin(admin.ModelAdmin):
    list_display = ("usuario", "codigo", "tipo", "carrera", "carnet_activo")
    list_filter = ("tipo", "carnet_activo")
    search_fields = ("usuario__username", "codigo", "carrera")


@admin.register(Prestamo)
class PrestamoAdmin(admin.ModelAdmin):
    list_display = ("libro", "usuario", "fecha_prestamo", "fecha_devolucion", "estado")
    list_filter = ("estado",)
    list_select_related = ("libro", "usuario")


admin.site.register(Reserva)
admin.site.register(SolicitudAdquisicion)
