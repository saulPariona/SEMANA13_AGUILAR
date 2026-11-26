# Flujo de trabajo Git/GitHub del equipo

## Ramas
| Rama | Responsable | Uso |
|------|-------------|-----|
| `main` | Ambos | Versión entregable. Solo se actualiza por Pull Request aprobado. |
| `dev/integrante-1` | Integrante 1 | Caso 1 · Biblioteca UNCP (`biblioteca/`) |
| `dev/integrante-2` | Integrante 2 | Caso 2 · TecnoMarket Perú (`tienda/`) |

## Pasos
```bash
git checkout main && git pull
git checkout -b dev/integrante-1        # o dev/integrante-2
# ... cambios + tests ...
python manage.py test
git add . && git commit -m "feat(biblioteca): préstamos con límite de 5 y multas"
git push -u origin dev/integrante-1
# En GitHub: Pull Request dev/integrante-1 -> main
```

## Convención de commits
`feat(biblioteca): ...` · `feat(tienda): ...` · `fix(...): ...` · `docs: ...` · `test: ...`

## Code review
- Cada PR necesita **1 aprobación del otro integrante** (no del autor).
- El revisor usa el checklist de la plantilla de PR y deja comentarios en las líneas del código.
- El CI (GitHub Actions) debe estar en verde.
- Antes del merge: `git merge main` en la rama y resolver los conflictos localmente.
