import django_filters
from django.contrib.auth import get_user_model

from .models import Categoria, Libro, PerfilLector, Prestamo, Revista

User = get_user_model()


class LibroFilter(django_filters.FilterSet):
    """?categoria=ingenieria  ?año_gte=2020  ?disponible=true  (también ?anio_gte=2020)."""

    categoria = django_filters.ChoiceFilter(choices=Categoria.choices)
    año = django_filters.NumberFilter(field_name="anio")
    año_gte = django_filters.NumberFilter(field_name="anio", lookup_expr="gte")
    año_lte = django_filters.NumberFilter(field_name="anio", lookup_expr="lte")
    anio_gte = django_filters.NumberFilter(field_name="anio", lookup_expr="gte")
    anio_lte = django_filters.NumberFilter(field_name="anio", lookup_expr="lte")
    disponible = django_filters.BooleanFilter(method="filtrar_disponible", label="Disponible (stock > 0)")
    autor = django_filters.NumberFilter(field_name="autor_id")
    piso = django_filters.NumberFilter()

    class Meta:
        model = Libro
        fields = ("categoria", "editorial", "autor", "piso")

    def filtrar_disponible(self, queryset, name, value):
        return queryset.filter(stock__gt=0) if value else queryset.filter(stock=0)


class RevistaFilter(django_filters.FilterSet):
    area = django_filters.ChoiceFilter(choices=Categoria.choices)
    año_gte = django_filters.NumberFilter(field_name="anio", lookup_expr="gte")

    class Meta:
        model = Revista
        fields = ("area", "indexada_en")


class PrestamoFilter(django_filters.FilterSet):
    estado = django_filters.ChoiceFilter(choices=Prestamo.Estado.choices)
    desde = django_filters.DateFilter(field_name="fecha_prestamo", lookup_expr="gte")
    hasta = django_filters.DateFilter(field_name="fecha_prestamo", lookup_expr="lte")

    class Meta:
        model = Prestamo
        fields = ("estado", "usuario", "libro")


class UsuarioFilter(django_filters.FilterSet):
    tipo = django_filters.ChoiceFilter(field_name="perfil_lector__tipo", choices=PerfilLector.Tipo.choices)
    carrera = django_filters.CharFilter(field_name="perfil_lector__carrera", lookup_expr="icontains")
    carnet_activo = django_filters.BooleanFilter(field_name="perfil_lector__carnet_activo")

    class Meta:
        model = User
        fields = ("tipo", "carrera", "carnet_activo")
