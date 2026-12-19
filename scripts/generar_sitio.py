#!/usr/bin/env python3
"""Genera lo que el sitio necesita para leerse sin JavaScript.

Lee los productos de Supabase (solo lectura, con la clave publica) y escribe:

  producto/<id>/index.html   una pagina por producto, con datos estructurados
  index.html                 las tarjetas del catalogo, entre las marcas gen:catalogo
  sitemap.xml                inicio, vitrina y una entrada por producto
  productos.json             la lista "productos" (el respaldo si Supabase no responde)

Uso, desde la raiz del repo:

  python3 scripts/generar_sitio.py                  # lee Supabase
  python3 scripts/generar_sitio.py --fuente json    # lee productos.json (pruebas sin red)
  python3 scripts/generar_sitio.py --revisar        # no escribe; sale con 1 si algo cambiaria

Solo libreria estandar. El resultado depende unicamente de los datos: dos corridas con los
mismos datos dejan los mismos archivos, para que "publicar solo si cambio" funcione.
Si Supabase falla o devuelve algo raro, no se escribe nada.
"""

import argparse
import html
import json
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SITIO = 'https://flickbga.com'

SUPABASE_URL = 'https://nisegpuyvfujzrcjlhtw.supabase.co'
SUPABASE_KEY = 'sb_publishable_ULilyHHntqtHTcrihvy_Pw_8ylQBEC_'  # clave publica, la misma de app.js
CAMPOS = ('id,nombre,marca,categoria,destacado,agotado,colores,gancho,descripcion,specs,'
          'nota_honesta,fotos,tiene_fotos,placeholder,precio,precio_regular')
ALMACEN = SUPABASE_URL + '/storage/v1/object/public/productos/'

MARCA_INI = '<!-- gen:catalogo (lo escribe scripts/generar_sitio.py; no editar a mano) -->'
MARCA_FIN = '<!-- /gen:catalogo -->'
SELLO = '<!-- Pagina generada por scripts/generar_sitio.py. No editar a mano: se sobrescribe. -->'

ID_OK = re.compile(r'^[a-z0-9-]+$')

ICONO_WA = ('<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true">'
            '<path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm5.2 14.1c-.2.6-1.3 1.2-1.8 1.2-.5.1-1 .2-3.3-.7'
            '-2.8-1.2-4.6-4-4.7-4.2-.1-.2-1.1-1.5-1.1-2.8s.7-2 1-2.3c.2-.3.5-.3.7-.3h.5c.2 0 .4 0 .6.5l.8 2c.1.2.1.3 0 .5l-.3.4'
            '-.4.4c-.1.2-.3.3-.1.6.2.3.7 1.2 1.5 1.9 1 .9 1.8 1.2 2.1 1.3.3.1.4.1.6-.1l.8-1c.2-.3.4-.2.6-.1l1.9.9c.3.1.5.2.5.3'
            '.1.2.1.7-.1 1.4z"/></svg>')
ICONO_AVISO = ('<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3L2 20h20z"/>'
               '<path d="M12 10v5M12 17.5v.01"/></svg>')
ICONO_IG = ('<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/>'
            '<circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none"/></svg>')
ICONO_TT = ('<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3v11.5a3.5 3.5 0 1 1-3.5-3.5"/>'
            '<path d="M14 3c.4 2.6 2.1 4.3 5 4.6"/></svg>')


class Fallo(Exception):
    """Algo impide generar con seguridad. No se escribe nada."""


# ---------- utilidades ----------

def e(v):
    return html.escape(str(v), quote=True)


def tiene(v):
    return v is not None and str(v).strip() != ''


def es_entero(v):
    return isinstance(v, int) and not isinstance(v, bool)


def plata(n):
    return '$' + f'{n:,}'.replace(',', '.')


def lista_es(items):
    """['a','b','c'] -> 'a, b y c' """
    items = [i for i in items if tiene(i)]
    if len(items) <= 1:
        return ''.join(items)
    return ', '.join(items[:-1]) + ' y ' + items[-1]


def json_ld(obj):
    # "</" no puede aparecer dentro de un <script>
    return json.dumps(obj, ensure_ascii=False, indent=1).replace('</', '<\\/')


def ruta_abs(src):
    """Ruta de una foto vista desde cualquier pagina: '/img/x.jpg' o la URL completa."""
    return src if re.match(r'^https?://', src) else '/' + src.lstrip('/')


def url_abs(src):
    return src if re.match(r'^https?://', src) else SITIO + '/' + src.lstrip('/')


def miniatura(src, ancho):
    """Misma regla que thumbSrc() de app.js. Devuelve src si no hay miniatura."""
    m = re.match(r'^img/([^/]+)\.jpe?g$', src, re.I)
    if m:
        mini = f'img/thumb/{m.group(1)}-{ancho}.webp'
        return mini if (RAIZ / mini).is_file() else src
    if src.startswith(ALMACEN) and re.search(r'\.jpg$', src, re.I):
        return re.sub(r'\.jpg$', f'-{ancho}.jpg', src, flags=re.I)
    return src


# ---------- datos ----------

def leer_sitio():
    datos = json.loads((RAIZ / 'productos.json').read_text(encoding='utf-8'))
    return datos


def leer_supabase():
    consulta = urllib.parse.urlencode({'select': CAMPOS + ',updated_at', 'order': 'orden'})
    pedido = urllib.request.Request(f'{SUPABASE_URL}/rest/v1/productos?{consulta}',
                                    headers={'apikey': SUPABASE_KEY, 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resp:
            filas = json.loads(resp.read().decode('utf-8'))
    except (urllib.error.URLError, TimeoutError, ValueError) as err:
        raise Fallo(f'Supabase no respondio bien: {err}') from err
    return filas


def validar(filas, categorias):
    if not isinstance(filas, list) or not filas:
        raise Fallo('La lista de productos llego vacia o con otra forma.')
    cats = {c['id'] for c in categorias}
    vistos = set()
    for p in filas:
        pid = p.get('id')
        if not isinstance(pid, str) or not ID_OK.match(pid):
            raise Fallo(f'Id de producto invalido: {pid!r}')
        if pid in vistos:
            raise Fallo(f'Id repetido: {pid}')
        vistos.add(pid)
        for campo in ('nombre', 'marca', 'categoria'):
            if not tiene(p.get(campo)):
                raise Fallo(f'{pid}: falta {campo}')
        if p['categoria'] not in cats:
            raise Fallo(f'{pid}: categoria desconocida {p["categoria"]!r}')
        if not isinstance(p.get('fotos') or [], list) or not isinstance(p.get('specs') or {}, dict):
            raise Fallo(f'{pid}: fotos o specs con otra forma')
    return filas


def revisar_caida(filas):
    """Si de repente llega menos de la mitad de los productos, es mas probable una falla que un cambio real."""
    carpeta = RAIZ / 'producto'
    antes = len([d for d in carpeta.iterdir() if d.is_dir()]) if carpeta.is_dir() else 0
    if antes >= 4 and len(filas) * 2 < antes:
        raise Fallo(f'Llegaron {len(filas)} productos y habia {antes} paginas. '
                    'Si es correcto, corre de nuevo con --forzar.')


# ---------- piezas compartidas ----------

def precio_visible(p, sitio):
    """El precio se muestra si los precios estan encendidos y el producto tiene precio, este
    disponible o agotado. Para que un agotado no lo muestre, se le borra el precio en el panel."""
    return sitio.get('mostrar_precios') is True and es_entero(p.get('precio'))


def bloque_precio(p, sitio, condicion=False):
    """Igual a priceHTML() de app.js."""
    if not precio_visible(p, sitio):
        return ''
    if p.get('agotado'):
        return ('<div class="price price-ultimo"><p class="price-now"><span class="price-label">Último precio</span>'
                f'<strong class="price-val">{plata(p["precio"])}</strong></p></div>')
    reg = p.get('precio_regular')
    if es_entero(reg) and reg > p['precio']:
        etiqueta = f'<span class="price-label">{e(sitio["promo_etiqueta"])}</span>' if tiene(sitio.get('promo_etiqueta')) else ''
        nota = f'<p class="price-cond">{e(sitio["promo_condicion"])}</p>' if condicion and tiene(sitio.get('promo_condicion')) else ''
        return ('<div class="price price-promo"><p class="price-reg"><span class="price-label">Precio regular</span>'
                f'<s>{plata(reg)}</s></p><p class="price-now">{etiqueta}<strong class="price-val">{plata(p["precio"])}</strong></p>{nota}</div>')
    return f'<div class="price"><p class="price-now"><strong class="price-val">{plata(p["precio"])}</strong></p></div>'


def marcador(p, chico=False):
    """El recuadro que queda debajo de la foto (y a la vista si la foto falla)."""
    v = p.get('placeholder')
    num = ''
    if tiene(v):
        m = re.match(r'^(\d+(?:[.,]\d+)?)\s+([^\d\s].*)$', str(v).strip())
        num = (f'<span class="ph-num">{e(m.group(1))}<span class="ph-unit">{e(m.group(2))}</span></span>' if m
               else f'<span class="ph-num">{e(v)}</span>')
    clase = 'ph ph-sm' if chico else 'ph'
    return f'<div class="{clase}" aria-hidden="true">{num}<span class="ph-name">{e(p["nombre"])}</span></div>'


def fotos_de(p):
    return [f for f in (p.get('fotos') or []) if tiene(f)] if p.get('tiene_fotos') is True else []


def url_whatsapp(sitio, plantilla, nombre=None):
    texto = plantilla.replace('{producto}', nombre) if nombre else plantilla
    return f'https://wa.me/{sitio["whatsapp"]}?text={urllib.parse.quote(texto, safe="")}'


def orden_catalogo(productos):
    """Mismo orden de renderGrid() en "Todos": destacados disponibles, resto, agotados."""
    def rango(p):
        return 2 if p.get('agotado') else (0 if p.get('destacado') else 1)
    return sorted(productos, key=rango)  # sorted es estable


# ---------- tarjetas del inicio ----------

def tarjeta(p, sitio):
    fotos = fotos_de(p)
    img = ''
    if fotos:
        img = f'<img src="{e(miniatura(fotos[0], 640))}" alt="{e(p["nombre"])}" loading="lazy" decoding="async">'
    cinta = '<span class="agotado-ribbon">Agotado</span>' if p.get('agotado') else ''
    gancho = f'<p class="card-hook">{e(p["gancho"])}</p>' if tiene(p.get('gancho')) else ''
    agotado = ' is-agotado' if p.get('agotado') else ''
    return (f'<article class="card"><a class="card-static" href="producto/{p["id"]}/">'
            f'<div class="media{agotado}">{marcador(p)}{img}{cinta}</div>'
            f'<div class="card-body"><p class="brand">{e(p["marca"])}</p>'
            f'<h3 class="card-name">{e(p["nombre"])}</h3>{gancho}{bloque_precio(p, sitio)}</div></a></article>')


def inicio_con_tarjetas(productos, sitio):
    texto = (RAIZ / 'index.html').read_text(encoding='utf-8')
    if texto.count(MARCA_INI) != 1 or texto.count(MARCA_FIN) != 1:
        raise Fallo('index.html no tiene (una sola vez) las marcas gen:catalogo.')
    ini = texto.index(MARCA_INI) + len(MARCA_INI)
    fin = texto.index(MARCA_FIN)
    if fin < ini:
        raise Fallo('Las marcas gen:catalogo de index.html estan al reves.')
    tarjetas = '\n'.join('            ' + tarjeta(p, sitio) for p in orden_catalogo(productos))
    return texto[:ini] + '\n' + tarjetas + '\n            ' + texto[fin:]


# ---------- pagina de producto ----------

def textos_entrega(sitio):
    """Frases de entrega, pago y garantia armadas con sitio.entrega (la misma fuente del inicio)."""
    ent = sitio.get('entrega') or {}
    zonas = [ent[k] for k in ('zona_1', 'zona_2', 'zona_3') if ent.get(k)]
    lineas = []
    for z in zonas:
        lineas.append(f'<li><strong>{e(z["nombre"])}:</strong> domicilio <span class="mono">{plata(z["costo"])}</span>, '
                      f'gratis desde <span class="mono">{plata(z["gratis_desde"])}</span>.</li>')
    if tiene(ent.get('nacional')):
        lineas.append(f'<li><strong>Resto de Colombia:</strong> {e(ent["nacional"])}.</li>')
    if tiene(ent.get('recogida')):
        lineas.append(f'<li>{e(ent["recogida"])}.</li>')
    meses = ent.get('garantia_meses')
    garantia = f'{meses} {"mes" if meses == 1 else "meses"}' if meses else ''
    # "Bucaramanga y Girón" + "Floridablanca" + "Piedecuesta" -> lista de municipios
    municipios = []
    for z in zonas:
        municipios += [m.strip() for m in re.split(r',|\by\b', z['nombre']) if m.strip()]
    return {'lineas': lineas, 'garantia': garantia, 'municipios': lista_es(municipios)}


def descripcion_meta(p, sitio, ent):
    partes = []
    if tiene(p.get('gancho')):
        partes.append(str(p['gancho']).strip())
    if p.get('agotado'):
        if precio_visible(p, sitio):
            partes.append(f'Agotado por ahora (último precio: {plata(p["precio"])}): pregunta por WhatsApp si vuelve.')
        else:
            partes.append('Agotado por ahora: pregunta por WhatsApp si vuelve.')
    else:
        if precio_visible(p, sitio):
            partes.append(f'{plata(p["precio"])}.')
        donde = f' en {ent["municipios"]}' if ent['municipios'] else ''
        partes.append(f'Pago contraentrega y domicilio{donde}.')
        if ent['garantia']:
            partes.append(f'Garantía de {ent["garantia"]}.')
    return ' '.join(partes)


def datos_estructurados(p, sitio, cat, url):
    fotos = fotos_de(p)
    producto = {
        '@type': 'Product',
        '@id': url + '#producto',
        'name': p['nombre'],
        'url': url,
        'sku': p['id'],
        'brand': {'@type': 'Brand', 'name': p['marca']},
        'category': cat['nombre'],
    }
    descripcion = ' '.join(str(p[k]).strip() for k in ('gancho', 'descripcion') if tiene(p.get(k)))
    if descripcion:
        producto['description'] = descripcion
    if fotos:
        producto['image'] = [url_abs(f) for f in fotos]
    colores = [c for c in (p.get('colores') or []) if tiene(c)]
    if colores:
        producto['color'] = ', '.join(colores)
    specs = [(k, v) for k, v in (p.get('specs') or {}).items() if tiene(v)]
    if specs:
        producto['additionalProperty'] = [{'@type': 'PropertyValue', 'name': k, 'value': str(v)} for k, v in specs]
    # La oferta solo va cuando el precio esta a la vista en la pagina: los datos estructurados
    # no pueden decir algo que la pagina no muestra. Un agotado con precio va como OutOfStock.
    if precio_visible(p, sitio):
        producto['offers'] = {
            '@type': 'Offer',
            'url': url,
            'price': p['precio'],
            'priceCurrency': 'COP',
            'availability': 'https://schema.org/' + ('OutOfStock' if p.get('agotado') else 'InStock'),
            'itemCondition': 'https://schema.org/NewCondition',
            'seller': {'@id': SITIO + '/#negocio'},
        }
    migas = {
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Inicio', 'item': SITIO + '/'},
            {'@type': 'ListItem', 'position': 2, 'name': cat['nombre'], 'item': SITIO + '/#catalogo'},
            {'@type': 'ListItem', 'position': 3, 'name': p['nombre'], 'item': url},
        ],
    }
    negocio = {'@type': 'Store', '@id': SITIO + '/#negocio', 'name': sitio['marca'], 'url': SITIO + '/'}
    return {'@context': 'https://schema.org', '@graph': [producto, migas, negocio]}


def pagina_producto(p, datos, ent):
    sitio = datos['sitio']
    cat = next(c for c in datos['categorias'] if c['id'] == p['categoria'])
    url = f'{SITIO}/producto/{p["id"]}/'
    fotos = fotos_de(p)
    agotado = bool(p.get('agotado'))

    titulo = f'{p["nombre"]} en Bucaramanga | {sitio["marca"]}'
    meta = descripcion_meta(p, sitio, ent)
    og_img = url_abs(fotos[0]) if fotos else f'{SITIO}/img/marca/flick-perfil-1080.png'

    # galeria
    principal = ''
    if fotos:
        principal = f'<img src="{e(ruta_abs(fotos[0]))}" alt="{e(p["nombre"])}" decoding="async">'
    cinta = '<span class="agotado-ribbon">Agotado</span>' if agotado else ''
    minis = ''
    if len(fotos) > 1:
        botones = []
        for i, f in enumerate(fotos):
            mini = miniatura(f, 200)
            completa = f' data-full="{e(ruta_abs(f))}"' if mini != f else ''
            botones.append(
                f'<button type="button" class="thumb" data-src="{e(ruta_abs(f))}" aria-label="Ver foto {i + 1}" '
                f'aria-current="{"true" if i == 0 else "false"}"><div class="ph ph-sm" aria-hidden="true">'
                f'<span class="ph-num">{i + 1}</span></div><img src="{e(ruta_abs(mini))}"{completa} alt="" '
                'loading="lazy" decoding="async"></button>')
        minis = f'<div class="thumbs">{"".join(botones)}</div>'

    # ficha
    specs = [(k, v) for k, v in (p.get('specs') or {}).items() if tiene(v)]
    tabla = ''
    if specs:
        filas = ''.join(f'<tr><th scope="row">{e(k)}</th><td>{e(v)}</td></tr>' for k, v in specs)
        tabla = f'<h2 class="pdp-h2">Especificaciones</h2><table class="specs"><tbody>{filas}</tbody></table>'
    nota = ''
    if tiene(p.get('nota_honesta')):
        nota = (f'<div class="honest" role="note">{ICONO_AVISO}<div><p class="honest-title">Tenlo en cuenta</p>'
                f'<p>{e(p["nota_honesta"])}</p></div></div>')
    colores = [c for c in (p.get('colores') or []) if tiene(c)]
    chips = ''
    if colores:
        chips = ('<div class="chips"><span class="chips-label">Colores</span>'
                 + ''.join(f'<span class="chip">{e(c)}</span>' for c in colores) + '</div>')

    wa_pedir = url_whatsapp(sitio, sitio['mensaje_whatsapp'], p['nombre'])
    wa_vuelve = url_whatsapp(sitio, sitio.get('mensaje_whatsapp_agotado') or sitio['mensaje_whatsapp'], p['nombre'])
    wa_general = url_whatsapp(sitio, sitio['mensaje_whatsapp_general'])
    boton = (f'<a class="btn btn-wa" id="pdpWa" href="{e(wa_vuelve if agotado else wa_pedir)}" data-producto="{p["id"]}" target="_blank" rel="noopener">'
             f'{ICONO_WA}<span id="pdpWaTexto">{"Preguntar si vuelve" if agotado else "Pedir por WhatsApp"}</span></a>')
    estado = ('<p class="pdp-estado" id="pdpEstado">Agotado por ahora. Escríbenos y te contamos si lo vamos a traer otra vez.</p>'
              if agotado else '<p class="pdp-estado" id="pdpEstado" hidden></p>')

    # lo que producto.js necesita para poner al dia precio y disponibilidad
    vivo = {
        'id': p['id'], 'agotado': agotado,
        'precio': p.get('precio') if es_entero(p.get('precio')) else None,
        'precio_regular': p.get('precio_regular') if es_entero(p.get('precio_regular')) else None,
        'mostrar_precios': sitio.get('mostrar_precios') is True,
        'promo_etiqueta': sitio.get('promo_etiqueta'), 'promo_condicion': sitio.get('promo_condicion'),
        'wa_pedir': wa_pedir, 'wa_vuelve': wa_vuelve,
    }

    # compra, entrega y garantia
    garantia = (f'<li><strong>Garantía:</strong> {ent["garantia"]} por defectos de fábrica.</li>' if ent['garantia'] else '')
    compra = (
        '<section class="pdp-compra" aria-labelledby="pdpCompra"><div class="container">'
        '<h2 class="pdp-h2" id="pdpCompra">Cómo se compra</h2><ul class="pdp-lista">'
        '<li><strong>Pedido:</strong> nos escribes por WhatsApp y coordinamos día, hora y lugar.</li>'
        '<li><strong>Pago:</strong> contraentrega. Pagas cuando recibes el producto.</li>'
        + ''.join(ent['lineas']) + garantia +
        '</ul><p class="pdp-mas"><a href="/#preguntas">Ver todas las preguntas frecuentes</a></p></div></section>')

    # otros productos de la misma categoria (solo nombres, para no rehacer esta pagina cuando cambie un precio ajeno)
    otros = [o for o in orden_catalogo(datos['productos']) if o['categoria'] == p['categoria'] and o['id'] != p['id']]
    mas = ''
    if otros:
        marca_agotado = ' <span class="pdp-agotado">Agotado</span>'
        enlaces = ''.join(f'<li><a href="/producto/{o["id"]}/">{e(o["nombre"])}</a>'
                          f'{marca_agotado if o.get("agotado") else ""}</li>' for o in otros)
        mas = (f'<section class="pdp-otros" aria-labelledby="pdpOtros"><div class="container">'
               f'<h2 class="pdp-h2" id="pdpOtros">Más en {e(cat["nombre"])}</h2><ul class="pdp-enlaces">{enlaces}</ul>'
               '<p class="pdp-mas"><a href="/#catalogo">Ver todo el catálogo</a></p></div></section>')

    redes = ''
    if tiene(sitio.get('instagram')):
        redes += f'<li><a href="{e(sitio["instagram"])}" target="_blank" rel="noopener" aria-label="Instagram">{ICONO_IG}</a></li>'
    if tiene(sitio.get('tiktok')):
        redes += f'<li><a href="{e(sitio["tiktok"])}" target="_blank" rel="noopener" aria-label="TikTok">{ICONO_TT}</a></li>'
    gancho = f'<p class="lead">{e(p["gancho"])}</p>' if tiene(p.get('gancho')) else ''
    descripcion = f'<p class="desc">{e(p["descripcion"])}</p>' if tiene(p.get('descripcion')) else ''
    clase_media = 'media is-agotado' if agotado else 'media'
    marca_mayus = e(sitio['marca'].upper())
    tel = sitio['whatsapp']
    tel_visible = f'+{tel[:2]} {tel[2:5]} {tel[5:8]} {tel[8:]}' if len(tel) == 12 else '+' + tel

    return f'''<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  {SELLO}
  <title>{e(titulo)}</title>
  <meta name="description" content="{e(meta)}">
  <link rel="canonical" href="{url}">
  <meta property="og:type" content="product">
  <meta property="og:locale" content="es_CO">
  <meta property="og:site_name" content="{e(sitio["marca"])}">
  <meta property="og:title" content="{e(titulo)}">
  <meta property="og:description" content="{e(meta)}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{e(og_img)}">
  <meta property="og:image:alt" content="{e(p["nombre"])}">
  <meta name="theme-color" content="#0A0A0A">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Bebas+Neue&family=JetBrains+Mono:wght@400;700&family=Manrope:wght@400;600;800&display=swap" rel="stylesheet">
  <link rel="icon" href="/favicon.ico" sizes="48x48">
  <link rel="icon" href="/img/marca/favicon-192.png" type="image/png" sizes="192x192">
  <link rel="apple-touch-icon" href="/img/marca/apple-touch-icon.png">
  <link rel="stylesheet" href="/styles.css">
  <script type="application/ld+json">
{json_ld(datos_estructurados(p, sitio, cat, url))}
  </script>
</head>
<body class="pdp-page">
  <a class="skip-link" href="#producto">Saltar al producto</a>

  <header class="site-header" id="top">
    <div class="container header-inner">
      <a class="logo" href="/" aria-label="{e(sitio["marca"])}, inicio"><img class="brand-disc" src="/img/marca/flick-simbolo.svg" alt="" aria-hidden="true" width="40" height="40"><span class="logo-letters" aria-hidden="true">{marca_mayus}</span></a>
      <ul class="socials" aria-label="Redes sociales">{redes}</ul>
      <button class="nav-toggle" id="navToggle" type="button" aria-expanded="false" aria-controls="mainNav" aria-label="Abrir menú">
        <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>
      </button>
      <nav class="main-nav" id="mainNav" aria-label="Secciones"><a href="/#catalogo">Catálogo</a><a href="/#entrega">Entrega</a><a href="/#preguntas">Preguntas</a><a href="/vitrina/">Vitrina</a></nav>
    </div>
  </header>

  <main>
    <article class="pdp" id="producto">
      <div class="container">
        <nav class="migas" aria-label="Ruta"><ol><li><a href="/">Inicio</a></li><li><a href="/#catalogo">{e(cat["nombre"])}</a></li><li aria-current="page">{e(p["nombre"])}</li></ol></nav>
        <div class="pdp-body">
          <div class="gallery">
            <div class="{clase_media}" id="mainMedia">{marcador(p)}{principal}{cinta}</div>
            {minis}
          </div>
          <div class="info">
            <p class="brand">{e(p["marca"])}</p>
            <h1 class="pdp-name">{e(p["nombre"])}</h1>
            <div id="pdpPrecio">{bloque_precio(p, sitio, condicion=True)}</div>
            {estado}
            {gancho}
            {descripcion}
            {boton}
            {tabla}
            {nota}
            {chips}
          </div>
        </div>
      </div>
    </article>
    {compra}
    {mas}
  </main>

  <footer class="site-footer">
    <div class="container footer-inner">
      <div>
        <p class="foot-brand">{marca_mayus}</p>
        <p class="foot-line">{e(sitio["ciudad"])}</p>
        <p class="foot-line foot-nota">Contamos las visitas de forma anónima, sin cookies.</p>
      </div>
      <div>
        <p class="foot-head">Catálogo</p>
        <ul class="foot-list"><li><a href="/#catalogo">Todos los productos</a></li><li><a href="/vitrina/">Vitrina de teclados</a></li></ul>
        <p class="foot-line"><a class="foot-faq" href="/#preguntas">Preguntas frecuentes</a></p>
      </div>
      <div>
        <p class="foot-head">Escríbenos</p>
        <p class="foot-line"><a class="foot-wa" href="{e(wa_general)}" target="_blank" rel="noopener">{tel_visible}</a></p>
        <ul class="socials" aria-label="Redes sociales">{redes}</ul>
      </div>
    </div>
  </footer>

  <a class="wa-float" href="{e(wa_general)}" target="_blank" rel="noopener" aria-label="Escríbenos por WhatsApp">
    <svg viewBox="0 0 24 24" width="28" height="28" fill="currentColor" aria-hidden="true"><path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm5.2 14.1c-.2.6-1.3 1.2-1.8 1.2-.5.1-1 .2-3.3-.7-2.8-1.2-4.6-4-4.7-4.2-.1-.2-1.1-1.5-1.1-2.8s.7-2 1-2.3c.2-.3.5-.3.7-.3h.5c.2 0 .4 0 .6.5l.8 2c.1.2.1.3 0 .5l-.3.4-.4.4c-.1.2-.3.3-.1.6.2.3.7 1.2 1.5 1.9 1 .9 1.8 1.2 2.1 1.3.3.1.4.1.6-.1l.8-1c.2-.3.4-.2.6-.1l1.9.9c.3.1.5.2.5.3.1.2.1.7-.1 1.4z"/></svg>
  </a>

  <script type="application/json" id="pdpDatos">{json_ld(vivo)}</script>
  <script src="/medir.js"></script>
  <script src="/producto.js"></script>
</body>
</html>
'''


# ---------- sitemap y productos.json ----------

def sitemap(productos):
    fechas = [p['updated_at'][:10] for p in productos if tiene(p.get('updated_at'))]
    def entrada(loc, fecha=None):
        mod = f'<lastmod>{fecha}</lastmod>' if fecha else ''
        return f'  <url><loc>{loc}</loc>{mod}</url>'
    lineas = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
              entrada(SITIO + '/', max(fechas) if fechas else None),
              entrada(SITIO + '/vitrina/')]
    for p in orden_catalogo(productos):
        fecha = p['updated_at'][:10] if tiene(p.get('updated_at')) else None
        lineas.append(entrada(f'{SITIO}/producto/{p["id"]}/', fecha))
    lineas.append('</urlset>')
    return '\n'.join(lineas) + '\n'


def json_con_productos(productos):
    """Cambia solo la lista "productos" de productos.json; el resto del archivo queda letra por letra."""
    texto = (RAIZ / 'productos.json').read_text(encoding='utf-8')
    m = re.search(r'\n  "productos": \[', texto)
    if not m or texto.count('\n  "productos": [') != 1:
        raise Fallo('No encontre (una sola vez) la lista "productos" en productos.json.')
    fin = texto.rstrip()
    if not fin.endswith('}') or not fin[:-1].rstrip().endswith(']'):
        raise Fallo('productos.json no termina en la lista "productos".')
    campos = CAMPOS.split(',')
    limpios = [{k: p.get(k) for k in campos} for p in productos]
    lista = json.dumps(limpios, ensure_ascii=False, indent=2)
    lista = '\n'.join(('  ' + linea if i else linea) for i, linea in enumerate(lista.split('\n')))
    nuevo = texto[:m.start()] + '\n  "productos": ' + lista + '\n}\n'
    json.loads(nuevo)  # si esto falla, no se escribe
    return nuevo


# ---------- principal ----------

def generar(fuente, forzar):
    datos = leer_sitio()
    if fuente == 'supabase':
        productos = leer_supabase()
    else:
        productos = datos['productos']
    validar(productos, datos['categorias'])
    if not forzar:
        revisar_caida(productos)
    datos['productos'] = productos
    ent = textos_entrega(datos['sitio'])

    archivos = {}
    for p in productos:
        archivos[f'producto/{p["id"]}/index.html'] = pagina_producto(p, datos, ent)
    archivos['index.html'] = inicio_con_tarjetas(productos, datos['sitio'])
    archivos['sitemap.xml'] = sitemap(productos)
    if fuente == 'supabase':
        archivos['productos.json'] = json_con_productos(productos)

    sobran = []
    carpeta = RAIZ / 'producto'
    if carpeta.is_dir():
        ids = {p['id'] for p in productos}
        for d in sorted(carpeta.iterdir()):
            if d.is_dir() and d.name not in ids:
                pagina = d / 'index.html'
                # solo se borra lo que este script creo
                if [x.name for x in d.iterdir()] == ['index.html'] and SELLO in pagina.read_text(encoding='utf-8'):
                    sobran.append(d)
    return archivos, sobran


def main():
    ap = argparse.ArgumentParser(description='Genera las paginas de producto, las tarjetas del inicio y el sitemap.')
    ap.add_argument('--fuente', choices=('supabase', 'json'), default='supabase')
    ap.add_argument('--revisar', action='store_true', help='no escribe; sale con 1 si habria cambios')
    ap.add_argument('--forzar', action='store_true', help='acepta una caida grande en el numero de productos')
    args = ap.parse_args()

    try:
        archivos, sobran = generar(args.fuente, args.forzar)
    except Fallo as err:
        print(f'ERROR: {err}', file=sys.stderr)
        return 2

    cambios = []
    for ruta, contenido in sorted(archivos.items()):
        destino = RAIZ / ruta
        actual = destino.read_text(encoding='utf-8') if destino.is_file() else None
        if actual != contenido:
            cambios.append(('nuevo' if actual is None else 'cambia', ruta))
            if not args.revisar:
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_text(contenido, encoding='utf-8', newline='\n')
    for d in sobran:
        cambios.append(('se borra', f'producto/{d.name}/'))
        if not args.revisar:
            shutil.rmtree(d)

    productos = len([r for r in archivos if r.startswith('producto/')])
    print(f'{productos} productos leidos de {args.fuente}.')
    for que, ruta in cambios:
        print(f'  {que}: {ruta}')
    if not cambios:
        print('  Sin cambios.')
    return 1 if (args.revisar and cambios) else 0


if __name__ == '__main__':
    sys.exit(main())
