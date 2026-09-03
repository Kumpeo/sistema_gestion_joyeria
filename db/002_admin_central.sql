-- Sistema Cotizador de Joyas — Fase "Admin central"
-- Agrega una cuenta separada, por encima de las empresas, que crea y
-- administra las cuentas de cada artesano (empresa). Correr en Supabase
-- (SQL Editor) una sola vez.

create table administradores_centrales (
    id              uuid primary key default gen_random_uuid(),
    nombre          text not null,
    email           text not null unique,
    password_hash   text not null,
    creado_en       timestamptz not null default now()
);

alter table administradores_centrales enable row level security;

-- Permite desactivar la cuenta de un artesano sin borrar sus datos —
-- login rechazado mientras activo = false.
alter table empresas add column activo boolean not null default true;
