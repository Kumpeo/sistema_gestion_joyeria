-- Sistema Cotizador de Joyas — Módulo de Ventas
-- Registra la venta real: puede originarse en un producto del stock, en una
-- cotización (sin pasar antes por stock), o quedar suelta (solo con
-- descripción). Cierra el ciclo cotizar -> (stock) -> vender -> cobrar, que
-- hasta ahora terminaba en la cotización sin dejar ningún registro de venta
-- ni de cobro real.
--
-- Medio de pago: si es Redcompra (tarjeta), el pago queda registrado en un
-- solo movimiento, con el código de transacción de la Redcompra — no se
-- emite ningún PDF ni comprobante, según decisión explícita de Jorge. Si es
-- efectivo/transferencia/otro, se arma un plan de cuotas (venta_cuotas) y
-- cada una se va marcando pagada por separado — eso permite avisar cuáles
-- cuotas están vencidas sin pagar.
--
-- Correr en Supabase (SQL Editor) una sola vez.

create table ventas (
    id                  uuid primary key default gen_random_uuid(),
    empresa_id          uuid not null references empresas(id) on delete cascade,
    cliente_id          uuid references clientes(id) on delete set null,
    producto_id         uuid references productos(id) on delete set null,
    cotizacion_id       uuid references cotizaciones(id) on delete set null,
    descripcion         text,
    total               numeric(12, 2) not null,
    medio_pago          text not null check (medio_pago in ('redcompra', 'efectivo', 'transferencia', 'otro')),
    estado_pago         text not null default 'pendiente' check (estado_pago in ('pendiente', 'pagada')),
    codigo_transaccion  text,
    fecha               timestamptz not null default now(),
    creado_en           timestamptz not null default now()
);

create index idx_ventas_empresa on ventas(empresa_id);
create index idx_ventas_cliente on ventas(cliente_id);
create index idx_ventas_producto on ventas(producto_id);

-- Plan de cuotas de una venta en efectivo/transferencia/otro (no aplica a
-- Redcompra, que se paga en un solo movimiento al momento de la venta).
create table venta_cuotas (
    id                  uuid primary key default gen_random_uuid(),
    venta_id            uuid not null references ventas(id) on delete cascade,
    numero              integer not null,
    monto               numeric(12, 2) not null,
    fecha_vencimiento   date,
    pagada              boolean not null default false,
    fecha_pago          timestamptz
);

create index idx_venta_cuotas_venta on venta_cuotas(venta_id);

alter table ventas enable row level security;
alter table venta_cuotas enable row level security;
