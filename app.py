"""
CotiWatts: cotizador de consumo eléctrico domiciliario
Proyecto ABPro - Funciones y Matrices (MVFM01), INACAP

Nociones matemáticas utilizadas:
  1. Funciones lineales      -> E = P × h × d × unidades ÷ 1000
  2. Matrices                -> H mensual × P = consumo mensual por escenario
  3. Sucesiones y sumatorias -> c_n = energía base · (1 + r)^(n-1) + cargo fijo
  4. Criterio de alerta      -> consumo real > 1,15 × consumo estimado
"""

import math

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from calculos import (
    CONSUMO, COSTO, DIAS, HORAS, NOMBRE, POTENCIA, UNIDADES,
    historial_csv, matrices_escenarios, preparar_artefactos, proyectar_gasto,
)

st.set_page_config(page_title="CotiWatts", page_icon="⚡", layout="wide")

# ---------------------------------------------------------------------------
# Datos de ejemplo (hogar de ejemplo de la Tabla 2)
# ---------------------------------------------------------------------------
ARTEFACTOS_EJEMPLO = pd.DataFrame(
    {
        NOMBRE: ["Estufa eléctrica", "Hervidor eléctrico", "Plancha de ropa",
                      "Refrigerador", 'Televisor LED 43"', "Ampolleta tradicional"],
        POTENCIA: [2000, 1800, 1200, 150, 100, 60],
        HORAS: [2.0, 0.3, 0.5, 8.0, 4.0, 5.0],
        DIAS: [30] * 6,
        UNIDADES: [1, 1, 1, 1, 1, 1],
    }
).astype({NOMBRE: "string", POTENCIA: "float64", HORAS: "float64", DIAS: "float64", UNIDADES: "float64"})
MARGEN_ALERTA = 1.15
HORAS_ALTERNATIVAS = "Horas/día alternativas"
COLOR_GRAFICOS = "#B3450A"


def pesos(valor: float) -> str:
    """Formatea un número como pesos chilenos: $49.843"""
    return "$" + f"{valor:,.0f}".replace(",", ".")


def num(valor: float, dec: int = 1) -> str:
    """Formatea un número con coma decimal: 211,2"""
    return f"{valor:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def guardar_lista_artefactos(artefactos, siguiente_numero):
    """Conserva las ediciones al cambiar la cantidad de filas del editor."""
    st.session_state.lista_artefactos = artefactos
    st.session_state.siguiente_artefacto = siguiente_numero
    st.session_state.revision_artefactos += 1
    st.rerun()


def formulario_artefacto(dias_periodo, abierto):
    with st.expander("Agregar artefacto", expanded=abierto, icon=":material/add:"):
        with st.form("nuevo_artefacto", clear_on_submit=True, border=False):
            nombre = st.text_input(
                "Nombre del artefacto", placeholder="Ej. Refrigerador", max_chars=80, key="nuevo_nombre",
            )
            izquierda, derecha = st.columns(2)
            potencia = izquierda.number_input(
                POTENCIA, min_value=0.0, step=1.0, value=None, placeholder="Ej. 150",
                help="Busca el valor en watts (W) en la etiqueta del equipo.", key="nueva_potencia",
            )
            horas = derecha.number_input(
                "Horas de uso al día", min_value=0.0, max_value=24.0, step=0.1, value=None,
                placeholder="Ej. 8", key="nuevas_horas",
            )
            izquierda, derecha = st.columns(2)
            dias = izquierda.number_input(
                "Días de uso en el período", min_value=0, max_value=dias_periodo, step=1, value=None,
                placeholder=f"Ej. {dias_periodo}", key="nuevos_dias",
            )
            unidades = derecha.number_input(
                UNIDADES, min_value=1, step=1, value=None, placeholder="Ej. 1",
                help="Cantidad de equipos iguales con los mismos horarios.", key="nuevas_unidades",
            )
            if st.form_submit_button("Agregar a mi lista", type="primary"):
                return nombre, potencia, horas, dias, unidades


def mostrar_lista_artefactos(dias_periodo, formulario):
    artefactos = st.session_state.setdefault("lista_artefactos", ARTEFACTOS_EJEMPLO.iloc[:0].copy())
    revision = st.session_state.setdefault("revision_artefactos", 0)
    siguiente = st.session_state.setdefault("siguiente_artefacto", 1)

    editados = artefactos
    if not artefactos.empty:
        st.subheader("Tu lista de artefactos")
        st.caption("Haz doble clic en una celda para editarla. Para eliminar una fila, selecciónala y pulsa la papelera.")
        editados = st.data_editor(
            artefactos, num_rows="delete", width="stretch", hide_index=False,
            placeholder="—", key=f"editor_artefactos_{revision}",
            column_config={
                "_index": st.column_config.NumberColumn("N.º", disabled=True),
                NOMBRE: st.column_config.TextColumn(max_chars=80),
                POTENCIA: st.column_config.NumberColumn(min_value=0.0, step=1.0),
                HORAS: st.column_config.NumberColumn(min_value=0.0, max_value=24.0, step=0.1),
                DIAS: st.column_config.NumberColumn(min_value=0, max_value=31, step=1, format="%d"),
                UNIDADES: st.column_config.NumberColumn(min_value=1, step=1, format="%d"),
            },
        )

    with formulario:
        fila = formulario_artefacto(dias_periodo, abierto=editados.empty)
        if fila is not None:
            nuevo = pd.DataFrame([fila], columns=editados.columns, index=[siguiente]).astype(ARTEFACTOS_EJEMPLO.dtypes)
            guardar_lista_artefactos(pd.concat([editados, nuevo]), siguiente + 1)

        if editados.empty and st.button("Cargar datos de ejemplo", key="cargar_ejemplo"):
            ejemplo = ARTEFACTOS_EJEMPLO.assign(**{DIAS: float(dias_periodo)})
            ejemplo.index = pd.RangeIndex(siguiente, siguiente + len(ejemplo))
            guardar_lista_artefactos(ejemplo, siguiente + len(ejemplo))
    return editados


# ---------------------------------------------------------------------------
# Barra lateral: parámetros actualizables (para que la app se mantenga vigente)
# ---------------------------------------------------------------------------
st.sidebar.header("Parámetros de la boleta")
st.sidebar.caption("Usa la tarifa y los días del período que quieres estimar.")
tarifa = st.sidebar.number_input("Tarifa ($ por kWh)", min_value=1.0, value=236.0, step=1.0,
                                 help="Ingresa el precio final por kWh, con IVA incluido.")
cargo_fijo = st.sidebar.number_input("Cargo fijo mensual ($)", min_value=0.0, value=0.0, step=100.0,
                                     help="Ingresa el monto final del cargo fijo que figura en tu boleta.")
dias_periodo = st.sidebar.number_input(
    "Días del período", min_value=1, max_value=31, value=30, step=1,
    help="Cantidad de días del período de consumo. Los días de uso de cada artefacto deben estar dentro de este límite.",
)

# ---------------------------------------------------------------------------
# Encabezado
# ---------------------------------------------------------------------------
st.title("⚡ CotiWatts")
st.write("Estima cuánto gastas en electricidad y descubre qué artefactos consumen más.")

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["Mis artefactos", "Comparar escenarios", "Proyección anual", "Comparar con mi boleta", "Historial"]
)

# ---------------------------------------------------------------------------
# 1. Mis artefactos — función lineal
# ---------------------------------------------------------------------------
with tab1:
    st.caption("Ajusta la tarifa y los días del período en la barra lateral. "
               "Agrega tus artefactos o carga un ejemplo para probar.")
    formulario = st.container()
    notificaciones = st.container()
    editados = mostrar_lista_artefactos(dias_periodo, formulario)
    datos, avisos = preparar_artefactos(editados, dias_periodo, tarifa)
    if avisos:
        notificaciones.warning("\n\n".join(
            f"El artefacto n.º {numero} no se está considerando en el cálculo porque {motivo}."
            for numero, motivo in avisos.items()
        ))

    total_kwh = None
    if not datos.empty:
        total_kwh = float(datos[CONSUMO].sum())
        total_costo = float(datos[COSTO].sum()) + cargo_fijo
        datos["% del consumo"] = datos[CONSUMO] / total_kwh * 100 if total_kwh > 0 else 0

        with st.container(border=True):
            st.subheader("Resultado del período")
            c1, c2, c3 = st.columns(3)
            c1.metric("Consumo mensual", f"{num(total_kwh)} kWh")
            c2.metric("Costo mensual estimado", pesos(total_costo))
            c3.metric("Artefactos incluidos", len(datos))
            if total_kwh > 0:
                mayor = datos.loc[datos[CONSUMO].idxmax()]
                st.caption(f"Mayor consumo: {mayor[NOMBRE]} · {num(mayor['% del consumo'], 0)} % del consumo estimado.")

        ranking = datos.sort_values(CONSUMO, ascending=False)
        st.subheader("Gasto por artefacto")
        fig = px.bar(ranking, x=COSTO, y=NOMBRE, orientation="h",
                     text=ranking[COSTO].map(pesos), color_discrete_sequence=[COLOR_GRAFICOS])
        fig.update_layout(yaxis={"categoryorder": "total ascending"}, height=60 + 45 * len(ranking),
                          margin=dict(l=10, r=10, t=10, b=10), yaxis_title="")
        st.plotly_chart(fig, width="stretch")
        tabla = ranking.copy()
        tabla[CONSUMO] = tabla[CONSUMO].map(num)
        tabla[COSTO] = tabla[COSTO].map(pesos)
        tabla["% del consumo"] = tabla["% del consumo"].map(lambda v: num(v, 0) + "%")
        with st.expander("Ver detalle por artefacto"):
            st.dataframe(tabla, hide_index=True, width="stretch")
    elif not editados.empty:
        st.info("Completa los datos de al menos un artefacto para ver tu estimación.")

# ---------------------------------------------------------------------------
# 2. Comparar escenarios — multiplicación de matrices H × P
# ---------------------------------------------------------------------------
def mostrar_escenarios(datos, tarifa, cargo_fijo):
    st.subheader("Simula un cambio en tus hábitos")
    if datos.empty:
        st.info("Agrega al menos un artefacto completo en «Mis artefactos» para comparar escenarios.")
        return

    st.caption("Edita las horas/día alternativas. Ambos escenarios usan los mismos días de uso por artefacto.")
    base = datos[["Artefacto", HORAS, DIAS]].rename(columns={HORAS: "Horas/día actuales"})
    actual = datos[HORAS].to_numpy(dtype=float)
    if base["Artefacto"].tolist() == ARTEFACTOS_EJEMPLO["Artefacto"].tolist() and np.array_equal(
        actual, ARTEFACTOS_EJEMPLO[HORAS]
    ):
        # Escenario de ahorro de la Tabla 2.
        sugerido = [1.0, 0.3, 0.5, 8.0, 3.0, 5.0]
    else:
        sugerido = actual.copy()
        idx_mayor = int(np.argmax(datos[CONSUMO].to_numpy()))
        sugerido[idx_mayor] = max(0.0, sugerido[idx_mayor] - 1)
    base[HORAS_ALTERNATIVAS] = sugerido
    firma = hash(tuple(base[["Artefacto", "Horas/día actuales"]].itertuples()))
    editados = st.data_editor(
        base, width="stretch", hide_index=True, key=f"editor_ahorro_{firma}",
        disabled=["Artefacto", "Horas/día actuales", DIAS],
        column_config={
            HORAS_ALTERNATIVAS: st.column_config.NumberColumn(min_value=0.0, max_value=24.0, step=0.1),
        },
    )
    try:
        _, H_mes, P = matrices_escenarios(datos, editados[HORAS_ALTERNATIVAS])
    except ValueError as error:
        st.warning(str(error))
        return

    consumos = H_mes @ P
    mensual = consumos.ravel()
    costo = mensual * tarifa + cargo_fijo
    ahorro_kwh = mensual[0] - mensual[1]
    ahorro_pesos = ahorro_kwh * tarifa
    c1, c2, c3 = st.columns(3)
    c1.metric("Uso actual", f"{num(mensual[0])} kWh/mes", pesos(costo[0]), delta_color="off")
    c2.metric("Uso alternativo", f"{num(mensual[1])} kWh/mes", pesos(costo[1]), delta_color="off")
    if ahorro_kwh >= 0:
        c3.metric("Ahorro mensual", pesos(ahorro_pesos), f"{num(ahorro_kwh)} kWh menos", delta_color="off")
    else:
        c3.metric("Costo adicional mensual", pesos(-ahorro_pesos), f"{num(-ahorro_kwh)} kWh más", delta_color="off")

    comp = pd.DataFrame({"Escenario": ["Uso actual", "Uso alternativo"], COSTO: costo})
    fig2 = px.bar(comp, x="Escenario", y=COSTO, text=comp[COSTO].map(pesos),
                  color="Escenario", color_discrete_sequence=[COLOR_GRAFICOS, "#2F6B58"])
    fig2.update_layout(showlegend=False, height=320, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig2, width="stretch")

with tab2:
    mostrar_escenarios(datos, tarifa, cargo_fijo)

# ---------------------------------------------------------------------------
# 3. Proyección anual — sucesión geométrica y sumatoria
# ---------------------------------------------------------------------------
def mostrar_proyeccion(total_kwh, tarifa, cargo_fijo):
    st.subheader("Estima el gasto de los próximos meses")
    st.caption("La proyección mantiene el consumo mensual y el cargo fijo. El alza se aplica a la tarifa por kWh.")
    col_a, col_b = st.columns(2)
    alza = col_a.number_input("Alza mensual estimada de la tarifa (%)", min_value=0.0, max_value=20.0, value=1.0, step=0.1)
    meses = int(col_b.number_input("Meses a proyectar", min_value=1, max_value=36, value=12, step=1))
    r = alza / 100
    c1_val = total_kwh * tarifa + cargo_fijo
    n = np.arange(1, meses + 1)
    c_n, suma_formula = proyectar_gasto(total_kwh, tarifa, cargo_fijo, r, meses)
    sin_alza = c1_val * meses

    c1, c2, c3 = st.columns(3)
    c1.metric("Costo del primer mes", pesos(c1_val))
    c2.metric(f"Gasto total en {meses} meses", pesos(suma_formula))
    c3.metric("Costo extra por el alza", pesos(suma_formula - sin_alza), f"vs {pesos(sin_alza)} sin alza", delta_color="off")

    proy = pd.DataFrame({"Mes": n, "Costo mensual ($)": c_n, "Acumulado ($)": np.cumsum(c_n)})
    fig3 = px.bar(proy, x="Mes", y=COSTO, color_discrete_sequence=[COLOR_GRAFICOS])
    fig3.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), xaxis=dict(dtick=1))
    st.plotly_chart(fig3, width="stretch")
    with st.expander("Ver gasto mes a mes"):
        vista = proy.copy()
        vista["Costo mensual ($)"] = vista["Costo mensual ($)"].map(pesos)
        vista["Acumulado ($)"] = vista["Acumulado ($)"].map(pesos)
        st.dataframe(vista, hide_index=True, width="stretch")

with tab3:
    if total_kwh is None:
        st.info("Agrega al menos un artefacto completo en «Mis artefactos» para proyectar el gasto.")
    else:
        mostrar_proyeccion(total_kwh, tarifa, cargo_fijo)


# ---------------------------------------------------------------------------
# 4. Comparar con la boleta — criterio de alerta
# ---------------------------------------------------------------------------
def mostrar_comparacion(estimado):
    st.subheader("Compara el consumo del mismo período")
    real = st.number_input(
        "Consumo real según la boleta (kWh)", min_value=0.0, value=None, step=1.0, placeholder="Ej. 136",
    )
    if estimado is None:
        st.info("Agrega al menos un artefacto completo en «Mis artefactos» para comparar.")
        return real

    limite = MARGEN_ALERTA * estimado

    c1, c2, c3 = st.columns(3)
    c1.metric("Consumo estimado", f"{num(estimado)} kWh")
    c2.metric("Límite de tolerancia (15%)", f"{num(limite)} kWh")
    if estimado == 0:
        st.info("Se necesita un consumo estimado mayor que cero para calcular la diferencia porcentual.")
    elif real is not None:
        dif = (real - estimado) / estimado * 100
        c3.metric("Diferencia", f"{num(dif)}%")
        if real > limite and not math.isclose(real, limite, rel_tol=1e-12, abs_tol=1e-12):
            st.warning("La boleta supera en más de un 15 % el consumo estimado. Revisa los artefactos y sus horas "
                       "de uso. Si la diferencia persiste, consulta a tu distribuidora o a un instalador autorizado.")
        elif real < estimado and dif < -15:
            st.info("La boleta es más de un 15 % menor que la estimación. Revisa las potencias y los tiempos de uso.")
        else:
            st.success("La diferencia está dentro del margen de comparación del proyecto.")
    return real


with tab4:
    real = mostrar_comparacion(total_kwh)


# ---------------------------------------------------------------------------
# 5. Historial de comparaciones mensuales
# ---------------------------------------------------------------------------
with tab5:
    st.subheader("Historial mensual")
    st.caption("Elige una fecha del mes que quieres registrar. Guarda la estimación actual junto al consumo de la "
               "boleta si lo ingresaste. Guardar el mismo mes actualiza su registro.")
    fecha = st.date_input("Fecha del mes a registrar")
    historial = st.session_state.setdefault("historial", {})
    puede_guardar = fecha is not None and total_kwh is not None
    if st.button("Guardar mes", key="guardar_mes", disabled=not puede_guardar):
        periodo = fecha.strftime("%Y-%m")
        historial[periodo] = {
            "Mes": periodo,
            "Días del período": dias_periodo,
            "Consumo estimado (kWh)": total_kwh,
            "Consumo en boleta (kWh)": real,
            "Tarifa ($/kWh)": tarifa,
            "Cargo fijo ($)": cargo_fijo,
            "Costo estimado ($)": total_costo,
        }
        st.success(f"Registro de {periodo} guardado en esta sesión.")
    if historial:
        registros = pd.DataFrame(historial.values()).sort_values("Mes")
        st.dataframe(registros, hide_index=True, width="stretch")
        st.caption("Descarga el CSV antes de cerrar la aplicación para conservar los registros de esta sesión.")
        st.download_button(
            "Descargar historial CSV", historial_csv(registros), "cotiwatts_historial.csv",
            mime="text/csv", on_click="ignore",
        )

st.divider()
st.caption("CotiWatts · Proyecto ABPro, Funciones y Matrices (MVFM01), INACAP. "
           "Los resultados son estimaciones; la tarifa y el consumo real dependen de tu boleta.")
