from datetime import date
import json
from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest


class CotiWattsTest(unittest.TestCase):
    def setUp(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        self.app = AppTest.from_file(str(app_path)).run()
        self.assertFalse(self.app.exception)

    def metricas(self):
        return {metrica.label: metrica.value for metrica in self.app.metric}

    def editar_filas(self, clave, filas):
        self.app.session_state[clave] = {"edited_rows": filas, "added_rows": [], "deleted_rows": []}
        self.app.run()
        self.assertFalse(self.app.exception)

    def ingresar_numero(self, etiqueta, valor):
        control = next(campo for campo in self.app.number_input if campo.label == etiqueta)
        control.set_value(valor)

    def clave_escenario(self):
        return next(clave for clave in self.app.session_state.filtered_state if clave.startswith("editor_ahorro_"))

    def test_resultados_del_informe_y_boleta_inicial_en_blanco(self):
        self.ingresar_numero("Tarifa ($ por kWh)", 293.3)
        self.app.run()
        metricas = self.metricas()
        self.assertEqual(metricas["Consumo mensual"], "211,2 kWh")
        self.assertEqual(metricas["Uso actual"], "211,2 kWh/mes")
        self.assertEqual(metricas["Uso alternativo"], "148,2 kWh/mes")
        self.assertEqual(metricas["Ahorro mensual"], "$18.478")
        self.assertNotIn("Diferencia", metricas)

    def test_escenario_solo_utiliza_el_cambio_de_horas_alternativas(self):
        editor = next(tabla for tabla in self.app.dataframe if "alternativas" in tabla.proto.columns)
        columnas = json.loads(editor.proto.columns)
        for columna in ("Artefacto", "Horas/día actuales", "Días de uso"):
            self.assertTrue(columnas[columna]["disabled"])
        limites = columnas["Horas/día alternativas"]["type_config"]
        self.assertEqual((limites["min_value"], limites["max_value"]), (0.0, 24.0))

        self.editar_filas(self.clave_escenario(), {
            0: {"Horas/día actuales": 0.0, "Días de uso": 0, "Horas/día alternativas": 0.5},
        })
        metricas = self.metricas()
        self.assertEqual(metricas["Uso actual"], "211,2 kWh/mes")
        self.assertEqual(metricas["Uso alternativo"], "118,2 kWh/mes")

    def test_admite_artefactos_con_el_mismo_nombre(self):
        self.editar_filas("editor_artefactos", {1: {"Artefacto": "Estufa eléctrica"}})
        self.assertEqual(self.metricas()["Uso actual"], "211,2 kWh/mes")

    def test_entrada_invalida_impide_mostrar_resultados_del_escenario(self):
        self.editar_filas(self.clave_escenario(), {0: {"Horas/día alternativas": -2.0}})
        self.assertNotIn("Uso alternativo", self.metricas())
        self.assertIn("entre 0 y 24", self.app.warning[0].value)

    def test_dias_individuales_se_reflejan_en_ambas_pestanas(self):
        self.editar_filas("editor_artefactos", {0: {"Días de uso": 15}})
        metricas = self.metricas()
        self.assertEqual(metricas["Consumo mensual"], "151,2 kWh")
        self.assertEqual(metricas["Uso actual"], "151,2 kWh/mes")
        self.assertEqual(metricas["Uso alternativo"], "118,2 kWh/mes")

    def test_horas_invalidas_de_un_artefacto_impiden_guardar(self):
        self.editar_filas("editor_artefactos", {0: {"Horas/día": 25.0}})
        self.assertNotIn("Consumo mensual", self.metricas())
        self.assertTrue(self.app.button(key="guardar_mes").disabled)
        self.assertIn("entre 0 y 24", self.app.warning[0].value)

    def test_proyeccion_con_cargo_fijo_y_formula_para_tasa_cero(self):
        self.ingresar_numero("Cargo fijo mensual ($)", 5000.0)
        self.app.run()
        self.assertEqual(self.metricas()["Gasto total en 12 meses"], "$692.137")

        self.ingresar_numero("Alza mensual estimada de la tarifa (%)", 0.0)
        self.app.run()
        self.assertEqual(self.metricas()["Costo extra por el alza"], "$0")
        self.assertTrue(any(r"m(A+F)" in formula.value for formula in self.app.latex))

    def test_boleta_en_el_limite_y_sobre_el_limite(self):
        self.ingresar_numero("Consumo real según la boleta (kWh)", 242.88)
        self.app.run()
        self.assertFalse(self.app.warning)
        self.assertEqual(self.metricas()["Diferencia"], "15,0%")
        self.ingresar_numero("Consumo real según la boleta (kWh)", 242.89)
        self.app.run()
        self.assertIn("supera en más de un 15 %", self.app.warning[0].value)

    def test_historial_guarda_varios_meses_y_actualiza_sin_duplicar(self):
        self.app.date_input[0].set_value(date(2026, 10, 20))
        self.app.button(key="guardar_mes").click().run()
        self.assertIsNone(self.app.session_state["historial"]["2026-10"]["Consumo en boleta (kWh)"])

        self.app.date_input[0].set_value(date(2026, 11, 10))
        self.ingresar_numero("Consumo real según la boleta (kWh)", 250.0)
        self.app.button(key="guardar_mes").click().run()
        self.ingresar_numero("Consumo real según la boleta (kWh)", 240.0)
        self.app.button(key="guardar_mes").click().run()

        self.assertFalse(self.app.exception)
        historial = self.app.session_state["historial"]
        self.assertEqual(set(historial), {"2026-10", "2026-11"})
        self.assertEqual(historial["2026-11"]["Consumo en boleta (kWh)"], 240.0)
        self.assertAlmostEqual(historial["2026-11"]["Costo estimado ($)"], 49843.2)
        self.assertEqual(len(self.app.get("download_button")), 1)

    def test_historial_con_fecha_borrada(self):
        self.app.date_input[0].set_value(None).run()
        self.assertFalse(self.app.exception)
        self.assertTrue(self.app.button(key="guardar_mes").disabled)
