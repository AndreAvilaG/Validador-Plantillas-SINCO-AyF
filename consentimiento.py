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


def bienvenida(datos, correo):
    """Segundo ingreso: None si ese correo NO ha aceptado el aviso vigente; si ya aceptó, {'nombre': nombre de pila, 'empresa': empresa} para el mensaje de bienvenida.
    Si la función nueva todavía no existe en Supabase usa la anterior (solo sí/no) y la bienvenida sale sin datos. Lanza excepción si no se puede consultar."""
    try:
        r = _llamar_rpc(datos["url"], datos["clave"], "consentimiento_bienvenida", {"p_correo": correo, "p_aviso_version": datos["aviso_version"]})
    except Exception:
        return {"nombre": "", "empresa": ""} if ya_acepto(datos, correo) else None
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
_CSS = """<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stSidebarNav"], [data-testid="stAppSkeleton"] { display: none !important; }
.stApp { background: #F1F4F9 !important; }
[data-testid="stMain"] { display: flex !important; flex-direction: column !important; justify-content: center !important; }
[data-testid="stMainBlockContainer"] { max-width: 540px !important; width: 100% !important; margin: 0 auto !important; padding: 26px 30px 24px !important;
    background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 18px; box-shadow: 0 10px 34px rgba(27, 58, 107, .13); }
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] { gap: .55rem !important; }
.cs-cab { background: #2A426E; color: #fff; border-radius: 14px; padding: 16px 14px 14px; text-align: center; margin-bottom: 6px; }
.cs-cab .t1 { font-size: 1.3rem; font-weight: 800; letter-spacing: .2px; }
.cs-cab .t2 { font-size: .98rem; font-weight: 700; margin-top: 2px; }
.cs-cab .t3 { font-size: .8rem; font-weight: 500; margin-top: 2px; opacity: .9; }
.cs-logo { height: 38px; margin-bottom: 6px; }
.cs-info { display: flex; gap: 10px; align-items: flex-start; background: #EEF4FB; border: 1px solid #D5E2F3; border-radius: 12px; padding: 10px 12px; margin: 2px 0 10px; }
.cs-info svg { flex: 0 0 auto; margin-top: 2px; }
.cs-info .a { font-weight: 700; color: #1B3A6B; font-size: .9rem; }
.cs-info .b { color: #475569; font-size: .8rem; line-height: 1.35; margin-top: 1px; }
.cs-doc { border: 1px solid #D5DEEA; border-radius: 10px; padding: 10px 12px; margin-bottom: 8px; background: #F8FAFD; }
.cs-doc .n { font-weight: 700; color: #0F172A; font-size: .92rem; }
.cs-doc .d { font-size: .78rem; color: #64748B; margin: 2px 0 4px; }
.cs-doc .o { font-size: .78rem; color: #64748B; margin-top: 4px; }
.cs-doc a { font-size: .82rem; font-weight: 700; color: #1D5FB8 !important; text-decoration: none; }
.cs-campo-err { color: #B91C1C; font-size: .82rem; font-weight: 600; margin: -4px 0 2px; }
.cs-aviso { border: 1px solid #FCA5A5; background: #FEF2F2; color: #7F1D1D; border-radius: 10px; padding: 10px 12px; margin: 6px 0; font-size: .88rem; }
[data-testid="stMainBlockContainer"] [data-baseweb="checkbox"]:has(input[aria-checked="true"]) > span:first-child, [data-testid="stDialog"] [data-baseweb="checkbox"]:has(input[aria-checked="true"]) > span:first-child { background-color: #1B3A6B !important; border-color: #1B3A6B !important; }
[data-testid="stMainBlockContainer"] [data-testid="stCheckbox"] label[data-selected="true"] > div:nth-of-type(1), [data-testid="stDialog"] [data-testid="stCheckbox"] label[data-selected="true"] > div:nth-of-type(1) { background-color: #1B3A6B !important; border-color: #1B3A6B !important; }
.cs-bien { background: #F0F7F1; border: 1px solid #BFE0C6; border-radius: 12px; padding: 14px 16px; text-align: center; margin: 4px 0 6px; }
.cs-bien .t { font-size: 1.15rem; font-weight: 800; color: #1B3A6B; }
.cs-bien .e { font-size: .95rem; font-weight: 600; color: #334155; margin-top: 2px; }
.cs-bien .s { font-size: .8rem; color: #475569; margin-top: 6px; }
.cs-correo { font-size: .85rem; color: #334155; margin-bottom: 4px; }
[data-testid="stMainBlockContainer"] label p, [data-testid="stDialog"] label p { font-size: .88rem !important; }
[data-testid="stMainBlockContainer"] button[kind="primary"], [data-testid="stDialog"] button[kind="primary"] { background: #1B3A6B !important; border-color: #1B3A6B !important; color: #fff !important; font-weight: 700 !important; border-radius: 10px !important; }
[data-testid="stMainBlockContainer"] button[kind="primary"]:hover:not(:disabled), [data-testid="stDialog"] button[kind="primary"]:hover:not(:disabled) { background: #14305C !important; }
[data-testid="stMainBlockContainer"] button[kind="primary"]:disabled, [data-testid="stDialog"] button[kind="primary"]:disabled { background: #CBD5E1 !important; border-color: #CBD5E1 !important; color: #64748B !important; }
[data-testid="stMainBlockContainer"] button[kind="secondary"], [data-testid="stDialog"] button[kind="secondary"] { border-radius: 10px !important; border: 1px solid #BFCBDD !important; color: #1B3A6B !important; background: #fff !important; font-weight: 600 !important; }
@media (max-width: 640px) { [data-testid="stMainBlockContainer"] { padding: 18px 16px 18px !important; border-radius: 14px; margin: 0 .35rem !important; width: auto !important; } .cs-cab .t1 { font-size: 1.15rem; } }
</style>"""

_ESCUDO = ('<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#1B3A6B" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
           '<path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3z"/><path d="M9 12l2 2 4-4"/></svg>')

_LOGO = {"b64": ""}          # logo de SINCO que la app le pasa a exigir(); sin logo, la pantalla sale igual (solo con texto)


def _cabecera():
    logo = (f'<img class="cs-logo" src="data:image/png;base64,{_LOGO["b64"]}" alt="SINCO ERP">' if _LOGO["b64"] else "")
    st.markdown(_CSS + '<div class="cs-cab">' + logo + '<div class="t1">SINCO A&amp;F</div><div class="t2">Bienvenido a nuestra plataforma</div><div class="t3">Asistente y Validador de Migración</div></div>', unsafe_allow_html=True)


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
    """«Volver» del modal: cierra el modal, deja la pantalla de datos para corregirlos y desmarca las casillas."""
    for k in ("_consent_error", "_consent_msgs"):
        st.session_state.pop(k, None)
    st.session_state["_consent_chk_aviso"] = False
    st.session_state["_consent_chk_decl"] = False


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
            _dar_acceso(datos, correo, registrada=True)
        raise RuntimeError("Supabase no confirmó el registro")
    except Exception:
        st.session_state["_consent_error"] = True
        st.session_state["_consent_msgs"] = ["No pudimos guardar tu aceptación, por eso todavía no puedes ingresar. Verifica tu conexión e inténtalo de nuevo con el botón."]
        st.rerun(scope="fragment")


@st.dialog("Protección de datos personales", width="medium")
def _paso_completo(datos, version_app):
    """Ventana modal: aviso (con desplazamiento interno), las dos casillas obligatorias, «Aceptar y continuar» y «Volver»."""
    correo = st.session_state.get("_consent_correo", "")
    st.markdown(f'<div class="cs-correo">Correo: <b>{html.escape(correo)}</b></div>', unsafe_allow_html=True)
    _documentos(datos)
    acepta_aviso = st.checkbox(TEXTO_AVISO, key="_consent_chk_aviso", value=False)
    con_decl = declaracion_activa()
    acepta_decl = st.checkbox(TEXTO_DECLARACION, key="_consent_chk_decl", value=False) if con_decl else True
    for m in st.session_state.get("_consent_msgs") or []:
        _aviso(m)
    hubo_fallo = bool(st.session_state.get("_consent_error"))
    c1, c2 = st.columns([3, 1.4])
    with c2:
        volver = st.button("Volver", key="_consent_btn_cambiar", use_container_width=True, on_click=_volver)
    if volver:
        st.rerun()                                              # rerun completo: cierra el modal y deja la pantalla inicial
    with c1:
        pulsado = st.button("REINTENTAR" if hubo_fallo else "Aceptar y continuar", key="_consent_btn_aceptar", type="primary", use_container_width=True, disabled=not (acepta_aviso and acepta_decl))
    if pulsado:
        st.session_state.pop("_consent_msgs", None)
        st.session_state.pop("_consent_error", None)
        _registrar_todo(datos, version_app, con_decl)


def _limpiar_fase():
    for k in ("_consent_paso", "_consent_error", "_consent_msgs", "_consent_campo_err", "_consent_bienvenida", "_consent_identidad"):
        st.session_state.pop(k, None)


def _fase_correo(datos):
    """Ingreso: solo el correo. Si ya aceptó el aviso vigente → bienvenida; si no → pide nombre y empresa y la aceptación."""
    _cabecera()
    err = st.session_state.get("_consent_campo_err") or {}
    correo = st.text_input("Correo electrónico", value=st.session_state.get("_consent_correo", ""), key="_consent_correo_in", placeholder="usuario@empresa.com")
    if err.get("correo"):
        _error_campo(err["correo"])
    for m in st.session_state.get("_consent_msgs") or []:
        _aviso(m)
    hubo_fallo = bool(st.session_state.get("_consent_error"))
    if st.button("Reintentar" if hubo_fallo else "Continuar", key="_consent_btn_correo", type="primary", use_container_width=True):
        c = str(correo or "").strip().lower()
        for k in ("_consent_msgs", "_consent_error", "_consent_campo_err"):
            st.session_state.pop(k, None)
        if not correo_valido(c):
            st.session_state["_consent_campo_err"] = {"correo": "Escribe un correo electrónico válido (por ejemplo, usuario@empresa.com)."}
            st.rerun()
        try:
            conocido = bienvenida(datos, c)
        except Exception:
            st.session_state["_consent_error"] = True
            st.session_state["_consent_msgs"] = ["No pudimos verificar tu aceptación en este momento. Por favor inténtalo de nuevo."]
            st.rerun()
        st.session_state["_consent_correo"] = c
        if conocido is not None:
            st.session_state["_consent_paso"], st.session_state["_consent_bienvenida"] = "bienvenida", conocido
        else:
            st.session_state["_consent_paso"] = "datos"
        st.rerun()


def _fase_bienvenida(datos):
    """Segundo ingreso: reconoce el correo, saluda con el nombre de pila y la empresa y permite entrar directo al asistente."""
    _cabecera()
    correo = st.session_state.get("_consent_correo", "")
    b = st.session_state.get("_consent_bienvenida") or {}
    nombre, empresa = html.escape(str(b.get("nombre") or "")), html.escape(str(b.get("empresa") or ""))
    st.markdown(f'<div style="padding-bottom:8px"><div class="cs-bien"><div class="t">¡Bienvenido de nuevo{", " + nombre if nombre else ""}!</div>'
                + (f'<div class="e">{empresa}</div>' if empresa else "")
                + f'<div class="s">Ya aceptaste el Aviso de Privacidad vigente (versión {html.escape(datos["aviso_version"])}). Puedes ingresar directamente al asistente.</div></div></div>', unsafe_allow_html=True)
    if st.button("Ingresar al asistente", key="_consent_btn_ingresar", type="primary", use_container_width=True):
        _dar_acceso(datos, correo)
    if st.button("Usar otro correo", key="_consent_btn_otro_correo", use_container_width=True):
        _limpiar_fase()
        st.rerun()


def _fase_datos(datos, version_app):
    """Primer ingreso: nombre y nombre de la empresa (las mismas validaciones de siempre) + aviso corto + «Continuar», que abre el modal de aceptación."""
    _cabecera()
    err = st.session_state.get("_consent_campo_err") or {}
    st.text_input("Correo electrónico", value=st.session_state.get("_consent_correo", ""), disabled=True, key="_consent_correo_fijo")
    nombre = st.text_input("Nombre completo", key="_consent_nombre", placeholder="Ingresa tu nombre completo")
    if err.get("nombre"):
        _error_campo(err["nombre"])
    empresa = st.text_input("Nombre de la empresa", key="_consent_empresa", placeholder="Ej. Constructora ABC S.A.S.")
    if err.get("empresa"):
        _error_campo(err["empresa"])
    st.markdown(f'<div style="padding-bottom:8px"><div class="cs-info">{_ESCUDO}<div><div class="a">Protección de datos personales</div>'
                f'<div class="b">Para ingresar necesitamos tu autorización para tratar tus datos personales. Antes de aceptar podrás leer el aviso de privacidad completo.</div></div></div></div>', unsafe_allow_html=True)
    if st.button("📄 Consultar aviso de privacidad", key="_consent_btn_aviso", use_container_width=True):
        _dialogo_consulta(datos)
    for m in st.session_state.get("_consent_msgs") or []:
        _aviso(m)
    if st.button("Continuar", key="_consent_btn_datos", type="primary", use_container_width=True):
        for k in ("_consent_msgs", "_consent_error", "_consent_campo_err"):
            st.session_state.pop(k, None)
        problemas = {}
        if not nombre_valido(nombre):
            problemas["nombre"] = "Escribe tu nombre completo."
        if not empresa_valida(empresa):
            problemas["empresa"] = "Escribe el nombre de tu empresa."
        if problemas:
            st.session_state["_consent_campo_err"] = problemas
            st.rerun()
        st.session_state["_consent_identidad"] = {"nombre": str(nombre).strip(), "empresa": str(empresa).strip()}
        st.session_state["_consent_chk_aviso"] = False         # el modal siempre abre con las casillas SIN marcar
        st.session_state["_consent_chk_decl"] = False
        _paso_completo(datos, version_app)
    if st.button("← Cambiar correo", key="_consent_btn_otro_correo", use_container_width=True):
        _limpiar_fase()
        st.rerun()


def _paso_correo(datos, version_app):
    """Elige la fase de la pantalla de ingreso: correo → (bienvenida si ya aceptó | datos + modal si es la primera vez)."""
    paso = st.session_state.get("_consent_paso")
    if paso == "bienvenida":
        _fase_bienvenida(datos)
    elif paso == "datos":
        _fase_datos(datos, version_app)
    else:
        _fase_correo(datos)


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
        st.markdown('<div style="font-size:12px;color:#86EFAC;margin:4px 0 8px 0">✅ Declaración del cliente registrada para esta etapa.</div>', unsafe_allow_html=True)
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
        st.markdown('<div style="font-size:12px;color:#FCA5A5;margin:4px 0">No pudimos guardar tu declaración, por eso todavía no puedes cargar archivos con información de terceros. Inténtalo de nuevo.</div>', unsafe_allow_html=True)
        if st.button("Reintentar", key=f"_decl_btn_{int(etapa)}"):
            st.session_state.pop(clave_error, None)
            st.rerun()
    elif not marcada:
        st.session_state.pop(clave_error, None)
        st.markdown('<div style="font-size:11px;color:#FDE68A;margin:2px 0 6px 0">Marca la declaración para habilitar la carga de archivos con información de terceros.</div>', unsafe_allow_html=True)
