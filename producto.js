'use strict';

/* Página de producto (/producto/<id>/). El HTML ya trae todo escrito por
   scripts/generar_sitio.py; este archivo solo agrega:
     - el menú en celular,
     - el cambio de foto al tocar una miniatura,
     - y pone al día precio y disponibilidad con lo que diga el panel en este momento
       (la página se genera una vez al día; el panel manda). */

const SUPABASE_URL = 'https://nisegpuyvfujzrcjlhtw.supabase.co';
const SUPABASE_KEY = 'sb_publishable_ULilyHHntqtHTcrihvy_Pw_8ylQBEC_';  // clave pública, la misma de app.js
const SUPABASE_TIMEOUT_MS = 4000;

const $ = (sel, root = document) => root.querySelector(sel);
const isInt = (v) => Number.isInteger(v);
const money = (n) => '$' + new Intl.NumberFormat('es-CO').format(n);
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ESC[c]);
const hasValue = (v) => v !== null && v !== undefined && String(v).trim() !== '';

/* ---------- menú ---------- */
function setupNavToggle() {
  const btn = $('#navToggle');
  const nav = $('#mainNav');
  if (!btn || !nav) return;
  btn.addEventListener('click', () => {
    const open = nav.classList.toggle('is-open');
    btn.setAttribute('aria-expanded', String(open));
    btn.setAttribute('aria-label', open ? 'Cerrar menú' : 'Abrir menú');
  });
}

/* ---------- fotos ---------- */
// Una miniatura que no existe cae una vez a la foto completa (data-full); si esa también falla, se oculta
// y queda a la vista el recuadro de respaldo.
function failImage(img) {
  if (img.dataset.full && !img.dataset.fellBack) {
    img.dataset.fellBack = '1';
    img.src = img.dataset.full;
    return;
  }
  img.hidden = true;
}

function setupGallery() {
  const gallery = $('.gallery');
  if (!gallery) return;
  gallery.addEventListener('error', (e) => {
    if (e.target.tagName === 'IMG') failImage(e.target);
  }, true);
  gallery.querySelectorAll('img').forEach((img) => {
    if (img.complete && img.naturalWidth === 0) failImage(img);
  });
  gallery.addEventListener('click', (e) => {
    const thumb = e.target.closest('.thumb');
    if (!thumb) return;
    const main = $('#mainMedia img');
    if (!main) return;
    main.hidden = false;
    delete main.dataset.fellBack;
    main.src = thumb.dataset.src;
    gallery.querySelectorAll('.thumb').forEach((t) => t.setAttribute('aria-current', String(t === thumb)));
  });
}

/* ---------- precio y disponibilidad al día ---------- */
// Igual a priceHTML() de app.js.
function priceHTML(d) {
  if (d.mostrar_precios !== true || !isInt(d.precio)) return '';
  if (d.agotado) return `<div class="price price-ultimo"><p class="price-now"><span class="price-label">Último precio</span><strong class="price-val">${money(d.precio)}</strong></p></div>`;
  if (isInt(d.precio_regular) && d.precio_regular > d.precio) {
    const label = hasValue(d.promo_etiqueta) ? `<span class="price-label">${esc(d.promo_etiqueta)}</span>` : '';
    const note = hasValue(d.promo_condicion) ? `<p class="price-cond">${esc(d.promo_condicion)}</p>` : '';
    return `<div class="price price-promo"><p class="price-reg"><span class="price-label">Precio regular</span><s>${money(d.precio_regular)}</s></p><p class="price-now">${label}<strong class="price-val">${money(d.precio)}</strong></p>${note}</div>`;
  }
  return `<div class="price"><p class="price-now"><strong class="price-val">${money(d.precio)}</strong></p></div>`;
}

function applyLive(d) {
  $('#pdpPrecio').innerHTML = priceHTML(d);

  const media = $('#mainMedia');
  media.classList.toggle('is-agotado', d.agotado);
  let ribbon = $('.agotado-ribbon', media);
  if (d.agotado && !ribbon) {
    ribbon = document.createElement('span');
    ribbon.className = 'agotado-ribbon';
    ribbon.textContent = 'Agotado';
    media.appendChild(ribbon);
  } else if (!d.agotado && ribbon) {
    ribbon.remove();
  }

  const estado = $('#pdpEstado');
  estado.hidden = !d.agotado;
  if (d.agotado) estado.textContent = 'Agotado por ahora. Escríbenos y te contamos si lo vamos a traer otra vez.';

  $('#pdpWa').href = d.agotado ? d.wa_vuelve : d.wa_pedir;
  $('#pdpWaTexto').textContent = d.agotado ? 'Preguntar si vuelve' : 'Pedir por WhatsApp';
}

async function refreshFromPanel() {
  const holder = $('#pdpDatos');
  if (!holder) return;
  let d;
  try { d = JSON.parse(holder.textContent); } catch (err) { return; }

  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), SUPABASE_TIMEOUT_MS);
  try {
    const url = `${SUPABASE_URL}/rest/v1/productos?select=agotado,precio,precio_regular&id=eq.${encodeURIComponent(d.id)}`;
    const res = await fetch(url, { headers: { apikey: SUPABASE_KEY }, signal: ctrl.signal });
    if (!res.ok) return;
    const rows = await res.json();
    if (!Array.isArray(rows) || rows.length !== 1) return;   // sin respuesta clara: queda lo que ya está escrito
    const row = rows[0];
    const same = row.agotado === d.agotado
      && (isInt(row.precio) ? row.precio : null) === d.precio
      && (isInt(row.precio_regular) ? row.precio_regular : null) === d.precio_regular;
    if (same) return;
    applyLive({ ...d, agotado: row.agotado === true, precio: row.precio, precio_regular: row.precio_regular });
  } catch (err) {
    /* sin red o sin respuesta a tiempo: la página ya tiene los datos de la última generación */
  } finally {
    clearTimeout(timer);
  }
}

setupNavToggle();
setupGallery();
refreshFromPanel();
