# Semana 13: APIs RESTful con Django REST Framework

Este repositorio contiene dos APIs construidas con **Django REST Framework** dentro del mismo proyecto `aguilar_semana13`:

| | Caso | App | Resumen |
|---|------|-----|---------|
| 📚 | **Caso 1**: Sistema de gestión de la Biblioteca Central UNCP | `biblioteca` | Libros, revistas científicas, préstamos con multas, usuarios (estudiantes, docentes, investigadores) |
| 🛒 | **Caso 2**: E-commerce de TecnoMarket Perú | `tienda` | Catálogo, carrito, checkout, órdenes con flujo de estados, reseñas verificadas, marketplace de vendedores |

**Stack:** Django 5.2 · DRF 3.18 · django-filter · drf-spectacular (OpenAPI 3.0) · django-cors-headers · SimpleJWT · SQLite.

---

## Índice
1. [Instalación paso a paso](#1-instalación-paso-a-paso)
2. [Datos de prueba (`populate_data.py`)](#2-datos-de-prueba-populate_datapy)
3. [Diagrama de arquitectura](#3-diagrama-de-arquitectura)
4. [Autenticación](#4-autenticación)
5. [Endpoints del Caso 1 (Biblioteca UNCP)](#5-endpoints-del-caso-1-biblioteca-uncp)
6. [Endpoints del Caso 2 (TecnoMarket Perú)](#6-endpoints-del-caso-2-tecnomarket-perú)
7. [Filtrado, paginación, throttling y CORS](#7-filtrado-paginación-throttling-y-cors)
8. [Decisiones de diseño](#8-decisiones-de-diseño)
9. [Colección de Postman](#9-colección-de-postman)
10. [Flujo Git/GitHub](#10-flujo-gitgithub)
11. [Tests y calidad](#11-tests-y-calidad)
12. [Evidencias por fase](#12-evidencias-por-fase)
13. [Estructura del proyecto](#13-estructura-del-proyecto)

---

## 1. Instalación paso a paso

Requisitos: **Python 3.12** y Git.

```bash
# 1. Clonar el repositorio
git clone <URL-DEL-REPOSITORIO>
cd <carpeta-del-repositorio>

# 2. Crear y activar el entorno virtual
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux / macOS

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Crear la base de datos
python manage.py migrate

# 5. Cargar los datos de prueba de ambos casos
python populate_data.py

# 6. Verificar e iniciar el servidor
python manage.py check
python manage.py runserver
```

| URL | Descripción |
|-----|-------------|
| http://127.0.0.1:8000/api/ | Raíz navegable de la API (DefaultRouter) |
| http://127.0.0.1:8000/api/docs/ | **Swagger UI**. Escribe `Caso 1` o `Caso 2` en el filtro, o abre `/api/docs/?filter=Caso%201` |
| http://127.0.0.1:8000/api/redoc/ | ReDoc |
| http://127.0.0.1:8000/api/schema/ | Esquema OpenAPI 3.0 |
| http://127.0.0.1:8000/admin/ | Admin de Django |

> **Throttling en la demo:** las tasas siguen el enunciado (**10 peticiones por hora**), así que Swagger se bloquea rápido con 429. Para probar con calma, súbelas sin tocar el código:
> `set THROTTLE_ANON=1000/hour` · `set THROTTLE_USER=1000/hour` · `set THROTTLE_BURST=1000/minute` (en PowerShell: `$env:THROTTLE_ANON="1000/hour"`).

Variables de entorno opcionales: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` (0 activa HTTPS obligatorio), `DJANGO_ALLOWED_HOSTS`, `TOKEN_EXPIRATION_HOURS` (24 por defecto) y `THROTTLE_<SCOPE>`.

## 2. Datos de prueba (`populate_data.py`)

```bash
python populate_data.py              # ambos casos
python populate_data.py biblioteca   # solo el Caso 1
python populate_data.py tienda       # solo el Caso 2
```

El script es **idempotente**: puedes ejecutarlo varias veces sin duplicar registros. También existen como comandos: `python manage.py poblar_biblioteca` y `poblar_tienda`.

| Caso | Datos generados |
|------|-----------------|
| 1 | 10 autores reales, **10 libros**, **10 revistas científicas** (Nature, Rev. Peruana de Medicina Experimental, ...), **10 lectores** (6 estudiantes, 2 docentes, 2 investigadores) y préstamos activos, vencidos y devueltos |
| 2 | 4 categorías, 2 vendedores, **10 productos** (Dell G15, iPhone 16, RTX 4070...) con imágenes y especificaciones, **10 usuarios** (admin, 2 vendedores, 7 clientes), cupones y órdenes en cada estado con reseñas |

| Caso | Usuario | Contraseña | Rol |
|------|---------|------------|-----|
| 1 y 2 | `admin` | `Admin2026!` | Administrador (`is_staff`) |
| 1 | `bibliotecario` | `Biblio2026!` | Bibliotecario (grupo) |
| 1 | `jquispe`, `mrojas`, `lcanchari`, `aflores`, `ctaipe`, `rhuaman` | `Lector2026!` | Estudiantes |
| 1 | `pvilchez`, `emendoza` · `gcastro`, `sparedes` | `Lector2026!` | Docentes · Investigadores |
| 2 | `vend_gamerzone`, `vend_celulandia` | `Vende2026!` | Vendedores aprobados |
| 2 | `cli_rmendoza`, `cli_vlopez`, `cli_jchavez`, ... | `Cliente2026!` | Clientes |

Cupones del Caso 2: `CYBERWOW` (15%) y `BLACKFRIDAY` (20%).

## 3. Diagrama de arquitectura

```mermaid
flowchart LR
    subgraph Clientes["Consumidores de la API"]
        CV["Campus virtual UNCP<br/>app-movil.uncp.edu.pe"]
        APP["App móvil / web<br/>TecnoMarket"]
        EXT["Sistemas externos<br/>(Mendeley, pasarelas, logística)"]
        DEV["Desarrolladores<br/>Swagger / Postman"]
    end

    subgraph Django["Proyecto Django · aguilar_semana13"]
        MW["Middleware<br/>CORS → Sesión → CSRF → Auth"]
        subgraph DRF["Django REST Framework"]
            AUTH["Autenticación<br/>Token con expiración · JWT · Sesión"]
            PERM["Permisos<br/>IsAdminUser · IsOwnerOrReadOnly<br/>PuedeCrearPrestamo · PuedeVender<br/>EsCompradorVerificado"]
            THR["Throttling + log<br/>anon · user · burst · checkout · search"]
            ROUTER["DefaultRouter (/api/)"]
            FILT["DjangoFilterBackend · SearchFilter<br/>OrderingFilter · Paginación (máx. 10)"]
        end
        subgraph Apps
            BIB["biblioteca<br/>ViewSets · Serializers · Filters"]
            TIE["tienda<br/>ViewSets · Serializers · services.py"]
            COM["comun<br/>auth · throttling · auditoría · paginación"]
        end
        DOCS["drf-spectacular<br/>/api/docs · /api/redoc · /api/schema"]
    end

    DB[("SQLite<br/>(PostgreSQL en producción)")]
    LOGS[["logs/auditoria.log<br/>logs/throttling.log"]]

    Clientes -->|HTTPS + JSON| MW --> AUTH --> PERM --> THR --> ROUTER
    ROUTER --> BIB & TIE
    BIB & TIE --> FILT
    BIB & TIE -->|ORM| DB
    COM -.-> AUTH & THR
    COM -.-> LOGS
    ROUTER -.-> DOCS
```

**Flujo de una petición:** CORS valida el origen → se autentica (Token, JWT o sesión) → se verifican los permisos por acción y por objeto → el throttling limita la tasa y registra los 429 → el router despacha al ViewSet → el serializer valida y transforma → la capa de servicios (checkout) ejecuta la transacción → se responde en JSON con enlaces HATEOAS.

### Modelo de datos

```mermaid
erDiagram
    AUTOR ||--o{ LIBRO : escribe
    LIBRO ||--o{ PRESTAMO : "se presta en"
    USER ||--o| PERFIL_LECTOR : tiene
    USER ||--o{ PRESTAMO : solicita
    USER ||--o{ RESERVA : reserva
    LIBRO ||--o{ RESERVA : ""
    USER ||--o{ SOLICITUD_ADQUISICION : solicita

    CATEGORIA ||--o{ PRODUCTO : agrupa
    VENDEDOR ||--o{ PRODUCTO : publica
    USER ||--o| VENDEDOR : es
    PRODUCTO ||--o{ IMAGEN_PRODUCTO : tiene
    USER ||--o{ CARRITO : "1 activo"
    CARRITO ||--o{ ITEM_CARRITO : contiene
    CUPON |o--o{ CARRITO : aplica
    USER ||--o{ ORDEN : realiza
    ORDEN ||--o{ ITEM_ORDEN : "snapshot de precio"
    PRODUCTO ||--o{ RESENA : recibe
    USER ||--o{ RESENA : escribe
```

## 4. Autenticación

```bash
# Token DRF (expira a las 24 h; un token vencido devuelve 401 "El token ha expirado")
curl -X POST http://127.0.0.1:8000/api/auth/token/ -H "Content-Type: application/json" ^
     -d "{\"username\":\"bibliotecario\",\"password\":\"Biblio2026!\"}"
# {"token": "9944b0...", "expira": "2026-11-27T10:00:00-05:00", "usuario": "bibliotecario", "es_admin": false}

curl -H "Authorization: Token 9944b0..." http://127.0.0.1:8000/api/prestamos/

# JWT opcional para apps móviles (Caso 2)
curl -X POST http://127.0.0.1:8000/api/auth/jwt/ -d "username=cli_rmendoza&password=Cliente2026!"
curl -H "Authorization: Bearer <access>" http://127.0.0.1:8000/api/carrito/

# Revocar el token (logout)
curl -X POST -H "Authorization: Token 9944b0..." http://127.0.0.1:8000/api/auth/logout/
```

| Endpoint | Método | Uso |
|----------|--------|-----|
| `/api/auth/token/` | POST | Token DRF (lo renueva si expiró) |
| `/api/auth/logout/` | POST | Revoca el token |
| `/api/auth/jwt/` · `/api/auth/jwt/refresh/` | POST | JWT access (30 min) y refresh (1 día) |

## 5. Endpoints del Caso 1 (Biblioteca UNCP)

| Actor | Cómo se identifica | Permisos |
|-------|-------------------|----------|
| Administrador | `is_staff` | CRUD completo |
| Bibliotecario | grupo `Bibliotecario` | Crear/editar libros y préstamos, devolver |
| Estudiante | `PerfilLector.tipo = estudiante` | Catálogo, sus préstamos, su perfil |
| Docente / Investigador | `tipo = docente / investigador` | Lo anterior + reservar y solicitar adquisiciones |
| Sistema externo | anónimo | Solo lectura del catálogo |

| Método | Endpoint | Permiso | Descripción |
|--------|----------|---------|-------------|
| GET | `/api/libros/` | Público | Lista paginada (máx. 10) con filtros |
| GET | `/api/libros/{id}/` | Público | Detalle con autor anidado |
| POST | `/api/libros/` | Bibliotecario / admin | Crear |
| PUT · PATCH | `/api/libros/{id}/` | Bibliotecario / admin | Actualizar |
| DELETE | `/api/libros/{id}/` | **Solo admin** | Eliminar |
| POST | `/api/libros/{id}/reservar/` | Docente / investigador | `@action` reservar |
| CRUD | `/api/autores/` · `/api/revistas/` | Igual que libros | Autores y revistas científicas |
| GET | `/api/prestamos/` | Propietario (personal: todos) | Lista |
| POST | `/api/prestamos/` | Bibliotecario / admin + `PuedeCrearPrestamo` | Registrar |
| PATCH | `/api/prestamos/{id}/` | Bibliotecario / admin | Renovar (`fecha_devolucion`) |
| POST | `/api/prestamos/{id}/devolver/` | Bibliotecario / admin | `@action` devolver |
| GET | `/api/prestamos/vencidos/` | Autenticado | `@action` préstamos vencidos |
| GET | `/api/usuarios/` | **Solo admin** | Lista (LimitOffsetPagination) |
| GET | `/api/usuarios/{id}/` | Público / propio | Vista pública o privada según el solicitante |
| PATCH | `/api/usuarios/{id}/` | Propio o admin (`IsOwnerOrReadOnly`) | Actualizar contacto |
| GET | `/api/usuarios/perfil/` | Autenticado | `@action` perfil propio |
| GET · POST | `/api/adquisiciones/` | Docente / investigador | Solicitudes de compra |

**Ejemplo: libro (GET `/api/libros/1/`)**, con HATEOAS, autor anidado y campos calculados:
```json
{
  "url": "http://127.0.0.1:8000/api/libros/1/",
  "id": 1, "isbn": "978-0262046305", "titulo": "Introduction to Algorithms",
  "autor": {"url": "http://127.0.0.1:8000/api/autores/1/", "id": 1, "nombre": "Thomas H. Cormen",
            "nacionalidad": "Estadounidense", "biografia": "Profesor de Dartmouth...", "total_libros": 1},
  "editorial": "MIT Press", "anio": 2022, "categoria": "ingenieria", "categoria_nombre": "Ingeniería",
  "stock": 3, "disponible": true, "estante": "B-12", "piso": 2, "ubicacion": "Piso 2 · Estante B-12"
}
```

**Ejemplo: registrar préstamo (POST `/api/prestamos/`, token de bibliotecario)**
```json
// request
{"usuario": 6, "libro": 10}
// response 201
{"id": 7, "usuario": 6, "usuario_nombre": "Ana Flores Ríos", "libro": 10, "fecha_prestamo": "2026-11-26",
 "fecha_devolucion": "2026-12-10", "fecha_entrega": null, "estado": "activo", "dias_restantes": 14, "multa": "0.00",
 "links": {"self": ".../api/prestamos/7/", "devolver": ".../api/prestamos/7/devolver/"}}
// response 403 si ya tiene 5 activos
{"detail": "El usuario ya tiene 5 préstamos activos; debe devolver alguno antes."}
// response 400 si no hay stock
{"libro": ["El libro no tiene stock disponible."]}
```

**Multa:** `multa = S/ 2.00 × días de atraso`. `dias_restantes = fecha_devolucion − hoy`; un valor negativo indica atraso.

## 6. Endpoints del Caso 2 (TecnoMarket Perú)

| Actor | Cómo se identifica | Permisos |
|-------|-------------------|----------|
| Administrador | `is_staff` | CRUD completo, cualquier orden |
| Vendedor | `Vendedor.aprobado = True` | Sus productos y las órdenes que los incluyen |
| Cliente | usuario autenticado | Carrito, órdenes y reseñas propias |
| Invitado | anónimo | Catálogo público |

| Método | Endpoint | Permiso | Descripción |
|--------|----------|---------|-------------|
| GET | `/api/productos/` · `/api/productos/{id}/` | Público | Catálogo / detalle con especificaciones |
| POST | `/api/productos/` | Admin o `PuedeVender` | Crear |
| PUT · PATCH | `/api/productos/{id}/` | Vendedor propietario o admin | Actualizar |
| DELETE | `/api/productos/{id}/` | **Solo admin** | Eliminar |
| GET | `/api/productos/{id}/reseñas/` | Público | `@action` reseñas del producto |
| GET | `/api/categorias/` · `/api/vendedores/` | Público | Categorías y tiendas |
| GET | `/api/carrito/` | Propietario | Carrito actual (se crea si no existe) |
| POST | `/api/carrito/agregar/` | Propietario | `{"producto": 2, "cantidad": 1}` |
| POST | `/api/carrito/eliminar/` | Propietario | `{"producto": 2}` |
| POST | `/api/carrito/actualizar/` | Propietario | `{"producto": 2, "cantidad": 3}` |
| POST | `/api/carrito/vaciar/` | Propietario | Vacía el carrito |
| POST | `/api/carrito/aplicar-cupon/` | Propietario | `{"codigo": "CYBERWOW"}` |
| POST | `/api/carrito/checkout/` | Propietario + `CheckoutRateThrottle` | Convierte el carrito en orden |
| POST | `/api/ordenes/` | Cliente | Crea la orden desde el carrito |
| GET | `/api/ordenes/` · `/api/ordenes/{id}/` | Propietario / vendedor / admin | LimitOffsetPagination |
| PATCH | `/api/ordenes/{id}/` | Admin o vendedor del producto | Cambiar estado |
| POST | `/api/ordenes/{id}/cancelar/` | Propietario, solo `pendiente` | `@action` |
| GET | `/api/ordenes/mis-ordenes/` | Autenticado | `@action` |
| GET | `/api/reseñas/` (alias `/api/resenas/`) | Público | Lista |
| POST | `/api/reseñas/` | `EsCompradorVerificado` | Crear (calificación 1-5) |
| DELETE | `/api/reseñas/{id}/` | Propietario o admin | Eliminar |

**Ejemplo: checkout (POST `/api/carrito/checkout/`)**
```json
// request
{"direccion_envio": "Av. Javier Prado Este 4200, Surco, Lima", "metodo_pago": "culqi"}
// response 201
{"id": 5, "usuario": "cli_rmendoza", "estado": "pendiente",
 "items": [{"producto": 2, "sku": "LAP-LEN-IP5", "nombre": "Lenovo IdeaPad Slim 5", "vendedor": "GamerZone Perú",
            "precio_unitario": "3299.00", "cantidad": 1, "subtotal": "3299.00"}],
 "subtotal": "4071.20", "impuestos": "732.82", "descuento": "720.60", "total": "4083.42", "cupon": "CYBERWOW",
 "numero_seguimiento": "", "tiempo_estimado_entrega": {"desde": "2026-11-29", "hasta": "2026-12-01"},
 "links": {"self": ".../api/ordenes/5/", "cancelar": ".../api/ordenes/5/cancelar/"}}
```

**Flujo de estados de la orden:**
```mermaid
stateDiagram-v2
    [*] --> pendiente: checkout
    pendiente --> pagada
    pendiente --> cancelada: cancelar (cliente) · devuelve stock
    pagada --> enviada: genera numero_seguimiento
    pagada --> cancelada: admin/vendedor · devuelve stock
    enviada --> entregada
    entregada --> [*]
    cancelada --> [*]
```

## 7. Filtrado, paginación, throttling y CORS

| Caso | Ejemplos de query params |
|------|--------------------------|
| 1 | `?categoria=ingenieria` · `?año_gte=2020` · `?disponible=true` · `?search=algoritmos` · `?ordering=-año` · `?ordering=título` |
| 2 | `?categoria=laptops` · `?marca=dell` · `?precio_min=500&precio_max=2000` · `?disponible=true` · `?search=gaming laptop` · `?ordering=-precio` · `?ordering=rating_promedio` · `?ordering=-fecha_creacion` |

| Requisito | Configuración |
|-----------|---------------|
| Paginación por defecto | `PageNumberPagination`, `PAGE_SIZE = 10`, `max_page_size = 10` (`?page=2&page_size=5`) |
| Paginación específica | `LimitOffsetPagination` (máx. 10) en `/api/usuarios/` y `/api/ordenes/` (`?limit=5&offset=5`) |
| Filtros | `DjangoFilterBackend` + `SearchFilter` + `OrderingFilter` (configurados en `REST_FRAMEWORK`) |
| Throttling | `anon` 10/hour · `user` 10/hour · `burst` 10/minute · `checkout` 10/hour · `search` 10/hour, con log de cada 429 en `logs/throttling.log` |
| CORS | `https://campus.uncp.edu.pe`, `https://app-movil.uncp.edu.pe`, `https://tecnomarket.pe`, `https://app.tecnomarket.pe`, `https://admin.tecnomarket.pe` (+ localhost en desarrollo), `CORS_ALLOW_CREDENTIALS = True` |
| CSRF | Exento para Token/JWT; se mantiene para el admin web y la Browsable API (sesión) |
| HTTPS | Con `DJANGO_DEBUG=0`: `SECURE_SSL_REDIRECT`, HSTS, cookies `Secure` |
| Auditoría | `logs/auditoria.log`: crear, editar, eliminar, devolver, checkout, cambio de estado, login |

## 8. Decisiones de diseño

| # | Decisión | Motivo |
|---|----------|--------|
| 1 | **Un proyecto, dos apps** (`biblioteca`, `tienda`) y una app `comun` compartida | Una sola configuración de DRF, docs y CI; cada caso queda aislado en su app y se puede extraer sin cambios. |
| 2 | **Un solo `DefaultRouter`** donde cada app registra sus ViewSets (`registrar(router)`) | Una única raíz navegable `/api/` y rutas exactas del enunciado (`/api/libros/`, `/api/productos/`...). Los `basename` del Caso 2 llevan prefijo `tm-` para no chocar. |
| 3 | **Roles sin modelos extra**: admin = `is_staff`, bibliotecario = grupo, lector = `PerfilLector`, vendedor = `Vendedor.aprobado` | Se reutiliza `auth.User` y `IsAdminUser` de DRF. Los permisos custom solo leen esos datos. |
| 4 | **Permisos por acción** (`get_permissions`) además de permisos de objeto | Cada endpoint tiene exactamente la regla del enunciado (por ejemplo, DELETE solo admin). Los querysets también se filtran por usuario, así que un recurso ajeno responde 404 en lugar de 403 y no revela su existencia. |
| 5 | **Validación en dos capas** para el límite de 5 préstamos: permiso `PuedeCrearPrestamo` (403) + `validate()` del serializer (400) | El permiso custom que pide la rúbrica responde antes; el serializer protege igual si se reutiliza en otro flujo. |
| 6 | **Campos calculados como `@property` del modelo** (`disponible`, `multa`, `precio_con_descuento`, totales del carrito) | Una sola fuente de verdad que usan serializers, admin y tests. `rating_promedio` se anota con `Avg` para poder ordenar por él en SQL. |
| 7 | **Snapshot de precios en `ItemOrden`** | La orden guarda nombre, SKU, vendedor y precio del momento de la compra; si el producto cambia o se borra, la orden no varía. |
| 8 | **Checkout en `services.py` con `transaction.atomic` + `select_for_update`** | Evita sobreventa con usuarios concurrentes (Cyber Wow). La lógica queda fuera de la vista y la reutilizan `/carrito/checkout/` y `POST /ordenes/`. |
| 9 | **1 carrito activo** garantizado con `UniqueConstraint(condition=activo=True)` | La regla se cumple a nivel de base de datos, no solo en código. |
| 10 | **Máquina de estados explícita** (`Orden.TRANSICIONES`) | Las transiciones inválidas (por ejemplo, `pendiente → entregada`) devuelven 400; `numero_seguimiento` se genera en `save()` al pasar a `enviada`. |
| 11 | **Token con expiración** propio (`ExpiringTokenAuthentication`) + JWT opcional | DRF no trae expiración de tokens; JWT cubre a las apps móviles del Caso 2. |
| 12 | **Throttles con log** (`LogThrottleMixin`) y tasas configurables por variable de entorno | Cumple el "logs de throttling" y permite usar valores reales en producción sin cambiar código. `SearchRateThrottle` solo cuenta peticiones con `?search=`. |
| 13 | **Filtros con nombres del enunciado** (`?año_gte=`, `?ordering=título`) | `año`/`título` se exponen como alias (filtro y anotación) del campo ASCII `anio`/`titulo`, para no usar `ñ`/tildes en columnas. |
| 14 | **Serialización diferenciada** (vista pública/privada de usuario, listado liviano/detalle de producto) | Menos datos expuestos y respuestas más pequeñas en los listados. |

## 9. Colección de Postman

Archivo: [`postman/API_Semana13_Biblioteca_TecnoMarket.postman_collection.json`](postman/API_Semana13_Biblioteca_TecnoMarket.postman_collection.json): **58 peticiones** organizadas en *Caso 1* y *Caso 2*.

1. Postman → **Import** → selecciona el archivo `.json`.
2. Ejecuta primero las carpetas **Autenticación**: sus *tests* guardan cada token en variables de la colección (`token_bibliotecario`, `token_cliente`, ...).
3. Ejecuta el resto. Las peticiones de error esperado (403, 400) traen aserciones.

Desde la terminal también se puede ejecutar con [Newman](https://www.npmjs.com/package/newman):
```bash
npx newman run postman/API_Semana13_Biblioteca_TecnoMarket.postman_collection.json --folder "Caso 1 · Biblioteca UNCP"
```

## 10. Flujo Git/GitHub

| Rama | Responsable | Contenido |
|------|-------------|-----------|
| `main` | — | Versión entregable; solo recibe merges por Pull Request aprobado |
| `dev/integrante-1` | Integrante 1 | Caso 1 · Biblioteca UNCP (`biblioteca/`) |
| `dev/integrante-2` | Integrante 2 | Caso 2 · TecnoMarket Perú (`tienda/`) |

1. Cada integrante trabaja en su rama `dev/integrante-N` con commits convencionales (`feat(biblioteca): ...`, `fix(tienda): ...`).
2. Abre un **Pull Request** hacia `main` usando la [plantilla de PR](.github/pull_request_template.md).
3. El **otro integrante hace el code review** y lo aprueba; el CI de GitHub Actions debe estar en verde.
4. Merge sin conflictos (antes, actualizar la rama con `main`).

Detalle en [CONTRIBUTING.md](CONTRIBUTING.md).

## 11. Tests y calidad

```bash
python manage.py test                 # 44 tests: 22 biblioteca + 22 tienda
coverage run --source=comun,biblioteca,tienda --omit="*/migrations/*,*/tests.py" manage.py test
coverage report                       # 96 % de cobertura
python manage.py spectacular --validate --fail-on-warn --file schema.yml   # OpenAPI sin errores ni warnings
```

El CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) corre en cada push y PR: `check`, migraciones pendientes, validación de OpenAPI y tests con cobertura mínima del 80%.

## 12. Evidencias por fase

Todas las capturas se tomaron con el proyecto corriendo en local con los datos de `populate_data.py`. Las respuestas HTTP son reales: Swagger, ReDoc y la Browsable API se capturaron con Chrome, y la colección de Postman se ejecutó con Newman (CLI oficial de Postman).

### 📚 Caso 1: Biblioteca UNCP (`capturas/caso1_biblioteca/`)

| Fase | Evidencias |
|------|------------|
| **Configuración inicial** (settings.py, INSTALLED_APPS) | [INSTALLED_APPS](capturas/caso1_biblioteca/01_config_installed_apps.png) · [REST_FRAMEWORK](capturas/caso1_biblioteca/02_config_rest_framework.png) · [Modelo Libro](capturas/caso1_biblioteca/03_modelo_libro.png) |
| **Serializadores** | [LibroSerializer (HATEOAS + nested)](capturas/caso1_biblioteca/04_serializer_libro.png) · [PrestamoSerializer (validaciones)](capturas/caso1_biblioteca/05_serializer_prestamo_validaciones.png) · [Usuario público/privado](capturas/caso1_biblioteca/06_serializer_usuario_publico_privado.png) |
| **ViewSets y routers** | [PrestamoViewSet + @action](capturas/caso1_biblioteca/07_viewset_prestamos.png) · [Permisos custom](capturas/caso1_biblioteca/08_permisos_custom.png) · [Router](capturas/caso1_biblioteca/09_router_biblioteca.png) · [API root](capturas/caso1_biblioteca/11_api_root_router.png) |
| **Endpoints probados** (request + response) | [Detalle libro](capturas/caso1_biblioteca/14_get_libro_detalle_hateoas.png) · [POST préstamo 201](capturas/caso1_biblioteca/15_post_prestamo_201.png) · [Sin stock 400](capturas/caso1_biblioteca/16_post_prestamo_sin_stock_400.png) · [Límite 5 → 403](capturas/caso1_biblioteca/17_limite_5_prestamos_403.png) · [Estudiante 403](capturas/caso1_biblioteca/18_estudiante_no_crea_403.png) · [Vencidos](capturas/caso1_biblioteca/19_action_vencidos.png) · [Devolver](capturas/caso1_biblioteca/20_action_devolver.png) · [Perfil](capturas/caso1_biblioteca/21_usuarios_perfil_privado.png) · [Vista pública](capturas/caso1_biblioteca/22_usuario_vista_publica.png) · [Listar 403](capturas/caso1_biblioteca/23_usuarios_listar_403.png) · [Reservar](capturas/caso1_biblioteca/24_docente_reserva.png) |
| **Postman** | [Colección ejecutada (Newman)](capturas/caso1_biblioteca/34_postman_newman_coleccion.png) · [Reporte HTML](capturas/caso1_biblioteca/35_postman_reporte_html.png) |
| **Swagger UI** (/api/docs/) | [Swagger UI](capturas/caso1_biblioteca/25_swagger_ui.png) · [ReDoc](capturas/caso1_biblioteca/26_redoc.png) |
| **Filtrado y paginación** | [FilterSet](capturas/caso1_biblioteca/10_filterset_libros.png) · [Filtro + paginación (Browsable API)](capturas/caso1_biblioteca/27_filtro_paginacion_browsable.png) · [Búsqueda + ordenamiento](capturas/caso1_biblioteca/28_busqueda_ordenamiento.png) |
| **Throttling (429)** | [Respuesta 429](capturas/caso1_biblioteca/31_throttling_429.png) · [429 en navegador](capturas/caso1_biblioteca/32_throttling_429_browsable.png) · [Log de throttling](capturas/caso1_biblioteca/33_log_throttling.png) |
| **CORS** | [Preflight desde campus.uncp.edu.pe](capturas/caso1_biblioteca/29_cors_preflight_headers.png) · [Origen no permitido](capturas/caso1_biblioteca/30_cors_origen_no_permitido.png) |
| **Autenticación con tokens** | [POST /api/auth/token/](capturas/caso1_biblioteca/12_autenticacion_token.png) · [Sin token → 401](capturas/caso1_biblioteca/13_sin_token_401.png) |
| **Tests** | [Tests unitarios](capturas/caso1_biblioteca/36_tests_unitarios.png) · [Cobertura](capturas/caso1_biblioteca/37_cobertura_tests.png) |

<details><summary>Ver las capturas principales del Caso 1</summary>

![Swagger Caso 1](capturas/caso1_biblioteca/25_swagger_ui.png)
![Préstamo 201](capturas/caso1_biblioteca/15_post_prestamo_201.png)
![Filtro y paginación](capturas/caso1_biblioteca/27_filtro_paginacion_browsable.png)
![Throttling 429](capturas/caso1_biblioteca/32_throttling_429_browsable.png)
![CORS](capturas/caso1_biblioteca/29_cors_preflight_headers.png)
![Token](capturas/caso1_biblioteca/12_autenticacion_token.png)
</details>

### 🛒 Caso 2: TecnoMarket Perú (`capturas/caso2_tecnomarket/`)

| Fase | Evidencias |
|------|------------|
| **Configuración inicial** (settings.py, INSTALLED_APPS) | [INSTALLED_APPS](capturas/caso2_tecnomarket/01_config_installed_apps.png) · [CORS y CSRF](capturas/caso2_tecnomarket/02_config_cors_csrf.png) · [Throttling y JWT](capturas/caso2_tecnomarket/03_config_throttling_jwt.png) |
| **Serializadores** | [ProductoSerializer](capturas/caso2_tecnomarket/04_serializer_producto.png) · [Carrito (validaciones)](capturas/caso2_tecnomarket/05_serializer_carrito_validaciones.png) · [Reseña](capturas/caso2_tecnomarket/06_serializer_resena.png) |
| **ViewSets y routers** | [CarritoViewSet (@actions)](capturas/caso2_tecnomarket/07_viewset_carrito_actions.png) · [OrdenViewSet](capturas/caso2_tecnomarket/08_viewset_ordenes.png) · [Permisos custom](capturas/caso2_tecnomarket/09_permisos_custom.png) · [Router y urls.py](capturas/caso2_tecnomarket/10_router_urls_proyecto.png) · [Servicio de checkout](capturas/caso2_tecnomarket/11_servicio_checkout.png) |
| **Endpoints probados** (request + response) | [Detalle producto](capturas/caso2_tecnomarket/12_detalle_producto_browsable.png) · [Crear producto 201](capturas/caso2_tecnomarket/16_post_producto_vendedor_201.png) · [Cliente 403](capturas/caso2_tecnomarket/17_post_producto_cliente_403.png) · [Agregar al carrito](capturas/caso2_tecnomarket/18_carrito_agregar.png) · [Stock 400](capturas/caso2_tecnomarket/19_carrito_stock_400.png) · [Cupón y totales](capturas/caso2_tecnomarket/20_carrito_cupon_totales.png) · [Checkout 201](capturas/caso2_tecnomarket/21_checkout_orden_201.png) · [Estado enviada](capturas/caso2_tecnomarket/22_orden_estado_enviada.png) · [Cancelar 400](capturas/caso2_tecnomarket/23_cancelar_no_pendiente_400.png) · [Mis órdenes](capturas/caso2_tecnomarket/24_mis_ordenes_limitoffset.png) · [Reseña sin compra 403](capturas/caso2_tecnomarket/25_resena_sin_compra_403.png) · [Reseña 201](capturas/caso2_tecnomarket/26_resena_compra_verificada_201.png) · [Reseñas del producto](capturas/caso2_tecnomarket/27_action_resenas_producto.png) |
| **Postman** | [Colección ejecutada (Newman)](capturas/caso2_tecnomarket/35_postman_newman_coleccion.png) · [Reporte HTML](capturas/caso2_tecnomarket/36_postman_reporte_html.png) |
| **Swagger UI** (/api/docs/) | [Swagger UI](capturas/caso2_tecnomarket/28_swagger_ui.png) |
| **Filtrado y paginación** | [Filtro + paginación (Browsable API)](capturas/caso2_tecnomarket/29_filtro_paginacion_browsable.png) · [Búsqueda + rating](capturas/caso2_tecnomarket/30_busqueda_rating.png) · [LimitOffset](capturas/caso2_tecnomarket/24_mis_ordenes_limitoffset.png) |
| **Throttling (429)** | [Respuesta 429 (search)](capturas/caso2_tecnomarket/32_throttling_429.png) · [429 en navegador](capturas/caso2_tecnomarket/33_throttling_429_browsable.png) · [Log de throttling](capturas/caso2_tecnomarket/34_log_throttling.png) |
| **CORS** | [Preflight desde app.tecnomarket.pe](capturas/caso2_tecnomarket/31_cors_preflight_headers.png) |
| **Autenticación con tokens** | [Token DRF](capturas/caso2_tecnomarket/13_autenticacion_token.png) · [JWT](capturas/caso2_tecnomarket/14_autenticacion_jwt.png) · [Bearer en el carrito](capturas/caso2_tecnomarket/15_jwt_bearer_carrito.png) |
| **Tests** | [Tests unitarios](capturas/caso2_tecnomarket/37_tests_unitarios.png) · [Cobertura](capturas/caso2_tecnomarket/38_cobertura_tests.png) |

<details><summary>Ver las capturas principales del Caso 2</summary>

![Swagger Caso 2](capturas/caso2_tecnomarket/28_swagger_ui.png)
![Checkout](capturas/caso2_tecnomarket/21_checkout_orden_201.png)
![Filtro y paginación](capturas/caso2_tecnomarket/29_filtro_paginacion_browsable.png)
![Throttling 429](capturas/caso2_tecnomarket/33_throttling_429_browsable.png)
![CORS](capturas/caso2_tecnomarket/31_cors_preflight_headers.png)
![JWT](capturas/caso2_tecnomarket/14_autenticacion_jwt.png)
</details>

## 13. Estructura del proyecto

```
├── aguilar_semana13/        # settings.py (DRF, CORS, throttling, JWT, logs, HTTPS) y urls.py (router + docs + auth)
├── comun/                   # código compartido
│   ├── authentication.py    #   ExpiringTokenAuthentication
│   ├── throttling.py        #   Anon/User/Burst/Checkout/Search throttles con log
│   ├── auditoria.py         #   logs de auditoría (AuditoriaMixin)
│   ├── pagination.py        #   PageNumber (máx. 10) y LimitOffset
│   └── views.py             #   /api/auth/token/ y /api/auth/logout/
├── biblioteca/              # CASO 1: models, serializers, views, permissions, filters, urls, tests
│   └── management/commands/poblar_biblioteca.py
├── tienda/                  # CASO 2: models, serializers, views, services, permissions, filters, urls, tests
│   └── management/commands/poblar_tienda.py
├── postman/                 # colección de Postman exportada (.json)
├── capturas/                # evidencias: caso1_biblioteca/ y caso2_tecnomarket/
├── .github/                 # CI (GitHub Actions) y plantilla de Pull Request
├── populate_data.py         # script de datos de prueba
├── api.http                 # peticiones para REST Client / Thunder Client
├── requirements.txt
└── manage.py
```
