from datetime import timedelta

from django.conf import settings
from drf_spectacular.utils import OpenApiExample, extend_schema, inline_serializer
from rest_framework import permissions, serializers, status
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.serializers import AuthTokenSerializer
from rest_framework.response import Response
from rest_framework.views import APIView

from .auditoria import auditar
from .authentication import token_expirado

TokenRespuesta = inline_serializer(
    name="TokenRespuesta",
    fields={
        "token": serializers.CharField(),
        "expira": serializers.DateTimeField(),
        "usuario": serializers.CharField(),
        "es_admin": serializers.BooleanField(),
    },
)


class ObtenerTokenView(APIView):
    """Intercambia usuario/contraseña por un token DRF (renovándolo si expiró)."""

    permission_classes = (permissions.AllowAny,)
    authentication_classes = ()
    serializer_class = AuthTokenSerializer

    @extend_schema(
        tags=["Autenticación"],
        summary="Obtener token de acceso",
        request=AuthTokenSerializer,
        responses={200: TokenRespuesta},
        examples=[
            OpenApiExample("Credenciales", value={"username": "bibliotecario", "password": "Biblio2026!"}, request_only=True),
            OpenApiExample(
                "Token emitido",
                value={"token": "9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b", "expira": "2026-11-27T10:00:00-05:00",
                       "usuario": "bibliotecario", "es_admin": False},
                response_only=True,
            ),
        ],
    )
    def post(self, request):
        serializer = AuthTokenSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        token, _ = Token.objects.get_or_create(user=user)
        if token_expirado(token):
            token.delete()
            token = Token.objects.create(user=user)
        auditar(request, "login_token", user)
        expira = token.created + timedelta(hours=getattr(settings, "TOKEN_EXPIRATION_HOURS", 24))
        return Response(
            {"token": token.key, "expira": expira, "usuario": user.username, "es_admin": user.is_staff},
            status=status.HTTP_200_OK,
        )


class RevocarTokenView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    @extend_schema(tags=["Autenticación"], summary="Revocar (logout) el token actual", request=None, responses={204: None})
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        auditar(request, "logout_token", request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)
