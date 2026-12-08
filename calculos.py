"""Cálculos de consumo, comparación de escenarios y proyección de CotiWatts."""

import math

import numpy as np
import pandas as pd

CONSUMO = "Consumo (kWh/mes)"
COSTO = "Costo mensual ($)"
DIAS = "Días de uso"
HORAS = "Horas/día"
POTENCIA = "Potencia (W)"
UNIDADES = "Unidades"


def horas_validas(horas):
    """Verifica que las horas diarias sean valores finitos entre 0 y 24."""
    return bool((np.isfinite(horas) & (horas >= 0) & (horas <= 24)).all())


def preparar_artefactos(editados, dias_periodo, tarifa):
    """Valida las filas del editor y calcula la energía y el cargo variable."""
    # Las filas vacías que deja el editor se ignoran.
    datos = editados.replace(r"^\s*$", np.nan, regex=True).dropna(how="all").copy()
    datos["Artefacto"] = datos["Artefacto"].astype("string").str.strip()
    if datos["Artefacto"].isna().any():
        raise ValueError("Ingresa un nombre para cada artefacto con datos.")

    try:
        for columna in (POTENCIA, HORAS, DIAS, UNIDADES):
            datos[columna] = pd.to_numeric(datos[columna])
    except ValueError as error:
        raise ValueError("Revisa que los datos de potencia, horas, días y unidades sean números.") from error

    datos[DIAS] = datos[DIAS].fillna(dias_periodo)
    datos[UNIDADES] = datos[UNIDADES].fillna(1)

    potencia = datos[POTENCIA].to_numpy(dtype=float)
    horas = datos[HORAS].to_numpy(dtype=float)
    dias = datos[DIAS].to_numpy(dtype=float)
    unidades = datos[UNIDADES].to_numpy(dtype=float)
    if not (np.isfinite(potencia) & (potencia >= 0)).all():
        raise ValueError("Ingresa una potencia en watts mayor o igual a cero para cada artefacto.")
    if not horas_validas(horas):
        raise ValueError("Ingresa las horas diarias de cada artefacto con un valor entre 0 y 24.")
    if not (np.isfinite(dias) & (dias == np.floor(dias)) & (dias >= 0) & (dias <= dias_periodo)).all():
        raise ValueError(f"Ingresa días de uso enteros entre 0 y {dias_periodo} o deja la celda vacía.")
    if not (np.isfinite(unidades) & (unidades == np.floor(unidades)) & (unidades >= 1)).all():
        raise ValueError("La cantidad de unidades debe ser un número entero mayor o igual a 1.")

    datos[DIAS] = dias.astype(int)
    datos[UNIDADES] = unidades.astype(int)
    datos[CONSUMO] = (potencia * unidades / 1000) * horas * dias
    datos[COSTO] = datos[CONSUMO] * tarifa
    return datos


def matrices_escenarios(datos, horas_alternativas):
    """Construye H, H mensual y P. La primera fila siempre proviene del registro actual."""
    actual = datos[HORAS].to_numpy(dtype=float)
    alternativa = np.asarray(horas_alternativas, dtype=float)
    if alternativa.shape != actual.shape or not horas_validas(alternativa):
        raise ValueError("Completa todas las horas del escenario con valores entre 0 y 24.")

    horas = np.vstack([actual, alternativa])
    horas_mes = horas * datos[DIAS].to_numpy()
    potencias_kw = datos[POTENCIA].to_numpy(dtype=float) * datos[UNIDADES].to_numpy() / 1000
    return horas, horas_mes, potencias_kw.reshape(-1, 1)


def proyectar_gasto(consumo_kwh, tarifa, cargo_fijo, tasa, meses):
    """Proyecta el cargo de energía con una sucesión geométrica y suma el cargo fijo."""
    energia_base = consumo_kwh * tarifa
    if tasa == 0:
        return np.full(meses, energia_base + cargo_fijo), meses * (energia_base + cargo_fijo)

    log_factor = math.log1p(tasa)
    gastos = energia_base * np.exp(np.arange(meses) * log_factor) + cargo_fijo
    suma = energia_base * math.expm1(meses * log_factor) / tasa + meses * cargo_fijo
    return gastos, suma


def historial_csv(historial):
    """Genera un CSV con encabezados acentuados y separadores aptos para planillas en Chile."""
    return historial.to_csv(index=False, sep=";", decimal=",", float_format="%.6f").encode("utf-8-sig")
