from datetime import date

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework.reverse import reverse

from .models import (
    MAX_PRESTAMOS_ACTIVOS,
    Autor,
    Libro,
    PerfilLector,
    Prestamo,
    Reserva,
    Revista,
    SolicitudAdquisicion,
)

User = get_user_model()


# --------------------------------------------------------------------------- catálogo
class AutorSerializer(serializers.HyperlinkedModelSerializer):
    total_libros = serializers.IntegerField(source="libros.count", read_only=True)

    class Meta:
        model = Autor
        fields = ("url", "id", "nombre", "nacionalidad", "biografia", "total_libros")
        extra_kwargs = {"url": {"view_name": "autor-detail"}}


class LibroSerializer(serializers.HyperlinkedModelSerializer):
    """Libro con autor anidado (lectura), autor_id (escritura), HATEOAS y campos calculados."""

    autor = AutorSerializer(read_only=True)
    autor_id = serializers.PrimaryKeyRelatedField(source="autor", queryset=Autor.objects.all(), write_only=True)
    disponible = serializers.BooleanField(read_only=True, help_text="True si stock > 0")
    ubicacion = serializers.SerializerMethodField()
    categoria_nombre = serializers.CharField(source="get_categoria_display", read_only=True)

    class Meta:
        model = Libro
        fields = (
            "url", "id", "isbn", "titulo", "autor", "autor_id", "editorial", "anio",
            "categoria", "categoria_nombre", "stock", "disponible", "estante", "piso", "ubicacion",
        )
        extra_kwargs = {"url": {"view_name": "libro-detail"}}

    @extend_schema_field({"type": "string", "example": "Piso 2 · Estante B-12"})
    def get_ubicacion(self, obj) -> str:
        return f"Piso {obj.piso} · Estante {obj.estante}"

    def validate_isbn(self, value):
        limpio = value.replace("-", "").replace(" ", "")
        if len(limpio) not in (10, 13) or not limpio[:-1].isdigit():
            raise serializers.ValidationError("ISBN inválido: debe tener 10 o 13 dígitos.")
        return value

    def validate_anio(self, value):
        if value > date.today().year:
            raise serializers.ValidationError("El año de publicación no puede ser futuro.")
        return value


class LibroResumenSerializer(serializers.HyperlinkedModelSerializer):
    autor = serializers.CharField(source="autor.nombre", read_only=True)

    class Meta:
        model = Libro
        fields = ("url", "id", "isbn", "titulo", "autor")
        extra_kwargs = {"url": {"view_name": "libro-detail"}}


class RevistaSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = Revista
        fields = ("url", "id", "issn", "titulo", "editorial", "area", "volumen", "numero", "anio", "indexada_en", "url_doi")
        extra_kwargs = {"url": {"view_name": "revista-detail"}}


# --------------------------------------------------------------------------- préstamos
class PrestamoSerializer(serializers.HyperlinkedModelSerializer):
    usuario = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(is_active=True))
    libro = serializers.PrimaryKeyRelatedField(queryset=Libro.objects.all())
    usuario_nombre = serializers.SerializerMethodField()
    libro_detalle = LibroResumenSerializer(source="libro", read_only=True)
    dias_restantes = serializers.IntegerField(read_only=True, help_text="fecha_devolucion - hoy (negativo = atraso)")
    multa = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True, help_text="S/ 2.00 por día de atraso")
    links = serializers.SerializerMethodField()

    class Meta:
        model = Prestamo
        fields = (
            "url", "id", "usuario", "usuario_nombre", "libro", "libro_detalle", "fecha_prestamo",
            "fecha_devolucion", "fecha_entrega", "estado", "dias_restantes", "multa", "links",
        )
        read_only_fields = ("fecha_entrega", "estado")
        extra_kwargs = {"url": {"view_name": "prestamo-detail"}}

    def get_usuario_nombre(self, obj) -> str:
        return obj.usuario.get_full_name() or obj.usuario.username

    def get_links(self, obj) -> dict:
        request = self.context.get("request")
        links = {"self": reverse("prestamo-detail", args=[obj.pk], request=request)}
        if obj.estado != Prestamo.Estado.DEVUELTO:
            links["devolver"] = reverse("prestamo-devolver", args=[obj.pk], request=request)
        return links

    def validate_usuario(self, usuario):
        perfil = getattr(usuario, "perfil_lector", None)
        if perfil is None:
            raise serializers.ValidationError("El usuario no está registrado como lector de la biblioteca.")
        if not perfil.carnet_activo:
            raise serializers.ValidationError("El carnet del usuario no está activo.")
        return usuario

    def validate(self, attrs):
        usuario = attrs.get("usuario")
        libro = attrs.get("libro")
        if usuario and Prestamo.objects.activos().filter(usuario=usuario).count() >= MAX_PRESTAMOS_ACTIVOS:
            raise serializers.ValidationError({"usuario": f"No puede tener más de {MAX_PRESTAMOS_ACTIVOS} préstamos activos."})
        if libro and libro.stock <= 0:
            raise serializers.ValidationError({"libro": "El libro no tiene stock disponible."})
        inicio = attrs.get("fecha_prestamo") or date.today()
        fin = attrs.get("fecha_devolucion")
        if fin and fin <= inicio:
            raise serializers.ValidationError({"fecha_devolucion": "Debe ser posterior a la fecha de préstamo."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        libro = Libro.objects.select_for_update().get(pk=validated_data["libro"].pk)
        if libro.stock <= 0:
            raise serializers.ValidationError({"libro": "El libro no tiene stock disponible."})
        Libro.objects.filter(pk=libro.pk).update(stock=F("stock") - 1)
        return super().create(validated_data)


class PrestamoHistorialSerializer(serializers.ModelSerializer):
    libro = serializers.CharField(source="libro.titulo")

    class Meta:
        model = Prestamo
        fields = ("id", "libro", "fecha_prestamo", "fecha_devolucion", "fecha_entrega", "estado", "multa")


# --------------------------------------------------------------------------- usuarios
class UsuarioPublicoSerializer(serializers.HyperlinkedModelSerializer):
    """Vista pública: solo nombre, tipo y carrera."""

    nombre = serializers.SerializerMethodField()
    tipo = serializers.CharField(source="perfil_lector.tipo", read_only=True, default=None)
    carrera = serializers.CharField(source="perfil_lector.carrera", read_only=True, default=None)

    class Meta:
        model = User
        fields = ("url", "id", "nombre", "tipo", "carrera")
        extra_kwargs = {"url": {"view_name": "lector-detail"}}

    def get_nombre(self, obj) -> str:
        return obj.get_full_name() or obj.username


class UsuarioPrivadoSerializer(UsuarioPublicoSerializer):
    """Vista privada (propio usuario o admin): contacto + historial de préstamos."""

    codigo = serializers.CharField(source="perfil_lector.codigo", read_only=True, default=None)
    telefono = serializers.CharField(source="perfil_lector.telefono", required=False, allow_blank=True)
    carnet_activo = serializers.BooleanField(source="perfil_lector.carnet_activo", read_only=True, default=None)
    prestamos_activos = serializers.SerializerMethodField()
    historial_prestamos = PrestamoHistorialSerializer(source="prestamos", many=True, read_only=True)

    class Meta(UsuarioPublicoSerializer.Meta):
        fields = UsuarioPublicoSerializer.Meta.fields + (
            "username", "first_name", "last_name", "email", "codigo", "telefono",
            "carnet_activo", "prestamos_activos", "historial_prestamos",
        )
        read_only_fields = ("username",)

    def get_prestamos_activos(self, obj) -> int:
        anotado = getattr(obj, "num_prestamos_activos", None)
        return anotado if anotado is not None else obj.prestamos.activos().count()

    def update(self, instance, validated_data):
        perfil_data = validated_data.pop("perfil_lector", {})
        instance = super().update(instance, validated_data)
        if perfil_data and hasattr(instance, "perfil_lector"):
            PerfilLector.objects.filter(pk=instance.perfil_lector.pk).update(**perfil_data)
        return instance


# --------------------------------------------------------------------------- docentes
class ReservaSerializer(serializers.ModelSerializer):
    libro = LibroResumenSerializer(read_only=True)

    class Meta:
        model = Reserva
        fields = ("id", "libro", "fecha", "atendida")


class SolicitudAdquisicionSerializer(serializers.ModelSerializer):
    solicitante = serializers.ReadOnlyField(source="solicitante.username")

    class Meta:
        model = SolicitudAdquisicion
        fields = ("id", "solicitante", "titulo", "autor", "isbn", "justificacion", "cantidad", "estado", "fecha")
        read_only_fields = ("estado", "fecha")
