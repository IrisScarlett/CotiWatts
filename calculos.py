"""Cálculos de consumo, comparación de escenarios y proyección de CotiWatts."""

import math

import numpy as np
import pandas as pd

CONSUMO = "Consumo (kWh/mes)"
COSTO = "Costo mensual ($)"
NOMBRE = "Artefacto"
DIAS = "Días de uso"
HORAS = "Horas/día"
POTENCIA = "Potencia (W)"
UNIDADES = "Unidades"
CAMPOS_ARTEFACTO = (NOMBRE, POTENCIA, HORAS, DIAS, UNIDADES)


def horas_validas(horas):
    """Verifica que las horas diarias sean valores finitos entre 0 y 24."""
    return bool((np.isfinite(horas) & (horas >= 0) & (horas <= 24)).all())


def preparar_artefactos(editados, dias_periodo, tarifa):
    """Devuelve los artefactos válidos y el motivo de exclusión de cada fila omitida."""
    filas = editados.loc[:, list(CAMPOS_ARTEFACTO)]
    validos = []
    avisos = {}
    for numero, *valores in filas.itertuples(name=None):
        faltantes = [
            campo for campo, valor in zip(CAMPOS_ARTEFACTO, valores)
            if pd.isna(valor) or (isinstance(valor, str) and not valor.strip())
        ]
        if faltantes:
            verbo = "falta el valor de" if len(faltantes) == 1 else "faltan los valores de"
            avisos[numero] = f"{verbo} {', '.join(faltantes)}"
            continue

        nombre, *magnitudes = valores
        try:
            potencia, horas, dias, unidades = map(float, magnitudes)
        except (ValueError, TypeError, OverflowError):
            avisos[numero] = "la potencia, las horas, los días y las unidades deben ser números"
            continue

        if not math.isfinite(potencia) or potencia < 0:
            avisos[numero] = "la potencia debe ser un número mayor o igual a cero"
        elif not 0 <= horas <= 24:
            avisos[numero] = "las horas por día deben estar entre 0 y 24"
        elif not dias.is_integer() or not 0 <= dias <= dias_periodo:
            avisos[numero] = f"los días de uso deben ser un número entero entre 0 y {dias_periodo}"
        elif not unidades.is_integer() or unidades < 1:
            avisos[numero] = "las unidades deben ser un número entero mayor o igual a 1"
        else:
            validos.append((numero, str(nombre).strip(), potencia, horas, int(dias), int(unidades)))

    datos = pd.DataFrame(validos, columns=["N.º", *CAMPOS_ARTEFACTO]).set_index("N.º")
    datos[CONSUMO] = datos[POTENCIA] / 1000 * datos[HORAS] * datos[DIAS] * datos[UNIDADES]
    datos[COSTO] = datos[CONSUMO] * tarifa
    return datos, avisos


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
