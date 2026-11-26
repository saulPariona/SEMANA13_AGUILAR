import secrets
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

IGV = Decimal("0.18")
CENTIMOS = Decimal("0.01")


def redondear(valor) -> Decimal:
    return Decimal(valor).quantize(CENTIMOS, rounding=ROUND_HALF_UP)


class Categoria(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    descripcion = models.TextField(blank=True)
    imagen = models.URLField(blank=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name_plural = "categorías"

    def __str__(self):
        return self.nombre


class Vendedor(models.Model):
    """Tienda registrada en el marketplace."""

    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vendedor")
    nombre_tienda = models.CharField(max_length=120, unique=True)
    ruc = models.CharField("RUC", max_length=11, unique=True)
    aprobado = models.BooleanField(default=False, help_text="Solo vendedores aprobados pueden publicar")
    fecha_registro = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nombre_tienda"]
        verbose_name_plural = "vendedores"

    def __str__(self):
        return self.nombre_tienda


class Producto(models.Model):
    sku = models.CharField("SKU", max_length=30, unique=True)
    nombre = models.CharField(max_length=150, db_index=True)
    descripcion = models.TextField()
    marca = models.CharField(max_length=60, db_index=True)
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="productos")
    vendedor = models.ForeignKey(Vendedor, on_delete=models.PROTECT, related_name="productos", null=True, blank=True)
    precio = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    descuento = models.PositiveSmallIntegerField(
        "descuento (%)", default=0, validators=[MaxValueValidator(90)], help_text="Porcentaje 0-90"
    )
    stock = models.PositiveIntegerField(default=0)
    especificaciones = models.JSONField(default=dict, blank=True)
    activo = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-fecha_creacion"]
        indexes = [
            models.Index(fields=["categoria", "precio"], name="idx_prod_cat_precio"),
            models.Index(fields=["marca"], name="idx_prod_marca"),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.sku})"

    @property
    def disponible(self) -> bool:
        return self.stock > 0

    @property
    def precio_con_descuento(self) -> Decimal:
        return redondear(self.precio * (Decimal(100 - self.descuento) / 100))


class ImagenProducto(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="imagenes")
    url = models.URLField()
    texto_alternativo = models.CharField(max_length=150, blank=True)
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden", "id"]


class Cupon(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    porcentaje = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(50)])
    activo = models.BooleanField(default=True)
    vence = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "cupón"
        verbose_name_plural = "cupones"

    def __str__(self):
        return f"{self.codigo} (-{self.porcentaje}%)"

    @property
    def vigente(self) -> bool:
        return self.activo and (self.vence is None or self.vence >= timezone.localdate())


class Carrito(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="carritos")
    activo = models.BooleanField(default=True)
    cupon = models.ForeignKey(Cupon, on_delete=models.SET_NULL, null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # Validación de negocio: un usuario no puede tener más de 1 carrito activo
            models.UniqueConstraint(fields=["usuario"], condition=models.Q(activo=True), name="uniq_carrito_activo")
        ]

    def __str__(self):
        return f"Carrito #{self.pk} de {self.usuario}"

    @property
    def cantidad_items(self) -> int:
        return sum(item.cantidad for item in self.items.all())

    @property
    def subtotal(self) -> Decimal:
        return redondear(sum((item.subtotal for item in self.items.all()), Decimal("0")))

    @property
    def impuestos(self) -> Decimal:
        return redondear(self.subtotal * IGV)

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.impuestos

    @property
    def descuento_cupon(self) -> Decimal:
        if self.cupon and self.cupon.vigente:
            return redondear(self.total * Decimal(self.cupon.porcentaje) / 100)
        return Decimal("0.00")

    @property
    def total_con_descuento(self) -> Decimal:
        return self.total - self.descuento_cupon


class ItemCarrito(models.Model):
    carrito = models.ForeignKey(Carrito, on_delete=models.CASCADE, related_name="items")
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="+")
    cantidad = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["carrito", "producto"], name="uniq_item_carrito")]

    @property
    def subtotal(self) -> Decimal:
        return self.producto.precio_con_descuento * self.cantidad


class Orden(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        PAGADA = "pagada", "Pagada"
        ENVIADA = "enviada", "Enviada"
        ENTREGADA = "entregada", "Entregada"
        CANCELADA = "cancelada", "Cancelada"

    class MetodoPago(models.TextChoices):
        CULQI = "culqi", "Culqi"
        MERCADOPAGO = "mercadopago", "MercadoPago"
        NIUBIZ = "niubiz", "Niubiz"
        CONTRAENTREGA = "contraentrega", "Pago contra entrega"

    # Flujo de estados permitido
    TRANSICIONES = {
        Estado.PENDIENTE: {Estado.PAGADA, Estado.CANCELADA},
        Estado.PAGADA: {Estado.ENVIADA, Estado.CANCELADA},
        Estado.ENVIADA: {Estado.ENTREGADA},
        Estado.ENTREGADA: set(),
        Estado.CANCELADA: set(),
    }
    ESTADOS_COMPRA_VERIFICADA = (Estado.PAGADA, Estado.ENVIADA, Estado.ENTREGADA)

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ordenes")
    direccion_envio = models.CharField(max_length=255)
    metodo_pago = models.CharField(max_length=15, choices=MetodoPago.choices)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    impuestos = models.DecimalField(max_digits=12, decimal_places=2)
    descuento = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    cupon = models.CharField(max_length=20, blank=True)
    numero_seguimiento = models.CharField(max_length=20, blank=True)
    fecha_creacion = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-fecha_creacion"]
        verbose_name_plural = "órdenes"
        indexes = [models.Index(fields=["usuario", "estado"], name="idx_orden_usuario_estado")]

    def __str__(self):
        return f"Orden #{self.pk} ({self.estado})"

    @property
    def tiempo_estimado_entrega(self) -> dict:
        base = timezone.localtime(self.fecha_creacion).date()
        return {"desde": base + timedelta(days=3), "hasta": base + timedelta(days=5)}

    def puede_pasar_a(self, nuevo_estado) -> bool:
        return nuevo_estado in self.TRANSICIONES.get(self.estado, set())

    def save(self, *args, **kwargs):
        if self.estado == self.Estado.ENVIADA and not self.numero_seguimiento:
            self.numero_seguimiento = f"TM-{timezone.localdate():%Y%m%d}-{secrets.token_hex(3).upper()}"
        super().save(*args, **kwargs)


class ItemOrden(models.Model):
    """Snapshot del producto al momento de la compra (precio histórico, no el actual)."""

    orden = models.ForeignKey(Orden, on_delete=models.CASCADE, related_name="items")
    producto = models.ForeignKey(Producto, on_delete=models.SET_NULL, null=True, related_name="items_orden")
    vendedor = models.ForeignKey(Vendedor, on_delete=models.SET_NULL, null=True, blank=True, related_name="items_vendidos")
    sku = models.CharField(max_length=30)
    nombre = models.CharField(max_length=150)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    cantidad = models.PositiveIntegerField()

    class Meta:
        ordering = ["id"]

    @property
    def subtotal(self) -> Decimal:
        return self.precio_unitario * self.cantidad


class Resena(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="resenas")
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="resenas")
    calificacion = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    titulo = models.CharField(max_length=120)
    comentario = models.TextField()
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_creacion"]
        verbose_name = "reseña"
        verbose_name_plural = "reseñas"
        constraints = [
            models.UniqueConstraint(fields=["usuario", "producto"], name="uniq_resena_usuario_producto"),
            models.CheckConstraint(condition=models.Q(calificacion__gte=1, calificacion__lte=5), name="resena_calificacion_1_5"),
        ]

    def __str__(self):
        return f"{self.producto} · {self.calificacion}★"

    @property
    def es_compra_verificada(self) -> bool:
        return compra_verificada(self.usuario_id, self.producto_id)


def compra_verificada(usuario_id, producto_id) -> bool:
    return ItemOrden.objects.filter(
        orden__usuario_id=usuario_id,
        producto_id=producto_id,
        orden__estado__in=Orden.ESTADOS_COMPRA_VERIFICADA,
    ).exists()
