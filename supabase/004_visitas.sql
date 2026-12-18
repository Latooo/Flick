-- Flick: medición propia de la web (visitas, vistas de producto y clics a WhatsApp).
-- Idempotente: se puede correr varias veces. Requiere schema.sql (usa public.is_admin()).
--
-- La web (medir.js) inserta una fila por evento con la clave pública. Sin cookies, sin IP y
-- sin nada que identifique a la persona. Cualquiera puede INSERTAR; solo los admins leen y borran.
-- Como la tabla queda abierta a inserciones, cada columna tiene formato y largo cerrados,
-- y el cliente no puede escribir ni el id ni la fecha.

create table if not exists public.visitas (
  id        bigint generated always as identity primary key,
  creado    timestamptz not null default now(),
  tipo      text not null check (tipo in ('pagina', 'producto', 'whatsapp')),
  pagina    text not null check (pagina ~ '^/[a-z0-9/_-]{0,79}$'),          -- solo la ruta, sin dominio ni parámetros
  producto  text null check (producto ~ '^[a-z0-9-]{1,60}$'),               -- id del producto, si aplica
  origen    text not null check (origen in ('directo', 'google', 'bing', 'instagram', 'tiktok', 'facebook', 'whatsapp',
                                            'chatgpt', 'perplexity', 'claude', 'copilot', 'gemini', 'otro')),
  sitio     text null check (sitio ~ '^[a-z0-9.-]{1,80}$'),                 -- solo el nombre del sitio de origen
  ref       text null check (ref ~ '^[a-z0-9_-]{1,40}$'),                   -- ?ref= o ?utm_source= del enlace
  sesion    text null check (sesion ~ '^[a-z0-9]{8,16}$'),                  -- código al azar de la pestaña; no identifica a nadie
  movil     boolean null
);

create index if not exists visitas_creado_idx on public.visitas (creado);

-- ---------- vistas para el panel (conteos ya agrupados, en hora de Bogotá) ----------

drop view if exists public.visitas_dia_origen;
drop view if exists public.visitas_dia_producto;

-- Visitas (sesiones distintas) por día y origen. Cada sesión cuenta una sola vez por día,
-- con el origen, el ref y el tipo de pantalla de su primer registro de ese día.
create view public.visitas_dia_origen
with (security_invoker = true) as
with primera as (
  select distinct on ((creado at time zone 'America/Bogota')::date, coalesce(sesion, id::text))
    (creado at time zone 'America/Bogota')::date as dia,
    origen,
    ref,
    coalesce(movil, false) as movil
  from public.visitas
  order by (creado at time zone 'America/Bogota')::date, coalesce(sesion, id::text), creado, id
)
select dia, origen, ref, movil, count(*)::int as visitas
from primera
group by 1, 2, 3, 4;

-- Por día y producto: cuántas visitas lo vieron y cuántas tocaron WhatsApp.
-- producto null = el botón general de WhatsApp (sin producto).
create view public.visitas_dia_producto
with (security_invoker = true) as
select
  (creado at time zone 'America/Bogota')::date as dia,
  producto,
  (count(distinct coalesce(sesion, id::text)) filter (where tipo = 'producto'))::int as vistas,
  (count(distinct coalesce(sesion, id::text)) filter (where tipo = 'whatsapp'))::int as whatsapp
from public.visitas
where tipo in ('producto', 'whatsapp')
group by 1, 2;

-- ---------- RLS ----------

alter table public.visitas enable row level security;

drop policy if exists "visitas_insertar" on public.visitas;
create policy "visitas_insertar" on public.visitas
  for insert to anon, authenticated
  with check (true);

drop policy if exists "visitas_leer_admin" on public.visitas;
create policy "visitas_leer_admin" on public.visitas
  for select to authenticated
  using (public.is_admin());

drop policy if exists "visitas_borrar_admin" on public.visitas;
create policy "visitas_borrar_admin" on public.visitas
  for delete to authenticated
  using (public.is_admin());

-- ---------- GRANTs ----------
-- Insertar: solo estas columnas (id y creado los pone la base). Leer y borrar: authenticated, y el RLS deja solo a los admins.

revoke all on public.visitas from anon, authenticated;
revoke all on public.visitas_dia_origen, public.visitas_dia_producto from anon;

grant insert (tipo, pagina, producto, origen, sitio, ref, sesion, movil) on public.visitas to anon, authenticated;
grant select, delete on public.visitas to authenticated;
grant select on public.visitas_dia_origen, public.visitas_dia_producto to authenticated;
