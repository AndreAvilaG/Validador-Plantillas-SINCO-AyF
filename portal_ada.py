"""ADA — Portal de gestión y seguimiento (SINCO A&F).

Qué es: UNA sola entrada (…/?portal=1) con menú lateral para las dos consultas internas: «Seguimiento de clientes» y «Auditoría de aceptaciones».
Cada persona entra con el código de SU perfil; el perfil decide qué ve: seguimiento, auditoría y exportar son permisos independientes.

Cómo protege los datos:
  * Los permisos se comprueban DENTRO de la base (funciones portal_* de portal_ada_supabase.sql). Ocultar un elemento del menú es solo comodidad:
    aunque alguien pidiera la lectura directamente, la base la negaría sin el permiso.
  * Exportar exige el permiso «exportar» además del de auditoría.
  * Solo lee: no modifica ni borra nada (y el historial de aceptaciones queda protegido en la base).
  * Todo texto que escribió un usuario se muestra como texto (nunca como HTML); al exportar a Excel o CSV se neutraliza para que no se ejecute como fórmula.
El panel de seguimiento (?panel=1) y la auditoría (?auditoria=1) siguen funcionando como antes mientras no se retiren.
"""
from datetime import datetime, timezone

import auditoria_aceptaciones as _aud
import panel_seguimiento as _ps

SECCIONES = (("seguimiento", "Seguimiento de clientes", ":material/monitoring:", "seguimiento"),
             ("auditoria", "Auditoría de aceptaciones", ":material/fact_check:", "auditoria"))
TAMANOS_PAGINA = (10, 25, 50, 100)
COLUMNAS = _aud.COLUMNAS[:6]          # el portal no muestra ni exporta «Versión de la app» (la auditoría vieja, ?auditoria=1, no cambia)
ORDENES = (("fecha", "Fecha y hora"), ("nombre", "Nombre"), ("correo", "Correo"), ("empresa", "Empresa"), ("version", "Versión del aviso"))
SEGUNDOS_VIGENCIA = 300

MENSAJES = dict(_ps.MENSAJES_ERROR)
MENSAJES["sin_permiso"] = "Tu perfil no tiene permiso para ver esto."
MENSAJES["codigo_incorrecto"] = "El código no es correcto."
MENSAJES["sin_configurar"] = "El portal todavía no tiene perfiles configurados."
CLAVES_SESION = ("_ada_codigo", "_ada_sesion", "_ada_seccion", "_ada_aud_cache", "_ada_aud_filtros", "_ada_aud_pagina",
                 "_panel_codigo", "_panel_datos", "_panel_cargado", "_panel_historial", "_panel_vista")


# ───────────────────────── lógica sin pantalla (se prueba aparte) ─────────────────────────
def secciones_permitidas(permisos):
    """Las secciones del menú que el perfil puede ver, en orden. Es solo para dibujar el menú: la base vuelve a comprobar cada lectura."""
    permisos = set(permisos or [])
    return [(clave, texto, icono) for clave, texto, icono, permiso in SECCIONES if permiso in permisos]


def total_paginas(total, tamano):
    return max(1, -(-int(total or 0) // max(1, int(tamano or 1))))


def acotar_pagina(pagina, total, tamano):
    return min(max(1, int(pagina or 1)), total_paginas(total, tamano))


def rango_mostrado(pagina, total, tamano):
    """(primera, última) fila visible de la página, para «Mostrando 1–25 de 140». (0, 0) si no hay filas."""
    if not total:
        return 0, 0
    desde = (pagina - 1) * tamano + 1
    return desde, min(total, pagina * tamano)


def parametros_filtros(f):
    """Filtros de pantalla → parámetros de la base (solo los que se usan)."""
    p = {"p_buscar": (f.get("buscar") or "").strip() or None,
         "p_empresa": None if f.get("empresa") in (None, "", "Todas") else f["empresa"],
         "p_version": None if f.get("version") in (None, "", "Todas") else f["version"],
         "p_desde": f["desde"].isoformat() if f.get("desde") else None,
         "p_hasta": f["hasta"].isoformat() if f.get("hasta") else None}
    return p


def parametros_pagina(codigo, f, pagina, tamano, orden, direccion):
    p = {"p_codigo": codigo, **parametros_filtros(f), "p_orden": orden, "p_direccion": direccion,
         "p_limite": int(tamano), "p_desplazamiento": (int(pagina) - 1) * int(tamano)}
    return p


def hay_filtros(f):
    return any([(f.get("buscar") or "").strip(), f.get("empresa") not in (None, "", "Todas"), f.get("version") not in (None, "", "Todas"), f.get("desde"), f.get("hasta")])


def rango_de_fechas(valor):
    """Lo que devuelve el selector de fechas → (desde, hasta, incompleto). Con una sola fecha elegida el rango aún no está completo."""
    fechas = [d for d in (valor if isinstance(valor, (list, tuple)) else [valor]) if d]
    if len(fechas) == 2:
        return fechas[0], fechas[1], False
    return None, None, len(fechas) == 1


def detalle_de_fila(fila):
    """Pares (etiqueta, valor) para la vista de detalle de una aceptación: todos los campos, como texto."""
    d = fila.get(COLUMNAS[0])
    return [("Fecha y hora (Colombia)", d.strftime("%d/%m/%Y %H:%M:%S") if d else "—")] + [(c, str(fila.get(c) or "—")) for c in COLUMNAS[1:]]


# ───────────────────────── banda con los logos ─────────────────────────
_LOGOS = {"erp": "", "ps": ""}          # los pasa la app (los mismos del validador); sin logos, la banda sale igual con solo el texto


def _logo(b64, alto, descripcion):
    b64 = "".join(c for c in str(b64 or "") if c.isalnum() or c in "+/=")           # solo caracteres de base64: nada que pueda cerrar la etiqueta
    return f'<img src="data:image/png;base64,{b64}" height="{alto}" alt="{descripcion}" style="vertical-align:middle;display:inline-block;">' if b64 else ""


def html_banda(titulo, subtitulo, logo_erp="", logo_ps=""):
    """Banda azul de arriba (la misma del validador) con el logo de SINCO ERP a la izquierda y el de Proyectos y Servicios a la derecha. `titulo` y `subtitulo` son texto fijo."""
    erp = _logo(logo_erp, 44, "SINCO ERP")
    ps = _logo(logo_ps, 48, "Proyectos y Servicios")
    return ('<div style="background:linear-gradient(135deg,#1B3A6B 0%,#4A7FB5 100%);padding:14px 28px;border-radius:14px;margin-bottom:18px;display:flex;align-items:center;gap:24px;'
            'box-shadow:0 4px 18px rgba(27,58,107,0.25);flex-wrap:wrap">'
            + (f'<div>{erp}</div><div style="width:1px;height:44px;background:rgba(255,255,255,0.25)"></div>' if erp else "")
            + f'<div><div style="color:#FFFFFF;font-size:24px;font-weight:700;line-height:1.2">{titulo}</div>'
              f'<div style="color:#DCE9F8;font-size:14px;margin-top:2px">{subtitulo}</div></div>'
            + (f'<div style="margin-left:auto">{ps}</div>' if ps else "") + '</div>')


def _banda(st, subtitulo):
    st.markdown(html_banda("ADA — Portal de gestión y seguimiento", subtitulo, _LOGOS["erp"], _LOGOS["ps"]), unsafe_allow_html=True)


# ───────────────────────── acceso ─────────────────────────
def _cerrar_sesion(st):
    for k in CLAVES_SESION:
        st.session_state.pop(k, None)


def _estilo(st):
    st.markdown("""<style>
    .stApp { background: #F3F6FB !important; }
    .block-container { max-width: 1360px !important; padding-top: 3.6rem !important; padding-left: 2rem !important; padding-right: 2rem !important; }
    [data-testid="stSidebar"] { background: #1B3A6B !important; }
    [data-testid="stSidebar"] * { color: #FFFFFF; }
    [data-testid="stSidebar"] .stButton > button { justify-content: flex-start; width: 100%; border: 0; border-radius: 10px; min-height: 44px; font-weight: 600;
        background: transparent; color: #DCE9F8; }
    [data-testid="stSidebar"] .stButton > button:hover { background: rgba(255,255,255,.10); color: #FFFFFF; }
    [data-testid="stSidebar"] .stButton > button[kind="primary"] { background: #FFFFFF; color: #1B3A6B; }
    [data-testid="stSidebar"] .stButton > button * { color: #DCE9F8 !important; }
    [data-testid="stSidebar"] .stButton > button:hover * { color: #FFFFFF !important; }
    [data-testid="stSidebar"] .stButton > button[kind="primary"] * { color: #1B3A6B !important; }
    [data-testid="stSidebar"] .stButton > button > div { justify-content: flex-start !important; text-align: left; }
    .ada-marca { font-size: 26px; font-weight: 800; letter-spacing: .5px; margin: 4px 0 0; }
    .ada-sub { font-size: 13px; color: #C9D8EE; margin: 0 0 18px; line-height: 1.4; }
    .ada-perfil { font-size: 12px; color: #C9D8EE; margin: 14px 0 6px; }
    .ada-titulo { font-size: 26px; font-weight: 700; color: #0F1E36; margin: 0; padding: 0; line-height: 1.2; }
    .ada-desc { font-size: 15px; color: #506078; margin: 4px 0 14px; }
    .ms { font-family: "Material Symbols Rounded"; font-weight: normal; font-style: normal; line-height: 1; letter-spacing: normal; text-transform: none; display: inline-block;
          white-space: nowrap; font-feature-settings: "liga"; -webkit-font-feature-settings: "liga"; vertical-align: middle; }
    [data-testid="stSidebar"] .stButton > button { min-height: 50px; font-size: 17px; }
    [data-testid="stSidebar"] .stButton > button p { font-size: 17px; }
    [data-testid="stSidebar"] .stButton > button [data-testid="stIconMaterial"] { font-size: 26px; }
    .ada-tarjeta { background: #FFFFFF; border: 1px solid #D9E2EF; border-radius: 12px; padding: 14px 16px; display: flex; align-items: center; gap: 14px; height: 100%; min-height: 86px; }
    .ada-tarjeta .t { font-size: 13px; color: #506078; font-weight: 600; line-height: 1.25; }
    .ada-tarjeta .v { font-size: 30px; font-weight: 700; color: #0F1E36; line-height: 1.05; }
    .ada-ico { width: 46px; height: 46px; border-radius: 12px; display: flex; align-items: center; justify-content: center; flex: none; }
    .ada-activa { border: 2px solid #1B3A6B; box-shadow: 0 2px 10px rgba(27,58,107,.15); }
    [class*="st-key-ada_card_"] { position: relative; }
    [class*="st-key-ada_card_"] [data-testid="stElementContainer"]:has(.stButton) { position: absolute; inset: 0; z-index: 2; }
    [class*="st-key-ada_card_"] .stButton, [class*="st-key-ada_card_"] .stButton > button { width: 100%; height: 100%; }
    [class*="st-key-ada_card_"] .stButton > button { opacity: 0; cursor: pointer; }
    [class*="st-key-ada_card_"]:hover .ada-tarjeta { border-color: #1B3A6B; }
    [class*="st-key-ada_card_"]:has(button:focus-visible) .ada-tarjeta { outline: 3px solid #4A7FB5; }
    .ada-lista { background: #FFFFFF; border: 1px solid #D9E2EF; border-radius: 12px; overflow-x: auto; }
    .ada-grid { display: grid; grid-template-columns: minmax(200px,2.2fr) minmax(120px,1.3fr) minmax(150px,1.3fr) repeat(4, minmax(78px,.8fr)) minmax(100px,1fr) 32px; gap: 14px; align-items: center; min-width: 1020px; padding: 14px 18px; }
    .ada-cab { background: #F5F8FC; font-size: 12px; font-weight: 700; color: #506078; text-transform: uppercase; letter-spacing: .4px; padding-top: 10px; padding-bottom: 10px; }
    .ada-cliente { border-top: 1px solid #E3EAF4; }
    .ada-cliente > summary { list-style: none; cursor: pointer; }
    .ada-cliente > summary::-webkit-details-marker { display: none; }
    .ada-cliente > summary:hover { background: #F8FAFD; }
    .ada-cliente[open] > summary { background: #F5F8FC; }
    .ada-cliente[open] .chev { transform: rotate(180deg); }
    .ada-cliente .chev { color: #506078; transition: transform .15s; display: flex; }
    .ada-cliente .nom { font-weight: 700; color: #0F1E36; font-size: 15px; }
    .ada-cliente .nit, .ada-cliente .ult { font-size: 13px; color: #506078; }
    .ada-global { font-weight: 700; font-size: 18px; color: #0F1E36; }
    .ada-pct { font-size: 14px; font-weight: 600; color: #0F1E36; }
    .ada-nd { font-size: 13px; color: #7B8BA3; }
    .ada-detalle { padding: 6px 18px 18px 18px; background: #F5F8FC; border-top: 1px solid #E3EAF4; min-width: 1020px; }
    .ada-atencion { display: flex; gap: 10px; align-items: flex-start; font-size: 14px; color: #33445E; margin: 10px 0 14px; }
    .ada-atencion .ms { color: #A61B1B; }
    .ada-etapas { display: grid; gap: 10px; margin-bottom: 8px; }
    .ada-fila-etapa { display: grid; grid-template-columns: 250px minmax(220px,1fr) minmax(220px,1.2fr); gap: 16px; align-items: center; font-size: 14px; color: #33445E; }
    .ada-fila-etapa .n { font-weight: 600; color: #0F1E36; }
    .ada-fila-etapa .d { color: #506078; font-size: 13px; }
    .ada-subt { font-size: 14px; font-weight: 700; color: #0F1E36; margin: 14px 0 6px; }
    .ada-tabla-pend { width: 100%; border-collapse: collapse; background: #FFFFFF; border: 1px solid #D9E2EF; font-size: 14px; color: #33445E; }
    .ada-tabla-pend th { text-align: left; font-size: 12px; text-transform: uppercase; color: #506078; padding: 8px 12px; background: #EDF2F9; }
    .ada-tabla-pend td { padding: 8px 12px; border-top: 1px solid #E3EAF4; }
    .ada-ok { display: flex; gap: 8px; align-items: center; color: #14693A; font-size: 14px; margin-top: 10px; }
    .ada-sin-id { display: flex; gap: 8px; align-items: center; font-size: 14px; color: #33445E; margin-top: 10px; }
    .ada-nota { font-size: 13px; color: #506078; margin: 6px 0 14px; }
    .ada-seccion { font-size: 18px; font-weight: 700; color: #0F1E36; margin: 18px 0 8px; }
    </style>""", unsafe_allow_html=True)


def _pantalla_de_acceso(st, cfg):
    _banda(st, "Acceso con el código de tu perfil")
    with st.form("ada_acceso"):
        codigo = st.text_input("Código de acceso", type="password", key="ada_codigo_in")
        entrar = st.form_submit_button("Entrar", width="stretch")
    if not entrar:
        return
    if not codigo.strip():
        st.error("Escribe tu código de acceso.")
        return
    try:
        with st.spinner("Verificando…"):
            r = _ps.consultar(cfg[0], cfg[1], "portal_sesion", {"p_codigo": codigo.strip()})
    except _ps.ErrorPanel as e:
        st.error(MENSAJES.get(e.tipo, MENSAJES["sin_conexion"]))
        return
    st.session_state["_ada_codigo"] = codigo.strip()
    st.session_state["_ada_sesion"] = {"perfil": r.get("perfil"), "permisos": list(r.get("permisos") or [])}
    st.session_state["_panel_codigo"] = codigo.strip()
    st.rerun()


def _barra_lateral(st, sesion, secciones, actual):
    with st.sidebar:
        st.markdown('<div class="ada-marca">ADA</div><div class="ada-sub">Portal de gestión y seguimiento</div>', unsafe_allow_html=True)
        for clave, texto, icono in secciones:
            if st.button(texto, icon=icono, key=f"ada_menu_{clave}", type="primary" if clave == actual else "secondary", width="stretch"):
                if clave != actual:
                    st.session_state["_ada_seccion"] = clave
                    st.session_state.pop("_panel_vista", None)
                    st.rerun()
        st.markdown(f'<div class="ada-perfil">Perfil: {_ps._e(sesion.get("perfil") or "")}</div>', unsafe_allow_html=True)
        if st.button("Cerrar sesión", icon=":material/logout:", key="ada_salir", width="stretch"):
            _cerrar_sesion(st)
            st.rerun()


def _volver_a_acceso(st, tipo):
    _cerrar_sesion(st)
    st.session_state["_ada_aviso"] = MENSAJES.get(tipo, MENSAJES["sin_conexion"])
    st.rerun()



# ───────────────────────── vistas (HTML) del seguimiento ─────────────────────────
TONOS = {"neutro": ("#1B3A6B", "#EAF0F8"), "completado": ("#14693A", "#E4F4EA"), "requiere_correcciones": ("#A61B1B", "#FBE9E9"),
         "en_proceso": ("#7A4504", "#FCF1D6"), "inactivos": ("#506078", "#EDF0F5")}
TARJETAS = (("todos", "Clientes registrados", "groups", "neutro"), ("completado", "Completados", "task_alt", "completado"),
            ("requiere_correcciones", "Requieren correcciones", "error", "requiere_correcciones"), ("en_proceso", "En proceso", "pending", "en_proceso"),
            ("inactivos", f"Sin actividad hace más de {_ps.DIAS_SIN_ACTIVIDAD} días", "schedule", "inactivos"))


def icono(nombre, tamano=22):
    """Ícono de Material Symbols (el mismo juego de íconos del validador)."""
    return f'<span class="ms" style="font-size:{int(tamano)}px" aria-hidden="true">{nombre}</span>'


def html_tarjeta(nombre_icono, titulo, valor, tono="neutro", activa=False):
    color, fondo = TONOS.get(tono, TONOS["neutro"])
    return (f'<div class="ada-tarjeta{" ada-activa" if activa else ""}"><div class="ada-ico" style="background:{fondo};color:{color}">{icono(nombre_icono, 24)}</div>'
            f'<div><div class="v">{valor}</div><div class="t">{titulo}</div></div></div>')


def _mini_etapa(e):
    if not e["aplica"]:
        return '<div class="ada-etapa"><span class="ada-nd">No aplica</span></div>'
    v = _ps.pct_visible(e["pct"], e["estado"])
    return f'<div class="ada-etapa"><span class="ada-pct">{v}%</span>{_ps._barra(v, _ps.ESTADOS[e["estado"]]["barra"], 6)}</div>'


def html_detalle_cliente(c):
    """Lo que se despliega de un cliente: qué requiere atención, cada etapa con su avance y las inconsistencias pendientes (categoría, columna y casos)."""
    a = c["analisis"]
    etapas = []
    for n in sorted(a["etapas"]):
        e = a["etapas"][n]
        if not e["aplica"]:
            etapas.append(f'<div class="ada-fila-etapa"><div class="n">Etapa {n} · {_ps.NOMBRES_ETAPA[n]}</div><div class="ada-nd">No aplica</div><div></div></div>')
            continue
        v = _ps.pct_visible(e["pct"], e["estado"])
        etapas.append(f'<div class="ada-fila-etapa"><div class="n">Etapa {n} · {_ps.NOMBRES_ETAPA[n]}</div>'
                      f'<div style="display:flex;align-items:center;gap:10px"><div style="flex:1">{_ps._barra(v, _ps.ESTADOS[e["estado"]]["barra"], 8)}</div><b>{v}%</b>{_ps._chip(e["estado"])}</div>'
                      f'<div class="d">{_ps._e(_ps._detalle_texto_etapa(e, a["etapas"]))}</div></div>')
    pend = []
    for n, e in sorted(a["etapas"].items()):
        if e["estado"] != "requiere_correcciones":
            continue
        filas = "".join(f'<tr><td>{_ps._e(_ps.nombre_visible(p["plantilla"]))}</td><td><b>{_ps._e(p["que_falta"])}</b></td><td>{_ps._e(p["columna"])}</td>'
                        f'<td style="text-align:right"><b>{_ps.miles(p["casos"])}</b></td></tr>' for p in _ps.pendientes_de(e["cargadas"]))
        if filas:
            pend.append(f'<div class="ada-subt">Inconsistencias de la Etapa {n}</div><table class="ada-tabla-pend"><thead><tr><th>Plantilla</th><th>Qué falta</th><th>Columna</th>'
                        f'<th style="text-align:right">Casos</th></tr></thead><tbody>{filas}</tbody></table>')
    cierre = "".join(pend) if pend else '<div class="ada-ok">' + icono("check_circle", 20) + ' Sin inconsistencias pendientes en las plantillas cargadas.</div>'
    return (f'<div class="ada-atencion">{icono("flag", 20)}<div><b>Requiere atención</b><br>{_ps._e(_ps.requiere_atencion(a))}</div></div>'
            f'<div class="ada-etapas">{"".join(etapas)}</div>{cierre}'
            '<div class="ada-nota">Solo se registran la categoría del error, la columna y la cantidad de casos; no se guardan valores de celdas ni datos de terceros.</div>')


def html_lista_clientes(clientes, sin_identificar, ahora):
    cab = "".join(f"<div>{t}</div>" for t in ("Cliente", "Avance global", "Estado", "Etapa 1", "Etapa 2", "Etapa 3", "Etapa 4", "Última actividad", ""))
    filas = []
    for c in clientes:
        a = c["analisis"]
        v = _ps.pct_visible(a["pct"], a["estado"])
        ultima = _ps.hace_texto(c["ultima"], ahora)
        marca = f'<span style="color:#7A4504;font-weight:700">● {ultima}</span>' if _ps.inactivo(c, ahora) else ultima
        filas.append(
            '<details class="ada-cliente"><summary class="ada-grid">'
            f'<div><div class="nom">{_ps._e(c["nombre"])}</div><div class="nit">NIT {_ps._e(_ps.nit_con_puntos(c["nit"]))}</div></div>'
            f'<div><span class="ada-global">{v}%</span>{_ps._barra(v, _ps.ESTADOS[a["estado"]]["barra"], 8)}</div>'
            f'<div>{_ps._chip(a["estado"])}</div>' + "".join(_mini_etapa(a["etapas"][n]) for n in (1, 2, 3, 4))
            + f'<div class="ult">{marca}</div><div class="chev">{icono("expand_more", 24)}</div></summary>'
            f'<div class="ada-detalle">{html_detalle_cliente(c)}</div></details>')
    recientes = [x for x in sin_identificar or [] if (_ps._numero(x.get("usos_14_dias")) or 0) > 0]
    extra = ""
    if recientes:
        usos = sum(int(_ps._numero(x.get("usos_14_dias")) or 0) for x in recientes)
        extra = (f'<div class="ada-sin-id">{icono("help", 20)} <b>Uso sin NIT:</b> {usos} validaciones sin NIT en las últimas 2 semanas. '
                 'No se puede calcular el avance de un cliente sin identificar.</div>')
    return f'<div class="ada-lista"><div class="ada-grid ada-cab">{cab}</div>{"".join(filas)}</div>{extra}'


# ───────────────────────── seguimiento ─────────────────────────
def _seccion_seguimiento(st, pd, cfg):
    ahora = datetime.now(timezone.utc)
    if not st.session_state.get("_panel_datos"):
        try:
            with st.spinner("Cargando seguimiento…"):
                _ps._pedir_resumen(st, cfg, portal=True)
        except _ps.ErrorPanel as e:
            if e.tipo in ("codigo_incorrecto", "bloqueado", "sin_configurar"):
                _volver_a_acceso(st, e.tipo)
            st.error(MENSAJES.get(e.tipo, MENSAJES["sin_conexion"]))
            return
    elif (ahora - st.session_state.get("_panel_cargado", ahora)).total_seconds() > _ps.REFRESCO_AUTOMATICO_SEG:
        if not _ps._con_aviso_si_falla(st, cfg, portal=True):
            _volver_a_acceso(st, "sin_conexion")
    datos = st.session_state["_panel_datos"]
    clientes = _ps.agrupar_clientes(datos.get("avance"))
    cliente = next((c for c in clientes if c["nit"] == st.session_state.get("_panel_vista")), None)
    if cliente is not None:
        _ps._pantalla_detalle(st, pd, cfg, cliente, ahora, portal=True)
        return
    st.session_state.pop("_panel_vista", None)
    t, a = st.columns([5, 1])
    hora = _ps.hora_colombia(st.session_state["_panel_cargado"])
    t.markdown(f'<h1 class="ada-titulo">Seguimiento de clientes</h1><div class="ada-desc">Avance de cada cliente en las cuatro etapas de la migración. Actualizado {hora:%d/%m/%Y %H:%M}.</div>',
               unsafe_allow_html=True)
    if a.button("Actualizar", icon=":material/refresh:", key="ada_seg_actualizar", width="stretch"):
        _ps._con_aviso_si_falla(st, cfg, portal=True)
        st.rerun()
    if not clientes:
        st.info("Todavía no hay clientes con avance registrado.")
        return
    # las tarjetas son los filtros de estado: pulsar una filtra la tabla, pulsar la activa (o «Clientes registrados») vuelve a mostrar todos
    cuentas = _ps.contar_filtros(clientes, ahora)
    filtro = st.session_state.get("_ada_seg_filtro", "todos")
    columnas = st.columns(len(TARJETAS))
    for col, (clave, titulo, ico, tono) in zip(columnas, TARJETAS):
        with col.container(key=f"ada_card_{clave}"):
            st.markdown(html_tarjeta(ico, titulo, cuentas[clave], tono, activa=(clave == filtro and clave != "todos")), unsafe_allow_html=True)
            if st.button(f"{titulo}: {cuentas[clave]}. Filtrar la tabla", key=f"ada_card_btn_{clave}"):
                st.session_state["_ada_seg_filtro"] = "todos" if clave == filtro else clave
                st.rerun()
    b1, b2, b3 = st.columns([3, 2, 1.2])
    texto = b1.text_input("Buscar", key="ada_seg_buscar", placeholder="Nombre del cliente o NIT", icon=":material/search:", label_visibility="collapsed")
    elegido_orden = b2.selectbox("Ordenar por", [t_ for _, t_ in _ps.ORDENES], key="ada_seg_orden", label_visibility="collapsed")
    orden = next(k for k, t_ in _ps.ORDENES if t_ == elegido_orden)
    visibles = _ps.ordenar_clientes(_ps.filtrar_clientes(clientes, filtro, texto, ahora), orden)
    if filtro != "todos" or (texto or "").strip():
        if b3.button("Limpiar filtros", icon=":material/filter_alt_off:", key="ada_seg_limpiar", width="stretch"):
            st.session_state["_ada_seg_filtro"] = "todos"
            st.session_state.pop("ada_seg_buscar", None)
            st.rerun()
    nombre_filtro = dict((k, t_) for k, t_, _, _ in TARJETAS)[filtro]
    st.caption(f"Mostrando {len(visibles)} de {len(clientes)} clientes" + (f" · Filtro: {nombre_filtro}" if filtro != "todos" else "") + ". Pulsa un cliente para ver sus inconsistencias.")
    if visibles or filtro == "todos":
        st.markdown(html_lista_clientes(visibles, datos.get("sin_identificar") if filtro == "todos" else None, ahora), unsafe_allow_html=True)
    if not visibles:
        st.info("Ningún cliente coincide con la búsqueda o el filtro.")
    else:
        opciones = {f"{c['nombre']} — NIT {_ps.nit_con_puntos(c['nit'])}": c["nit"] for c in visibles}
        d1, d2 = st.columns([4, 1.3])
        elegido = d1.selectbox("Ver el historial y la evolución de un cliente", list(opciones), key="ada_seg_empresa")
        d2.markdown("<div style='height:1.9rem'></div>", unsafe_allow_html=True)
        if d2.button("Abrir detalle completo", icon=":material/arrow_forward:", icon_position="right", width="stretch", key="ada_seg_abrir"):
            st.session_state["_panel_vista"] = opciones[elegido]
            st.rerun()
    st.markdown(_ps.html_leyenda(), unsafe_allow_html=True)


# ───────────────────────── auditoría ─────────────────────────
def _pedir_auditoria(st, cfg, f, pagina, tamano, orden, direccion, forzar=False):
    """Una página de aceptaciones (con los indicadores de TODO lo filtrado). Se guarda unos minutos para que escribir o navegar no repita la consulta."""
    codigo = st.session_state["_ada_codigo"]
    clave = repr((sorted((k, str(v)) for k, v in f.items()), pagina, tamano, orden, direccion))
    cache = st.session_state.setdefault("_ada_aud_cache", {})
    ahora = datetime.now(timezone.utc)
    if not forzar and clave in cache and (ahora - cache[clave][0]).total_seconds() < SEGUNDOS_VIGENCIA:
        return cache[clave][1]
    r = _ps.consultar(cfg[0], cfg[1], "portal_aceptaciones", parametros_pagina(codigo, f, pagina, tamano, orden, direccion))
    if len(cache) > 30:
        cache.clear()
    cache[clave] = (ahora, r)
    return r


def _datos_exportacion(cfg, codigo, f, formato):
    """Se ejecuta solo cuando la persona pulsa la descarga: trae TODO lo que coincide con los filtros (la base exige el permiso de exportar)."""
    r = _ps.consultar(cfg[0], cfg[1], "portal_aceptaciones_exportar", {"p_codigo": codigo, **parametros_filtros(f)})
    filas = _aud.filas_para_tabla(r.get("aceptaciones"))
    return _aud.a_excel(filas, COLUMNAS) if formato == "excel" else _aud.a_csv(filas, COLUMNAS)


def _mostrar_detalle(st, pares):
    @st.dialog("Detalle de la aceptación")
    def _d():
        for etiqueta, valor in pares:
            st.markdown(f"**{etiqueta}**")
            st.text(valor)                                   # como texto: lo que escribió el usuario nunca se interpreta como HTML
    _d()


def _tarjeta(valor, titulo, nombre_icono="info"):
    return html_tarjeta(nombre_icono, titulo, valor)


def _seccion_auditoria(st, pd, cfg):
    permisos = set(st.session_state["_ada_sesion"]["permisos"])
    codigo = st.session_state["_ada_codigo"]
    estado = st.session_state.setdefault("_ada_aud_filtros", {})
    # opciones de los desplegables (una consulta; se guarda en la sesión)
    if "opciones" not in estado:
        try:
            r = _ps.consultar(cfg[0], cfg[1], "portal_aceptaciones_filtros", {"p_codigo": codigo})
            estado["opciones"] = {"empresas": r.get("empresas") or [], "versiones": r.get("versiones") or []}
        except _ps.ErrorPanel as e:
            if e.tipo in ("codigo_incorrecto", "bloqueado", "sin_configurar"):
                _volver_a_acceso(st, e.tipo)
            st.error(MENSAJES.get(e.tipo, MENSAJES["sin_conexion"]))
            return
    opciones = estado["opciones"]

    # filtros (se pintan arriba de la tabla, pero se leen antes para pedir los datos)
    t, b_act, b_exp = st.columns([5, 1.2, 1.4])
    t.markdown('<h1 class="ada-titulo">Auditoría de aceptaciones</h1>'
               '<div class="ada-desc">Consulta la trazabilidad de las aceptaciones del aviso de privacidad y tratamiento de datos personales.</div>', unsafe_allow_html=True)
    st.markdown('<div class="ada-seccion">Filtros</div>', unsafe_allow_html=True)
    with st.container(border=True):
        f1, f2, f3 = st.columns([3, 2, 2])
        buscar = f1.text_input("Buscar", key="ada_aud_buscar", placeholder="Nombre, correo o empresa", icon=":material/search:")
        empresa = f2.selectbox("Empresa", ["Todas"] + opciones["empresas"], key="ada_aud_empresa")
        version = f3.selectbox("Versión del aviso", ["Todas"] + opciones["versiones"], key="ada_aud_version")
        g1, g2, g3 = st.columns([3, 2, 2])
        fechas = g1.date_input("Rango de fechas", value=(), key="ada_aud_fechas", format="DD/MM/YYYY")
        desde, hasta, incompleto = rango_de_fechas(fechas)
        orden_txt = g2.selectbox("Ordenar por", [t for _, t in ORDENES], key="ada_aud_orden")
        direccion_txt = g3.selectbox("Orden", ["Más reciente / Z–A primero", "Más antiguo / A–Z primero"], key="ada_aud_dir")
    f = {"buscar": buscar, "empresa": empresa, "version": version, "desde": desde, "hasta": hasta}
    orden = next(k for k, t_ in ORDENES if t_ == orden_txt)
    direccion = "desc" if direccion_txt.startswith("Más reciente") else "asc"
    clave_filtros = repr((sorted((k, str(v)) for k, v in f.items()), orden, direccion))
    if estado.get("clave") != clave_filtros:                 # cambió un filtro: vuelve a la primera página
        estado["clave"] = clave_filtros
        st.session_state["_ada_aud_pagina"] = 1
    if incompleto:
        st.caption("Elige también la fecha final para aplicar el rango.")

    # tamaño y página
    tamano = st.session_state.get("ada_aud_tamano", 25)
    pagina = st.session_state.get("_ada_aud_pagina", 1)
    if b_act.button("Actualizar", icon=":material/refresh:", key="ada_aud_actualizar", width="stretch"):
        st.session_state.pop("_ada_aud_cache", None)
        estado.pop("opciones", None)
        st.rerun()
    try:
        with st.spinner("Cargando aceptaciones…"):
            r = _pedir_auditoria(st, cfg, f, pagina, tamano, orden, direccion)
            total = int((r.get("indicadores") or {}).get("total") or 0)
            if pagina != acotar_pagina(pagina, total, tamano):       # p. ej. quedó una página que ya no existe
                pagina = acotar_pagina(pagina, total, tamano)
                st.session_state["_ada_aud_pagina"] = pagina
                r = _pedir_auditoria(st, cfg, f, pagina, tamano, orden, direccion)
    except _ps.ErrorPanel as e:
        if e.tipo in ("codigo_incorrecto", "bloqueado", "sin_configurar"):
            _volver_a_acceso(st, e.tipo)
        st.error(MENSAJES.get(e.tipo, MENSAJES["sin_conexion"]))
        return

    # exportar (solo con permiso; la base lo vuelve a exigir)
    if "exportar" in permisos:
        with b_exp.popover("Exportar", icon=":material/download:", width="stretch"):
            st.caption("Se exporta todo lo que coincide con los filtros, no solo esta página.")
            st.download_button("Excel (.xlsx)", data=lambda: _datos_exportacion(cfg, codigo, f, "excel"), file_name="Auditoria_aceptaciones_aviso.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore", icon=":material/table:",
                               key="ada_aud_excel", width="stretch")
            st.download_button("CSV (.csv)", data=lambda: _datos_exportacion(cfg, codigo, f, "csv"), file_name="Auditoria_aceptaciones_aviso.csv",
                               mime="text/csv", on_click="ignore", icon=":material/description:", key="ada_aud_csv", width="stretch")

    ind = r.get("indicadores") or {}
    total = int(ind.get("total") or 0)
    m1, m2, m3 = st.columns(3)
    m1.markdown(_tarjeta(f'{total:,}'.replace(",", "."), "Aceptaciones registradas", "how_to_reg"), unsafe_allow_html=True)
    m2.markdown(_tarjeta(f'{int(ind.get("correos_unicos") or 0):,}'.replace(",", "."), "Correos únicos", "alternate_email"), unsafe_allow_html=True)
    m3.markdown(_tarjeta(f'{int(ind.get("empresas") or 0):,}'.replace(",", "."), "Empresas registradas", "apartment"), unsafe_allow_html=True)
    st.markdown('<div class="ada-nota">Un mismo correo puede pertenecer a varias personas: cada persona (correo y nombre) queda registrada por separado.</div>', unsafe_allow_html=True)

    st.markdown('<div class="ada-seccion">Historial de aceptaciones</div>', unsafe_allow_html=True)
    if hay_filtros(f):
        h1, h2 = st.columns([4, 1])
        h1.caption(f"{total:,} registros coinciden con los filtros.".replace(",", "."))
        if h2.button("Limpiar filtros", icon=":material/filter_alt_off:", key="ada_aud_limpiar", width="stretch"):
            for k in ("ada_aud_buscar", "ada_aud_empresa", "ada_aud_version", "ada_aud_fechas", "ada_aud_orden", "ada_aud_dir"):
                st.session_state.pop(k, None)
            st.rerun()
    filas = _aud.filas_para_tabla(r.get("aceptaciones"))
    if not filas:
        st.info("Ninguna aceptación coincide con los filtros." if hay_filtros(f) else "Todavía no hay aceptaciones registradas.")
        return
    evento = st.dataframe(pd.DataFrame(filas, columns=list(COLUMNAS)), hide_index=True, width="stretch", height="content", on_select="rerun", selection_mode="single-row",
                          key=f"ada_aud_tabla_{pagina}_{tamano}", column_config={COLUMNAS[0]: st.column_config.DatetimeColumn(COLUMNAS[0], format="DD/MM/YYYY HH:mm:ss")})
    seleccion = (evento.get("selection") or {}).get("rows") if hasattr(evento, "get") else None
    if seleccion and seleccion[0] < len(filas):
        marca = (filas[seleccion[0]].get(_aud.COLUMNAS[2]), str(filas[seleccion[0]].get(_aud.COLUMNAS[0])), seleccion[0])
        if st.session_state.get("_ada_aud_detalle") != marca:         # se abre una vez por selección, no en cada recarga
            st.session_state["_ada_aud_detalle"] = marca
            _mostrar_detalle(st, detalle_de_fila(filas[seleccion[0]]))
    p1, p2, p3, p4 = st.columns([3, 1.2, 1.2, 1.6])
    primera, ultima = rango_mostrado(pagina, total, tamano)
    paginas = total_paginas(total, tamano)
    p1.caption(f"Mostrando {primera}–{ultima} de {total:,} · Página {pagina} de {paginas}".replace(",", "."))
    if p2.button("Anterior", icon=":material/chevron_left:", key="ada_aud_ant", disabled=pagina <= 1, width="stretch"):
        st.session_state["_ada_aud_pagina"] = pagina - 1
        st.rerun()
    if p3.button("Siguiente", icon=":material/chevron_right:", icon_position="right", key="ada_aud_sig", disabled=pagina >= paginas, width="stretch"):
        st.session_state["_ada_aud_pagina"] = pagina + 1
        st.rerun()
    nuevo = p4.selectbox("Filas por página", TAMANOS_PAGINA, index=TAMANOS_PAGINA.index(tamano) if tamano in TAMANOS_PAGINA else 1, key="ada_aud_tamano")
    if nuevo != tamano:
        st.session_state["_ada_aud_pagina"] = 1
        st.rerun()
    st.caption("Las horas están en hora de Colombia. Selecciona una fila para ver su detalle.")


# ───────────────────────── entrada ─────────────────────────
def render_portal(logo_erp="", logo_ps=""):
    """Dibuja el portal (acceso, menú y la sección elegida). La app lo llama cuando la dirección trae ?portal=1 y le pasa los logos de SINCO ERP y de Proyectos y Servicios."""
    import pandas as pd
    import streamlit as st
    _LOGOS["erp"], _LOGOS["ps"] = str(logo_erp or ""), str(logo_ps or "")
    _estilo(st)
    try:
        cfg = _ps.leer_configuracion(st.secrets.get("seguimiento", {}))
    except Exception:
        cfg = None
    if cfg is None:
        _banda(st, "Portal interno")
        st.error(MENSAJES["no_configurado"])
        return
    if not (st.session_state.get("_ada_codigo") and st.session_state.get("_ada_sesion")):
        st.markdown("<style>[data-testid='stSidebar'], [data-testid='stSidebarCollapsedControl'] { display: none !important; }</style>", unsafe_allow_html=True)
        aviso = st.session_state.pop("_ada_aviso", None)
        _pantalla_de_acceso(st, cfg)
        if aviso:
            st.warning(aviso)
        return
    sesion = st.session_state["_ada_sesion"]
    secciones = secciones_permitidas(sesion.get("permisos"))
    if not secciones:
        _banda(st, "Portal interno")
        st.warning("Tu perfil no tiene ninguna sección habilitada. Pide que te asignen los permisos que necesitas.")
        if st.button("Cerrar sesión", key="ada_salir_sin_permisos"):
            _cerrar_sesion(st)
            st.rerun()
        return
    actual = st.session_state.get("_ada_seccion")
    if actual not in [c for c, _, _ in secciones]:
        actual = secciones[0][0]
        st.session_state["_ada_seccion"] = actual
    _barra_lateral(st, sesion, secciones, actual)
    _banda(st, "Portal interno · " + {"seguimiento": "Seguimiento de clientes", "auditoria": "Auditoría de aceptaciones"}.get(actual, ""))
    if actual == "seguimiento":
        _seccion_seguimiento(st, pd, cfg)
    else:
        _seccion_auditoria(st, pd, cfg)
