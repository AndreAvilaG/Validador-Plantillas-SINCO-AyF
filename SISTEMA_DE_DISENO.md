# Sistema de diseño — Asistente y Validador de Migración SINCO A&F (ADA)

Fecha de esta versión: 30-dic-2026. Referencias: Brand Book SINCO ERP V3.2024 (principal) y Brand Book SINCOSOFT V1.2024 (solo referencia de empresa).
Este documento describe lo que la aplicación implementa hoy. Lo que no está definido en los brand books o no se pudo comprobar está marcado como **PENDIENTE**.

## 1. Dónde vive cada cosa (fuente única)

| Qué | Dónde | Regla |
|---|---|---|
| Variables tipográficas (`--fuente`, `--fs-*`, `--fw-*`, `--lh-lectura`) | Bloque `_TIPOGRAFIA_CSS` en `validador_sinco_ayf.py`; el mismo bloque, idéntico, en `TIPOGRAFIA_CSS` de `consentimiento.py` (una prueba exige que sean iguales) | Se definen una sola vez. |
| Colores de marca | `C_DARK`, `C_MID`, `C_LIGHT` en `validador_sinco_ayf.py` y `conciliacion.py` | Los componentes usan estas constantes o los HEX de la sección 3. |
| Cargador de archivos | CSS del cargador en `validador_sinco_ayf.py` y el mismo bloque en `conciliacion.py` (Etapa 4) | El diseño es idéntico en las cuatro etapas. |
| Recorrido guiado | `guia_interactiva.py` | Usa Roboto y tamaños de la escala (12, 14, 16, 20 px). |
| PDF de inconsistencias | `generar_pdf_inconsistencias` en `validador_sinco_ayf.py`; fuentes en la carpeta `fuentes/` del repositorio | Roboto; si faltan los .ttf usa Helvetica. |

Regla para nuevas funcionalidades: un componente nuevo no define tamaños en px propios. Usa `var(--fs-…)` y `var(--fw-…)`.

## 2. Tipografía

Familia: **Roboto** en pantalla y en el PDF de inconsistencias. Antipasto Pro Extralight se reserva exclusivamente para el imagotipo (la app no lo usa en ningún texto).
Pesos funcionales permitidos: 400 (texto), 500 (botones), 600 (títulos y texto destacado), 700 (énfasis). No se usan Thin (100), ExtraLight (200) ni Light (300) en textos funcionales.

| Nivel | Variable | Tamaño | Uso |
|---|---|---|---|
| Título principal | `--fs-pagina` | 24 px | Título del encabezado de cada etapa |
| Título de sección | `--fs-seccion` | 20 px | Títulos de bloque con barra azul a la izquierda (`.seccion` y equivalentes) |
| Título de tarjeta | `--fs-tarjeta` | 18 px | Título de las tarjetas de etapa, nombre del cliente en los resúmenes, pasos del recorrido |
| Subtítulo | `--fs-subtitulo` | 16 px | Subtítulos, encabezados de expanders, valores de tarjetas de resultado |
| Texto | `--fs-texto` | 14 px | Descripciones, instrucciones, botones y campos |
| Información secundaria | `--fs-aux` | 12 px | Rótulos, chips, notas. Es el mínimo permitido |

Interlineado de lectura: `--lh-lectura` 1,5. Peso de títulos: `--fw-titulo` 600. Peso de botones: `--fw-boton` 500.
Regla de adaptación: si un texto no cabe, se adapta el componente (ancho, altura, salto de línea). No se reduce la letra.

## 3. Colores

### Marca (Brand Book SINCO ERP)
| Nombre | HEX | Uso en la app |
|---|---|---|
| Azul corporativo oscuro | `#0D4170` | Encabezado, barra lateral, títulos, botones principales, encabezados de tablas en Excel y PDF |
| Azul corporativo | `#1F639F` | Degradado del encabezado, bordes, acentos, foco |
| Azul intermedio | `#3872A9` | Apoyo (disponible; úsalo para estados intermedios de la marca) |
| Azul claro | `#4E91C3` | Apoyo (disponible) |
| Gris azulado | `#36465A` | Texto sobre fondos claros cuando se necesita un tono de marca |
| A&F complementario 1 | `#728EA0` | Acento del módulo A&F (`C_LIGHT`) |
| A&F complementario 2 | `#88A7BA` | Acento del módulo A&F (disponible) |

**PENDIENTE:** los HEX se leyeron de imágenes de baja resolución del brand book; deben confirmarse con diseño.
Los brand books no definen colores de estado ni de texto neutro. Esos valores son de la aplicación (sección siguiente).

### Estados (semántica fija)
| Significado | Color | Fondo | Uso |
|---|---|---|---|
| Rojo — corrección obligatoria | `#B91C1C` (PDF), `#DC2626` (pantalla) | `#FEF2F2` | Inconsistencias que bloquean la migración |
| Ámbar — recomendación | `#B45309` (PDF), `#D97706` (pantalla) | `#FFFBEB` | Recomendaciones que no bloquean |
| Azul — información e instrucciones | `#315E92` / `#1F639F` | `#EFF6FF`, línea `#BFDBFE` | Información y bloques «Qué debes hacer» |
| Verde — validación exitosa | `#16A34A` | `#F0FDF4` | Solo resultados correctos. **Nunca** en bloques de instrucciones pendientes de corrección |

Neutros: texto principal `#1E293B`, secundario `#475569`, fondo de página `#F8FAFC`, líneas `#E2E8F0`.
Regla: el color nunca es el único indicador; va acompañado de rótulo o texto.

## 4. Componentes

### Cargador de archivos (las cuatro etapas)
- Estructura: ícono de subida + texto principal + texto secundario, todo el conjunto centrado en el recuadro.
- Texto principal: «Arrastra o selecciona tu archivo», 14 px, peso 600, color `#0D4170`.
- Texto secundario: «Formato .xlsx», 12 px, peso 400, color `#475569`. El formato mostrado corresponde al permitido por el cargador (hoy todos los cargadores aceptan solo .xlsx).
- Recuadro: fondo `#EFF6FF`, borde discontinuo 1,5 px `#93B4E0`, esquinas de 12 px, altura 52 px.
- Al arrastrar un archivo encima: fondo `#DBEAFE` y borde `#315E92` (clase `ada-arrastrando`, la agrega el motor del recorrido guiado).
- Foco con teclado: contorno de 3 px `#1F639F`.
- Toda la superficie abre el selector: el botón nativo de Streamlit se estira, transparente, sobre el recuadro vacío. Con un archivo cargado no se superpone, para no tapar la «X» de quitar.
- Para que el texto principal quepa sin reducir la letra, la barra lateral mide 320 px (antes 300) y su relleno lateral es de 12 px.

### Botones y campos
Texto de 14 px, botones en peso 500, altura mínima de 44 px. Botón principal en `#0D4170` con texto blanco.

### Tarjetas de etapa
Título de 18 px (peso 600), descripción de 14 px, rótulo de etapa y chips de 12 px.

### Tablas, mensajes de validación y PDF
- Tablas en pantalla: texto de 14 px.
- PDF: Roboto. Bloque «Qué debes hacer» en azul (`#EFF6FF`, borde `#BFDBFE`, texto `#334155`) con flechas; nunca en verde. Tamaños del PDF en puntos: celdas 9,5, encabezados de tabla 9, instrucciones 10.
- Excel marcado: errores en rojo (`#FFCCCC`, fuente `#CC0000`), recomendaciones en amarillo (`#FFF2CC`, fuente `#7F6000`), encabezados `#0D4170`. **PENDIENTE:** la fuente del Excel depende de la que tenga instalada quien lo abre.

### Ventanas emergentes y recorrido guiado
Roboto; títulos de 16 a 20 px, texto de 14 px y notas de 12 px. Los recorridos aprobados no cambian su contenido ni sus pasos.

## 5. Comunicación con el usuario
Tono cercano, profesional, claro y asertivo. Siempre tuteo («Diligencia…», «Guarda los cambios y vuelve a cargar la plantilla.»). Mensajes orientados a la acción: qué pasó, qué debes hacer. Sin jerga técnica innecesaria.

## 6. Verificación (cómo comprobar el diseño)
1. Abre la app en Chrome al 100 % de zoom.
2. En las herramientas del navegador, revisa el tamaño computado de cada nivel de la sección 2.
3. Confirma que ningún texto funcional baja de 12 px ni usa peso 100, 200 o 300.
4. Confirma que el cargador de las cuatro etapas se ve igual y abre el selector al hacer clic en cualquier punto.
Medido el 30-dic-2026 en Chrome a 100 %: título principal 24 px, título de tarjeta 18 px, descripción 14 px, rótulo de etapa y chips 12 px, botón de ingreso 14 px, campo de código 14 px, cargador 14 px y 12 px, todo en Roboto.

## 7. Fuera de alcance / pendiente
- `portal_ada.py` y `panel_seguimiento.py` (portales internos) conservan sus tamaños propios.
- Los PDF de la Etapa 4 (conciliación) y el de consentimiento siguen en Helvetica.
- Confirmar con diseño los HEX del brand book y si SINCO ERP y SINCOSOFT piden un orden de logos distinto en el encabezado (cobranding).
