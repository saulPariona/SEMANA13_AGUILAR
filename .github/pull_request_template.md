## Descripción
<!-- Qué cambia y por qué. Referencia el requisito: Caso 1 RF2, Caso 2 RF3, etc. -->

## Tipo de cambio
- [ ] Nueva funcionalidad (feat)
- [ ] Corrección (fix)
- [ ] Documentación / tests

## Checklist para el revisor
- [ ] `python manage.py test` pasa en local y en CI
- [ ] Los endpoints nuevos tienen `extend_schema` con ejemplos
- [ ] Permisos y throttling revisados para cada actor
- [ ] Sin migraciones pendientes (`makemigrations --check`)
