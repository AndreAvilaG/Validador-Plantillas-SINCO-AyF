"""Auditoría de aceptaciones del aviso de privacidad — SINCO A&F.

Qué es: la pantalla para ver QUIÉN aceptó el aviso, A QUÉ HORA, con qué correo y de qué empresa (una fila por persona y versión del aviso).
Se abre SOLO con el enlace especial ?auditoria=1 de la app (no existe ningún botón para los clientes) y exige el MISMO código de directores del panel de seguimiento.

Cómo protege los datos:
  * La tabla aceptaciones_politicas sigue cerrada al público. La pantalla solo llama a panel_aceptaciones, que comprueba el código DENTRO de la base
    (5 intentos fallidos = bloqueo de 10 minutos). No se usa ninguna llave secreta.
  * Solo lee: no modifica ni borra nada.
  * Todo texto que escribió un usuario (nombre, correo, empresa) se muestra como texto (nunca como HTML) y, al exportar a Excel o CSV, se neutraliza para que no se
    ejecute como fórmula.

La función se crea con auditoria_aceptaciones_supabase.sql.
"""
import io
from datetime import datetime, timezone

import panel_seguimiento as _ps

COLUMNAS = ("Fecha y hora (Colombia)", "Nombre", "Correo", "Empresa", "Versión del aviso", "Declaración de la empresa", "Versión de la app")
MAX_FILAS = 5000                                   # lo mismo que entrega la base


def texto_seguro_excel(valor):
    """Un texto que empieza con = + - @ (o tabulador / salto) lo leería Excel como FÓRMULA: se le antepone una comilla simple para que se vea como texto."""
    t = "" if valor is None else str(valor)
    return "'" + t if t[:1] in ("=", "+", "-", "@", "\t", "\r", "\n") else t


def filas_para_tabla(aceptaciones):
    """Lista de dicts → lista de filas listas para mostrar y exportar (hora de Colombia; «Sí / No / —» para la declaración)."""
    filas = []
    for a in aceptaciones or []:
        d = _ps.hora_colombia(_ps.fecha_utc(a.get("creado_en")))
        decl = a.get("acepta_declaracion")
        filas.append({
            COLUMNAS[0]: d,
            COLUMNAS[1]: str(a.get("nombre") or ""),
            COLUMNAS[2]: str(a.get("correo") or ""),
            COLUMNAS[3]: str(a.get("empresa") or ""),
            COLUMNAS[4]: str(a.get("aviso_version") or ""),
            COLUMNAS[5]: "Sí" if decl is True else ("No" if decl is False else "—"),
            COLUMNAS[6]: str(a.get("app_version") or ""),
        })
    return filas


def filtrar(filas, texto="", version="Todas"):
    """Búsqueda por nombre, correo o empresa (sin importar mayúsculas) y filtro por versión del aviso."""
    t = str(texto or "").strip().lower()
    res = []
    for f in filas:
        if version != "Todas" and f[COLUMNAS[4]] != version:
            continue
        if t and not any(t in str(f[c]).lower() for c in (COLUMNAS[1], COLUMNAS[2], COLUMNAS[3])):
            continue
        res.append(f)
    return res


def resumen(filas):
    """Conteos para las tarjetas: aceptaciones, correos distintos, empresas distintas."""
    return {"aceptaciones": len(filas),
            "correos": len({f[COLUMNAS[2]].lower() for f in filas}),
            "empresas": len({f[COLUMNAS[3]].strip().lower() for f in filas})}


def _fila_exportable(f, columnas=COLUMNAS):
    return [f[columnas[0]].strftime("%Y-%m-%d %H:%M:%S") if f[columnas[0]] else ""] + [texto_seguro_excel(f[c]) for c in columnas[1:]]


def a_csv(filas, columnas=COLUMNAS):
    """CSV (UTF-8 con BOM, para que Excel respete las tildes). `columnas` permite exportar un subconjunto (el portal ADA no incluye la versión de la app)."""
    import csv
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(columnas)
    for f in filas:
        w.writerow(_fila_exportable(f, columnas))
    return ("﻿" + buf.getvalue()).encode("utf-8")


def a_excel(filas, columnas=COLUMNAS):
    """Libro de Excel con una hoja «Aceptaciones»."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Aceptaciones"
    ws.append(list(columnas))
    for f in filas:
        ws.append(_fila_exportable(f, columnas))
    for col, ancho in zip("ABCDEFG"[:len(columnas)], (24, 30, 34, 34, 18, 24, 18)):
        ws.column_dimensions[col].width = ancho
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _salir(st):
    for k in ("_aud_codigo", "_aud_datos", "_aud_cargado"):
        st.session_state.pop(k, None)


def _pedir(st, cfg):
    st.session_state["_aud_datos"] = _ps.consultar(cfg[0], cfg[1], "panel_aceptaciones", {"p_codigo": st.session_state["_aud_codigo"]})
    st.session_state["_aud_cargado"] = datetime.now(timezone.utc)


def _pantalla_de_acceso(st, cfg):
    with st.form("aud_acceso"):
        codigo = st.text_input("Código de directores", type="password", key="aud_codigo_in")
        entrar = st.form_submit_button("Entrar", width="stretch")
    if not entrar:
        return
    if not codigo.strip():
        st.error("Escribe el código de directores.")
        return
    st.session_state["_aud_codigo"] = codigo.strip()
    try:
        with st.spinner("Verificando…"):
            _pedir(st, cfg)
    except _ps.ErrorPanel as e:
        _salir(st)
        st.error(_ps.MENSAJES_ERROR.get(e.tipo, _ps.MENSAJES_ERROR["sin_conexion"]))
        return
    st.rerun()


def render_auditoria():
    """Dibuja la auditoría (acceso o tabla de aceptaciones). La app lo llama cuando la dirección trae ?auditoria=1."""
    import pandas as pd
    import streamlit as st
    _ps._estilo(st)
    try:
        cfg = _ps.leer_configuracion(st.secrets.get("seguimiento", {}))
    except Exception:
        cfg = None
    st.markdown(_ps.html_encabezado("Auditoría de aceptaciones", "Aviso de privacidad y tratamiento de datos personales"), unsafe_allow_html=True)
    if cfg is None:
        st.error(_ps.MENSAJES_ERROR["no_configurado"])
        return
    aviso = st.session_state.pop("_aud_aviso", None)
    if not (st.session_state.get("_aud_codigo") and st.session_state.get("_aud_datos")):
        _pantalla_de_acceso(st, cfg)
        if aviso:
            st.warning(aviso)
        return
    datos = st.session_state["_aud_datos"]
    todas = filas_para_tabla(datos.get("aceptaciones"))
    c1, c2, _ = st.columns([1, 1, 6])
    if c1.button("🔄 Actualizar", width="stretch", key="aud_actualizar"):
        try:
            _pedir(st, cfg)
        except _ps.ErrorPanel as e:
            _salir(st)
            st.session_state["_aud_aviso"] = _ps.MENSAJES_ERROR.get(e.tipo, _ps.MENSAJES_ERROR["sin_conexion"])
        st.rerun()
    if c2.button("Salir", width="stretch", key="aud_salir"):
        _salir(st)
        st.rerun()
    versiones = ["Todas"] + sorted({f[COLUMNAS[4]] for f in todas})
    b1, b2 = st.columns([3, 2])
    texto = b1.text_input("Buscar por nombre, correo o empresa", key="aud_buscar", placeholder="Escribe parte del nombre, del correo o de la empresa")
    version = b2.selectbox("Versión del aviso", versiones, key="aud_version")
    visibles = filtrar(todas, texto, version)
    r = resumen(visibles)
    m1, m2, m3 = st.columns(3)
    m1.metric("Aceptaciones", r["aceptaciones"])
    m2.metric("Correos distintos", r["correos"])
    m3.metric("Empresas distintas", r["empresas"])
    if visibles:
        st.dataframe(pd.DataFrame(visibles, columns=list(COLUMNAS)), hide_index=True, width="stretch",
                     column_config={COLUMNAS[0]: st.column_config.DatetimeColumn(COLUMNAS[0], format="DD/MM/YYYY HH:mm:ss")})
        d1, d2, _ = st.columns([1, 1, 4])
        d1.download_button("⬇ Descargar Excel", data=a_excel(visibles), file_name="Auditoria_aceptaciones_aviso.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="aud_excel", width="stretch")
        d2.download_button("⬇ Descargar CSV", data=a_csv(visibles), file_name="Auditoria_aceptaciones_aviso.csv", mime="text/csv", key="aud_csv", width="stretch")
    else:
        st.info("Ninguna aceptación coincide con la búsqueda." if todas else "Todavía no hay aceptaciones registradas.")
    if (datos.get("total") or 0) > MAX_FILAS:
        st.caption(f"Se muestran las {MAX_FILAS:,} más recientes de {datos['total']:,}.".replace(",", "."))
    st.caption("Las horas están en hora de Colombia. Se registra la primera aceptación de cada persona (correo y nombre) por versión del aviso.")
