from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from biblioteca.urls import registrar as registrar_biblioteca
from comun.views import ObtenerTokenView, RevocarTokenView
from tienda.urls import registrar as registrar_tienda

# Un único DefaultRouter: genera las rutas de los ViewSets de ambos casos y la raíz navegable /api/
router = DefaultRouter()
registrar_biblioteca(router)  # Caso 1: /api/libros/, /api/prestamos/, /api/usuarios/ ...
registrar_tienda(router)  # Caso 2: /api/productos/, /api/carrito/, /api/ordenes/, /api/reseñas/ ...

urlpatterns = [
    path("admin/", admin.site.urls),
    # Documentación OpenAPI 3.0
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    # Autenticación
    path("api/auth/token/", ObtenerTokenView.as_view(), name="auth-token"),
    path("api/auth/logout/", RevocarTokenView.as_view(), name="auth-logout"),
    path("api/auth/jwt/", TokenObtainPairView.as_view(), name="jwt-obtain"),
    path("api/auth/jwt/refresh/", TokenRefreshView.as_view(), name="jwt-refresh"),
    path("api/", include(router.urls)),
    path("api-auth/", include("rest_framework.urls")),
    path("", RedirectView.as_view(url="/api/docs/", permanent=False)),
]
