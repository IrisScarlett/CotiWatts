# CotiWatts ⚡

Cotizador de consumo eléctrico domiciliario. Proyecto ABPro – Funciones y Matrices (MVFM01), INACAP.

## Uso

1. **Mis artefactos.** Ajusta la tarifa por kWh, el cargo fijo y los días del período en «Parámetros de la boleta». Abre **Agregar artefacto** para ingresar el nombre, la potencia, las horas diarias, los días de uso y las unidades. Los registros incompletos permanecen en la lista con un aviso. La estimación usa los artefactos completos. Puedes ajustar sus datos en la tabla o usar **Cargar datos de ejemplo** al iniciar.
2. **Comparar escenarios.** Edita las horas del escenario alternativo. La app toma las horas actuales de «Mis artefactos». Para obtener los kWh mensuales, pondera cada columna de la matriz de horas por los días de uso del artefacto y multiplica por el vector de potencias en kW.
3. **Proyección anual.** Elige el alza mensual de la tarifa y la cantidad de meses. El costo de la energía sigue una sucesión geométrica y el mismo cargo fijo se suma cada mes.
4. **Comparar con mi boleta.** Ingresa los kWh de la boleta del mismo período. La alerta aparece si el consumo de la boleta supera en más del 15 % el estimado. La diferencia indica que conviene revisar los datos ingresados.
5. **Historial.** Elige una fecha del mes y presiona **Guardar mes**. El registro incluye el consumo estimado, el consumo de la boleta si se ingresó, los días del período, la tarifa, el cargo fijo y el costo estimado. Guardar el mismo mes actualiza su registro. Presiona **Descargar historial CSV** antes de cerrar la app para conservar una copia. El CSV se exporta en UTF‑8, con punto y coma como separador de columnas y coma decimal.

Al cargar el ejemplo del ABPro con un período de 30 días, obtendrás 211,2 kWh de uso actual y 148,2 kWh de uso alternativo. A $293,3/kWh, el ahorro de 63 kWh equivale a aproximadamente $18.478.

## Ejecutar en el computador

Abre una terminal en la carpeta que contiene app.py. Puedes usar Python 3.12 o 3.14.

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### macOS y Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

Abre [http://localhost:8501](http://localhost:8501) en el navegador.

## Ejecutar las pruebas

En Windows (PowerShell)

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

En macOS y Linux

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Publicar gratis (Streamlit Community Cloud)

1. Descomprime el ZIP y sube su contenido a la raíz de un repositorio de GitHub. Incluye la carpeta .streamlit.
2. Entra a [Streamlit Community Cloud](https://share.streamlit.io) con tu cuenta de GitHub.
3. En **Create app**, selecciona el repositorio, la rama y app.py. Elige Python 3.12 en las opciones avanzadas y presiona **Deploy**.
