# Seguridad: cambios y configuración

## Variables de entorno nuevas en Render (antes de desplegar esta rama)
| Variable | Para qué | Valor |
|---|---|---|
| `JWT_SECRET_KEY` | Firma de sesiones | Ya existe. **Mínimo 32 caracteres aleatorios** (si es más corta, la app rechaza iniciar sesión). Cambiarla cierra todas las sesiones. |
| `BOOTSTRAP_TOKEN` | Habilita `POST /admin-central/bootstrap` (header `X-Bootstrap-Token`) | Solo si necesitas crear el primer admin central. Mínimo 24 caracteres. Si no existe, el endpoint responde 404. Bórrala después de usarla. |
| `APP_URL` | Base de los enlaces de recuperación de contraseña | Ej. `https://tu-app.onrender.com` |
| `ENTORNO` | `desarrollo` activa `/docs`; cualquier otro valor (o ninguno) los oculta | No definir en producción |

## Qué cambió
- `/admin-central/bootstrap` ya no es público.
- Todo texto de usuarios se escapa antes de dibujarse en `static/index.html` (XSS).
- Límite de intentos en login de empresa y de admin central (8 fallos / 10 min por cuenta+IP, 30 por IP).
- Recuperación de contraseña: enlace de un solo uso (30 min). Ya no se envía ni se cambia la contraseña por correo.
- Sesión: 12 horas (antes 7 días); cada petición revalida usuario y empresa activa en la BD.
- Rol `admin` obligatorio para editar el catálogo y borrar ventas.
- Subidas: máximo 5 MB y validación real del contenido con Pillow.
- PDF: textos escapados.
- Ventas: el stock se reserva antes de guardar la venta y se devuelve si falla.
- Cotas numéricas en las entradas de cotización.
- `/db-check` no revela detalles; `/docs` y `/openapi.json` ocultos; cabeceras de seguridad (CSP, HSTS, etc.).
- Dependencias actualizadas (`python-jose` reemplazado por `PyJWT`); CI con pruebas.

## Pendiente (requiere decisión)
- El token de sesión sigue en `localStorage`; moverlo a cookie HttpOnly exige cambios mayores.
- Supabase Free no tiene respaldos: programar un `pg_dump` periódico.
- Los precios siguen calculándose con `float`; migrar a `Decimal`.
- La CSP mantiene `'unsafe-inline'` porque la interfaz usa scripts y `onclick` en línea.

## Respaldos (workflow `mantenimiento.yml`)
Supabase Free no respalda. Este workflow mantiene activa la base (cada 3 días) y guarda un respaldo cifrado cada domingo (60 días de retención).
Secretos a crear en GitHub (Settings > Secrets and variables > Actions): `DATABASE_URL` (Session pooler de Supabase) y `BACKUP_PASSPHRASE` (frase larga; guárdala fuera de GitHub). Prueba una restauración al menos una vez.

## Cálculo de precios
El motor usa `Decimal` y redondea .5 hacia arriba; la última cuota de la forma de pago absorbe el redondeo para que la suma calce exacto.
Se corrigió que los servicios de precio fijo (arreglos, limpieza) se multiplicaban por el precio por gramo del metal elegido.
