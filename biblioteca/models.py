from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

MULTA_POR_DIA = Decimal("2.00")
MAX_PRESTAMOS_ACTIVOS = 5
DIAS_PRESTAMO = 14
GRUPO_BIBLIOTECARIO = "Bibliotecario"


class Categoria(models.TextChoices):
    INGENIERIA = "ingenieria", "Ingeniería"
    CIENCIAS = "ciencias", "Ciencias"
    MEDICINA = "medicina", "Medicina"
    HUMANIDADES = "humanidades", "Humanidades"
    ECONOMIA = "economia", "Economía"
    EDUCACION = "educacion", "Educación"


class Autor(models.Model):
    nombre = models.CharField(max_length=120, db_index=True)
    nacionalidad = models.CharField(max_length=60)
    biografia = models.TextField(blank=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name_plural = "autores"

    def __str__(self):
        return self.nombre


class Libro(models.Model):
    isbn = models.CharField("ISBN", max_length=17, unique=True)
    titulo = models.CharField(max_length=200, db_index=True)
    autor = models.ForeignKey(Autor, on_delete=models.PROTECT, related_name="libros")
    editorial = models.CharField(max_length=120)
    anio = models.PositiveSmallIntegerField("año", db_index=True)
    categoria = models.CharField(max_length=20, choices=Categoria.choices, db_index=True)
    stock = models.PositiveIntegerField(default=1)
    estante = models.CharField(max_length=10)
    piso = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["titulo"]
        indexes = [models.Index(fields=["categoria", "anio"], name="idx_libro_cat_anio")]

    def __str__(self):
        return self.titulo

    @property
    def disponible(self) -> bool:
        return self.stock > 0


class Revista(models.Model):
    issn = models.CharField("ISSN", max_length=9, unique=True)
    titulo = models.CharField(max_length=200, db_index=True)
    editorial = models.CharField(max_length=120)
    area = models.CharField(max_length=20, choices=Categoria.choices, db_index=True)
    volumen = models.PositiveIntegerField()
    numero = models.PositiveIntegerField()
    anio = models.PositiveSmallIntegerField("año")
    indexada_en = models.CharField(max_length=120, blank=True, help_text="Scopus, WoS, SciELO...")
    url_doi = models.URLField(blank=True)

    class Meta:
        ordering = ["titulo"]
        verbose_name = "revista científica"
        verbose_name_plural = "revistas científicas"

    def __str__(self):
        return f"{self.titulo} vol.{self.volumen} n.{self.numero}"


class PerfilLector(models.Model):
    class Tipo(models.TextChoices):
        ESTUDIANTE = "estudiante", "Estudiante"
        DOCENTE = "docente", "Docente"
        INVESTIGADOR = "investigador", "Investigador"

    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil_lector")
    codigo = models.CharField("código / carnet", max_length=20, unique=True)
    tipo = models.CharField(max_length=15, choices=Tipo.choices, default=Tipo.ESTUDIANTE)
    carrera = models.CharField(max_length=120)
    telefono = models.CharField(max_length=15, blank=True)
    carnet_activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "perfil de lector"
        verbose_name_plural = "perfiles de lector"

    def __str__(self):
        return f"{self.usuario.get_full_name() or self.usuario.username} ({self.tipo})"

    @property
    def permisos_extendidos(self) -> bool:
        return self.tipo in (self.Tipo.DOCENTE, self.Tipo.INVESTIGADOR)


def fecha_devolucion_por_defecto():
    return timezone.localdate() + timedelta(days=DIAS_PRESTAMO)


class PrestamoQuerySet(models.QuerySet):
    def activos(self):
        return self.filter(estado__in=(Prestamo.Estado.ACTIVO, Prestamo.Estado.VENCIDO))

    def vencidos(self):
        return self.activos().filter(fecha_devolucion__lt=timezone.localdate())

    def marcar_vencidos(self):
        """Pasa a 'vencido' los préstamos activos cuya fecha de devolución ya pasó."""
        return self.filter(estado=Prestamo.Estado.ACTIVO, fecha_devolucion__lt=timezone.localdate()).update(
            estado=Prestamo.Estado.VENCIDO
        )


class Prestamo(models.Model):
    class Estado(models.TextChoices):
        ACTIVO = "activo", "Activo"
        DEVUELTO = "devuelto", "Devuelto"
        VENCIDO = "vencido", "Vencido"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="prestamos")
    libro = models.ForeignKey(Libro, on_delete=models.PROTECT, related_name="prestamos")
    fecha_prestamo = models.DateField(default=timezone.localdate)
    fecha_devolucion = models.DateField(default=fecha_devolucion_por_defecto)
    fecha_entrega = models.DateField(null=True, blank=True, help_text="Fecha real en que se devolvió")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ACTIVO, db_index=True)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="prestamos_registrados"
    )

    objects = PrestamoQuerySet.as_manager()

    class Meta:
        ordering = ["-fecha_prestamo", "-id"]
        indexes = [models.Index(fields=["usuario", "estado"], name="idx_prestamo_usuario_estado")]

    def __str__(self):
        return f"{self.libro} → {self.usuario} ({self.estado})"

    @property
    def dias_restantes(self) -> int:
        referencia = self.fecha_entrega or timezone.localdate()
        return (self.fecha_devolucion - referencia).days

    @property
    def esta_vencido(self) -> bool:
        return self.estado != self.Estado.DEVUELTO and self.fecha_devolucion < timezone.localdate()

    @property
    def multa(self) -> Decimal:
        """S/ 2.00 por cada día de retraso (también si se devolvió tarde)."""
        atraso = -self.dias_restantes
        return MULTA_POR_DIA * atraso if atraso > 0 else Decimal("0.00")


class Reserva(models.Model):
    """Docentes/investigadores pueden reservar libros."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reservas")
    libro = models.ForeignKey(Libro, on_delete=models.CASCADE, related_name="reservas")
    fecha = models.DateTimeField(auto_now_add=True)
    atendida = models.BooleanField(default=False)

    class Meta:
        ordering = ["fecha"]
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "libro"], condition=models.Q(atendida=False), name="uniq_reserva_pendiente"
            )
        ]


class SolicitudAdquisicion(models.Model):
    """Docentes/investigadores pueden solicitar la compra de material."""

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        APROBADA = "aprobada", "Aprobada"
        RECHAZADA = "rechazada", "Rechazada"

    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="adquisiciones")
    titulo = models.CharField(max_length=200)
    autor = models.CharField(max_length=120)
    isbn = models.CharField(max_length=17, blank=True)
    justificacion = models.TextField()
    cantidad = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "solicitud de adquisición"
        verbose_name_plural = "solicitudes de adquisición"
