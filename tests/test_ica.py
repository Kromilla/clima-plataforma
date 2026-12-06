"""
tests/test_ica.py — Pruebas unitarias para el cálculo del ICA de Colombia (Res. 2254/2017).
"""
from ica import calcular_ica_pm25, resumen_pm25


def test_ica_buena():
    # 0.0 µg/m³ -> ICA 0
    res0 = calcular_ica_pm25(0.0)
    assert res0.valor == 0
    assert res0.categoria == "Buena"
    assert res0.semaforo == "verde"
    assert res0.color == "#10b981"

    # 12.0 µg/m³ -> ICA 50
    res12 = calcular_ica_pm25(12.0)
    assert res12.valor == 50
    assert res12.categoria == "Buena"

    # 6.0 µg/m³ -> ~ICA 25
    res6 = calcular_ica_pm25(6.0)
    assert 24 <= res6.valor <= 26
    assert res6.categoria == "Buena"


def test_ica_aceptable():
    # 12.1 µg/m³ -> ICA 51
    res = calcular_ica_pm25(12.1)
    assert res.valor == 51
    assert res.categoria == "Aceptable"
    assert res.semaforo == "amarillo"

    # 37.4 µg/m³ -> ICA 100
    res_top = calcular_ica_pm25(37.4)
    assert res_top.valor == 100
    assert res_top.categoria == "Aceptable"


def test_ica_grupos_sensibles():
    # 37.5 µg/m³ -> ICA 101
    res = calcular_ica_pm25(37.5)
    assert res.valor == 101
    assert res.categoria == "Dañina a grupos sensibles"
    assert res.semaforo == "naranja"

    # 55.4 µg/m³ -> ICA 150
    res_top = calcular_ica_pm25(55.4)
    assert res_top.valor == 150


def test_ica_danina():
    # 55.5 µg/m³ -> ICA 151
    res = calcular_ica_pm25(55.5)
    assert res.valor == 151
    assert res.categoria == "Dañina a la salud"
    assert res.semaforo == "rojo"

    # 150.4 µg/m³ -> ICA 200
    res_top = calcular_ica_pm25(150.4)
    assert res_top.valor == 200


def test_ica_muy_danina():
    # 150.5 µg/m³ -> ICA 201
    res = calcular_ica_pm25(150.5)
    assert res.valor == 201
    assert res.categoria == "Muy dañina a la salud"
    assert res.semaforo == "morado"

    # 250.4 µg/m³ -> ICA 300
    res_top = calcular_ica_pm25(250.4)
    assert res_top.valor == 300


def test_ica_peligrosa_y_extremos():
    # 250.5 µg/m³ -> ICA 301
    res = calcular_ica_pm25(250.5)
    assert res.valor == 301
    assert res.categoria == "Peligrosa"
    assert res.semaforo == "marron"

    # 500.4 µg/m³ -> ICA 500
    res_top = calcular_ica_pm25(500.4)
    assert res_top.valor == 500

    # Superior al tope (>500.4) se satura a 500
    res_max = calcular_ica_pm25(650.0)
    assert res_max.valor == 500
    assert res_max.categoria == "Peligrosa"

    # Negativo se ajusta a 0
    res_neg = calcular_ica_pm25(-5.0)
    assert res_neg.valor == 0
    assert res_neg.categoria == "Buena"


def test_ica_contenido_recomendaciones():
    res = calcular_ica_pm25(42.0)
    d = res.a_diccionario()
    assert "poblacion_general" in d
    assert "grupos_sensibles" in d
    assert "tips" in d
    assert len(d["tips"]) >= 2
    assert "asma" in d["grupos_sensibles"].lower()


def test_resumen_con_pocas_lecturas_no_se_presenta_como_oficial():
    resumen = resumen_pm25([10.0])
    assert resumen["base"] == "muestra_parcial"
    assert resumen["n_lecturas"] == 1
    assert "no es el índice oficial" in resumen["nota"]


def test_resumen_oficial_con_18_lecturas_usa_n_en_la_nota():
    """Con 18–23 lecturas la base es oficial, pero la nota debe decir n, no '24'."""
    resumen = resumen_pm25([10.0] * 18)
    assert resumen["base"] == "promedio_24h"
    assert resumen["n_lecturas"] == 18
    assert "18 lecturas" in resumen["nota"]
    assert "24 lecturas" not in resumen["nota"]


def test_resumen_de_24_horas_usa_el_promedio():
    resumen = resumen_pm25([0.0] * 12 + [12.0] * 12)
    assert resumen["base"] == "promedio_24h"
    assert resumen["n_lecturas"] == 24
    assert resumen["concentracion_pm25"] == 6.0
    assert "24 lecturas" in resumen["nota"]
