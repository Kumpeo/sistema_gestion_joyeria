-- Sistema Cotizador de Joyas — Maestros de Proveedores y Materiales
-- Dos módulos independientes entre sí y del catálogo de Metales/Tipos de joya:
-- Proveedores es un directorio de contactos; Materiales es un listado de
-- insumos con costo, que opcionalmente indica qué proveedor lo provee.
-- Ninguno de los dos se conecta todavía al cálculo de cotización. Correr en
-- Supabase (SQL Editor) una sola vez.

create table proveedores (
    id              uuid primary key default gen_random_uuid(),
    empresa_id      uuid not null references empresas(id) on delete cascade,
    nombre          text not null,
    rut             text,
    telefono        text,
    email           text,
    direccion       text,
    notas           text,
    creado_en       timestamptz not null default now()
);

create index idx_proveedores_empresa on proveedores(empresa_id);

create table materiales (
    id              uuid primary key default gen_random_uuid(),
    empresa_id      uuid not null references empresas(id) on delete cascade,
    nombre          text not null,
    descripcion     text,
    unidad_medida   text,
    costo_unitario  numeric(12, 2),
    proveedor_id    uuid references proveedores(id) on delete set null,
    notas           text,
    creado_en       timestamptz not null default now()
);

create index idx_materiales_empresa on materiales(empresa_id);

alter table proveedores enable row level security;
alter table materiales enable row level security;
