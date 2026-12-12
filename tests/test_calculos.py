import io
import unittest

import numpy as np
import pandas as pd

from calculos import (
    CONSUMO, COSTO, DIAS, HORAS, POTENCIA, UNIDADES,
    historial_csv, matrices_escenarios, preparar_artefactos, proyectar_gasto,
)


class CalculosTest(unittest.TestCase):
    def setUp(self):
        self.artefactos = pd.DataFrame({
            "Artefacto": ["Estufa", "Ampolleta", "Equipo sin uso"],
            POTENCIA: [2000, 100, 500],
            HORAS: [2.0, 4.0, 24.0],
            DIAS: [15.0, 30.0, 0.0],
            UNIDADES: [1, 2, 1],
        }, index=[1, 2, 3])

    def test_consumo_individual_con_dias_explicitos(self):
        datos, avisos = preparar_artefactos(self.artefactos, 30, 293.3)
        self.assertFalse(avisos)
        self.assertEqual(datos[DIAS].tolist(), [15, 30, 0])
        np.testing.assert_allclose(datos[CONSUMO], [60, 24, 0])
        self.assertAlmostEqual(datos[COSTO].sum(), 24637.2)

    def test_errores_en_horas_o_dias_del_artefacto(self):
        for columna, valor in ((HORAS, -1), (HORAS, 25), (HORAS, np.nan), (HORAS, np.inf),
                               (DIAS, -1), (DIAS, 31), (DIAS, 4.5)):
            with self.subTest(columna=columna, valor=valor):
                artefactos = self.artefactos.copy()
                artefactos.loc[1, columna] = valor
                datos, avisos = preparar_artefactos(artefactos, 30, 236)
                self.assertEqual(set(avisos), {1})
                self.assertEqual(datos.index.tolist(), [2, 3])

    def test_fila_incompleta_indica_todos_los_campos_ausentes(self):
        artefactos = self.artefactos.copy()
        artefactos.loc[2, ["Artefacto", HORAS, DIAS, UNIDADES]] = ["  ", np.nan, np.nan, np.nan]
        datos, avisos = preparar_artefactos(artefactos, 30, 236)
        self.assertEqual(avisos, {2: "faltan los valores de Artefacto, Horas/día, Días de uso, Unidades"})
        self.assertEqual(datos.index.tolist(), [1, 3])

    def test_matrices_con_distintos_dias_de_uso(self):
        datos, _ = preparar_artefactos(self.artefactos, 30, 236)
        horas, horas_mes, potencias = matrices_escenarios(datos, [1, 3, 0])
        np.testing.assert_allclose(horas @ potencias, [[16.8], [2.6]])
        np.testing.assert_allclose(horas_mes @ potencias, [[84], [48]])
        self.assertAlmostEqual((horas_mes @ potencias)[0, 0], datos[CONSUMO].sum())

    def test_horas_alternativas_invalidas(self):
        datos, _ = preparar_artefactos(self.artefactos, 30, 236)
        for horas in ([1, 3], [-1, 3, 0], [25, 3, 0], [1, np.nan, 0], [1, np.inf, 0]):
            with self.subTest(horas=horas), self.assertRaises(ValueError):
                matrices_escenarios(datos, horas)

    def test_alza_aplica_solo_a_la_energia(self):
        sin_fijo, _ = proyectar_gasto(211.2, 236, 0, 0.01, 12)
        con_fijo, total = proyectar_gasto(211.2, 236, 5000, 0.01, 12)
        np.testing.assert_allclose(con_fijo - sin_fijo, np.full(12, 5000))
        self.assertAlmostEqual(con_fijo[0], 54843.2)
        self.assertAlmostEqual(total, 692136.53418738)
        self.assertAlmostEqual(total, con_fijo.sum())

    def test_proyeccion_sin_alza(self):
        meses, total = proyectar_gasto(100, 250, 5000, 0, 12)
        np.testing.assert_allclose(meses, np.full(12, 30000))
        self.assertEqual(total, 360000)

    def test_csv_con_decimales_y_datos_opcionales(self):
        datos = pd.DataFrame({
            "Mes": ["2026-10", "2026-11"],
            "Días del período": [30, 30],
            "Consumo estimado (kWh)": [211.2, 151.2],
            "Consumo en boleta (kWh)": [None, 170.0],
            "Tarifa ($/kWh)": [293.3, 293.3],
        })
        contenido = historial_csv(datos)
        self.assertTrue(contenido.startswith(b"\xef\xbb\xbf"))
        self.assertIn(";211,200000;;293,300000", contenido.decode("utf-8-sig"))
        restaurados = pd.read_csv(io.BytesIO(contenido), sep=";", decimal=",", encoding="utf-8-sig")
        pd.testing.assert_frame_equal(restaurados, datos)
