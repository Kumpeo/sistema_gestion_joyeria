# Sistema Cotizador de Joyas

Plataforma web para cotizar, vender y administrar joyas. Calcula el precio a partir del metal, las
dimensiones, las piedras, la mano de obra, el margen y los impuestos (opcionales en cada cotización),
y guarda clientes, cotizaciones, productos en stock y ventas. Cada negocio (artesano) tiene su propia
cuenta y sus datos nunca se mezclan con los de otro.

Funciona en la web, sin instalar nada, y su arquitectura usa solo herramientas gratuitas.

## Qué hace

- **Cotizar:** peso del metal por fórmula (anillos, pulseras, collares) o pesado directo, más piedras,
  cadenas, mano de obra, margen e impuestos (IVA 19 %, impuesto a metales preciosos 15 %). Moneda: CLP.
- **PDF de la cotización** con logo del negocio e imagen del diseño (boceto o foto).
- **Clientes, proveedores, materiales y productos** con control de stock.
- **Ventas** con cobro en cuotas o por Redcompra, y aviso de cuotas vencidas.
- **Catálogo editable** (metales y precios, tipos de joya, impuestos, forma de pago) sin tocar código.
- **Varios negocios** en la misma plataforma, creados por un administrador central.

## Tecnología (todo gratuito)

| Pieza | Herramienta |
|---|---|
| Servidor | Python 3.11 + FastAPI |
| Base de datos | PostgreSQL en Supabase (plan Free) |
| Publicación | Render (plan Free) |
| Imágenes | Supabase Storage (bucket privado) |
| Correos | Resend |
| PDF | ReportLab |

Limitaciones del plan gratuito: Render apaga la app tras ~15 min sin uso (la primera visita tarda
~1 minuto) y Supabase Free no hace respaldos (ver «Respaldos»).

## Estructura

```
app.py                 Punto de entrada: monta las rutas y las cabeceras de seguridad
auth/                  Login, sesión en cookie, recuperación de contraseña, límite de intentos
admin_central/         Cuenta de administrador de la plataforma y alta de artesanos
catalogo/              Metales, tipos de joya, impuestos, forma de pago y cotizaciones
clientes/ proveedores/ materiales/ productos/ ventas/ empresa/   Módulos de negocio
motor_calculo/         Cálculo de precios (independiente del resto, con Decimal)
pdf/                   Generador del PDF de cotización
correo/ almacenamiento/  Envío de correos y subida de imágenes
base_datos/conexion.py Acceso a la base de datos (SQL parametrizado, filtrado por empresa)
db/                    Scripts SQL numerados para crear/actualizar tablas en Supabase
config/                Valores iniciales de metales, impuestos, tipos de joya y forma de pago
static/index.html      Interfaz web
tests/                 Pruebas automáticas
.github/workflows/     CI (pruebas) y mantenimiento (respaldos)
```

## Configuración en Render (variables de entorno)

| Variable | Para qué |
|---|---|
| `DATABASE_URL` | Conexión a la base de datos de Supabase |
| `SUPABASE_URL`, `SUPABASE_SECRET_KEY` | Almacenamiento de imágenes |
| `JWT_SECRET_KEY` | Firma de sesiones. **Mínimo 32 caracteres aleatorios** |
| `RESEND_API_KEY` | Envío de correos de recuperación |
| `APP_URL` | Dirección pública de la app (para los enlaces de los correos) |
| `PYTHON_VERSION` | `3.11.10` |
| `BOOTSTRAP_TOKEN` | *Solo* para crear el primer admin central (mín. 24 caracteres); bórrala después |

Las claves **nunca** se escriben en el código ni se suben a GitHub.

## Primer uso

1. En Supabase (SQL Editor) ejecutar en orden los scripts de `db/`.
2. Crear el primer administrador central con `POST /admin-central/bootstrap` enviando la cabecera
   `X-Bootstrap-Token` con el valor de `BOOTSTRAP_TOKEN`. Luego borrar esa variable.
3. Entrar a `/app/` como admin central y crear la cuenta de cada artesano.
4. Cada artesano entra con su correo y contraseña. Si la olvida, usa «Recuperar contraseña»
   (recibe un enlace de un solo uso, válido 30 minutos).

## Desarrollo local

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pytest httpx
ENTORNO=desarrollo JWT_SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(48))") \
DATABASE_URL=postgresql://... uvicorn app:app --reload
python -m pytest -q          # pruebas
```

Con `ENTORNO=desarrollo` se habilita `/docs` (documentación de la API); en producción está oculta.

## Seguridad

Ver [`SEGURIDAD.md`](./SEGURIDAD.md). En resumen: sesión en cookie HttpOnly, límite de intentos de
login, roles (solo `admin` edita el catálogo), imágenes validadas, textos escapados en pantalla y PDF,
SQL siempre parametrizado y filtrado por empresa, cabeceras de seguridad, y revisión periódica de
dependencias.

## Respaldos

Supabase Free no respalda la base. El workflow `.github/workflows/mantenimiento.yml` la mantiene
activa y guarda un respaldo cifrado cada domingo. Requiere los secretos de GitHub `DATABASE_URL`
(Session pooler de Supabase) y `BACKUP_PASSPHRASE`. Conviene probar una restauración al menos una vez.

## Cómo agregar un tipo de joya

1. Agregar la función de peso en `motor_calculo/formulas_joyas.py` y registrarla en `FORMULAS_DISPONIBLES`.
2. Agregar el tipo en `config/tipos_joya.json` (o desde la pantalla de catálogo).
3. Agregar una prueba en `tests/` o `motor_calculo/tests/`.

## Documentación de diseño

[`sistema_cotizador_joyas.md`](./sistema_cotizador_joyas.md) describe la arquitectura original y el plan
por fases. Parte de ese documento es anterior a los módulos actuales; este README es la referencia vigente.
