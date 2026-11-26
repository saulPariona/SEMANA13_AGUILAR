from django.db.models import Avg, Count, Q
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.settings import api_settings

from comun.auditoria import AuditoriaMixin, auditar
from comun.pagination import LimitOffsetCasos
from comun.throttling import CheckoutRateThrottle, SearchRateThrottle, UserLogThrottle

from . import services
from .filters import OrdenFilter, ProductoFilter, ResenaFilter
from .models import Carrito, Categoria, ItemCarrito, Orden, Producto, Resena, Vendedor
from .permissions import (
    EsCompradorVerificado,
    IsOwnerOrReadOnly,
    ProductoPermiso,
    PuedeGestionarOrden,
    es_admin,
    vendedor_de,
)
from .serializers import (
    ActualizarItemSerializer,
    AgregarItemSerializer,
    AplicarCuponSerializer,
    CarritoSerializer,
    CategoriaSerializer,
    CheckoutSerializer,
    EliminarItemSerializer,
    OrdenEstadoSerializer,
    OrdenSerializer,
    ProductoListaSerializer,
    ProductoSerializer,
    ResenaSerializer,
    VendedorSerializer,
)

EJEMPLO_PRODUCTO = {
    "sku": "LAP-DELL-G15",
    "nombre": "Laptop Dell G15 Gaming",
    "descripcion": "Laptop gamer con RTX 4060 y pantalla 165 Hz",
    "marca": "Dell",
    "categoria_id": 1,
    "precio": "4899.00",
    "descuento": 10,
    "stock": 8,
    "especificaciones": {"cpu": "Intel Core i7-13650HX", "ram": "16 GB DDR5", "gpu": "RTX 4060 8GB", "almacenamiento": "1 TB SSD"},
    "imagenes_urls": ["https://cdn.tecnomarket.pe/img/dell-g15-1.jpg", "https://cdn.tecnomarket.pe/img/dell-g15-2.jpg"],
}
EJEMPLO_CHECKOUT = {"direccion_envio": "Av. Javier Prado Este 4200, Surco, Lima", "metodo_pago": "culqi"}


class EsAdminOSoloLectura(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.method in permissions.SAFE_METHODS or es_admin(request.user)


# =========================================================================== RF1 Productos
@extend_schema(tags=["Caso 2 · TecnoMarket - Productos"])
@extend_schema_view(
    list=extend_schema(
        summary="Catálogo de productos (público)",
        responses=ProductoListaSerializer(many=True),
        parameters=[OpenApiParameter("ordering", str, description="precio, -precio, rating_promedio, -fecha_creacion")],
    ),
    retrieve=extend_schema(summary="Detalle con especificaciones completas"),
    create=extend_schema(
        summary="Crear producto (admin / vendedor aprobado)",
        examples=[OpenApiExample("Laptop", value=EJEMPLO_PRODUCTO, request_only=True)],
    ),
    update=extend_schema(summary="Reemplazar producto (propio o admin)"),
    partial_update=extend_schema(
        summary="Actualizar producto (propio o admin)",
        examples=[OpenApiExample("Oferta", value={"descuento": 15, "stock": 20}, request_only=True)],
    ),
    destroy=extend_schema(summary="Eliminar producto (solo admin)"),
)
class ProductoViewSet(AuditoriaMixin, viewsets.ModelViewSet):
    serializer_class = ProductoSerializer
    permission_classes = (ProductoPermiso,)
    throttle_classes = [*api_settings.DEFAULT_THROTTLE_CLASSES, SearchRateThrottle]
    filterset_class = ProductoFilter
    search_fields = ("nombre", "descripcion", "marca", "categoria__nombre", "sku")
    ordering_fields = ("precio", "rating_promedio", "fecha_creacion", "nombre", "stock")
    ordering = ("-fecha_creacion",)

    def get_queryset(self):
        queryset = (
            Producto.objects.select_related("categoria", "vendedor")
            .prefetch_related("imagenes")
            .annotate(rating_promedio=Avg("resenas__calificacion"), total_resenas=Count("resenas", distinct=True))
        )
        return queryset if es_admin(self.request.user) else queryset.filter(activo=True)

    def get_serializer_class(self):
        return ProductoListaSerializer if self.action == "list" else ProductoSerializer

    def perform_create(self, serializer):
        serializer.save(vendedor=vendedor_de(self.request.user))
        auditar(self.request, "crear", serializer.instance)

    @extend_schema(
        tags=["Caso 2 · TecnoMarket - Reseñas"],
        summary="Reseñas de un producto",
        responses=ResenaSerializer(many=True),
    )
    @action(detail=True, methods=["get"], url_path="reseñas", url_name="resenas", permission_classes=[permissions.AllowAny])
    def resenas(self, request, pk=None):
        producto = self.get_object()
        queryset = producto.resenas.select_related("usuario").order_by("-fecha_creacion")
        pagina = self.paginate_queryset(queryset)
        serializer = ResenaSerializer(pagina, many=True, context=self.get_serializer_context())
        return self.get_paginated_response(serializer.data)


@extend_schema(tags=["Caso 2 · TecnoMarket - Productos"])
class CategoriaViewSet(AuditoriaMixin, viewsets.ModelViewSet):
    queryset = Categoria.objects.all()
    serializer_class = CategoriaSerializer
    permission_classes = (EsAdminOSoloLectura,)
    search_fields = ("nombre", "descripcion")
    lookup_value_regex = r"\d+"


@extend_schema(tags=["Caso 2 · TecnoMarket - Productos"])
class VendedorViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Vendedor.objects.filter(aprobado=True).prefetch_related("productos")
    serializer_class = VendedorSerializer
    permission_classes = (permissions.AllowAny,)
    search_fields = ("nombre_tienda",)


# =========================================================================== RF2 Carrito
@extend_schema(tags=["Caso 2 · TecnoMarket - Carrito"])
class CarritoViewSet(viewsets.GenericViewSet):
    """Carrito del usuario autenticado. Solo el propietario puede verlo o modificarlo."""

    serializer_class = CarritoSerializer
    permission_classes = (permissions.IsAuthenticated,)
    queryset = Carrito.objects.none()
    pagination_class = None
    filter_backends = ()

    def _carrito(self):
        return services.obtener_carrito(self.request.user)

    def _respuesta(self, carrito, codigo=status.HTTP_200_OK):
        carrito = Carrito.objects.select_related("cupon", "usuario").prefetch_related("items__producto").get(pk=carrito.pk)
        return Response(CarritoSerializer(carrito, context=self.get_serializer_context()).data, status=codigo)

    def _validar(self, clase, carrito):
        serializer = clase(data=self.request.data, context={**self.get_serializer_context(), "carrito": carrito})
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    @extend_schema(summary="Ver carrito actual", responses=CarritoSerializer)
    def list(self, request):
        return self._respuesta(self._carrito())

    @extend_schema(
        summary="Agregar producto al carrito",
        request=AgregarItemSerializer,
        responses=CarritoSerializer,
        examples=[OpenApiExample("Agregar", value={"producto": 1, "cantidad": 2}, request_only=True)],
    )
    @action(detail=False, methods=["post"])
    def agregar(self, request):
        carrito = self._carrito()
        datos = self._validar(AgregarItemSerializer, carrito)
        item, creado = ItemCarrito.objects.get_or_create(
            carrito=carrito, producto=datos["producto"], defaults={"cantidad": datos["cantidad"]}
        )
        if not creado:
            item.cantidad += datos["cantidad"]
            item.save(update_fields=["cantidad"])
        carrito.save(update_fields=["fecha_actualizacion"])
        return self._respuesta(carrito, status.HTTP_201_CREATED if creado else status.HTTP_200_OK)

    @extend_schema(
        summary="Eliminar producto del carrito",
        request=EliminarItemSerializer,
        responses=CarritoSerializer,
        examples=[OpenApiExample("Eliminar", value={"producto": 1}, request_only=True)],
    )
    @action(detail=False, methods=["post"])
    def eliminar(self, request):
        carrito = self._carrito()
        datos = self._validar(EliminarItemSerializer, carrito)
        borrados, _ = carrito.items.filter(producto=datos["producto"]).delete()
        if not borrados:
            return Response({"producto": ["El producto no está en el carrito."]}, status=status.HTTP_400_BAD_REQUEST)
        return self._respuesta(carrito)

    @extend_schema(
        summary="Actualizar cantidad de un producto",
        request=ActualizarItemSerializer,
        responses=CarritoSerializer,
        examples=[OpenApiExample("Actualizar", value={"producto": 1, "cantidad": 3}, request_only=True)],
    )
    @action(detail=False, methods=["post"])
    def actualizar(self, request):
        carrito = self._carrito()
        datos = self._validar(ActualizarItemSerializer, carrito)
        carrito.items.filter(producto=datos["producto"]).update(cantidad=datos["cantidad"])
        return self._respuesta(carrito)

    @extend_schema(summary="Vaciar carrito completo", request=None, responses=CarritoSerializer)
    @action(detail=False, methods=["post"])
    def vaciar(self, request):
        carrito = self._carrito()
        carrito.items.all().delete()
        carrito.cupon = None
        carrito.save(update_fields=["cupon", "fecha_actualizacion"])
        return self._respuesta(carrito)

    @extend_schema(
        summary="Aplicar cupón de descuento",
        request=AplicarCuponSerializer,
        responses=CarritoSerializer,
        examples=[OpenApiExample("Cupón", value={"codigo": "CYBERWOW"}, request_only=True)],
    )
    @action(detail=False, methods=["post"], url_path="aplicar-cupon", url_name="aplicar-cupon")
    def aplicar_cupon(self, request):
        carrito = self._carrito()
        carrito.cupon = self._validar(AplicarCuponSerializer, carrito)["codigo"]
        carrito.save(update_fields=["cupon", "fecha_actualizacion"])
        return self._respuesta(carrito)

    @extend_schema(
        summary="Convertir carrito en orden (checkout)",
        request=CheckoutSerializer,
        responses={201: OrdenSerializer},
        examples=[OpenApiExample("Checkout", value=EJEMPLO_CHECKOUT, request_only=True)],
    )
    @action(detail=False, methods=["post"], throttle_classes=[UserLogThrottle, CheckoutRateThrottle])
    def checkout(self, request):
        carrito = self._carrito()
        datos = self._validar(CheckoutSerializer, carrito)
        orden = services.crear_orden_desde_carrito(carrito, **datos)
        auditar(request, "checkout", orden, total=orden.total)
        return Response(OrdenSerializer(orden, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED)


# =========================================================================== RF3 Órdenes
@extend_schema(tags=["Caso 2 · TecnoMarket - Órdenes"])
@extend_schema_view(
    list=extend_schema(summary="Listar órdenes (propias; admin todas; vendedor las de sus productos)"),
    retrieve=extend_schema(summary="Detalle de orden con items snapshot"),
    create=extend_schema(
        summary="Crear orden desde el carrito",
        request=CheckoutSerializer,
        responses={201: OrdenSerializer},
        examples=[OpenApiExample("Orden", value=EJEMPLO_CHECKOUT, request_only=True)],
    ),
    partial_update=extend_schema(
        summary="Actualizar estado (admin / vendedor del producto)",
        request=OrdenEstadoSerializer,
        responses=OrdenSerializer,
        examples=[OpenApiExample("Enviar", value={"estado": "enviada"}, request_only=True)],
    ),
)
class OrdenViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    http_method_names = ["get", "post", "patch", "head", "options"]
    pagination_class = LimitOffsetCasos
    filterset_class = OrdenFilter
    ordering_fields = ("fecha_creacion", "total", "estado")
    ordering = ("-fecha_creacion",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Orden.objects.none()
        user = self.request.user
        queryset = Orden.objects.select_related("usuario").prefetch_related("items__vendedor")
        if es_admin(user):
            return queryset
        vendedor = vendedor_de(user)
        if vendedor is not None:
            return queryset.filter(Q(usuario=user) | Q(items__vendedor=vendedor)).distinct()
        return queryset.filter(usuario=user)

    def get_serializer_class(self):
        if self.action == "create":
            return CheckoutSerializer
        if self.action == "partial_update":
            return OrdenEstadoSerializer
        return OrdenSerializer

    def get_permissions(self):
        if self.action == "partial_update":
            return [permissions.IsAuthenticated(), PuedeGestionarOrden()]
        if self.action == "cancelar":
            return [permissions.IsAuthenticated(), IsOwnerOrReadOnly()]
        return [permissions.IsAuthenticated()]

    def get_throttles(self):
        if self.action == "create":
            return [UserLogThrottle(), CheckoutRateThrottle()]
        return super().get_throttles()

    def create(self, request, *args, **kwargs):
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        carrito = services.obtener_carrito(request.user)
        orden = services.crear_orden_desde_carrito(carrito, **serializer.validated_data)
        auditar(request, "crear", orden, total=orden.total)
        return Response(OrdenSerializer(orden, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        orden = self.get_object()
        serializer = OrdenEstadoSerializer(orden, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        nuevo = serializer.validated_data.get("estado", orden.estado)
        if nuevo == Orden.Estado.CANCELADA and orden.estado != Orden.Estado.CANCELADA:
            services.cancelar_orden(orden)  # devuelve el stock
        else:
            serializer.save()  # Orden.save() genera numero_seguimiento al pasar a "enviada"
        auditar(request, "cambiar_estado", orden, estado=orden.estado)
        return Response(OrdenSerializer(orden, context=self.get_serializer_context()).data)

    @extend_schema(
        summary="Cancelar orden (solo si está pendiente)",
        request=None,
        responses=OrdenSerializer,
        examples=[OpenApiExample("No cancelable", value={"detail": "Solo se pueden cancelar órdenes pendientes."},
                                 response_only=True, status_codes=["400"])],
    )
    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        orden = self.get_object()
        if orden.estado != Orden.Estado.PENDIENTE:
            return Response({"detail": "Solo se pueden cancelar órdenes pendientes."}, status=status.HTTP_400_BAD_REQUEST)
        services.cancelar_orden(orden)
        auditar(request, "cancelar", orden)
        return Response(OrdenSerializer(orden, context=self.get_serializer_context()).data)

    @extend_schema(summary="Órdenes del usuario autenticado", responses=OrdenSerializer(many=True))
    @action(detail=False, methods=["get"], url_path="mis-ordenes", url_name="mis-ordenes")
    def mis_ordenes(self, request):
        queryset = self.filter_queryset(self.get_queryset().filter(usuario=request.user))
        pagina = self.paginate_queryset(queryset)
        return self.get_paginated_response(OrdenSerializer(pagina, many=True, context=self.get_serializer_context()).data)


# =========================================================================== RF4 Reseñas
@extend_schema(tags=["Caso 2 · TecnoMarket - Reseñas"])
@extend_schema_view(
    list=extend_schema(summary="Listar reseñas (público)"),
    retrieve=extend_schema(summary="Detalle de reseña"),
    create=extend_schema(
        summary="Crear reseña (comprador verificado)",
        examples=[
            OpenApiExample(
                "Reseña",
                value={"producto": 1, "calificacion": 5, "titulo": "Excelente laptop",
                       "comentario": "Corre todos los juegos en ultra, llegó en 3 días."},
                request_only=True,
            ),
            OpenApiExample(
                "Sin compra",
                value={"detail": "Solo puede reseñar productos que haya comprado (orden pagada, enviada o entregada)."},
                response_only=True,
                status_codes=["403"],
            ),
        ],
    ),
    destroy=extend_schema(summary="Eliminar reseña (propia o admin)"),
)
class ResenaViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet
):
    queryset = Resena.objects.select_related("usuario", "producto")
    serializer_class = ResenaSerializer
    filterset_class = ResenaFilter
    search_fields = ("titulo", "comentario")
    ordering_fields = ("fecha_creacion", "calificacion")
    ordering = ("-fecha_creacion",)

    def get_permissions(self):
        if self.action == "create":
            return [permissions.IsAuthenticated(), EsCompradorVerificado()]
        if self.action == "destroy":
            return [permissions.IsAuthenticated(), IsOwnerOrReadOnly()]
        return [permissions.AllowAny()]

    def perform_create(self, serializer):
        serializer.save(usuario=self.request.user)
        auditar(self.request, "crear", serializer.instance)

    def perform_destroy(self, instance):
        auditar(self.request, "eliminar", instance)
        instance.delete()


@extend_schema(exclude=True)
class ResenaAliasViewSet(ResenaViewSet):
    """Alias ASCII /api/resenas/ para clientes que no codifican la 'ñ'."""
