# GastroERP

ERP/POS gastronómico. Ver especificación funcional y de arquitectura en
`docs/` (`01_PRODUCT_REQUIREMENTS.md`, `02_ARCHITECTURE.md`,
`03_DATABASE.md`, `04_MODULE_01_SPEC.md`).

Estado actual: **Fase 1 (arquitectura ejecutable) validada.** Módulo 01
(CORE) en desarrollo — entidades `companies` y `locations` con modelo,
migración y test de humo listos; el resto de las entidades del Módulo 01
(usuarios, roles, categorías, productos, mesas, estaciones, medios de pago)
se agregan en los siguientes incrementos.

## Setup local (Windows, sin Docker — igual que VANTIS)

### 1. Base de datos

Usa la misma instancia de PostgreSQL 17 que ya tienes corriendo para VANTIS,
con una base de datos **nueva y separada** llamada `gastroerp`:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe" start -D "C:\Program Files\PostgreSQL\17\data"
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -c "CREATE DATABASE gastroerp;"
```

### 2. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

copy .env.example .env
# Editar .env: completar DATABASE_URL con tu password real de postgres
# y JWT_SECRET_KEY con una clave aleatoria.

alembic upgrade head
uvicorn gastroerp.main:gastroerp --reload
```

Verificar que quedó arriba:

- http://localhost:8000/api/v1/health → `{"status": "ok", ...}`
- http://localhost:8000/api/v1/health/db → confirma conexión real a PostgreSQL
- http://localhost:8000/docs → documentación interactiva de la API

### 3. Tests

```powershell
cd backend
pytest -v
```

## Estructura del proyecto

```
backend/gastroerp/
  domain/          # Entidades y reglas de negocio puras
  application/      # Casos de uso (orquestan domain, sin saber de FastAPI/SQL)
  infrastructure/    # SQLAlchemy, seguridad, integraciones externas
  api/v1/            # Endpoints FastAPI (traducen HTTP <-> casos de uso)
  core/              # Configuración transversal
backend/alembic/     # Migraciones de base de datos
backend/tests/        # domain/ application/ api/ — un tipo de test por capa
frontend/             # (pendiente, Fase 4)
```

Ver `docs/02_ARCHITECTURE.md` para el razonamiento detrás de cada decisión
de esta estructura.

## Convención de nombres (igual que VANTIS)

La instancia de FastAPI se llama `gastroerp`, no `app`. Comando de arranque:
`uvicorn gastroerp.main:gastroerp --reload`.
