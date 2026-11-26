from django.db import transaction
from drf_spectacular.utils import extend_schema_field, extend_schema_serializer
from rest_framework import serializers
from rest_framework.reverse import reverse

from .models import (
    Carrito,
    Categoria,
    Cupon,
    ImagenProducto,
    ItemCarrito,
    ItemOrden,
    Orden,
    Producto,
    Resena,
    Vendedor,
    compra_verificada,
)


# --------------------------------------------------------------------------- catálogo
@extend_schema_serializer(component_name="TMCategoria")
class CategoriaSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = Categoria
        fields = ("url", "id", "nombre", "slug", "descripcion", "imagen")
        extra_kwargs = {"url": {"view_name": "tm-categoria-detail"}}


class VendedorSerializer(serializers.HyperlinkedModelSerializer):
    productos = serializers.HyperlinkedRelatedField(many=True, read_only=True, view_name="tm-producto-detail")

    class Meta:
        model = Vendedor
        fields = ("url", "id", "nombre_tienda", "aprobado", "fecha_registro", "productos")
        extra_kwargs = {"url": {"view_name": "tm-vendedor-detail"}}


class ImagenProductoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImagenProducto
        fields = ("url", "texto_alternativo", "orden")


@extend_schema_serializer(component_name="TMProducto")
class ProductoSerializer(serializers.HyperlinkedModelSerializer):
    """Detalle completo: categoría anidada, imágenes, especificaciones JSON y enlaces HATEOAS."""

    categoria = CategoriaSerializer(read_only=True)
    categoria_id = serializers.PrimaryKeyRelatedField(source="categoria", queryset=Categoria.objects.all(), write_only=True)
    vendedor = serializers.HyperlinkedRelatedField(view_name="tm-vendedor-detail", read_only=True)
    vendedor_nombre = serializers.CharField(source="vendedor.nombre_tienda", read_only=True, default=None)
    reseñas = serializers.HyperlinkedIdentityField(view_name="tm-producto-resenas", read_only=True)
    imagenes = ImagenProductoSerializer(many=True, read_only=True)
    imagenes_urls = serializers.ListField(
        child=serializers.URLField(), write_only=True, required=False, max_length=10,
        help_text="Lista de URLs de imágenes (reemplaza las existentes)",
    )
    precio_con_descuento = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    rating_promedio = serializers.SerializerMethodField()
    total_resenas = serializers.SerializerMethodField()
    disponible = serializers.BooleanField(read_only=True)

    class Meta:
        model = Producto
        fields = (
            "url", "id", "sku", "nombre", "descripcion", "marca", "categoria", "categoria_id",
            "precio", "descuento", "precio_con_descuento", "stock", "disponible", "rating_promedio",
            "total_resenas", "imagenes", "imagenes_urls", "especificaciones", "vendedor",
            "vendedor_nombre", "reseñas", "fecha_creacion",
        )
        read_only_fields = ("fecha_creacion",)
        extra_kwargs = {"url": {"view_name": "tm-producto-detail"}}

    @extend_schema_field({"type": "number", "format": "float", "nullable": True, "example": 4.5})
    def get_rating_promedio(self, obj):
        valor = getattr(obj, "rating_promedio", None)
        return round(valor, 2) if valor is not None else None

    def get_total_resenas(self, obj) -> int:
        anotado = getattr(obj, "total_resenas", None)
        return anotado if anotado is not None else obj.resenas.count()

    def validate_sku(self, value):
        return value.strip().upper()

    def validate_especificaciones(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Las especificaciones deben ser un objeto JSON (clave: valor).")
        return value

    def _guardar_imagenes(self, producto, urls):
        if urls is None:
            return
        producto.imagenes.all().delete()
        ImagenProducto.objects.bulk_create(
            ImagenProducto(producto=producto, url=url, orden=i, texto_alternativo=producto.nombre)
            for i, url in enumerate(urls)
        )

    @transaction.atomic
    def create(self, validated_data):
        urls = validated_data.pop("imagenes_urls", None)
        producto = super().create(validated_data)
        self._guardar_imagenes(producto, urls)
        return producto

    @transaction.atomic
    def update(self, instance, validated_data):
        urls = validated_data.pop("imagenes_urls", None)
        producto = super().update(instance, validated_data)
        self._guardar_imagenes(producto, urls)
        return producto


@extend_schema_serializer(component_name="TMProductoLista")
class ProductoListaSerializer(ProductoSerializer):
    """Listado liviano (sin especificaciones ni descripción larga)."""

    class Meta(ProductoSerializer.Meta):
        fields = tuple(f for f in ProductoSerializer.Meta.fields if f not in ("descripcion", "especificaciones", "imagenes_urls"))


@extend_schema_serializer(component_name="TMProductoMini")
class ProductoMiniSerializer(serializers.HyperlinkedModelSerializer):
    precio_con_descuento = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Producto
        fields = ("url", "id", "sku", "nombre", "precio", "precio_con_descuento", "stock")
        extra_kwargs = {"url": {"view_name": "tm-producto-detail"}}


# --------------------------------------------------------------------------- carrito
class ItemCarritoSerializer(serializers.ModelSerializer):
    producto = ProductoMiniSerializer(read_only=True)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = ItemCarrito
        fields = ("id", "producto", "cantidad", "subtotal")


class CarritoSerializer(serializers.ModelSerializer):
    usuario = serializers.ReadOnlyField(source="usuario.username")
    items = ItemCarritoSerializer(many=True, read_only=True)
    cantidad_items = serializers.IntegerField(read_only=True)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    impuestos = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True, help_text="IGV 18%")
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    cupon = serializers.CharField(source="cupon.codigo", read_only=True, default=None)
    descuento_cupon = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total_con_descuento = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    links = serializers.SerializerMethodField()

    class Meta:
        model = Carrito
        fields = (
            "id", "usuario", "items", "cantidad_items", "subtotal", "impuestos", "total",
            "cupon", "descuento_cupon", "total_con_descuento", "fecha_actualizacion", "links",
        )

    def get_links(self, obj) -> dict:
        request = self.context.get("request")
        nombres = ("agregar", "eliminar", "actualizar", "vaciar", "aplicar-cupon", "checkout")
        return {n: reverse(f"tm-carrito-{n}", request=request) for n in nombres}


class _ProductoStockMixin:
    def _validar_stock(self, producto, cantidad):
        if not producto.activo:
            raise serializers.ValidationError({"producto": "El producto no está a la venta."})
        if cantidad > producto.stock:
            raise serializers.ValidationError(
                {"cantidad": f"Solo hay {producto.stock} unidades disponibles de {producto.nombre}."}
            )


class AgregarItemSerializer(_ProductoStockMixin, serializers.Serializer):
    producto = serializers.PrimaryKeyRelatedField(queryset=Producto.objects.all())
    cantidad = serializers.IntegerField(min_value=1, default=1)

    def validate(self, attrs):
        carrito = self.context["carrito"]
        existente = carrito.items.filter(producto=attrs["producto"]).first()
        total = attrs["cantidad"] + (existente.cantidad if existente else 0)
        self._validar_stock(attrs["producto"], total)
        return attrs


class ActualizarItemSerializer(_ProductoStockMixin, serializers.Serializer):
    producto = serializers.PrimaryKeyRelatedField(queryset=Producto.objects.all())
    cantidad = serializers.IntegerField(min_value=1)

    def validate(self, attrs):
        if not self.context["carrito"].items.filter(producto=attrs["producto"]).exists():
            raise serializers.ValidationError({"producto": "El producto no está en el carrito."})
        self._validar_stock(attrs["producto"], attrs["cantidad"])
        return attrs


class EliminarItemSerializer(serializers.Serializer):
    producto = serializers.PrimaryKeyRelatedField(queryset=Producto.objects.all())


class AplicarCuponSerializer(serializers.Serializer):
    codigo = serializers.CharField(max_length=20)

    def validate_codigo(self, value):
        cupon = Cupon.objects.filter(codigo__iexact=value.strip()).first()
        if cupon is None or not cupon.vigente:
            raise serializers.ValidationError("Cupón inválido o vencido.")
        return cupon


class CheckoutSerializer(serializers.Serializer):
    direccion_envio = serializers.CharField(max_length=255)
    metodo_pago = serializers.ChoiceField(choices=Orden.MetodoPago.choices)

    def validate_direccion_envio(self, value):
        if len(value.strip()) < 10:
            raise serializers.ValidationError("Ingrese una dirección de envío completa.")
        return value.strip()


# --------------------------------------------------------------------------- órdenes
class ItemOrdenSerializer(serializers.ModelSerializer):
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    vendedor = serializers.CharField(source="vendedor.nombre_tienda", read_only=True, default=None)

    class Meta:
        model = ItemOrden
        fields = ("producto", "sku", "nombre", "vendedor", "precio_unitario", "cantidad", "subtotal")


class TiempoEntregaSerializer(serializers.Serializer):
    desde = serializers.DateField()
    hasta = serializers.DateField()


class OrdenSerializer(serializers.HyperlinkedModelSerializer):
    usuario = serializers.ReadOnlyField(source="usuario.username")
    items = ItemOrdenSerializer(many=True, read_only=True)
    tiempo_estimado_entrega = TiempoEntregaSerializer(read_only=True)
    links = serializers.SerializerMethodField()

    class Meta:
        model = Orden
        fields = (
            "url", "id", "usuario", "items", "direccion_envio", "metodo_pago", "estado", "subtotal",
            "impuestos", "descuento", "total", "cupon", "numero_seguimiento", "fecha_creacion",
            "tiempo_estimado_entrega", "links",
        )
        read_only_fields = fields
        extra_kwargs = {"url": {"view_name": "tm-orden-detail"}}

    def get_links(self, obj) -> dict:
        request = self.context.get("request")
        links = {"self": reverse("tm-orden-detail", args=[obj.pk], request=request)}
        if obj.estado == Orden.Estado.PENDIENTE:
            links["cancelar"] = reverse("tm-orden-cancelar", args=[obj.pk], request=request)
        return links


class OrdenEstadoSerializer(serializers.ModelSerializer):
    """PATCH /api/ordenes/{id}/ — solo cambia el estado respetando el flujo."""

    class Meta:
        model = Orden
        fields = ("estado",)

    def validate_estado(self, value):
        if self.instance and value != self.instance.estado and not self.instance.puede_pasar_a(value):
            raise serializers.ValidationError(f"No se puede pasar de '{self.instance.estado}' a '{value}'.")
        return value


# --------------------------------------------------------------------------- reseñas
class ResenaSerializer(serializers.HyperlinkedModelSerializer):
    usuario = serializers.ReadOnlyField(source="usuario.username")
    producto = serializers.PrimaryKeyRelatedField(queryset=Producto.objects.all())
    producto_url = serializers.HyperlinkedRelatedField(source="producto", view_name="tm-producto-detail", read_only=True)
    es_compra_verificada = serializers.BooleanField(read_only=True)

    class Meta:
        model = Resena
        fields = (
            "url", "id", "usuario", "producto", "producto_url", "calificacion", "titulo",
            "comentario", "es_compra_verificada", "fecha_creacion",
        )
        read_only_fields = ("fecha_creacion",)
        extra_kwargs = {"url": {"view_name": "tm-resena-detail"}}

    def validate_calificacion(self, value):
        if not 1 <= value <= 5:
            raise serializers.ValidationError("La calificación debe estar entre 1 y 5.")
        return value

    def validate(self, attrs):
        usuario = self.context["request"].user
        producto = attrs.get("producto")
        if producto and self.instance is None:
            if not compra_verificada(usuario.pk, producto.pk):
                raise serializers.ValidationError({"producto": "Solo puede reseñar productos que ha comprado."})
            if Resena.objects.filter(usuario=usuario, producto=producto).exists():
                raise serializers.ValidationError({"producto": "Ya reseñó este producto."})
        return attrs
