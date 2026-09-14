-- Sistema Cotizador de Joyas — Maestro de Productos terminados (stock)
-- Un producto es una pieza terminada que el joyero decide mantener en stock,
-- en vez de (o antes de) entregarla directo a un cliente por medio de una
-- cotización. Puede nacer de una cotización ya calculada (botón "Enviar a
-- stock", que copia su costo y precio sugerido como punto de partida) o
-- cargarse a mano. Es independiente del cálculo de cotización: no lo
-- modifica ni lo bloquea, igual que Proveedores/Materiales. Correr en
-- Supabase (SQL Editor) una sola vez.

create table productos (
    id                      uuid primary key default gen_random_uuid(),
    empresa_id              uuid not null references empresas(id) on delete cascade,
    nombre                  text not null,
    descripcion             text,
    codigo                  text,
    costo                   numeric(12, 2),
    precio_venta            numeric(12, 2),
    stock                   integer not null default 1,
    estado                  text not null default 'en_stock' check (estado in ('en_stock', 'vendido')),
    cotizacion_origen_id    uuid references cotizaciones(id) on delete set null,
    creado_en               timestamptz not null default now()
);

create index idx_productos_empresa on productos(empresa_id);

alter table productos enable row level security;

-- Nota: el logo de la empresa (item nuevo del mismo pedido de Jorge) NO
-- necesita migración — usa la columna `empresas.logo_url`, que ya existía
-- desde la Fase 1 (001_modelo_multiempresa.sql) sin usarse hasta ahora.
