-- Sistema Cotizador de Joyas — Cotización con múltiples metales, piedras y
-- cadenas, más descripción y código serial. Reemplaza el modelo de
-- "un solo ítem por cotización" (cotizacion_items) por tres tablas de
-- detalle, una por concepto, para poder diferenciarlos en el PDF y en el
-- cálculo. Correr en Supabase (SQL Editor) una sola vez.

-- 1) Cotizaciones: el tipo de joya pasa a ser un dato de la cotización
--    completa (antes vivía en cotizacion_items), más descripción y código.
alter table cotizaciones add column tipo_joya_id uuid references tipos_joya(id);
alter table cotizaciones add column descripcion text;
alter table cotizaciones add column codigo text;
alter table cotizaciones add column mano_obra numeric;

-- 2) Tablas de detalle, una fila por metal / piedra / cadena agregada a la
--    cotización. `dimensiones_json` y `gramos` solo aplican a metales (se
--    calculan con la misma fórmula del tipo de joya, una vez por metal).
create table cotizacion_metales (
    id                  uuid primary key default gen_random_uuid(),
    cotizacion_id       uuid not null references cotizaciones(id) on delete cascade,
    metal_id            uuid references metales(id),
    dimensiones_json    jsonb,
    gramos              numeric,
    costo               numeric not null
);
create index idx_cotizacion_metales_cotizacion on cotizacion_metales(cotizacion_id);

create table cotizacion_piedras (
    id                  uuid primary key default gen_random_uuid(),
    cotizacion_id       uuid not null references cotizaciones(id) on delete cascade,
    descripcion         text not null,
    costo               numeric not null
);
create index idx_cotizacion_piedras_cotizacion on cotizacion_piedras(cotizacion_id);

create table cotizacion_cadenas (
    id                  uuid primary key default gen_random_uuid(),
    cotizacion_id       uuid not null references cotizaciones(id) on delete cascade,
    descripcion         text not null,
    costo               numeric not null
);
create index idx_cotizacion_cadenas_cotizacion on cotizacion_cadenas(cotizacion_id);

-- 3) Migrar las cotizaciones ya guardadas (modelo viejo: un solo metal por
--    cotización, en cotizacion_items) al modelo nuevo, para no perder el
--    historial. El costo del metal no estaba guardado directo — se
--    reconstruye multiplicando los gramos por el precio/gramo del metal.
insert into cotizacion_metales (cotizacion_id, metal_id, dimensiones_json, gramos, costo)
select ci.cotizacion_id, ci.metal_id, ci.dimensiones_json, ci.gramos_calculados,
       round(ci.gramos_calculados * m.precio_por_gramo)
from cotizacion_items ci
join metales m on m.id = ci.metal_id;

update cotizaciones c
set tipo_joya_id = ci.tipo_joya_id,
    mano_obra = ci.mano_obra
from cotizacion_items ci
where ci.cotizacion_id = c.id and c.tipo_joya_id is null;

-- 4) Código correlativo para las cotizaciones ya guardadas, que no lo
--    tenían (a partir de acá, el backend genera uno automático por
--    empresa al guardar una cotización nueva).
with numeradas as (
    select id, empresa_id, row_number() over (partition by empresa_id order by fecha) as n
    from cotizaciones
    where codigo is null
)
update cotizaciones c
set codigo = 'COT-' || lpad(numeradas.n::text, 4, '0')
from numeradas
where numeradas.id = c.id;

-- Un código no se repite dentro de la misma empresa (sí puede repetirse
-- entre empresas distintas).
create unique index idx_cotizaciones_codigo_empresa on cotizaciones(empresa_id, codigo);

-- 5) Orden real de las cuotas de forma de pago — hasta ahora se mostraban
--    ordenadas por porcentaje descendente, lo que a veces desordenaba
--    "Primer/Segundo/Tercer pago" cuando dos cuotas compartían porcentaje.
alter table forma_pago_config add column orden integer;
update forma_pago_config f
set orden = sub.rn
from (
    select id, row_number() over (partition by empresa_id order by porcentaje desc) as rn
    from forma_pago_config
) sub
where f.id = sub.id;

-- Nota: `cotizacion_items` queda en la base sin usarse desde ahora (no se
-- borra, por si hiciera falta revisar el historial viejo tal cual estaba).

alter table cotizacion_metales enable row level security;
alter table cotizacion_piedras enable row level security;
alter table cotizacion_cadenas enable row level security;
