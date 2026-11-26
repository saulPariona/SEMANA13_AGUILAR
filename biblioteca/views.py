from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from comun.auditoria import AuditoriaMixin, auditar
from comun.pagination import LimitOffsetCasos

from .filters import LibroFilter, PrestamoFilter, RevistaFilter, UsuarioFilter
from .models import Autor, Libro, Prestamo, Reserva, Revista, SolicitudAdquisicion
from .permissions import (
    CatalogoPermiso,
    EsBibliotecarioOAdmin,
    EsDocenteOInvestigador,
    EsPropietarioOPersonal,
    IsOwnerOrReadOnly,
    PuedeCrearPrestamo,
    es_admin,
    es_bibliotecario,
)
from .serializers import (
    AutorSerializer,
    LibroSerializer,
    PrestamoSerializer,
    ReservaSerializer,
    RevistaSerializer,
    SolicitudAdquisicionSerializer,
    UsuarioPrivadoSerializer,
    UsuarioPublicoSerializer,
)

User = get_user_model()

EJEMPLO_LIBRO = {
    "isbn": "978-0262046305",
    "titulo": "Introduction to Algorithms",
    "autor_id": 1,
    "editorial": "MIT Press",
    "anio": 2022,
    "categoria": "ingenieria",
    "stock": 3,
    "estante": "B-12",
    "piso": 2,
}


# =========================================================================== RF1 Libros
@extend_schema(tags=["Caso 1 · Biblioteca - Libros"])
@extend_schema_view(
    list=extend_schema(
        summary="Listar catálogo de libros (público)",
        parameters=[
            OpenApiParameter("año_gte", int, description="Año de publicación mínimo, ej. 2020"),
            OpenApiParameter("ordering", str, description="título, -año, stock, titulo, anio"),
        ],
    ),
    retrieve=extend_schema(summary="Detalle de libro con autor anidado"),
    create=extend_schema(
        summary="Crear libro (bibliotecario/admin)",
        examples=[OpenApiExample("Nuevo libro", value=EJEMPLO_LIBRO, request_only=True)],
    ),
    update=extend_schema(summary="Reemplazar libro (bibliotecario/admin)"),
    partial_update=extend_schema(
        summary="Actualizar libro (bibliotecario/admin)",
        examples=[OpenApiExample("Actualizar stock", value={"stock": 5}, request_only=True)],
    ),
    destroy=extend_schema(summary="Eliminar libro (solo admin)"),
)
class LibroViewSet(AuditoriaMixin, viewsets.ModelViewSet):
    queryset = Libro.objects.select_related("autor").annotate(año=F("anio"), título=F("titulo"))
    serializer_class = LibroSerializer
    permission_classes = (CatalogoPermiso,)
    filterset_class = LibroFilter
    search_fields = ("titulo", "autor__nombre", "isbn", "editorial")
    ordering_fields = ("titulo", "título", "anio", "año", "stock")
    ordering = ("titulo",)

    @extend_schema(summary="Reservar libro (docente/investigador)", request=None, responses={201: ReservaSerializer})
    @action(detail=True, methods=["post"], permission_classes=[EsDocenteOInvestigador])
    def reservar(self, request, pk=None):
        libro = self.get_object()
        reserva, creada = Reserva.objects.get_or_create(usuario=request.user, libro=libro, atendida=False)
        if creada:
            auditar(request, "reservar", reserva, libro=libro.pk)
        return Response(
            ReservaSerializer(reserva, context={"request": request}).data,
            status=status.HTTP_201_CREATED if creada else status.HTTP_200_OK,
        )


@extend_schema(tags=["Caso 1 · Biblioteca - Libros"])
class AutorViewSet(AuditoriaMixin, viewsets.ModelViewSet):
    queryset = Autor.objects.prefetch_related("libros")
    serializer_class = AutorSerializer
    permission_classes = (CatalogoPermiso,)
    search_fields = ("nombre", "nacionalidad")
    ordering_fields = ("nombre",)
    filterset_fields = ("nacionalidad",)


@extend_schema(tags=["Caso 1 · Biblioteca - Revistas"])
class RevistaViewSet(AuditoriaMixin, viewsets.ModelViewSet):
    queryset = Revista.objects.all()
    serializer_class = RevistaSerializer
    permission_classes = (CatalogoPermiso,)
    filterset_class = RevistaFilter
    search_fields = ("titulo", "editorial", "issn")
    ordering_fields = ("titulo", "anio", "volumen")


# =========================================================================== RF2 Préstamos
@extend_schema(tags=["Caso 1 · Biblioteca - Préstamos"])
@extend_schema_view(
    list=extend_schema(summary="Listar préstamos (propios; todos para personal)"),
    retrieve=extend_schema(summary="Detalle de préstamo (propietario o personal)"),
    create=extend_schema(
        summary="Registrar préstamo (bibliotecario/admin)",
        examples=[
            OpenApiExample("Préstamo", value={"usuario": 3, "libro": 1, "fecha_devolucion": "2026-12-10"}, request_only=True),
            OpenApiExample(
                "Límite superado",
                value={"detail": "El usuario ya tiene 5 préstamos activos; debe devolver alguno antes."},
                response_only=True,
                status_codes=["403"],
            ),
        ],
    ),
    partial_update=extend_schema(
        summary="Renovar / actualizar préstamo (bibliotecario/admin)",
        examples=[OpenApiExample("Renovar", value={"fecha_devolucion": "2026-12-24"}, request_only=True)],
    ),
    update=extend_schema(summary="Reemplazar préstamo (bibliotecario/admin)"),
    destroy=extend_schema(summary="Eliminar préstamo (solo admin)"),
)
class PrestamoViewSet(AuditoriaMixin, viewsets.ModelViewSet):
    serializer_class = PrestamoSerializer
    filterset_class = PrestamoFilter
    search_fields = ("libro__titulo", "usuario__username", "usuario__last_name")
    ordering_fields = ("fecha_prestamo", "fecha_devolucion", "estado")
    ordering = ("-fecha_prestamo",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # generación del esquema OpenAPI
            return Prestamo.objects.none()
        queryset = Prestamo.objects.select_related("usuario", "libro__autor")
        if es_bibliotecario(self.request.user):
            return queryset
        return queryset.filter(usuario=self.request.user)

    def get_permissions(self):
        if self.action == "create":
            clases = [permissions.IsAuthenticated, EsBibliotecarioOAdmin, PuedeCrearPrestamo]
        elif self.action in ("devolver", "update", "partial_update"):
            clases = [permissions.IsAuthenticated, EsBibliotecarioOAdmin]
        elif self.action == "destroy":
            clases = [permissions.IsAdminUser]
        else:
            clases = [permissions.IsAuthenticated, EsPropietarioOPersonal]
        return [clase() for clase in clases]

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        if getattr(serializer, "instance", None) is not None and not kwargs.get("many"):
            # usuario y libro no se cambian tras registrar el préstamo (afectaría el stock)
            for campo in ("usuario", "libro"):
                serializer.fields[campo].read_only = True
        return serializer

    def list(self, request, *args, **kwargs):
        Prestamo.objects.marcar_vencidos()
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(registrado_por=self.request.user)
        auditar(self.request, "crear", serializer.instance)

    def perform_destroy(self, instance):
        with transaction.atomic():
            if instance.estado != Prestamo.Estado.DEVUELTO:
                Libro.objects.filter(pk=instance.libro_id).update(stock=F("stock") + 1)
            super().perform_destroy(instance)

    @extend_schema(
        summary="Marcar préstamo como devuelto",
        request=None,
        responses={200: PrestamoSerializer},
        examples=[OpenApiExample("Ya devuelto", value={"detail": "El préstamo ya fue devuelto."}, response_only=True, status_codes=["400"])],
    )
    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        prestamo = self.get_object()
        if prestamo.estado == Prestamo.Estado.DEVUELTO:
            return Response({"detail": "El préstamo ya fue devuelto."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            prestamo.estado = Prestamo.Estado.DEVUELTO
            prestamo.fecha_entrega = timezone.localdate()
            prestamo.save(update_fields=["estado", "fecha_entrega"])
            Libro.objects.filter(pk=prestamo.libro_id).update(stock=F("stock") + 1)
        auditar(request, "devolver", prestamo, multa=prestamo.multa)
        return Response(self.get_serializer(prestamo).data)

    @extend_schema(summary="Listar préstamos vencidos", responses={200: PrestamoSerializer(many=True)})
    @action(detail=False, methods=["get"])
    def vencidos(self, request):
        Prestamo.objects.marcar_vencidos()
        queryset = self.filter_queryset(self.get_queryset().filter(estado=Prestamo.Estado.VENCIDO))
        pagina = self.paginate_queryset(queryset)
        serializer = self.get_serializer(pagina if pagina is not None else queryset, many=True)
        return self.get_paginated_response(serializer.data) if pagina is not None else Response(serializer.data)


# =========================================================================== RF3 Usuarios
@extend_schema(tags=["Caso 1 · Biblioteca - Usuarios"])
@extend_schema_view(
    list=extend_schema(summary="Listar lectores (solo admin)", responses=UsuarioPrivadoSerializer(many=True)),
    retrieve=extend_schema(
        summary="Detalle de lector: vista privada si es propio/admin, pública en otro caso",
        responses=UsuarioPrivadoSerializer,
    ),
    update=extend_schema(summary="Actualizar datos de contacto (propio o admin)"),
    partial_update=extend_schema(
        summary="Actualizar datos de contacto (propio o admin)",
        examples=[OpenApiExample("Contacto", value={"email": "lector@uncp.edu.pe", "telefono": "964123456"}, request_only=True)],
    ),
)
class UsuarioViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    pagination_class = LimitOffsetCasos
    filterset_class = UsuarioFilter
    search_fields = ("first_name", "last_name", "username", "perfil_lector__carrera", "perfil_lector__codigo")
    ordering_fields = ("id", "last_name", "first_name")
    ordering = ("id",)

    def get_queryset(self):
        return (
            User.objects.filter(is_active=True, perfil_lector__isnull=False)
            .select_related("perfil_lector")
            .prefetch_related("prestamos__libro")
            .annotate(
                num_prestamos_activos=Count(
                    "prestamos", filter=Q(prestamos__estado__in=[Prestamo.Estado.ACTIVO, Prestamo.Estado.VENCIDO])
                )
            )
        )

    def get_permissions(self):
        if self.action == "list":
            clases = [permissions.IsAdminUser]
        elif self.action == "retrieve":
            clases = [permissions.AllowAny]
        elif self.action == "perfil":
            clases = [permissions.IsAuthenticated]
        else:
            clases = [permissions.IsAuthenticated, IsOwnerOrReadOnly]
        return [clase() for clase in clases]

    def get_serializer_class(self):
        if self.action == "retrieve":
            usuario = self.request.user
            pk = str(self.kwargs.get(self.lookup_url_kwarg or self.lookup_field))
            if not (es_admin(usuario) or (usuario.is_authenticated and str(usuario.pk) == pk)):
                return UsuarioPublicoSerializer
        return UsuarioPrivadoSerializer

    @extend_schema(summary="Perfil del usuario autenticado", responses=UsuarioPrivadoSerializer)
    @action(detail=False, methods=["get"])
    def perfil(self, request):
        return Response(UsuarioPrivadoSerializer(request.user, context=self.get_serializer_context()).data)


# =========================================================================== Docentes/Investigadores
@extend_schema(tags=["Caso 1 · Biblioteca - Adquisiciones"])
@extend_schema_view(
    create=extend_schema(
        summary="Solicitar adquisición (docente/investigador)",
        examples=[
            OpenApiExample(
                "Solicitud",
                value={"titulo": "Deep Learning", "autor": "Ian Goodfellow", "isbn": "9780262035613",
                       "justificacion": "Curso de Inteligencia Artificial 2027-I", "cantidad": 2},
                request_only=True,
            )
        ],
    )
)
class SolicitudAdquisicionViewSet(
    mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    serializer_class = SolicitudAdquisicionSerializer
    filterset_fields = ("estado",)
    ordering_fields = ("fecha",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SolicitudAdquisicion.objects.none()
        queryset = SolicitudAdquisicion.objects.select_related("solicitante")
        return queryset if es_bibliotecario(self.request.user) else queryset.filter(solicitante=self.request.user)

    def get_permissions(self):
        if self.action == "create":
            return [EsDocenteOInvestigador()]
        return [permissions.IsAuthenticated()]

    def perform_create(self, serializer):
        serializer.save(solicitante=self.request.user)
        auditar(self.request, "solicitar_adquisicion", serializer.instance)
