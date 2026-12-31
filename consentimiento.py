"""Aceptación obligatoria del Aviso de Privacidad, y declaración del cliente antes de cargar información de terceros — Asistente y Validador de Migración · SINCO A&F.

Dos controles, los dos APAGADOS por defecto (se encienden en los Secrets de Streamlit; apagarlos es volver atrás)
-------------------------------------------------------------------------------------------------------------
1. PANTALLA DE INGRESO  ([consentimiento] activo = true). Sin aceptar no se llega a ninguna etapa (el código corre en el servidor; no se salta desde el navegador).
   Paso 1: el correo. Si ese correo ya aceptó la versión vigente del Aviso, entra directo. Si no, paso 2: nombre, nombre de la empresa, la casilla del Aviso de Privacidad (desmarcada) y el botón ACEPTAR Y CONTINUAR
   (deshabilitado hasta marcarla). La evidencia (quién, cuándo, la casilla, versión del aviso y versión de la app) se guarda en Supabase con registrar_aceptacion(). Si no se puede guardar o verificar,
   NO se deja entrar: mensaje claro y botón de reintentar. Si cambia la versión del aviso, se vuelve a pedir. (No hay «términos y condiciones» aparte: los dos textos son el aviso y la declaración del cliente.)
2. DECLARACIÓN DEL CLIENTE  ([consentimiento] declaracion_cliente = true, además de activo = true). UNA vez por etapa y por sesión, antes de la primera carga de información de terceros, hay que marcar la
   declaración (el cliente es Responsable, tiene la autorización de los titulares, instruye a SINCOSOFT como Encargado). Hasta marcarla, los cargadores de archivos con terceros o NIT quedan deshabilitados.
   Cada declaración se guarda en Supabase con registrar_declaracion_cliente() (correo, etapa, versión del texto y versión de la app); si no se puede guardar, no se habilitan los cargadores (reintentar).

Qué NO es: no es un inicio de sesión ni verifica que el correo sea de quien lo escribe; deja constancia de la aceptación asociada a un correo.

Configuración (Secrets de Streamlit; sin valores secretos aquí):
    [consentimiento]
    activo = true
    aviso_version = "1.0"                         # obligatoria (la define jurídica; el aviso trae la vigencia en blanco)
    aviso_fecha = "dd/mm/aaaa"                    # opcional: fecha de vigencia; también llena el espacio en blanco «rige a partir del ____» del aviso
    aviso_url = "https://..."                     # el enlace del aviso ... o  aviso_texto = \"\"\"...\"\"\"  ... o  aviso_archivo = "otro.md"
                                                  # Si no se pone ninguno, se usa el archivo aviso_privacidad.md que va junto a la app.
    declaracion_cliente = true                    # opcional: enciende la declaración del cliente antes de cargar terceros
Supabase se toma de la sección [seguimiento] (url y clave_publica), la misma que usa el seguimiento.
"""
import hashlib
import html
import json
import os
import re

import streamlit as st

# ── Documentos ──
AVISO_TITULO = "Aviso de Privacidad y de Tratamiento de Datos Personales"
AVISO_PLATAFORMA = "ASISTENTE Y VALIDADOR DE MIGRACIÓN — SINCO A&F"      # subtítulo del aviso en su versión del 9-dic-2026 (el texto de las casillas lo dio jurídica y no cambia)
AVISO_ARCHIVO_POR_DEFECTO = "aviso_privacidad.md"          # el aviso de Andrea convertido de Word (va junto a la app)
POLITICA_URL = "https://www.sinco.co/pol%C3%ADtica-de-tratamiento-y-procedimiento-para-la-protecci%C3%B3n-de-datos-personales"       # solo informativa (el aviso la cita en su apartado 7)
POLITICA_NOMBRE = "Política de Tratamiento de Datos Personales de SINCOSOFT S.A.S."
POLITICA_VERSION_INFORMATIVA = "002 · 10/09/2025"            # según la tabla «Control de cambios» de la página; es informativa: NO forma parte de la evidencia
SITIO_URL = "https://www.sinco.co/"

# ── Textos dados por Andrea (el área jurídica debe revisarlos antes de publicar) ──
TEXTO_AVISO = ("He leído el Aviso de Privacidad de PLATAFORMA DE PARAMETRIZACIÓN, MIGRACIÓN Y VALIDACIÓN DE INFORMACIÓN CONTABLE y autorizo a SINCOSOFT S.A.S., NIT 830.021.894-9, "
               "para tratar mis datos personales como usuario de la plataforma, con las finalidades allí descritas. Conozco que puedo conocer, actualizar, rectificar y suprimir mis datos "
               "y revocar esta autorización a través de datos_personales@sinco.co.")
TEXTO_DECLARACION = ("Declaro, que la empresa a la que represento es Responsable del Tratamiento de los datos personales contenidos en este archivo, que cuenta con la autorización de sus titulares "
                     "o con una causal legal que la exime de obtenerla, y que instruye a SINCOSOFT S.A.S., como Encargado, para tratarlos únicamente con las finalidades de parametrización, "
                     "migración, carga de saldos y validación contable del sistema contratado.")
TIMEOUT_SEG = 5

_RE_CORREO = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def version_declaracion():
    """La versión de la declaración es la huella de su texto: si el texto cambia, cambia sola (y queda en la evidencia)."""
    return hashlib.sha256(TEXTO_DECLARACION.encode("utf-8")).hexdigest()[:8]


# ───────────────────────── configuración ─────────────────────────
def _secreto(seccion):
    try:
        valor = st.secrets.get(seccion, {})
        return dict(valor) if valor else {}
    except Exception:
        return {}


def _verdadero(v):
    return str(v).strip().lower() in ("true", "1", "si", "sí", "yes")


def activo(cfg=None):
    """True si la pantalla de ingreso está encendida en los Secrets."""
    return _verdadero((_secreto("consentimiento") if cfg is None else cfg).get("activo"))


def declaracion_activa(cfg=None):
    """True si, además de la pantalla de ingreso, está encendida la declaración del cliente antes de cargar terceros."""
    cfg = _secreto("consentimiento") if cfg is None else cfg
    return _verdadero(cfg.get("activo")) and _verdadero(cfg.get("declaracion_cliente"))


def _leer_archivo_aviso(nombre):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), nombre), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def con_vigencia(texto, fecha):
    """Llena el espacio en blanco de la vigencia del aviso («rige a partir del ______») con la fecha de aviso_fecha de los Secrets. Así la fecha se cambia en UN solo lugar (no hay que editar el texto legal).
    Sin fecha, o si el texto no tiene ese espacio en blanco (por ejemplo, un aviso propio ya con fecha), lo devuelve igual."""
    fecha = str(fecha or "").strip()
    if not fecha or not texto:
        return texto
    return re.sub(r"(rige a partir del )_{3,}", lambda m: m.group(1) + fecha, texto, count=1)


def configuracion(cfg=None, seg=None):
    """(datos, faltantes). 'datos' trae las versiones y los documentos vigentes; 'faltantes' dice qué falta configurar (lista vacía = todo listo)."""
    cfg = _secreto("consentimiento") if cfg is None else cfg
    seg = _secreto("seguimiento") if seg is None else seg
    faltantes = []
    url, clave = str(seg.get("url") or "").strip(), str(seg.get("clave_publica") or "").strip()
    if not url.lower().startswith(("https://", "http://")) or not clave:
        faltantes.append("la conexión a Supabase (url y clave_publica de la sección [seguimiento])")
    av_ver = str(cfg.get("aviso_version") or "").strip()
    av_url, av_txt = str(cfg.get("aviso_url") or "").strip(), str(cfg.get("aviso_texto") or "").strip()
    if not av_url and not av_txt:
        av_txt = _leer_archivo_aviso(str(cfg.get("aviso_archivo") or AVISO_ARCHIVO_POR_DEFECTO).strip())
    av_fecha = str(cfg.get("aviso_fecha") or "").strip()
    av_txt = con_vigencia(av_txt, av_fecha)
    if not av_ver:
        faltantes.append("aviso_version")
    if not av_url and not av_txt:
        faltantes.append("el texto del aviso (aviso_url, aviso_texto o el archivo aviso_privacidad.md)")
    datos = {"url": url, "clave": clave,
             "aviso_version": av_ver, "aviso_fecha": av_fecha, "aviso_url": av_url, "aviso_texto": av_txt}
    return datos, faltantes


# ───────────────────────── Supabase ─────────────────────────
def _llamar_rpc(url, clave, funcion, parametros):
    """Llama a una función de Supabase y devuelve su resultado (JSON). Lanza excepción si algo falla. Es el punto que las pruebas sustituyen."""
    import urllib.error
    import urllib.request
    cabeceras = {"apikey": clave, "Content-Type": "application/json"}
    if clave.startswith("eyJ"):                 # llave antigua (JWT): también va como Bearer
        cabeceras["Authorization"] = f"Bearer {clave}"
    peticion = urllib.request.Request(url.rstrip("/") + "/rest/v1/rpc/" + funcion, data=json.dumps(parametros).encode("utf-8"), headers=cabeceras, method="POST")
    try:
        with urllib.request.urlopen(peticion, timeout=TIMEOUT_SEG) as r:
            cuerpo = r.read().decode("utf-8", "replace").strip()
    except urllib.error.HTTPError as e:
        detalle = ""
        try:
            detalle = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            pass
        raise RuntimeError(f"HTTP {e.code} {detalle}") from None
    return json.loads(cuerpo) if cuerpo else None


def ya_acepto(datos, correo):
    """True si ese correo ya aceptó la versión VIGENTE del aviso. Lanza excepción si no se puede consultar."""
    r = _llamar_rpc(datos["url"], datos["clave"], "consentimiento_ya_acepto", {"p_correo": correo, "p_aviso_version": datos["aviso_version"]})
    return r is True


def registrar(datos, nombre, correo, empresa, version_app="", declaracion_version=None):
    """Guarda la evidencia de la aceptación (con el estado de la declaración del cliente si estaba activada). Devuelve True solo si Supabase confirmó el registro. Lanza excepción si falla."""
    parametros = {"p_nombre": nombre, "p_correo": correo, "p_empresa": empresa, "p_aviso_version": datos["aviso_version"], "p_acepta_aviso": True, "p_app_version": version_app or ""}
    if declaracion_version:
        parametros.update({"p_acepta_declaracion": True, "p_declaracion_version": declaracion_version})
    r = _llamar_rpc(datos["url"], datos["clave"], "registrar_aceptacion", parametros)
    return r in ("registrado", "ya_aceptado")


def bienvenida(datos, correo, nombre):
    """Segundo ingreso: None si ESA PERSONA (correo + nombre) NO ha aceptado el aviso vigente; si ya aceptó, {'nombre': nombre de pila, 'empresa': empresa} para el mensaje de bienvenida.
    Otra persona con el mismo correo pero con otro nombre devuelve None (debe aceptar el aviso y queda registrada aparte). Lanza excepción si no se puede consultar
    (también si la función nueva todavía no existe en Supabase: no se reconoce a nadie solo por el correo)."""
    r = _llamar_rpc(datos["url"], datos["clave"], "consentimiento_bienvenida", {"p_correo": correo, "p_aviso_version": datos["aviso_version"], "p_nombre": str(nombre or "").strip()})
    if isinstance(r, dict):
        return {"nombre": str(r.get("nombre") or "").strip(), "empresa": str(r.get("empresa") or "").strip()}
    return None


def registrar_declaracion(datos, correo, etapa, version_app=""):
    """Guarda la evidencia de la declaración del cliente (correo, etapa, versión del texto, versión de la app). True solo si Supabase confirmó. Lanza excepción si falla."""
    r = _llamar_rpc(datos["url"], datos["clave"], "registrar_declaracion_cliente",
                    {"p_correo": correo, "p_etapa": int(etapa), "p_texto_version": version_declaracion(), "p_app_version": version_app or ""})
    return r == "registrado"


# ───────────────────────── validaciones ─────────────────────────
def correo_valido(texto):
    return bool(_RE_CORREO.fullmatch(str(texto or "").strip())) and len(str(texto).strip()) <= 254


def nombre_valido(texto):
    t = str(texto or "").strip()
    return len(t) >= 3 and len(re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", t)) >= 3


_PARTICULAS_NOMBRE = {"de", "del", "la", "las", "los", "y", "e", "da", "do", "dos", "van", "von"}


def formatear_nombre(texto):
    """«yuri  ANDREA avila» → «Yuri Andrea Avila»: primera letra de cada nombre y apellido en mayúscula (de, del, la, y… quedan en minúscula si no abren el nombre)."""
    palabras = re.sub(r"\s+", " ", str(texto or "").strip()).split(" ")
    def _cap(p):
        return "".join(t[:1].upper() + t[1:] for t in re.split(r"(?<=[-'’])", p.lower()))
    return " ".join(p.lower() if (i > 0 and p.lower() in _PARTICULAS_NOMBRE) else _cap(p) for i, p in enumerate(palabras) if p)


def formatear_empresa(texto):
    """El nombre de la empresa se guarda en MAYÚSCULAS, tal como lo digitó el cliente (espacios sobrantes quitados)."""
    return re.sub(r"\s+", " ", str(texto or "").strip()).upper()


def empresa_valida(texto):
    return len(str(texto or "").strip()) >= 3


# ───────────────────────── sesión ─────────────────────────
def autorizado(datos=None):
    """True si esta sesión ya aceptó las versiones vigentes (o si el control está apagado)."""
    if not activo():
        return True
    if datos is None:
        datos, faltantes = configuracion()
        if faltantes:
            return False
    ok = st.session_state.get("_consent_ok")
    return bool(ok) and ok.get("aviso") == datos["aviso_version"]


def _dar_acceso(datos, correo, registrada=False):
    st.session_state["_consent_ok"] = {"correo": correo, "aviso": datos["aviso_version"]}
    for k in ("_consent_error", "_consent_paso", "_consent_msgs", "_consent_campo_err"):
        st.session_state.pop(k, None)
    if registrada:
        st.session_state["_consent_recien"] = True
    st.rerun()


# ───────────────────────── pantalla de ingreso (rediseño 9-dic-2026) ─────────────────────────
# Pantalla inicial compacta: logo, títulos, correo, nombre, nombre de la empresa, aviso corto de «Protección de datos personales», botón secundario para
# consultar el aviso y botón «Continuar». Al continuar, si el correo NO ha aceptado el aviso vigente, se abre una ventana modal con el aviso y las dos casillas
# obligatorias (los textos legales no cambian). Si el correo ya había aceptado, entra directo (no se muestra el modal).
# Tipografía de toda la aplicación (23-dic-2026): UNA sola familia (Roboto, la del brand book) y una escala con variables CSS. Los componentes usan var(--fs-…) y no definen tamaños propios.
# Escala: página 24 px · sección y ventanas 18 px · tarjetas y observaciones 16 px · texto, instrucciones, botones y etiquetas 14 px · información complementaria 12 px (nada menor).
# El validador define las MISMAS variables en su CSS global (la pantalla de consentimiento se dibuja ANTES de ese CSS); una prueba verifica que los valores coincidan.
TIPOGRAFIA_CSS = ("@import url('https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700;900&display=swap');\n"
                  ":root{--fuente:'Roboto','Segoe UI',sans-serif;--fs-pagina:24px;--fs-seccion:20px;--fs-tarjeta:18px;--fs-subtitulo:16px;--fs-texto:14px;--fs-aux:12px;--lh-lectura:1.5;--fw-titulo:600;--fw-boton:500;--fw-texto:400;}\n"
                  "html,body,[class*=\"css\"],button,input,textarea,select{font-family:var(--fuente);}\n"
                  "html,body,[class*=\"css\"]{font-size:var(--fs-texto);line-height:var(--lh-lectura);}\n"
                  "/* Textos de Streamlit que traen su propia fuente («Source Sans») o tamaño: se llevan a la escala (Roboto; 14 px; botones en peso Medium). Los íconos (Material) no se tocan. */\n"
                  ".stApp [data-testid=\"stMarkdownContainer\"],.stApp [data-testid=\"stMarkdownContainer\"] *:not(code):not(pre),.stApp [data-testid=\"stExpander\"] summary *:not([data-testid=\"stIconMaterial\"]),.stApp [data-testid=\"stAlert\"] *:not(code),\n"
                  ".stApp .stButton button *:not([data-testid=\"stIconMaterial\"]),.stApp [data-testid=\"stDownloadButton\"] button *:not([data-testid=\"stIconMaterial\"]),.stApp label *:not([data-testid=\"stIconMaterial\"]){font-family:var(--fuente)!important;}\n"
                  ".stApp [data-testid=\"stExpander\"] summary p,.stApp .stButton button p,.stApp [data-testid=\"stDownloadButton\"] button p,.stApp [data-testid=\"stCheckbox\"] label p{font-size:var(--fs-texto);}\n"
                  ".stApp .stButton button p,.stApp [data-testid=\"stDownloadButton\"] button p{font-weight:var(--fw-boton);}\n")

_CSS = "<style>" + TIPOGRAFIA_CSS + """
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stSidebarNav"], [data-testid="stAppSkeleton"] { display: none !important; }
.stApp { background: #F1F4F9 !important; }
[data-testid="stMain"] { display: flex !important; flex-direction: column !important; padding: 64px 0 24px !important; }
[data-testid="stMainBlockContainer"] { max-width: 880px !important; width: 100% !important; margin: auto !important; padding: 40px 56px 36px !important;
    background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 18px; box-shadow: 0 10px 34px rgba(13,65,112, .13); }
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] { gap: .8rem !important; }
.cs-cab { background: #2A426E; color: #fff; border-radius: 14px; padding: 34px 20px 30px; text-align: center; margin-bottom: 12px; }
.cs-cab .t1 { font-size: var(--fs-tarjeta,18px); font-weight: 800; letter-spacing: .2px; }
.cs-cab .t2 { font-size: var(--fs-pagina,24px); font-weight: 700; margin-top: 2px; }
.cs-cab .t3 { font-size: var(--fs-tarjeta,18px); font-weight: 500; margin-top: 2px; opacity: .9; }
.cs-logo { height: 76px; margin-bottom: 14px; }
.cs-lec-cab { display: flex; justify-content: space-between; align-items: center; background: #2A426E; border-radius: 12px; padding: 10px 14px; margin-bottom: 8px; }
.cs-lec-cab .l img { height: 30px; display: block; }
.cs-lec-cab .l, .cs-lec-cab .l b { color: #fff; }
.cs-lec-cab .s { color: #DCE6F5; font-size: var(--fs-aux,12px); margin-top: 2px; }
.cs-lec-cab .pp { background: #DBEAFE; color: #1D4ED8; border-radius: 999px; font-size: var(--fs-aux,12px); font-weight: 700; padding: 3px 10px; white-space: nowrap; }
[data-testid="stDialog"] [data-testid="stExpander"] { border: 2px solid #1D5FB8 !important; background: #EAF2FD !important; border-radius: 12px !important; box-shadow: 0 2px 8px rgba(29,95,184,.18); }
[data-testid="stDialog"] [data-testid="stExpander"] summary { padding: 14px 16px !important; }
[data-testid="stDialog"] [data-testid="stExpander"] summary p, [data-testid="stDialog"] [data-testid="stExpander"] summary span { color: #1D5FB8 !important; font-weight: 800 !important; font-size: var(--fs-subtitulo,16px) !important; }
[data-testid="stDialog"] [data-testid="stExpander"] summary:hover { background: #DCEAFB !important; }
.cs-prog { display: flex; align-items: center; justify-content: center; gap: 10px; margin: 0 0 16px; }
.cs-prog .ps { display: flex; align-items: center; gap: 8px; color: #94A3B8; font-size: var(--fs-texto,14px); font-weight: 600; }
.cs-prog .ps .c { width: 28px; height: 28px; border-radius: 50%; border: 2px solid #CBD5E1; display: inline-flex; align-items: center; justify-content: center; font-size: var(--fs-texto,14px); font-weight: 700; color: #94A3B8; background: #fff; }
.cs-prog .ps.act { color: #0D4170; }
.cs-prog .ps.act .c { border-color: #0D4170; background: #0D4170; color: #fff; }
.cs-prog .ps.ok { color: #0D4170; }
.cs-prog .ps.ok .c { border-color: #0D4170; background: #fff; color: #0D4170; }
.cs-prog .ln { flex: 0 1 70px; height: 3px; border-radius: 2px; background: #CBD5E1; }
.cs-prog .ln.ok { background: #0D4170; }
@media (max-width: 640px) { .cs-prog { gap: 6px; } .cs-prog .ps { font-size: var(--fs-aux,12px); } .cs-prog .ln { flex-basis: 24px; } }
[data-testid="stMainBlockContainer"] [data-testid="stExpander"] { border: 2px solid #1D5FB8 !important; background: #EAF2FD !important; border-radius: 12px !important; box-shadow: 0 2px 8px rgba(29,95,184,.18); }
[data-testid="stMainBlockContainer"] [data-testid="stExpander"] summary { padding: 14px 16px !important; }
[data-testid="stMainBlockContainer"] [data-testid="stExpander"] summary p, [data-testid="stMainBlockContainer"] [data-testid="stExpander"] summary span { color: #1D5FB8 !important; font-weight: 800 !important; font-size: var(--fs-subtitulo,16px) !important; }
[data-testid="stMainBlockContainer"] [data-testid="stExpander"] summary:hover { background: #DCEAFB !important; }
.cs-lec-tit { font-size: var(--fs-tarjeta,18px); font-weight: 700; color: #0F172A; margin: 6px 0 2px; }
.cs-lec-sub { font-size: var(--fs-aux,12px); color: #64748B; text-transform: uppercase; margin-bottom: 8px; }
.cs-info2 { background: #F1F1F2; border-radius: 10px; padding: 12px 14px; margin-bottom: 8px; }
.cs-info2 .a { font-weight: 700; color: #0F172A; font-size: var(--fs-texto,14px); margin-top: 6px; }
.cs-info2 .a:first-child { margin-top: 0; }
.cs-info2 .b { color: #334155; font-size: var(--fs-texto,14px); margin-top: 2px; }
.cs-info2 .o { color: #64748B; font-size: var(--fs-texto,14px); margin-top: 8px; }
.cs-lee { display: flex; align-items: center; gap: 8px; font-weight: 700; color: #0F172A; font-size: var(--fs-texto,14px); margin: 10px 0 6px; }
.cs-aut { margin-top: 6px; }
.cs-aut .h { font-weight: 700; color: #0F172A; font-size: var(--fs-texto,14px); }
.cs-aut .p { color: #64748B; font-size: var(--fs-texto,14px); margin: 2px 0 4px; }
.cs-nota-lec { font-size: var(--fs-texto,14px); color: #64748B; margin: 4px 0; }
.cs-modal-logo { background: #2A426E; border-radius: 12px; padding: 10px 14px; text-align: center; margin-bottom: 8px; }
.cs-modal-logo img { height: 34px; }
.cs-info { display: flex; gap: 10px; align-items: flex-start; background: #EEF4FB; border: 1px solid #D5E2F3; border-radius: 12px; padding: 10px 12px; margin: 2px 0 10px; }
.cs-info svg { flex: 0 0 auto; margin-top: 2px; }
.cs-info .a { font-weight: 700; color: #0D4170; font-size: var(--fs-texto,14px); }
.cs-info .b { color: #475569; font-size: var(--fs-texto,14px); line-height: 1.35; margin-top: 1px; }
.cs-doc { border: 1px solid #D5DEEA; border-radius: 10px; padding: 10px 12px; margin-bottom: 8px; background: #F8FAFD; }
.cs-doc .n { font-weight: 700; color: #0F172A; font-size: var(--fs-texto,14px); }
.cs-doc .d { font-size: var(--fs-texto,14px); color: #64748B; margin: 2px 0 4px; }
.cs-doc .o { font-size: var(--fs-texto,14px); color: #64748B; margin-top: 4px; }
.cs-doc a { font-size: var(--fs-texto,14px); font-weight: 700; color: #1D5FB8 !important; text-decoration: none; }
.cs-campo-err { color: #B91C1C; font-size: var(--fs-texto,14px); font-weight: 600; margin: -4px 0 2px; }
.cs-aviso { border: 1px solid #FCA5A5; background: #FEF2F2; color: #7F1D1D; border-radius: 10px; padding: 10px 12px; margin: 6px 0; font-size: var(--fs-texto,14px); }
[data-testid="stMainBlockContainer"] [data-baseweb="checkbox"]:has(input[aria-checked="true"]) > span:first-child, [data-testid="stDialog"] [data-baseweb="checkbox"]:has(input[aria-checked="true"]) > span:first-child { background-color: #0D4170 !important; border-color: #0D4170 !important; }
[data-testid="stMainBlockContainer"] [data-testid="stCheckbox"] label[data-selected="true"] > div:nth-of-type(1), [data-testid="stDialog"] [data-testid="stCheckbox"] label[data-selected="true"] > div:nth-of-type(1) { background-color: #0D4170 !important; border-color: #0D4170 !important; }
.cs-bien { background: #F0F7F1; border: 1px solid #BFE0C6; border-radius: 12px; padding: 14px 16px; text-align: center; margin: 4px 0 6px; }
.cs-bien .t { font-size: var(--fs-tarjeta,18px); font-weight: 800; color: #14532D; margin-top: 4px; }
.st-key-cs_aviso_ok { background: #F0F7F1; border: 1px solid #BFE0C6; border-radius: 12px; padding: 14px 16px 6px; margin: 0 0 10px; }
.cs-ok-t { display: flex; align-items: center; gap: 8px; }
.cs-ok-t .n { font-weight: 700; color: #0F172A; font-size: var(--fs-subtitulo,16px); flex: 1; }
.cs-ok-t .ins { background: #DCFCE7; color: #15803D; font-size: var(--fs-aux,12px); font-weight: 700; border-radius: 999px; padding: 2px 10px; }
.cs-ok-p { color: #334155; font-size: var(--fs-texto,14px); margin: 8px 0 2px; }
.st-key-_consent_btn_consultar_aviso button { padding: 0 !important; min-height: 0 !important; }
.st-key-_consent_btn_consultar_aviso button, .st-key-_consent_btn_consultar_aviso button * { color: #1D5FB8 !important; font-weight: 700 !important; font-size: var(--fs-texto,14px) !important; }
.st-key-_consent_btn_pdf button, .st-key-_consent_btn_pdf_bienvenida button { background: #FFFFFF !important; border: 1px solid #1D5FB8 !important; border-radius: 10px !important; min-height: 44px !important; }
.st-key-_consent_btn_pdf button, .st-key-_consent_btn_pdf button *, .st-key-_consent_btn_pdf_bienvenida button, .st-key-_consent_btn_pdf_bienvenida button * { color: #1D5FB8 !important; font-weight: 700 !important; font-size: var(--fs-texto,14px) !important; }
.st-key-_consent_btn_pdf button:hover, .st-key-_consent_btn_pdf_bienvenida button:hover { background: #EFF6FF !important; }
.cs-reg { display: flex; align-items: center; gap: 8px; color: #15803D; font-size: var(--fs-texto,14px); font-weight: 600; padding: 8px 2px 0; }
.cs-bien .e { font-size: var(--fs-texto,14px); font-weight: 600; color: #334155; margin-top: 2px; }
.cs-bien .s { font-size: var(--fs-texto,14px); color: #475569; margin-top: 6px; }
.cs-nota { font-size: var(--fs-texto,14px); color: #64748B; margin: 2px 0 14px; padding-bottom: 12px; border-bottom: 1px solid #E2E8F0; }
.cs-sec { font-size: var(--fs-pagina,24px); font-weight: 700; color: #0D4170; margin: 6px 0 2px; }
.cs-correo { font-size: var(--fs-texto,14px); color: #334155; margin: 6px 0 4px; }
.cs-lec-intro { font-size: var(--fs-texto,14px); color: #475569; margin: 2px 0 8px; line-height: 1.5; }
.cs-lec-ver { font-size: var(--fs-aux,12px); color: #64748B; margin: 0 0 10px; }
[data-testid="stMainBlockContainer"] label p, [data-testid="stDialog"] label p { font-size: var(--fs-texto,14px) !important; }
[data-testid="stMainBlockContainer"] input { font-size: var(--fs-texto,14px) !important; min-height: 54px !important; }
[data-testid="stMainBlockContainer"] .stButton button { min-height: 54px !important; font-size: var(--fs-tarjeta,18px) !important; }
[data-testid="stMainBlockContainer"] button[kind="primary"], [data-testid="stDialog"] button[kind="primary"] { background: #0D4170 !important; border-color: #0D4170 !important; color: #fff !important; font-weight: 700 !important; border-radius: 10px !important; }
[data-testid="stMainBlockContainer"] button[kind="primary"]:hover:not(:disabled), [data-testid="stDialog"] button[kind="primary"]:hover:not(:disabled) { background: #14305C !important; }
[data-testid="stMainBlockContainer"] button[kind="primary"]:disabled, [data-testid="stDialog"] button[kind="primary"]:disabled { background: #CBD5E1 !important; border-color: #CBD5E1 !important; color: #64748B !important; }
[data-testid="stMainBlockContainer"] button[kind="secondary"], [data-testid="stDialog"] button[kind="secondary"] { border-radius: 10px !important; border: 1px solid #BFCBDD !important; color: #0D4170 !important; background: #fff !important; font-weight: 600 !important; }
@media (max-width: 640px) { [data-testid="stMainBlockContainer"] { padding: 18px 16px 18px !important; border-radius: 14px; margin: 0 .35rem !important; width: auto !important; } .cs-cab .t1 { font-size: var(--fs-tarjeta,18px); } }
</style>"""

_ESCUDO = ('<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#0D4170" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
           '<path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3z"/><path d="M9 12l2 2 4-4"/></svg>')

_LOGO = {"b64": ""}          # logo de SINCO que la app le pasa a exigir(); sin logo, la pantalla sale igual (solo con texto)


def _progreso(paso):
    """Indicador de progreso del ingreso (parte superior): «Datos de acceso» (paso 1) → «Protección de datos personales» (paso 2). El paso hecho lleva ✓ y el actual va resaltado."""
    def _p(n, texto):
        estado = "act" if n == paso else ("ok" if n < paso else "")
        return f'<div class="ps {estado}"><span class="c">{"✓" if n < paso else n}</span><span>{texto}</span></div>'
    return (f'<div class="cs-prog" role="group" aria-label="Paso {int(paso)} de 2">' + _p(1, "Datos de acceso") + f'<div class="ln{" ok" if paso > 1 else ""}"></div>'
            + _p(2, "Protección de datos personales") + '</div>')


def _cabecera(progreso=""):
    logo = (f'<img class="cs-logo" src="data:image/png;base64,{_LOGO["b64"]}" alt="SINCO ERP">' if _LOGO["b64"] else "")
    st.markdown(_CSS + progreso + '<div class="cs-cab">' + logo + '<div class="t2">Bienvenido a nuestra plataforma</div><div class="t3">Asistente y Validador de Migración</div></div>', unsafe_allow_html=True)


def _documentos(datos, con_texto=True):
    """Tarjeta del aviso (título, versión, enlaces) y, si con_texto, el texto COMPLETO del aviso en un cuadro con desplazamiento interno."""
    fecha_av = f' · {html.escape(datos["aviso_fecha"])}' if datos["aviso_fecha"] else ""
    enlace_av = (f'<a href="{html.escape(datos["aviso_url"])}" target="_blank" rel="noopener noreferrer">Abrir aviso ↗</a>' if datos["aviso_url"] else "")
    st.markdown(f'<div class="cs-doc"><div class="n">🔒 {html.escape(AVISO_TITULO)}</div>'
                f'<div class="d">{html.escape(AVISO_PLATAFORMA)} · Versión {html.escape(datos["aviso_version"])}{fecha_av}</div>{enlace_av}'
                f'<div class="o">Consulta también la <a href="{POLITICA_URL}" target="_blank" rel="noopener noreferrer">{html.escape(POLITICA_NOMBRE)} ↗</a> (versión vigente {html.escape(POLITICA_VERSION_INFORMATIVA)}).</div></div>', unsafe_allow_html=True)
    if con_texto and datos["aviso_texto"]:
        with st.container(height=210, border=True):
            st.markdown(datos["aviso_texto"])


def _error_campo(texto):
    """Mensaje de error justo debajo del campo que lo causó."""
    st.markdown(f'<div class="cs-campo-err" role="alert">⚠ {html.escape(texto)}</div>', unsafe_allow_html=True)


def _aviso(texto):
    st.markdown(f'<div class="cs-aviso">{html.escape(texto)}</div>', unsafe_allow_html=True)


@st.dialog("Aviso de Privacidad", width="medium")
def _dialogo_consulta(datos):
    """Consulta del aviso completo desde la pantalla inicial (solo lectura; no registra nada)."""
    _documentos(datos)
    if st.button("Cerrar", key="_consent_btn_cerrar_aviso", use_container_width=True):
        st.rerun()


def _volver():
    """«Volver» de la pantalla de protección de datos: regresa al formulario (nombre y empresa se restauran desde «_consent_identidad») y desmarca las casillas."""
    for k in ("_consent_error", "_consent_msgs", "_consent_paso"):
        st.session_state.pop(k, None)
    st.session_state["_consent_chk_aviso"] = False
    st.session_state["_consent_chk_decl"] = False
    st.session_state["_consent_doc_abierto"] = False
    st.session_state["_consent_exp_doc"] = False


def _registrar_todo(datos, version_app, con_decl):
    """Guarda la aceptación y, si está encendida, la declaración del cliente de las 4 etapas. Entra solo si Supabase confirmó todo; si no, deja el aviso de error."""
    correo = st.session_state.get("_consent_correo", "")
    ident = st.session_state.get("_consent_identidad") or {}
    try:
        if registrar(datos, str(ident.get("nombre", "")).strip(), correo, str(ident.get("empresa", "")).strip(), version_app, version_declaracion() if con_decl else None):
            if con_decl:                                   # la declaración marcada en el ingreso se registra para las 4 etapas (evidencia por etapa)
                for e in (1, 2, 3, 4):
                    if not registrar_declaracion(datos, correo, e, version_app):
                        raise RuntimeError("Supabase no confirmó la declaración")
                ok = dict(st.session_state.get("_decl_ok") or {})
                ok.update({e: version_declaracion() for e in (1, 2, 3, 4)})
                st.session_state["_decl_ok"] = ok
            if ident.get("empresa"):                       # la Etapa 1 toma de aquí el nombre de la empresa para que el cliente no lo digite otra vez
                st.session_state["_empresa_cliente_consentimiento"] = str(ident["empresa"]).strip()
            _dar_acceso(datos, correo, registrada=True)
        raise RuntimeError("Supabase no confirmó el registro")
    except Exception:
        st.session_state["_consent_error"] = True
        st.session_state["_consent_msgs"] = ["No pudimos guardar tu aceptación, por eso todavía no puedes ingresar. Verifica tu conexión e inténtalo de nuevo con el botón."]
        st.rerun()


_ICONO_ESCUDO = ('<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
                 '<path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6z"/><path d="m8.5 12 2.5 2.5 4.5-5"/></svg>')
_ICONO_DOC = ('<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#334155" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
              '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h6"/></svg>')


def _cabecera_lectura():
    """Cabecera de la pantalla de lectura: indicador «Paso 2 de 2» arriba, logo de SINCO ERP y protección de datos; título y subtítulo del aviso."""
    logo = (f'<img src="data:image/png;base64,{_LOGO["b64"]}" alt="SINCO ERP">' if _LOGO["b64"] else '<b>SINCO ERP</b>')
    st.markdown(_CSS + _progreso(2) + '<div class="cs-lec-cab"><div class="l">' + logo + '<div class="s">Protección de datos personales</div></div></div>'
                f'<div class="cs-lec-tit">Aviso de privacidad y tratamiento de datos personales</div>', unsafe_allow_html=True)


def _md_inline(t):
    """Texto de una línea del aviso (markdown) → marcado de ReportLab: **negrita**, <enlace> y caracteres especiales."""
    t = re.sub(r"<(https?://[^>\s]+|[^@<>\s]+@[^@<>\s]+)>", r"\1", t)
    t = html.escape(t, quote=False)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)


@st.cache_data(show_spinner=False)
def aviso_a_pdf(texto, version="", fecha=""):
    """El texto del aviso (markdown) convertido a un PDF listo para descargar. Devuelve los bytes, o b'' si no se pudo armar."""
    try:
        import io
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_JUSTIFY
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        base = ParagraphStyle("b", fontName="Helvetica", fontSize=9.5, leading=13, alignment=TA_JUSTIFY, spaceAfter=6)
        h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=18, alignment=0, textColor=colors.HexColor("#164E80"), spaceAfter=8)
        h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=11, leading=14, alignment=0, textColor=colors.HexColor("#164E80"), spaceBefore=8, spaceAfter=4)
        celda = ParagraphStyle("c", parent=base, fontSize=8, leading=10, alignment=0, spaceAfter=0)
        celda_h = ParagraphStyle("ch", parent=celda, fontName="Helvetica-Bold", textColor=colors.white)
        piezas, vinetas, tabla = [], [], []

        def cerrar_vinetas():
            if vinetas:
                piezas.append(ListFlowable([ListItem(Paragraph(_md_inline(v), base)) for v in vinetas], bulletType="bullet", start="•", leftIndent=14))
                vinetas.clear()

        def cerrar_tabla():
            if tabla:
                filas = [[Paragraph(_md_inline(c), celda_h if i == 0 else celda) for c in f] for i, f in enumerate(tabla)]
                ancho = 7.0 * inch
                t = Table(filas, colWidths=[ancho * 0.2, ancho * 0.45, ancho * 0.35], repeatRows=1)
                t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#164E80")), ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                                       ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                piezas.extend([t, Spacer(1, 6)])
                tabla.clear()

        for linea in str(texto).splitlines():
            ln = linea.strip()
            if ln.startswith("|"):
                cerrar_vinetas()
                celdas = [c.strip() for c in ln.strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in celdas):
                    tabla.append(celdas)
                continue
            cerrar_tabla()
            if ln.startswith("- "):
                vinetas.append(ln[2:].strip())
                continue
            cerrar_vinetas()
            if not ln:
                continue
            if ln.startswith("## "):
                piezas.append(Paragraph(_md_inline(ln[3:]), h2))
            elif ln.startswith("# "):
                piezas.append(Paragraph(_md_inline(ln[2:]), h1))
            else:
                piezas.append(Paragraph(_md_inline(ln), base))
        cerrar_vinetas()
        cerrar_tabla()
        pie = "Aviso de privacidad y tratamiento de datos personales" + (f" · Versión {version}" if version else "") + (f" · {fecha}" if fecha else "")

        def _pie(c, d):
            c.saveState()
            c.setFont("Helvetica", 8)
            c.setFillColor(colors.HexColor("#64748B"))
            c.drawString(0.75 * inch, 0.5 * inch, pie)
            c.drawRightString(letter[0] - 0.75 * inch, 0.5 * inch, f"Página {d.page}")
            c.restoreState()

        buf = io.BytesIO()
        SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch, topMargin=0.75 * inch, bottomMargin=0.8 * inch,
                          title="Aviso de privacidad - SINCO A&F", author="SINCOSOFT S.A.S.").build(piezas, onFirstPage=_pie, onLaterPages=_pie)
        return buf.getvalue()
    except Exception:
        return b""


def _boton_descarga_pdf(datos, key):
    """Botón «Descargar aviso de privacidad (PDF)» (ancho completo, borde azul, ícono de descarga). Solo si hay texto del aviso y el PDF se pudo armar; on_click="ignore" para que la ventana no se cierre."""
    if not datos["aviso_texto"]:
        return
    pdf = aviso_a_pdf(datos["aviso_texto"], datos["aviso_version"], datos["aviso_fecha"])
    if pdf:
        st.download_button("Descargar aviso de privacidad (PDF)", data=pdf, file_name="Aviso_de_privacidad_SINCO_AyF.pdf", mime="application/pdf",
                           key=key, icon=":material/download:", use_container_width=True, on_click="ignore")


def _info_lectura(datos):
    """Pantalla 2 simplificada (22-dic-2026): una frase, la versión y la política en una línea, y el acceso al documento completo (se despliega aquí mismo, antes de aceptar)."""
    st.markdown('<div class="cs-lec-intro">Consulta la información relacionada con la recolección, uso, almacenamiento y tratamiento de tus datos personales.</div>'
                f'<div class="cs-lec-ver">Versión {html.escape(datos["aviso_version"])}' + (f' · {html.escape(datos["aviso_fecha"])}' if datos["aviso_fecha"] else "") +
                f' · Consulta también la <a href="{POLITICA_URL}" target="_blank" rel="noopener noreferrer">{html.escape(POLITICA_NOMBRE)} ↗</a> (versión vigente {html.escape(POLITICA_VERSION_INFORMATIVA)})</div>', unsafe_allow_html=True)
    if datos["aviso_texto"]:
        # 28-dic-2026: el botón «Aceptar y continuar» exige que el cliente haya ABIERTO este documento (solo prueba que lo abrió, no que lo leyó); la marca queda aunque luego lo cierre.
        exp = st.expander("📄 Consultar documento completo ↗", key="_consent_exp_doc", on_change="rerun")
        with exp:
            with st.container(height=210, border=False):
                st.markdown(datos["aviso_texto"])
        if exp.open:
            st.session_state["_consent_doc_abierto"] = True
        _boton_descarga_pdf(datos, "_consent_btn_pdf")                  # debajo de «Consultar documento completo»
    elif datos["aviso_url"]:
        st.markdown(f'<a href="{html.escape(datos["aviso_url"])}" target="_blank" rel="noopener noreferrer">Consultar documento completo ↗</a>', unsafe_allow_html=True)


def documento_abierto(datos):
    """True si el cliente ya abrió «Consultar documento completo». Si no hay texto del aviso para mostrar aquí (solo un enlace externo) no se puede saber y no se bloquea."""
    return bool(st.session_state.get("_consent_doc_abierto")) or not datos["aviso_texto"]


def _paso_completo(datos, version_app):
    """Pantalla de protección de datos (paso 2 de 2; reemplaza al formulario, ya no es ventana emergente): aviso, las dos casillas obligatorias, «Aceptar y continuar» y «Volver»."""
    correo = st.session_state.get("_consent_correo", "")
    _cabecera_lectura()
    _info_lectura(datos)
    st.markdown(f'<div class="cs-correo">Aceptas con el correo: <b>{html.escape(correo)}</b></div>', unsafe_allow_html=True)
    st.markdown(f'<div class="cs-lee">{_ICONO_DOC}<span>Lee y confirma las siguientes autorizaciones</span></div>', unsafe_allow_html=True)
    st.markdown('<div class="cs-aut"><div class="h">1. Autorización de tratamiento de datos</div><div class="p">He leído el Aviso de Privacidad y autorizo a SINCOSOFT S.A.S. '
                'para el tratamiento de mis datos personales conforme a las finalidades allí descritas.</div></div>', unsafe_allow_html=True)
    acepta_aviso = st.checkbox(TEXTO_AVISO, key="_consent_chk_aviso", value=False)
    doc_abierto = documento_abierto(datos)
    con_decl = declaracion_activa()
    if con_decl:
        st.markdown('<div class="cs-aut"><div class="h">2. Declaración de responsabilidad de la empresa</div><div class="p">Declaro que la empresa que represento cuenta con las autorizaciones '
                    'necesarias para suministrar los datos personales contenidos en el archivo.</div></div>', unsafe_allow_html=True)
    acepta_decl = st.checkbox(TEXTO_DECLARACION, key="_consent_chk_decl", value=False) if con_decl else True
    if not doc_abierto:
        st.markdown('<div class="cs-nota-lec">Abre «Consultar documento completo» para poder continuar.</div>', unsafe_allow_html=True)
    if not (acepta_aviso and acepta_decl):
        st.markdown('<div class="cs-nota-lec">Debes completar ambas autorizaciones.</div>', unsafe_allow_html=True)
    for m in st.session_state.get("_consent_msgs") or []:
        _aviso(m)
    hubo_fallo = bool(st.session_state.get("_consent_error"))
    c1, c2 = st.columns([3, 1.4])
    with c2:
        volver = st.button("Volver", key="_consent_btn_cambiar", use_container_width=True, on_click=_volver)
    if volver:
        st.rerun()                                              # rerun completo: cierra el modal y deja la pantalla inicial
    with c1:
        pulsado = st.button("REINTENTAR" if hubo_fallo else "Aceptar y continuar", key="_consent_btn_aceptar", type="primary", use_container_width=True, disabled=not (acepta_aviso and acepta_decl and doc_abierto))
    if pulsado:
        st.session_state.pop("_consent_msgs", None)
        st.session_state.pop("_consent_error", None)
        _registrar_todo(datos, version_app, con_decl)


def _limpiar_fase():
    for k in ("_consent_doc_abierto", "_consent_exp_doc", "_consent_paso", "_consent_error", "_consent_msgs", "_consent_campo_err", "_consent_bienvenida", "_consent_identidad"):
        st.session_state.pop(k, None)


def _fase_correo(datos, version_app):
    """Ingreso: correo, nombre y nombre de la empresa en la misma ventana. El nombre se pide siempre: si esa persona (correo + nombre) ya aceptó el aviso vigente pasa a la bienvenida;
    si es nueva (también si el correo ya existe con otro nombre) debe completar la empresa y «Continuar» abre el modal de aceptación."""
    _cabecera(_progreso(1))
    err = st.session_state.get("_consent_campo_err") or {}
    ident = st.session_state.get("_consent_identidad") or {}          # al volver desde la pantalla de protección de datos, los campos reaparecen con lo que se había escrito
    st.session_state.setdefault("_consent_nombre", ident.get("nombre", ""))
    st.session_state.setdefault("_consent_empresa", ident.get("empresa", ""))
    st.markdown('<div class="cs-sec">Datos de acceso</div>', unsafe_allow_html=True)
    correo = st.text_input("Correo electrónico", value=st.session_state.get("_consent_correo", ""), key="_consent_correo_in", placeholder="usuario@empresa.com")
    if err.get("correo") and not correo_valido(correo):          # el error se quita en cuanto el campo deja de estar mal (no queda un aviso viejo junto a un dato ya correcto)
        _error_campo(err["correo"])
    nombre = st.text_input("Nombre completo", key="_consent_nombre", placeholder="Ingresa tu nombre completo")
    if err.get("nombre") and not nombre_valido(nombre):          # el error se quita en cuanto el campo deja de estar mal (no queda un aviso viejo junto a un dato ya correcto)
        _error_campo(err["nombre"])
    empresa = st.text_input("Nombre de la empresa", key="_consent_empresa", placeholder="Ej. Constructora ABC S.A.S.")
    if err.get("empresa") and not empresa_valida(empresa):          # el error se quita en cuanto el campo deja de estar mal (no queda un aviso viejo junto a un dato ya correcto)
        _error_campo(err["empresa"])
    st.markdown(f'<div style="padding-bottom:8px"><div class="cs-info">{_ESCUDO}<div><div class="a">Protección de datos personales</div>'
                f'<div class="b">Para ingresar necesitamos tu autorización para tratar tus datos personales. Antes de aceptar podrás leer el aviso de privacidad completo.</div></div></div></div>', unsafe_allow_html=True)
    for m in st.session_state.get("_consent_msgs") or []:
        _aviso(m)
    hubo_fallo = bool(st.session_state.get("_consent_error"))
    if st.button("Reintentar" if hubo_fallo else "Continuar", key="_consent_btn_correo", type="primary", use_container_width=True):
        c = str(correo or "").strip().lower()
        nombre, empresa = formatear_nombre(nombre), formatear_empresa(empresa)         # 28-dic-2026: nombre con iniciales en mayúscula y empresa en MAYÚSCULAS
        for k in ("_consent_msgs", "_consent_error", "_consent_campo_err"):
            st.session_state.pop(k, None)
        if not correo_valido(c):
            st.session_state["_consent_campo_err"] = {"correo": "Escribe un correo electrónico válido (por ejemplo, usuario@empresa.com)."}
            st.rerun()
        if not nombre_valido(nombre):                           # el nombre se pide siempre: con él se sabe si es la misma persona de un correo ya registrado o una persona nueva
            st.session_state["_consent_campo_err"] = {"nombre": "Escribe tu nombre completo."}
            st.rerun()
        try:
            conocido = bienvenida(datos, c, nombre)
        except Exception:
            st.session_state["_consent_error"] = True
            st.session_state["_consent_msgs"] = ["No pudimos verificar tu aceptación en este momento. Por favor inténtalo de nuevo."]
            st.rerun()
        st.session_state["_consent_correo"] = c
        if conocido is not None:                               # esta persona ya aceptó el aviso vigente: bienvenida (no se exige la empresa)
            st.session_state["_consent_paso"], st.session_state["_consent_bienvenida"] = "bienvenida", conocido
            st.rerun()
        problemas = {}                                          # persona nueva (aunque el correo ya exista con otro nombre): la empresa es obligatoria
        if not empresa_valida(empresa):
            problemas["empresa"] = "Escribe el nombre de tu empresa."
        if problemas:
            st.session_state["_consent_campo_err"] = problemas
            st.rerun()
        st.session_state["_consent_identidad"] = {"nombre": str(nombre).strip(), "empresa": str(empresa).strip()}
        st.session_state["_consent_chk_aviso"] = False         # el modal siempre abre con las casillas SIN marcar
        st.session_state["_consent_chk_decl"] = False
        st.session_state["_consent_doc_abierto"] = False       # y el documento sin abrir: hay que abrirlo para poder aceptar
        st.session_state["_consent_exp_doc"] = False
        st.session_state["_consent_paso"] = "aviso"            # el formulario se oculta y se muestra solo la pantalla de protección de datos personales
        st.rerun()


_ICONO_USUARIO_OK = ('<svg width="38" height="38" viewBox="0 0 24 24" fill="none" stroke="#15803D" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
                     '<circle cx="9" cy="7" r="4"/><path d="M2 21v-1a6 6 0 0 1 6-6h2a6 6 0 0 1 4 1.5"/><path d="m16 19 2 2 4-4"/></svg>')
_ICONO_ESCUDO_OK = ('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#15803D" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
                    '<path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6z"/><path d="m8.5 12 2.5 2.5 4.5-5"/></svg>')


def _fase_bienvenida(datos):
    """Segundo ingreso: reconoce el correo, saluda con el nombre de pila y la empresa y permite entrar directo al asistente."""
    _cabecera()
    correo = st.session_state.get("_consent_correo", "")
    b = st.session_state.get("_consent_bienvenida") or {}
    nombre, empresa = html.escape(str(b.get("nombre") or "")), html.escape(str(b.get("empresa") or ""))      # solo nombre de pila (lo entrega Supabase); se escapa el HTML
    st.markdown(f'<div style="padding-bottom:6px"><div class="cs-bien">{_ICONO_USUARIO_OK}<div class="t">¡Bienvenido nuevamente{", " + nombre if nombre else ""}!</div>'
                + (f'<div class="e">{empresa}</div>' if empresa else "")
                + '<div class="s">Hemos reconocido tu registro.</div></div></div>', unsafe_allow_html=True)
    with st.container(key="cs_aviso_ok"):                                   # tarjeta «Aviso de privacidad aceptado» (14-dic-2026)
        st.markdown(f'<div class="cs-ok-t">{_ICONO_ESCUDO_OK}<span class="n">Aviso de privacidad aceptado</span><span class="ins">Registrado</span></div>'
                    '<div class="cs-ok-p">Has aceptado previamente el Aviso de Privacidad y Tratamiento de Datos Personales de SINCO A&amp;F.</div>', unsafe_allow_html=True)
        if st.button("Consultar aviso de privacidad →", key="_consent_btn_consultar_aviso", type="tertiary"):
            _dialogo_consulta(datos)
        _boton_descarga_pdf(datos, "_consent_btn_pdf_bienvenida")            # debajo de «Consultar aviso de privacidad →», dentro de la tarjeta
    if st.button("Ingresar a la plataforma →", key="_consent_btn_ingresar", type="primary", use_container_width=True):
        _dar_acceso(datos, correo)
    if st.button("Usar otro correo", key="_consent_btn_otro_correo", use_container_width=True):
        _limpiar_fase()
        st.rerun()


def _paso_correo(datos, version_app):
    """Pantalla de ingreso: la ventana de datos o, si el correo ya aceptó, la bienvenida."""
    paso = st.session_state.get("_consent_paso")
    if paso == "bienvenida":
        _fase_bienvenida(datos)
    elif paso == "aviso" and st.session_state.get("_consent_identidad"):
        _paso_completo(datos, version_app)
    else:
        _fase_correo(datos, version_app)


def _pantalla_configuracion_incompleta(faltantes):
    _cabecera()
    _aviso("El control de aceptación está activado pero su configuración está incompleta, por eso la plataforma no puede abrirse. Falta: " + "; ".join(faltantes) + ". Avisa al administrador de la aplicación.")


def exigir(version_app="", logo_b64=""):
    """Si el control está encendido y esta sesión no ha aceptado, muestra la pantalla y DETIENE la app (st.stop). Si está apagado o ya aceptó, no hace nada."""
    if not activo():
        return
    _LOGO["b64"] = str(logo_b64 or "")
    datos, faltantes = configuracion()
    if faltantes:
        _pantalla_configuracion_incompleta(faltantes)
        st.stop()
    if autorizado(datos):
        if st.session_state.pop("_consent_recien", False):
            st.toast("Tu aceptación quedó registrada. ¡Bienvenido!", icon="✅")      # confirmación, una sola vez, justo después de aceptar
        return
    _paso_correo(datos, version_app)
    st.stop()


# ───────────────────────── declaración del cliente (una vez por etapa y sesión) ─────────────────────────
def _declarada(etapa):
    return (st.session_state.get("_decl_ok") or {}).get(int(etapa)) == version_declaracion()


def carga_bloqueada(etapa):
    """True si los cargadores de archivos con terceros de esa etapa deben estar DESHABILITADOS (declaración encendida y todavía sin marcar en esta sesión)."""
    return declaracion_activa() and not _declarada(etapa)


def mostrar_declaracion(etapa, version_app=""):
    """Muestra la declaración del cliente de esa etapa (casilla con el texto aprobado). Al marcarla guarda la evidencia en Supabase; si no se puede guardar, los cargadores siguen deshabilitados y se ofrece reintentar."""
    if not declaracion_activa():
        return
    datos, faltantes = configuracion()
    correo = (st.session_state.get("_consent_ok") or {}).get("correo", "")
    if faltantes or not correo:
        return                                          # sin configuración o sin ingreso aceptado no hay nada que registrar: los cargadores siguen bloqueados y la pantalla de ingreso ya avisa
    if _declarada(etapa):
        st.markdown('<div style="font-size:var(--fs-texto,14px);color:#86EFAC;margin:4px 0 8px 0">✅ Declaración del cliente registrada para esta etapa.</div>', unsafe_allow_html=True)
        return
    marcada = st.checkbox(TEXTO_DECLARACION, key=f"_decl_chk_{int(etapa)}", value=False)
    clave_error = f"_decl_err_{int(etapa)}"
    if marcada and not st.session_state.get(clave_error):
        try:
            guardada = registrar_declaracion(datos, correo, etapa, version_app)
        except Exception:
            guardada = False
        if guardada:
            ok = dict(st.session_state.get("_decl_ok") or {})
            ok[int(etapa)] = version_declaracion()
            st.session_state["_decl_ok"] = ok
            st.rerun()
        st.session_state[clave_error] = True
    if marcada and st.session_state.get(clave_error):
        st.markdown('<div style="font-size:var(--fs-texto,14px);color:#FCA5A5;margin:4px 0">No pudimos guardar tu declaración, por eso todavía no puedes cargar archivos con información de terceros. Inténtalo de nuevo.</div>', unsafe_allow_html=True)
        if st.button("Reintentar", key=f"_decl_btn_{int(etapa)}"):
            st.session_state.pop(clave_error, None)
            st.rerun()
    elif not marcada:
        st.session_state.pop(clave_error, None)
        st.markdown('<div style="font-size:var(--fs-texto,14px);color:#FDE68A;margin:2px 0 6px 0">Marca la declaración para habilitar la carga de archivos con información de terceros.</div>', unsafe_allow_html=True)
