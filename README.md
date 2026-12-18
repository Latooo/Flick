# Flick

**Tienda de periféricos gaming importados en Bucaramanga, Colombia.**

Catálogo en línea: **https://flickbga.com**

## Qué es Flick

Flick es un emprendimiento de Bucaramanga que vende periféricos gaming importados y los entrega en la ciudad y su área metropolitana. Este repositorio contiene el sitio web del catálogo: ahí se ven los productos con fotos reales, sus especificaciones y un botón para pedir por WhatsApp.

## Qué vendemos

| Categoría | Qué hay | Marcas |
|---|---|---|
| Mouses | Inalámbricos ultraligeros para gaming | Attack Shark, VXE, AJAZZ |
| Teclados | Mecánicos | Attack Shark |
| Headsets | Audífonos gaming | Attack Shark, Onikuma |
| Mouse pads | Varios tamaños | HOSWN y básicos XL |

El stock cambia seguido: el catálogo es la fuente actualizada, y los productos vendidos aparecen ahí como agotados.

## Cómo comprar

- Se elige el producto en el catálogo y se pide por WhatsApp desde el botón de cada producto.
- Pago contraentrega; no hay pasarela de pago.
- Entrega a domicilio en Bucaramanga, Girón, Floridablanca y Piedecuesta, o recogida en bodega.
- Envíos al resto de Colombia por Interrapidísimo, con pago al recibir.
- Garantía de 1 mes.

## Quiénes somos

Flick es de dos socios:

- **Juan Rivero** — [@juandariver9](https://github.com/juandariver9)
- **Daniel Latorre** — [@Latooo](https://github.com/Latooo)

## Sobre el sitio

Sitio estático: HTML, CSS y JS sin build. Los productos se leen de Supabase (ver más abajo).

| Archivo | Para qué |
|---|---|
| `index.html` | Estructura de la página. También lleva escritos a mano (no dependen de JS): zonas de entrega, redes, pie, preguntas frecuentes y los datos estructurados del negocio. Las tarjetas del catálogo, entre las marcas `gen:catalogo`, las escribe el generador |
| `styles.css` | Estilos |
| `app.js` | Carga los productos (Supabase, con respaldo a `productos.json`) y arma el catálogo |
| `productos.json` | Datos de la tienda y categorías; respaldo de los productos (la lista `productos` la pone al día el generador) |
| `producto/` | Una página por producto (`/producto/<id>/`). Generadas: no se editan a mano |
| `producto.js` | Menú, galería y precio al día de las páginas de producto |
| `medir.js` | Medición propia: visitas, vistas de producto y clics a WhatsApp (ver "Medición") |
| `img/` | Fotos de producto (1600 × 1600) |
| `img/thumb/` | Miniaturas WebP de las fotos (640 px para las tarjetas, 200 px para tiras y panel) |
| `_headers` | Caché del navegador en Netlify para `img/` y `media/` |
| `media/` | Video de portada |
| `admin/` | Panel de administrador (`/admin/`) |
| `vitrina/` | Vitrina de teclados (`/vitrina/`): muro con lámparas y vista de cerca |
| `img/vitrina/` | Imágenes de la vitrina, hechas con IA a partir de fotos reales (muro y vistas de cerca, WebP) |
| `supabase/` | SQL de la base de datos |
| `scripts/` | Utilidades de Python |
| `.github/workflows/` | Keep-alive de Supabase y generador de páginas del catálogo |
| `robots.txt` | Pide a los buscadores no indexar `/admin/` y les dice dónde está el sitemap |
| `sitemap.xml` | Lista de páginas para buscadores. Lo escribe el generador |

### Lo que hay que mantener igual en dos sitios

Para que la página se lea sin JavaScript (buscadores y asistentes de IA), parte del contenido está escrito directamente en `index.html`. `app.js` lo vuelve a pintar con los datos de `productos.json`, así que **si cambia un dato hay que cambiarlo en los dos lados**:

- **Zonas y costos de entrega:** `sitio.entrega` en `productos.json`, la lista `#deliveryGrid` de `index.html` y la pregunta "¿A dónde entregan…?" de las preguntas frecuentes.
- **Preguntas frecuentes:** la sección `#preguntas` de `index.html` y el bloque `FAQPage` del `<head>` (mismo texto).
- **WhatsApp, redes y ciudad:** `sitio` en `productos.json`, el pie de `index.html` y el bloque `Store` del `<head>`.
- **Horario de entregas:** la pregunta "¿En qué horario atienden?" y `openingHoursSpecification` del bloque `Store`; también el Perfil de Negocio de Google.
- **Opciones de "cómo nos conoció":** el `check` de `origen` en `supabase/003_inventario.sql`, la lista `ORIGENES` de `admin/inventario.js` y el `select` `#uOrigen` de `admin/index.html`.

## Productos y panel de administrador

- **De dónde salen los productos:** de Supabase (tabla `productos`). `productos.json` es el respaldo: si Supabase no responde en 4 segundos, el sitio muestra los productos del JSON. Además, de `productos.json` salen los datos del sitio (`sitio`) y las categorías.
- **El respaldo no se actualiza solo.** Lo que se edite desde el panel no se copia a `productos.json`; si hace falta que el respaldo esté al día, hay que actualizarlo a mano.
- **Panel:** está en `/admin/`. Solo entran las cuentas que estén en `public.admins`; cualquier otra cuenta se rechaza.
- **Agregar un admin:** crear el usuario en Supabase, Authentication → Users, y luego correr en el SQL Editor:

  ```sql
  insert into public.admins (user_id) select id from auth.users where email = 'correo@ejemplo.com';
  ```

- **Fotos subidas desde el panel:** se guardan en Storage en 1600 × 1600 y el panel sube también dos miniaturas (`…-640.jpg` y `…-200.jpg`). Si falta una miniatura, el sitio usa la foto grande.
- **Claves:** el repo solo lleva la clave pública (`sb_publishable_…`). La clave secreta o `service_role` nunca va al repo ni al navegador.

### `supabase/`

| Archivo | Para qué |
|---|---|
| `schema.sql` | Tablas `productos` y `admins`, permisos (RLS y GRANTs) y bucket `productos` de Storage. Se puede correr varias veces. |
| `seed.sql` | Carga inicial de los productos, generada desde `productos.json`. |
| `002_storage_select.sql` | Política para que los admins puedan listar y borrar fotos en Storage. |
| `004_visitas.sql` | Tabla `visitas` de la medición propia y las vistas que lee el panel. Cualquiera inserta; solo los admins leen y borran. Se puede correr varias veces. |

### `scripts/`

| Archivo | Para qué |
|---|---|
| `json_a_seed.py` | Genera `supabase/seed.sql` a partir de `productos.json`. |
| `verificar_supabase.py` | Compara la tabla con `productos.json` y comprueba que la clave pública no pueda escribir. |
| `miniaturas.py` | Genera las miniaturas de `img/*.jpg` en `img/thumb/`. Correrlo cada vez que se agregue o cambie una foto en `img/` (necesita Pillow). |
| `generar_sitio.py` | Lee los productos de Supabase y escribe `producto/<id>/index.html`, las tarjetas de `index.html`, `sitemap.xml` y la lista de `productos.json`. Solo librería estándar. |
| `e2e_panel.py` | Prueba de punta a punta del panel con una cuenta admin (credenciales en variables de entorno `FLICK_TEST_EMAIL` y `FLICK_TEST_PASSWORD`). |

### Vitrina de teclados

`/vitrina/` muestra un muro de pegboard con los teclados. Las imágenes son una demo hecha con IA a partir de las fotos reales, y la página lo avisa y enlaza al catálogo.

- El bloque `vitrina` de `productos.json` define los 6 espacios del muro: qué producto va en cada uno (`null` = Próximamente), su posición (`caja` y `lampara`, en % del muro) y la imagen de cerca.
- La lámpara sale del producto: si está agotado (desde el panel), la lámpara se apaga sola. Al pasar el mouse se prende en azul, o en naranja si está agotado.
- "Ver fotos reales" abre `/#producto=<id>`, que abre el modal de ese producto en el inicio.
- Para cambiar un teclado de espacio o agregar uno nuevo hay que generar de nuevo el muro y su vista de cerca; la posición del espacio se mide sobre el muro.

### Páginas de producto y generador

Para que buscadores y asistentes de IA lean el catálogo sin ejecutar JavaScript, `scripts/generar_sitio.py` escribe HTML estático a partir de lo que hay en el panel:

- una página por producto en `/producto/<id>/`, con título, descripción, fotos, specs y datos estructurados (`Product`; la oferta va cuando el producto tiene precio: disponible como `InStock`, agotado como `OutOfStock`);
- las tarjetas del catálogo dentro de `index.html` (cuando carga `app.js`, las reemplaza con los datos del momento);
- `sitemap.xml` y la lista `productos` de `productos.json`.

El panel sigue mandando: `app.js` y `producto.js` consultan Supabase al abrir la página y corrigen precio y disponibilidad si cambiaron después de la última generación.

Cómo se corre:

```
python3 scripts/generar_sitio.py              # lee Supabase y escribe
python3 scripts/generar_sitio.py --revisar    # no escribe; dice qué cambiaría
python3 scripts/generar_sitio.py --fuente json  # pruebas sin red, con productos.json
```

El workflow `Generar páginas del catálogo` corre el script todos los días a las 3:23 a. m. (hora de Colombia) y hace commit en `main` solo si algo cambió. Cada commit dispara un deploy de Netlify, así que tiene un tope de 8 publicaciones automáticas al mes: al llegar ahí deja de publicar, abre un issue de aviso en el repo y sigue al mes siguiente. También se puede correr a mano (pestaña Actions, "Run workflow"); a mano publica aunque el tope esté alcanzado.

Como el workflow escribe en `main`, antes de trabajar en otra rama hay que traer `main`.

GitHub pausa los workflows con horario si el repo pasa 60 días sin commits. Si eso pasa, se reactivan desde la pestaña Actions.

Si Supabase no responde, llega una lista vacía o de repente llega menos de la mitad de los productos, el script no escribe nada.

### Medición

`medir.js` registra en la tabla `visitas` de Supabase tres cosas: que se abrió una página, que se vio un producto (su ventana en el catálogo o su página) y que se tocó un enlace de WhatsApp. Con cada registro va de dónde llegó la persona (Google, Instagram, ChatGPT…, sacado del sitio de origen), el `?ref=` del enlace si lo trae, un código al azar que dura lo que dure la pestaña y si era celular. No usa cookies ni guarda IP ni nada que identifique a alguien.

No cuenta: robots, vistas previas ni pruebas locales (solo `flickbga.com`), ni el navegador donde se haya iniciado sesión en el panel.

Se ve en el panel, pestaña **Visitas**. La tabla acepta inserciones de cualquiera (con la clave pública) y solo los administradores pueden leerla o borrarla; por eso cada columna tiene formato y largo cerrados en `supabase/004_visitas.sql`.

Para que una visita no caiga en "directo", los enlaces propios pueden llevar `?ref=`: por ejemplo `https://flickbga.com/?ref=ig` en la biografía de Instagram.

Aparte, cada venta puede llevar **cómo nos conoció** el cliente (columna `origen` de `inventario`), que es distinto del canal por donde se cerró.

### Keep-alive

`.github/workflows/keepalive.yml` hace una consulta de lectura al día para que el proyecto gratis de Supabase no se pause por inactividad. No hace commits, así que no dispara un deploy. Los workflows programados solo corren desde la rama por defecto (`main`), y GitHub los desactiva si el repo pasa 60 días sin actividad; en ese caso se reactiva desde la pestaña Actions.
