"""
tests/test_huella.py - Tests de la calculadora de huella de carbono.
Sin red, sin BD: lógica pura.
"""
from huella import EntradaHuella, calcular_huella, PROMEDIO_COLOMBIA


# ---------------------------------------------------------------------------
# Estructura de la respuesta
# ---------------------------------------------------------------------------

def test_estructura_resultado():
    resultado = calcular_huella(EntradaHuella())
    assert "total_tco2" in resultado
    assert "desglose" in resultado
    assert "porcentajes" in resultado
    assert "comparacion" in resultado
    assert "tips" in resultado

    desglose = resultado["desglose"]
    assert "transporte_personal" in desglose
    assert "vuelos" in desglose
    assert "hogar" in desglose
    assert "dieta" in desglose
    assert "bienes_servicios" in desglose


def test_porcentajes_suman_100():
    resultado = calcular_huella(EntradaHuella(tipo_dieta="carnivor_medio"))
    porcentajes = resultado["porcentajes"]
    total = sum(porcentajes.values())
    assert abs(total - 100.0) < 0.5, f"Porcentajes suman {total}"


def test_comparacion_contiene_campos():
    resultado = calcular_huella(EntradaHuella())
    comp = resultado["comparacion"]
    assert "vs_colombia" in comp
    assert "promedio_colombia" in comp
    assert comp["promedio_colombia"] == PROMEDIO_COLOMBIA


# ---------------------------------------------------------------------------
# Casos límite
# ---------------------------------------------------------------------------

def test_entrada_vacia_no_explota():
    """Una entrada con todo en cero no debe crashear."""
    resultado = calcular_huella(EntradaHuella())
    assert resultado["total_tco2"] >= 0


def test_total_es_suma_de_desglose():
    entrada = EntradaHuella(
        km_auto_gasolina=10_000,
        kwh_electricidad_mes=200,
        personas_hogar=3,
        tipo_dieta="vegetariano",
        nivel_consumo="bajo",
    )
    resultado = calcular_huella(entrada)
    suma_desglose = sum(resultado["desglose"].values())
    assert abs(suma_desglose - resultado["total_tco2"]) < 0.01


def test_mas_km_auto_mas_huella():
    base = calcular_huella(EntradaHuella(km_auto_gasolina=5_000))
    alto = calcular_huella(EntradaHuella(km_auto_gasolina=20_000))
    assert alto["total_tco2"] > base["total_tco2"]


def test_dieta_vegana_menor_que_carnivor():
    vegano = calcular_huella(EntradaHuella(tipo_dieta="vegano"))
    carnivor = calcular_huella(EntradaHuella(tipo_dieta="carnivor_alto"))
    assert vegano["desglose"]["dieta"] < carnivor["desglose"]["dieta"]


def test_personas_hogar_divide_correctamente():
    uno = calcular_huella(EntradaHuella(kwh_electricidad_mes=300, personas_hogar=1))
    tres = calcular_huella(EntradaHuella(kwh_electricidad_mes=300, personas_hogar=3))
    # Con 3 personas el impacto per cápita debe ser ~3x menor
    assert abs(uno["desglose"]["hogar"] / tres["desglose"]["hogar"] - 3.0) < 0.1


def test_personas_hogar_minimo_uno():
    """Nunca debe dividir por cero aunque se pase 0 personas."""
    resultado = calcular_huella(EntradaHuella(kwh_electricidad_mes=200, personas_hogar=0))
    assert resultado["total_tco2"] >= 0


def test_vuelos_largos_por_km_menores_que_cortos():
    """Los vuelos largos son más eficientes por km que los cortos."""
    corto = calcular_huella(EntradaHuella(km_vuelos_cortos=1000))
    largo = calcular_huella(EntradaHuella(km_vuelos_largos=1000))
    assert largo["desglose"]["vuelos"] < corto["desglose"]["vuelos"]


# ---------------------------------------------------------------------------
# Tips
# ---------------------------------------------------------------------------

def test_tips_no_vacios():
    resultado = calcular_huella(EntradaHuella(km_auto_gasolina=15_000))
    assert len(resultado["tips"]) >= 1


def test_tips_max_tres():
    resultado = calcular_huella(EntradaHuella(
        km_auto_gasolina=20_000,
        km_vuelos_largos=10_000,
        tipo_dieta="carnivor_alto",
    ))
    assert len(resultado["tips"]) <= 3


# ---------------------------------------------------------------------------
# Razonabilidad de los valores
# ---------------------------------------------------------------------------

def test_huella_perfil_promedio_colombiano():
    """
    Un colombiano promedio (poco auto, dieta media, electricidad media)
    debe quedar cerca del promedio nacional ~2.3 tCO₂eq.
    """
    entrada = EntradaHuella(
        km_bus=3000,
        kwh_electricidad_mes=130,   # promedio colombiano hogar
        personas_hogar=4,
        m3_gas_mes=15,
        tipo_dieta="carnivor_bajo",
        nivel_consumo="bajo",
    )
    resultado = calcular_huella(entrada)
    # Rango razonable: 0.5 – 4.0 tCO₂eq
    assert 0.5 <= resultado["total_tco2"] <= 4.0
