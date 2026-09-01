# Sistema Cotizador de Joyas — Documento de Arquitectura y Desarrollo

## 0. Resumen del encargo

Construir una **plataforma web publicada en internet, 100% gratuita** (sin licencias, sin
suscripciones, sin API de pago), que reemplace la planilla Excel actual de presupuestos,
calculando automáticamente el precio de una joya a partir de: tipo de joya, dimensiones, metal,
piedras, mano de obra, margen e impuestos opcionales. Debe generar la cotización en PDF con imagen
(boceto o generada por IA) y guardar historial de clientes y cotizaciones.

**Requisito clave (actualizado):** la plataforma debe soportar **múltiples empresas/negocios de
joyería**, cada una con su propio catálogo, precios, clientes y cotizaciones, sin que los datos de
una se mezclen con los de otra.

Debe estar diseñada **tipo "lego"**: cada pieza (precios, fórmulas, plantillas, impuestos) se
actualiza sin tocar el resto del sistema.

---

## 1. Qué aprendimos de tu Excel actual (`ppto_joyas.xlsx`)

Esta parte no cambia por el requisito multi-empresa — es la lógica de negocio base que **cada
empresa va a poder ajustar a su manera** dentro de la plataforma.

**Cálculo de gramaje (anillos):**
```
Circunferencia (mm) = Número_anillo + 40 + (Ancho × Alto)
Volumen             = Circunferencia × Ancho × Alto
Gramos              = Volumen × factor_densidad_metal
```
Densidades reales por metal (reemplazan el factor único 0.01553 del Excel original):

| Metal | Factor de densidad |
|---|---|
| Oro Blanco 18k | 0.01480 |
| Oro Amarillo 18k | 0.01480 |
| Plata 925 | 0.01500 |
| Platino | 0.02100 |

**Cálculo de precio final:**
```
Costo materiales = Gramos × Precio_por_gramo_metal
Costo total       = Costo materiales + Piedras + Mano de obra
Precio con margen = Costo total × (1 + margen%)
Precio final       = Precio con margen × (1 + IVA%) × (1 + impuesto_metales%)
```
IVA y el recargo de metales preciosos son **opcionales por cotización**, igual que definimos antes.
Con multi-empresa, cada negocio define **sus propios** porcentajes de margen, IVA y recargo — no
son valores fijos de la plataforma.

**Forma de pago:** 20% / 40% / 40% por defecto, configurable por empresa.

---

## 2. Decisiones de arquitectura (y por qué)

| Decisión | Elegido | Por qué |
|---|---|---|
| Dónde vive el sistema | **Publicado en internet** | Requisito confirmado. |
| Cómo se usa | **Aplicación web multi-empresa** | Cada empresa entra con su cuenta y ve solo sus propios datos. |
| Cómo se separan los datos entre empresas | **Una sola base de datos compartida, con una columna `empresa_id` en cada tabla** (patrón estándar en plataformas SaaS) | Es la opción que mejor calza con "gratis": administrar una base de datos separada por cada empresa no cabe cómodamente en un plan gratuito (Supabase gratis da un solo proyecto activo). Con `empresa_id`, todas las empresas comparten la misma infraestructura gratuita, y el sistema filtra automáticamente "mostrar solo lo de mi empresa" en cada consulta. |
| Dónde se guardan los datos | **PostgreSQL alojado en Supabase (plan gratuito, "forever free")** | Soporta múltiples empresas y usuarios escribiendo al mismo tiempo sin problema, sin costo. |
| Dónde se aloja el servidor | **Render.com (plan gratuito)** | Python/FastAPI gratis, HTTPS automático, se conecta con GitHub para publicar solo. |
| Control de versiones | **Git + GitHub (gratis)** | Historial de cambios + publicación automática. |
| Cómo entra cada empresa | **Registro propio + login** (cada empresa crea su cuenta, invita a sus usuarios) | Aísla los datos y permite que cualquier joyería nueva se sume sin que tengamos que configurarle nada a mano. |
| Quién mantiene el sistema | Diseñado para alguien **sin experiencia en programación** | Cada empresa administra su propio catálogo desde una pantalla, sin tocar código. |

> **Nota de seguridad, ahora más importante:** con varias empresas compartiendo la misma base de
> datos, es crítico que el sistema **nunca** muestre datos de una empresa a otra. Cada consulta a
> la base de datos debe filtrar siempre por `empresa_id`, y esto se prueba explícitamente antes de
> publicar (ver Fase 3).

> **Nota sobre el plan gratuito de Render:** si el sistema no recibe visitas por un rato, "se
> duerme" y la primera visita después demora 30-60 segundos en cargar. No debería ser un problema
> para uso normal; existe un plan pagado (~USD 7/mes) para evitarlo si algún día molesta.

> **Nota sobre el plan gratuito de Supabase:** el proyecto se pausa si pasa **una semana entera sin
> ninguna actividad**. Se reactiva solo con la primera visita (demora un poco más esa vez). Para una
> plataforma con empresas usándola regularmente esto no debería pasar nunca, pero es bueno saberlo
> si el proyecto queda de prueba sin uso por mucho tiempo.

---

## 3. Stack tecnológico (100% gratuito y de código abierto)

| Capa | Herramienta | Costo | Rol |
|---|---|---|---|
| Lenguaje principal | **Python 3** | Gratis | Motor de cálculo, backend, generación de PDF |
| Servidor web / API | **FastAPI** | Gratis | Expone el motor de cálculo a la interfaz web |
| Interfaz de usuario | **HTML + CSS + JavaScript** (servido por FastAPI) | Gratis | Formularios de cotización, catálogo, clientes, panel de empresa |
| Base de datos | **PostgreSQL** (vía `SQLAlchemy`), alojada en **Supabase** | Gratis | Datos de todas las empresas, separados por `empresa_id` |
| Autenticación multi-empresa | **FastAPI + passlib + JWT** (usuario/contraseña, cada usuario asociado a una empresa) | Gratis | Registro de empresa nueva, login, aislamiento de datos |
| Hosting del servidor | **Render.com (plan gratuito)** | Gratis | Publica la plataforma en internet, con HTTPS automático |
| Control de versiones | **Git + GitHub (repositorio privado, gratis)** | Gratis | Historial de cambios + publicación automática |
| Generación de PDF | **WeasyPrint** o **ReportLab** | Gratis | Cotización final, con logo propio de cada empresa |
| Imagen del diseño (boceto) | Subida de archivo simple | Gratis | Guardar foto/boceto del cliente |
| Imagen del diseño (IA) | **Stable Diffusion local** vía **ComfyUI** o **Automatic1111** | Gratis | Imagen conceptual generada desde una descripción |
| Entorno de desarrollo | **VS Code** + **Git** | Gratis | Editar y versionar el sistema |

> Nota sobre la imagen IA: sigue generándose en un computador local con GPU (Render gratis no tiene
> GPU); solo la imagen final se sube a la plataforma. Sin cambios respecto a la versión anterior.

---

## 4. Arquitectura "tipo lego": los módulos

```
sistema-cotizador-joyas/
│
├── .github/workflows/            ← 🧩 PIEZA 0: publicación automática (CI/CD)
│   └── deploy.yml
│
├── plantillas_por_defecto/       ← 🧩 PIEZA 1: valores iniciales al registrar una empresa nueva
│   ├── metales.json               (una empresa nueva parte con estos metales/precios, y luego
│   ├── tipos_joya.json             los edita a su gusto desde su propio panel)
│   ├── impuestos.json
│   ├── forma_pago.json
│   └── plantilla_pdf.html
│
├── motor_calculo/                 ← 🧩 PIEZA 2: la lógica de precios (sin cambios, ya no sabe
│   ├── formulas_joyas.py            ni le importa de qué empresa son los números que recibe —
│   ├── calculadora.py               por eso no tuvo que tocarse para soportar multi-empresa)
│   └── tests/
│
├── empresas/                      ← 🧩 PIEZA 3 (nueva): registro y datos de cada empresa
│   └── modelos.py                  (nombre, rut, logo, plan, fecha de alta)
│
├── autenticacion/                 ← 🧩 PIEZA 4: login + asociación usuario→empresa
│   └── modelos.py                  (cada usuario pertenece a una empresa y tiene un rol)
│
├── catalogo/                      ← 🧩 PIEZA 5: metales, piedras, tipos de joya — por empresa
│   └── modelos.py
│
├── clientes_cotizaciones/         ← 🧩 PIEZA 6: historial — por empresa
│   └── modelos.py
│
├── generador_imagen/              ← 🧩 PIEZA 7 (reemplazable/opcional): boceto o IA
│   ├── subir_boceto.py
│   └── generar_ia.py
│
├── generador_pdf/                  ← 🧩 PIEZA 8: plantilla con logo/datos de cada empresa
│   └── exportar.py
│
├── interfaz_web/                   ← 🧩 PIEZA 9: lo único que el usuario ve
│   ├── registro_empresa.html
│   ├── login.html
│   ├── formulario_cotizacion.html
│   ├── panel_catalogo.html
│   └── panel_clientes.html
│
├── base_datos/
│   └── conexion.py                 (PostgreSQL en Supabase, una sola base para todas las empresas)
│
└── app.py                          (arranca todo el sistema)
```

**Lo más importante del diseño multi-empresa:** el **motor de cálculo no supo nunca de empresas**
— siempre recibió números sueltos (densidad, precio por gramo, margen, etc.) sin importar de dónde
vinieran. Por eso, agregar multi-empresa no significó tocar esa pieza para nada: solo se agregaron
piezas nuevas alrededor (`empresas/`, `autenticacion/`) y se le sumó una columna `empresa_id` a las
piezas que ya guardaban datos (`catalogo/`, `clientes_cotizaciones/`). Esa separación de
responsabilidades es exactamente el punto de diseñarlo "tipo lego".

---

## 5. Modelo de datos (multi-empresa)

```
empresas            (id, nombre, rut, logo_url, creado_en)
usuarios             (id, empresa_id, nombre, email, password_hash, rol)  -- rol: admin | vendedor

metales              (id, empresa_id, nombre, densidad, precio_por_gramo, actualizado_en)
piedras              (id, empresa_id, tipo, tamaño, precio, origen)
tipos_joya           (id, empresa_id, nombre, formula_clave)  -- formula_clave sigue apuntando
                                                                  al motor_calculo compartido
impuestos_config     (id, empresa_id, nombre, porcentaje, activo_por_defecto)
forma_pago_config    (id, empresa_id, nombre_cuota, porcentaje, descripcion)

clientes             (id, empresa_id, nombre, telefono, email, direccion, rut)
cotizaciones         (id, empresa_id, cliente_id, fecha, imagen_path, margen_aplicado,
                       impuestos_incluidos, forma_pago, total)
cotizacion_items     (id, cotizacion_id, tipo_joya_id, metal_id, dimensiones_json,
                       gramos_calculados, piedras_ids, mano_obra, subtotal)
```

Todas las tablas —excepto `empresas`— llevan `empresa_id`. Toda consulta desde la aplicación
**siempre** filtra por la empresa del usuario que inició sesión; esto se prueba automáticamente
(pruebas que verifican que la Empresa A jamás pueda leer datos de la Empresa B) antes de publicar
cada cambio.

---

## 6. Motor de cálculo — fórmulas por tipo de joya

Sin cambios respecto a la versión anterior — sigue siendo agnóstico de empresa:

```python
# motor_calculo/formulas_joyas.py

def calcular_gramos_anillo(numero_anillo, ancho_mm, alto_mm, densidad):
    circunferencia = numero_anillo + 40 + (ancho_mm * alto_mm)
    volumen = circunferencia * ancho_mm * alto_mm
    return volumen * densidad

def calcular_gramos_pulsera_collar(largo_mm, ancho_mm, alto_mm, densidad):
    return largo_mm * ancho_mm * alto_mm * densidad

def calcular_servicio_fijo(precio_servicio, **_ignorados):
    return precio_servicio
```

```python
# motor_calculo/calculadora.py

def calcular_precio_final(gramos, precio_gramo_metal, piedras, mano_obra,
                           margen_pct, impuestos):
    costo_materiales = gramos * precio_gramo_metal
    costo_total = costo_materiales + sum(piedras) + mano_obra
    precio_final = costo_total * (1 + margen_pct / 100)
    for impuesto in impuestos:
        if impuesto["incluir"]:
            precio_final *= (1 + impuesto["porcentaje"] / 100)
    return round(precio_final)
```

Cada empresa le pasa **sus propios** valores de densidad, precio por gramo, margen e impuestos —
la función no cambia. Ya está validado contra los casos reales de tu Excel (ver
`motor_calculo/tests/`, 6 pruebas, todas OK).

---

## 7. Módulo de imagen del diseño

Sin cambios de fondo. Cada empresa puede subir boceto o (más adelante) generar imagen con IA;
las imágenes quedan asociadas a `empresa_id` igual que el resto de los datos.

---

## 8. Generador de cotización en PDF

La plantilla (`plantillas_por_defecto/plantilla_pdf.html`) se usa como base al registrar una
empresa nueva, y cada empresa puede reemplazar su **logo y datos de contacto** sin tocar código —
la estructura del documento (desglose, imagen, forma de pago) es compartida entre todas.

---

## 9. Registro y autenticación multi-empresa

- Cualquier joyería puede **crear su cuenta** desde una pantalla de registro (nombre de la empresa,
  RUT, usuario administrador inicial).
- Al registrarse, se copian los `plantillas_por_defecto/*.json` como catálogo inicial de esa
  empresa (que luego edita libremente).
- Cada usuario queda asociado a **una** empresa y a un rol (`admin` puede editar catálogo y
  precios; `vendedor` solo arma cotizaciones).
- El sistema nunca deja ver, editar ni cotizar con datos de otra empresa — se refuerza con pruebas
  automáticas antes de cada publicación.

---

## 10. Plan de implementación por fases

| Fase | Qué se construye | Resultado | Tiempo estimado* |
|---|---|---|---|
| **0. Preparación** | Instalar Python, VS Code, Git; crear cuentas en GitHub, Render y Supabase | Entorno y cuentas listas | 0.5 - 1 día |
| **0.5. Publicación esqueleto** | Subir el proyecto a GitHub, conectar Render, publicar un "hola mundo", conectar Supabase vacío | Confirmar que funciona en internet antes de construir el resto | 1 - 2 días |
| **1. Modelo de datos multi-empresa** | Tablas `empresas`, `usuarios` y catálogo con `empresa_id` en Postgres | Base lista para más de una empresa desde el día 1 | 4 - 6 días |
| **2. Motor de cálculo** ✅ hecho | Fórmulas por tipo de joya + validación contra tu Excel histórico | Cálculo confiable, reutilizable por cualquier empresa | 3 - 4 días |
| **3. Registro y autenticación** | Registro de empresa nueva, login, roles, y pruebas de aislamiento entre empresas | Cada empresa entra a su propio espacio, seguro | 4 - 6 días |
| **4. Interfaz web** | Formulario de cotización + panel de catálogo, ya filtrados por empresa | Cotizar desde cualquier lugar, sin mezclar datos | 5 - 7 días |
| **5. PDF** | Exportar cotización con logo/datos de cada empresa | Documento entregable al cliente | 2 - 3 días |
| **6. Clientes e historial** | Guardar y buscar cotizaciones por cliente/fecha, por empresa | Reemplazo completo del Excel | 2 - 3 días |
| **7. Imagen — boceto** | Subida de foto/boceto a la cotización | Cotización visual | 1 - 2 días |
| **8. Imagen — IA (opcional)** | Generación local de imagen conceptual, subida a la plataforma | Diferenciador para el cliente | 3 - 5 días |
| **9. Futuro** | Módulo de compras, cotización automática de metales vía API, planes de pago distintos por empresa | Sistema creciendo sin rehacer nada | Se estima cuando se defina el alcance |

*\*Días de trabajo efectivo (no calendario), dedicación parcial/moderada. Sin la Fase 8, el sistema
completo y publicado (Fases 0-7) se estima en **22 a 34 días de trabajo** — subió respecto a la
versión de una sola empresa porque el registro/autenticación multi-empresa y el modelo de datos
ahora son más grandes desde el principio. En calendario (pocas horas por semana), esto es
aproximadamente **9 a 14 semanas**.*

> Vale la pena notar: construir multi-empresa **desde el principio** (como estamos haciendo ahora)
> termina siendo más eficiente que haberlo agregado después como plan original contemplaba — evita
> tener que rehacer el modelo de datos y la autenticación una segunda vez.

---

## 11. Costos y mantenimiento

- **Costo de licencias/software: $0.** Los planes gratuitos de Render y Supabase no piden tarjeta
  de crédito para partir.
- **Costo posible más adelante:** si una empresa individual genera mucho tráfico, o si el número
  total de empresas crece mucho, puede convenir subir de plan en Render o Supabase (pago, opcional,
  no obligatorio para operar).
- **Cada empresa administra su propio catálogo** (precios, tipos de joya, impuestos) desde su
  panel — no requiere tocar código ni pedirle nada al desarrollador.
- **Agregar un tipo de joya nuevo a nivel plataforma:** una función nueva en `formulas_joyas.py`,
  disponible para todas las empresas.
- **Respaldo:** Supabase respalda automáticamente la base de datos; el código queda respaldado en
  GitHub.

---

## 12. Control de versiones y publicación (Git + GitHub)

Todo el código vive en un **repositorio de GitHub** (gratis, privado). Beneficios:

1. **Historial de cambios** — se puede volver a una versión anterior si algo sale mal.
2. **Publicación automática** — Render se conecta a GitHub; cada cambio aprobado se publica solo.
3. **Respaldo natural** del código, independiente del computador de desarrollo.

**Flujo de trabajo:**
```
1. Se hace un cambio en el código
2. git add .
3. git commit -m "Descripción del cambio"
4. git push
5. Render detecta el cambio y publica la nueva versión automáticamente
```

---

## 13. Próximo paso

**Estado actual:** motor de cálculo (Fase 2) completo y validado. Proyecto reestructurado para
multi-empresa: `config/` pasó a ser `plantillas_por_defecto/` (valores iniciales al registrar una
empresa), y se agregaron las carpetas `empresas/`, `catalogo/` y `clientes_cotizaciones/` con
modelos de datos que incluyen `empresa_id`. Repositorio Git local actualizado con estos cambios.

**Lo que sigue:** subir el repositorio a GitHub (si no lo has hecho aún), y partir con la
**Fase 0.5** (publicación esqueleto) seguida de la **Fase 1** (modelo de datos multi-empresa en
Supabase) — ahí es donde el aislamiento entre empresas se vuelve real, no solo diseño en el papel.
