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
    CONSUMO, COSTO, DIAS, HORAS, POTENCIA, UNIDADES,
    historial_csv, matrices_escenarios, preparar_artefactos, proyectar_gasto,
)

st.set_page_config(page_title="CotiWatts", page_icon="⚡", layout="wide")

# ---------------------------------------------------------------------------
# Datos de ejemplo (hogar de ejemplo de la Tabla 2)
# ---------------------------------------------------------------------------
ARTEFACTOS_EJEMPLO = pd.DataFrame(
    {
        "Artefacto": ["Estufa eléctrica", "Hervidor eléctrico", "Plancha de ropa",
                      "Refrigerador", 'Televisor LED 43"', "Ampolleta tradicional"],
        POTENCIA: [2000, 1800, 1200, 150, 100, 60],
        HORAS: [2.0, 0.3, 0.5, 8.0, 4.0, 5.0],
        DIAS: [np.nan] * 6,
        UNIDADES: [1, 1, 1, 1, 1, 1],
    }
)
MARGEN_ALERTA = 1.15
HORAS_ALTERNATIVAS = "Horas/día alternativas"


def pesos(valor: float) -> str:
    """Formatea un número como pesos chilenos: $49.843"""
    return "$" + f"{valor:,.0f}".replace(",", ".")


def num(valor: float, dec: int = 1) -> str:
    """Formatea un número con coma decimal: 211,2"""
    return f"{valor:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def matriz_latex(matriz):
    """Escribe las entradas con coma decimal, a una precisión de hasta seis decimales."""
    filas = [
        " & ".join(f"{valor:.6f}".rstrip("0").rstrip(".").replace(".", "{,}") for valor in fila)
        for fila in matriz
    ]
    return r"\begin{bmatrix}" + r" \\ ".join(filas) + r"\end{bmatrix}"


# ---------------------------------------------------------------------------
# Barra lateral: parámetros actualizables (para que la app se mantenga vigente)
# ---------------------------------------------------------------------------
st.sidebar.title("⚙️ Parámetros")
st.sidebar.caption("Actualízalos con los datos de tu boleta. Así la app se mantiene vigente aunque cambien las tarifas.")
tarifa = st.sidebar.number_input("Tarifa ($ por kWh)", min_value=1.0, value=236.0, step=1.0,
                                 help="El valor inicial corresponde al ejemplo del ABPro. Revisa el valor en tu boleta.")
cargo_fijo = st.sidebar.number_input("Cargo fijo mensual ($)", min_value=0.0, value=0.0, step=100.0)
dias_periodo = st.sidebar.number_input(
    "Días del período", min_value=1, max_value=31, value=30, step=1,
    help="Se usa para los artefactos cuyo campo Días de uso está vacío.",
)

# ---------------------------------------------------------------------------
# Encabezado
# ---------------------------------------------------------------------------
st.title("⚡ CotiWatts")
st.subheader("Cotizador de consumo eléctrico domiciliario")
st.write("Descubre qué artefactos encarecen tu cuenta de luz, compara hábitos de ahorro, "
         "proyecta tu gasto y revisa diferencias con tu boleta.")

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["Mis artefactos", "Comparar escenarios", "Proyección anual", "Comparar con mi boleta", "Historial"]
)

# ---------------------------------------------------------------------------
# 1. Mis artefactos — función lineal
# ---------------------------------------------------------------------------
with tab1:
    st.markdown("#### Ingresa tus artefactos")
    st.caption("Usa la potencia en watts (W) de la etiqueta del artefacto. "
               "Si dejas los días de uso en blanco, se usa el período completo. "
               "Puedes agregar o borrar filas en la tabla.")
    editados = st.data_editor(
        ARTEFACTOS_EJEMPLO,
        num_rows="dynamic",
        width="stretch",
        hide_index=True,
        key="editor_artefactos",
        column_config={
            POTENCIA: st.column_config.NumberColumn(min_value=0, step=1),
            HORAS: st.column_config.NumberColumn(min_value=0.0, max_value=24.0, step=0.1),
            DIAS: st.column_config.NumberColumn(min_value=0, max_value=31, step=1),
            UNIDADES: st.column_config.NumberColumn(min_value=1, step=1, default=1),
        },
    )
    try:
        datos = preparar_artefactos(editados, dias_periodo, tarifa)
    except ValueError as error:
        st.warning(str(error))
        datos = None

    if datos is not None:
        total_kwh = float(datos[CONSUMO].sum())
        total_costo = float(datos[COSTO].sum()) + cargo_fijo
        datos["% del consumo"] = datos[CONSUMO] / total_kwh * 100 if total_kwh > 0 else 0

        st.latex(r"E_i = \frac{P_i \times h_i \times d_i \times u_i}{1000}"
                 r" \qquad C(E) = E \times \text{tarifa} + \text{cargo fijo}")

        c1, c2, c3 = st.columns(3)
        c1.metric("Consumo mensual", f"{num(total_kwh)} kWh")
        c2.metric("Costo mensual estimado", pesos(total_costo))
        if total_kwh > 0:
            mayor = datos.loc[datos[CONSUMO].idxmax()]
            c3.metric("Artefacto que más gasta", str(mayor["Artefacto"]),
                      f"{num(mayor['% del consumo'], 0)}% del consumo", delta_color="off")

        ranking = datos.sort_values(CONSUMO, ascending=False)
        if not ranking.empty:
            st.markdown("#### Ranking de gasto")
            fig = px.bar(ranking, x=COSTO, y="Artefacto", orientation="h",
                         text=ranking[COSTO].map(pesos), color_discrete_sequence=["#E8590C"])
            fig.update_layout(yaxis={"categoryorder": "total ascending"}, height=60 + 45 * len(ranking),
                              margin=dict(l=10, r=10, t=10, b=10), yaxis_title="")
            st.plotly_chart(fig, width="stretch")
            tabla = ranking.copy()
            tabla[CONSUMO] = tabla[CONSUMO].map(num)
            tabla[COSTO] = tabla[COSTO].map(pesos)
            tabla["% del consumo"] = tabla["% del consumo"].map(lambda v: num(v, 0) + "%")
            st.dataframe(tabla, hide_index=True, width="stretch")

# ---------------------------------------------------------------------------
# 2. Comparar escenarios — multiplicación de matrices H × P
# ---------------------------------------------------------------------------
def mostrar_escenarios(datos, tarifa, cargo_fijo):
    st.markdown("#### ¿Cuánto ahorras si cambias tus hábitos?")
    if datos is None or datos.empty:
        st.info("Completa los datos de tus artefactos para comparar escenarios.")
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
        H, H_mes, P = matrices_escenarios(datos, editados[HORAS_ALTERNATIVAS])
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
                  color="Escenario", color_discrete_sequence=["#E8590C", "#2F9E44"])
    fig2.update_layout(showlegend=False, height=320, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig2, width="stretch")

    with st.expander("Ver el cálculo matricial"):
        st.caption("Las filas corresponden al uso actual y al alternativo. P agrupa la potencia en kW por artefacto, "
                   "considerando sus unidades.")
        st.write("Consumo diario cuando se usan todos los artefactos")
        st.latex(r"H \times P = " + matriz_latex(H) + r"\times" + matriz_latex(P)
                 + "=" + matriz_latex(H @ P) + r"\ \text{kWh/día}")
        st.write("Consumo mensual según los días de uso de cada artefacto")
        st.latex(r"(H_{\mathrm{mes}})_{s,i}=H_{s,i}\,d_i")
        st.latex(r"H_{\mathrm{mes}} \times P = " + matriz_latex(H_mes) + r"\times" + matriz_latex(P)
                 + "=" + matriz_latex(consumos) + r"\ \text{kWh/mes}")


with tab2:
    mostrar_escenarios(datos, tarifa, cargo_fijo)

# ---------------------------------------------------------------------------
# 3. Proyección anual — sucesión geométrica y sumatoria
# ---------------------------------------------------------------------------
def mostrar_proyeccion(total_kwh, tarifa, cargo_fijo):
    st.markdown("#### ¿Cuánto pagarás en los próximos meses?")
    st.caption("La proyección mantiene el consumo mensual y el cargo fijo. El alza se aplica a la tarifa por kWh.")
    col_a, col_b = st.columns(2)
    alza = col_a.number_input("Alza mensual estimada de la tarifa (%)", min_value=0.0, max_value=20.0, value=1.0, step=0.1)
    meses = int(col_b.number_input("Meses a proyectar", min_value=1, max_value=36, value=12, step=1))
    r = alza / 100
    c1_val = total_kwh * tarifa + cargo_fijo
    n = np.arange(1, meses + 1)
    c_n, suma_formula = proyectar_gasto(total_kwh, tarifa, cargo_fijo, r, meses)
    sin_alza = c1_val * meses

    st.caption("A es el cargo inicial por energía, F es el cargo fijo mensual y r es la tasa de alza mensual.")
    if r == 0:
        st.latex(r"c_n = A + F \qquad \sum_{n=1}^{m} c_n = m(A+F)")
    else:
        st.latex(r"c_n = A(1+r)^{n-1} + F \qquad \sum_{n=1}^{m} c_n = A\frac{(1+r)^m - 1}{r} + mF")
    c1, c2, c3 = st.columns(3)
    c1.metric("Costo del mes 1 (c₁)", pesos(c1_val))
    c2.metric(f"Gasto total en {meses} meses", pesos(suma_formula))
    c3.metric("Costo extra por el alza", pesos(suma_formula - sin_alza), f"vs {pesos(sin_alza)} sin alza", delta_color="off")

    proy = pd.DataFrame({"Mes": n, "Costo mensual ($)": c_n, "Acumulado ($)": np.cumsum(c_n)})
    fig3 = px.bar(proy, x="Mes", y="Costo mensual ($)", color_discrete_sequence=["#E8590C"])
    fig3.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), xaxis=dict(dtick=1))
    st.plotly_chart(fig3, width="stretch")
    with st.expander("Ver la sucesión mes a mes"):
        vista = proy.copy()
        vista["Costo mensual ($)"] = vista["Costo mensual ($)"].map(pesos)
        vista["Acumulado ($)"] = vista["Acumulado ($)"].map(pesos)
        st.dataframe(vista, hide_index=True, width="stretch")
        st.caption(f"Comprobación: la suma mes a mes ({pesos(c_n.sum())}) coincide con la fórmula de la sumatoria ({pesos(suma_formula)}).")

with tab3:
    if datos is None:
        st.info("Corrige los datos de tus artefactos para proyectar el gasto.")
    else:
        mostrar_proyeccion(total_kwh, tarifa, cargo_fijo)


# ---------------------------------------------------------------------------
# 4. Comparar con la boleta — criterio de alerta
# ---------------------------------------------------------------------------
def mostrar_comparacion(estimado):
    st.markdown("#### ¿Tu boleta coincide con lo estimado?")
    st.caption("Ingresa el consumo en kWh de la boleta del mismo período.")
    real = st.number_input("Consumo real según la boleta (kWh)", min_value=0.0, value=None, step=1.0)
    if estimado is None:
        st.info("Corrige los datos de tus artefactos para comparar con la boleta.")
        return real

    limite = MARGEN_ALERTA * estimado

    st.latex(r"\text{Alerta si: } \text{consumo real} > 1{,}15 \times \text{consumo estimado}")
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
    real = mostrar_comparacion(None if datos is None else total_kwh)


# ---------------------------------------------------------------------------
# 5. Historial de comparaciones mensuales
# ---------------------------------------------------------------------------
with tab5:
    st.markdown("#### Historial mensual")
    st.caption("Elige una fecha del mes que quieres registrar. Guarda la estimación actual junto al consumo de la "
               "boleta si lo ingresaste. Guardar el mismo mes actualiza su registro.")
    fecha = st.date_input("Fecha del mes a registrar")
    historial = st.session_state.setdefault("historial", {})
    puede_guardar = fecha is not None and datos is not None and not datos.empty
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
