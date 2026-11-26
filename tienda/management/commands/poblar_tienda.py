"""Población automática del Caso 2: 10 productos y 10 usuarios de TecnoMarket Perú."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from tienda.models import Categoria, Cupon, ImagenProducto, ItemOrden, Orden, Producto, Resena, Vendedor, redondear, IGV

User = get_user_model()

PASSWORD_ADMIN = "Admin2026!"
PASSWORD_VENDEDOR = "Vende2026!"
PASSWORD_CLIENTE = "Cliente2026!"
CDN = "https://cdn.tecnomarket.pe/img"

CATEGORIAS = [
    ("Laptops", "laptops", "Portátiles para estudio, trabajo y gaming"),
    ("Smartphones", "smartphones", "Teléfonos inteligentes Android e iOS"),
    ("Componentes", "componentes", "Tarjetas de video, procesadores, memorias y almacenamiento"),
    ("Accesorios", "accesorios", "Periféricos, audio y cargadores"),
]

# username, tienda, RUC
VENDEDORES = [
    ("vend_gamerzone", "GamerZone Perú", "20601234567"),
    ("vend_celulandia", "Celulandia SAC", "20509876543"),
]

# sku, nombre, marca, categoría, precio, descuento, stock, vendedor_idx, especificaciones, descripción
PRODUCTOS = [
    ("LAP-DELL-G15", "Laptop Dell G15 Gaming", "Dell", "laptops", "4899.00", 10, 8, 0,
     {"cpu": "Intel Core i7-13650HX", "ram": "16 GB DDR5", "gpu": "RTX 4060 8GB", "pantalla": "15.6\" 165 Hz"},
     "Laptop gaming con RTX 4060 ideal para juegos y renderizado."),
    ("LAP-LEN-IP5", "Lenovo IdeaPad Slim 5", "Lenovo", "laptops", "3299.00", 0, 12, 0,
     {"cpu": "AMD Ryzen 7 7730U", "ram": "16 GB", "almacenamiento": "512 GB SSD"},
     "Ultrabook liviana para estudiantes y oficina."),
    ("LAP-APL-MBA13", "MacBook Air 13 M3", "Apple", "laptops", "5499.00", 5, 4, None,
     {"chip": "Apple M3", "ram": "8 GB", "almacenamiento": "256 GB SSD"},
     "MacBook Air con chip M3 y batería de hasta 18 horas."),
    ("CEL-SAM-A55", "Samsung Galaxy A55 5G", "Samsung", "smartphones", "1699.00", 15, 25, 1,
     {"pantalla": "6.6\" Super AMOLED", "ram": "8 GB", "almacenamiento": "256 GB"},
     "Smartphone gama media con cámara de 50 MP."),
    ("CEL-APL-IP16", "iPhone 16 128GB", "Apple", "smartphones", "4299.00", 0, 6, 1,
     {"chip": "A18", "almacenamiento": "128 GB", "camara": "48 MP"},
     "El nuevo iPhone 16 con botón de cámara."),
    ("CEL-XIA-RN13", "Xiaomi Redmi Note 13 Pro", "Xiaomi", "smartphones", "1199.00", 20, 0, 1,
     {"pantalla": "6.67\" AMOLED 120 Hz", "camara": "200 MP"},
     "Gama media con cámara de 200 MP y carga de 67 W."),
    ("GPU-NVI-4070S", "Tarjeta de video RTX 4070 Super", "NVIDIA", "componentes", "3199.00", 0, 5, 0,
     {"vram": "12 GB GDDR6X", "tdp": "220 W"},
     "GPU para gaming 1440p y trabajo con IA."),
    ("SSD-KIN-1TB", "SSD Kingston NV2 1TB NVMe", "Kingston", "componentes", "249.00", 0, 40, 0,
     {"interfaz": "PCIe 4.0 NVMe", "lectura": "3500 MB/s"},
     "Unidad de estado sólido NVMe de 1 TB."),
    ("ACC-LOG-MXM3", "Mouse Logitech MX Master 3S", "Logitech", "accesorios", "429.00", 10, 30, None,
     {"dpi": "8000", "conexion": "Bluetooth / Logi Bolt"},
     "Mouse ergonómico inalámbrico de alta precisión."),
    ("ACC-SNY-WH5", "Audífonos Sony WH-1000XM5", "Sony", "accesorios", "1499.00", 12, 9, None,
     {"cancelacion_ruido": True, "bateria": "30 h"},
     "Audífonos con la mejor cancelación de ruido del mercado."),
]

# username, nombre, apellido
CLIENTES = [
    ("cli_rmendoza", "Ricardo", "Mendoza"), ("cli_vlopez", "Valeria", "López"), ("cli_jchavez", "Jorge", "Chávez"),
    ("cli_dtorres", "Daniela", "Torres"), ("cli_fsalazar", "Fernando", "Salazar"), ("cli_kgarcia", "Karen", "García"),
    ("cli_mpalomino", "Miguel", "Palomino"),
]


def crear_usuario(username, password, solo_si_nuevo=False, **campos):
    """Crea/actualiza el usuario. Con solo_si_nuevo=True no toca un usuario existente (p. ej. tu admin)."""
    if solo_si_nuevo and User.objects.filter(username=username).exists():
        return User.objects.get(username=username)
    usuario, _ = User.objects.update_or_create(username=username, defaults=campos)
    usuario.set_password(password)
    usuario.save()
    return usuario


class Command(BaseCommand):
    help = "Pobla la base con datos realistas de TecnoMarket Perú (Caso 2)."

    @transaction.atomic
    def handle(self, *args, **opciones):
        crear_usuario("admin", PASSWORD_ADMIN, solo_si_nuevo=True, email="admin@tecnomarket.pe", is_staff=True, is_superuser=True)

        categorias = {
            slug: Categoria.objects.update_or_create(
                slug=slug, defaults={"nombre": nombre, "descripcion": desc, "imagen": f"{CDN}/cat-{slug}.jpg"}
            )[0]
            for nombre, slug, desc in CATEGORIAS
        }
        vendedores = []
        for username, tienda, ruc in VENDEDORES:
            usuario = crear_usuario(username, PASSWORD_VENDEDOR, email=f"{username}@tecnomarket.pe")
            vendedores.append(Vendedor.objects.update_or_create(
                usuario=usuario, defaults={"nombre_tienda": tienda, "ruc": ruc, "aprobado": True})[0])

        productos = []
        for sku, nombre, marca, cat, precio, desc, stock, vend, specs, descripcion in PRODUCTOS:
            producto, _ = Producto.objects.update_or_create(
                sku=sku,
                defaults=dict(nombre=nombre, marca=marca, categoria=categorias[cat], precio=Decimal(precio),
                              descuento=desc, stock=stock, vendedor=vendedores[vend] if vend is not None else None,
                              especificaciones=specs, descripcion=descripcion),
            )
            producto.imagenes.all().delete()
            ImagenProducto.objects.bulk_create(
                ImagenProducto(producto=producto, url=f"{CDN}/{sku.lower()}-{i}.jpg", orden=i, texto_alternativo=nombre)
                for i in (1, 2)
            )
            productos.append(producto)

        clientes = [
            crear_usuario(u, PASSWORD_CLIENTE, first_name=n, last_name=a, email=f"{u[4:]}@gmail.com")
            for u, n, a in CLIENTES
        ]
        Cupon.objects.update_or_create(codigo="CYBERWOW", defaults={"porcentaje": 15, "activo": True,
                                                                   "vence": timezone.localdate() + timedelta(days=30)})
        Cupon.objects.update_or_create(codigo="BLACKFRIDAY", defaults={"porcentaje": 20, "activo": True, "vence": None})

        if not Orden.objects.exists():
            # (cliente, [(producto, cantidad)], estado, reseña?)
            historial = [
                (0, [(0, 1), (8, 1)], Orden.Estado.ENTREGADA, (0, 5, "Excelente para gaming", "Corre todo en ultra.")),
                (1, [(3, 1)], Orden.Estado.ENVIADA, (3, 4, "Buena relación calidad-precio", "La batería dura todo el día.")),
                (2, [(7, 2)], Orden.Estado.PAGADA, (7, 5, "Rápido y económico", "Mi PC arranca en segundos.")),
                (3, [(9, 1)], Orden.Estado.PENDIENTE, None),
            ]
            for cli, items, estado, resena in historial:
                subtotal = sum(productos[p].precio_con_descuento * c for p, c in items)
                impuestos = redondear(subtotal * IGV)
                orden = Orden.objects.create(
                    usuario=clientes[cli], direccion_envio="Jr. Ica 450, Huancayo, Junín", metodo_pago="culqi",
                    estado=estado, subtotal=subtotal, impuestos=impuestos, total=subtotal + impuestos,
                )
                for p, c in items:
                    prod = productos[p]
                    ItemOrden.objects.create(orden=orden, producto=prod, vendedor=prod.vendedor, sku=prod.sku,
                                             nombre=prod.nombre, precio_unitario=prod.precio_con_descuento, cantidad=c)
                if resena:
                    p, calif, titulo, comentario = resena
                    Resena.objects.create(usuario=clientes[cli], producto=productos[p], calificacion=calif,
                                          titulo=titulo, comentario=comentario)

        self.stdout.write(self.style.SUCCESS(
            f"Caso 2 listo: {Producto.objects.count()} productos, {Categoria.objects.count()} categorías, "
            f"{len(vendedores)} vendedores, {len(clientes)} clientes, {Orden.objects.count()} órdenes."
        ))
        self.stdout.write(f"  admin / {PASSWORD_ADMIN}   vend_gamerzone / {PASSWORD_VENDEDOR}   "
                          f"cli_rmendoza / {PASSWORD_CLIENTE}   cupones: CYBERWOW, BLACKFRIDAY")
