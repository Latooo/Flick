/* Medición propia de Flick: visitas, vistas de producto y clics a WhatsApp.
   Sin cookies, sin IP y sin servicios de terceros: manda una fila corta a la tabla
   "visitas" de Supabase (supabase/004_visitas.sql), que solo se puede leer desde el panel.

   Qué manda:
     pagina    al abrir una página
     producto  al ver un producto (su página, o su ventana en el catálogo)
     whatsapp  al tocar un enlace de WhatsApp (con el producto, si el enlace lo trae en data-producto)

   No cuenta: robots, vistas previas ni pruebas locales (solo flickbga.com), ni el navegador
   donde se inició sesión en el panel. Si algo falla, no se nota: nunca frena la página. */
(function () {
  'use strict';

  var DESTINO = 'https://nisegpuyvfujzrcjlhtw.supabase.co/rest/v1/visitas';
  var CLAVE = 'sb_publishable_ULilyHHntqtHTcrihvy_Pw_8ylQBEC_';   // clave pública, la misma de app.js
  var SITIOS = ['flickbga.com', 'www.flickbga.com'];
  var ROBOTS = /bot|crawl|spider|slurp|headless|lighthouse|pagespeed|facebookexternalhit/i;

  function activo() {
    try {
      if (SITIOS.indexOf(location.hostname) === -1) return false;
      if (navigator.webdriver) return false;
      if (ROBOTS.test(navigator.userAgent || '')) return false;
      if (localStorage.getItem('flick_no_medir') === '1') return false;   // lo pone el panel al iniciar sesión
    } catch (e) { /* sin localStorage se sigue contando */ }
    return true;
  }

  // De dónde llegó la persona. El orden importa: gemini.google.com antes que google.
  var REGLAS = [
    ['gemini', /(^|\.)gemini\.google\.com$/],
    ['chatgpt', /(^|\.)(chatgpt\.com|openai\.com)$/],
    ['perplexity', /(^|\.)perplexity\.ai$/],
    ['claude', /(^|\.)(claude\.ai|anthropic\.com)$/],
    ['copilot', /(^|\.)copilot\.microsoft\.com$/],
    ['google', /(^|\.)google\.(com|[a-z]{2,3})(\.[a-z]{2})?$|^com\.google\.android\.googlequicksearchbox$/],
    ['bing', /(^|\.)bing\.com$/],
    ['instagram', /(^|\.)instagram\.com$|^com\.instagram\./],
    ['tiktok', /(^|\.)tiktok\.com$|^com\.zhiliaoapp\.|^com\.ss\.android\.ugc\./],
    ['facebook', /(^|\.)(facebook\.com|fb\.com|fb\.me|messenger\.com)$|^com\.facebook\./],
    ['whatsapp', /(^|\.)(whatsapp\.com|wa\.me)$|^com\.whatsapp/]
  ];

  function limpiar(texto, patron, largo) {
    var t = String(texto || '').toLowerCase().replace(patron, '').slice(0, largo);
    return t || null;
  }

  function origenDe(referente) {
    var sitio = null;
    try {
      if (referente) {
        // las apps de Android llegan como android-app://com.paquete/
        var m = /^android-app:\/\/([^/]+)/i.exec(referente);
        sitio = m ? m[1] : new URL(referente).hostname;
      }
    } catch (e) { sitio = null; }
    sitio = limpiar(sitio, /[^a-z0-9.-]/g, 80);
    if (!sitio || SITIOS.indexOf(sitio) !== -1 || /(^|\.)flickcol\.netlify\.app$/.test(sitio)) return { origen: 'directo', sitio: null };
    for (var i = 0; i < REGLAS.length; i++) if (REGLAS[i][1].test(sitio)) return { origen: REGLAS[i][0], sitio: sitio };
    return { origen: 'otro', sitio: sitio };
  }

  function refDe(busqueda) {
    try {
      var p = new URLSearchParams(busqueda);
      return limpiar(p.get('ref') || p.get('utm_source'), /[^a-z0-9_-]/g, 40);
    } catch (e) { return null; }
  }

  // La sesión vive lo que viva la pestaña: guarda con qué origen llegó, para que al pasar
  // de una página a otra dentro del sitio no se pierda.
  function sesion() {
    var nueva = origenDe(document.referrer);
    nueva.ref = refDe(location.search);
    nueva.id = null;
    try {
      var guardada = JSON.parse(sessionStorage.getItem('flick_sesion') || 'null');
      if (guardada && /^[a-z0-9]{8,16}$/.test(guardada.id)) return guardada;
      nueva.id = (Math.random().toString(36) + Math.random().toString(36)).replace(/[^a-z0-9]/g, '').slice(2, 14);
      sessionStorage.setItem('flick_sesion', JSON.stringify(nueva));
    } catch (e) { /* sin sessionStorage: se cuenta cada evento por separado */ }
    return nueva;
  }

  function ruta() {
    var r = location.pathname.toLowerCase().replace(/index\.html$/, '');
    return /^\/[a-z0-9\/_-]{0,79}$/.test(r) ? r : '/otra';
  }

  var contar = activo();
  var S = contar ? sesion() : null;
  var enviados = {};   // en una misma carga de página, cada cosa se manda una vez

  function medir(tipo, producto) {
    if (!contar) return;
    try {
      var id = limpiar(producto, /[^a-z0-9-]/g, 60);
      var llave = tipo + '|' + (id || '');
      if (enviados[llave]) return;
      enviados[llave] = true;
      fetch(DESTINO, {
        method: 'POST',
        keepalive: true,   // para que el clic a WhatsApp alcance a salir aunque se cambie de página
        headers: { apikey: CLAVE, 'Content-Type': 'application/json', Prefer: 'return=minimal' },
        body: JSON.stringify({
          tipo: tipo, pagina: ruta(), producto: id, origen: S.origen, sitio: S.sitio, ref: S.ref, sesion: S.id,
          movil: window.matchMedia ? window.matchMedia('(max-width: 767px)').matches : null
        })
      }).catch(function () {});
    } catch (e) { /* medir nunca rompe la página */ }
  }

  // app.js avisa por aquí cuando se abre la ventana de un producto
  window.flickMedir = medir;

  var enProducto = /^\/producto\/([a-z0-9-]+)\/?$/.exec(ruta());
  if (enProducto) medir('producto', enProducto[1]);
  else medir('pagina');

  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest ? e.target.closest('a[href*="wa.me/"]') : null;
    if (!a) return;
    medir('whatsapp', a.getAttribute('data-producto') || (enProducto ? enProducto[1] : null));
  }, true);
})();
