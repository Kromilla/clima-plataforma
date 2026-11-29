"""
huella.py - Calculadora de huella de carbono personal.

Cálculo puro (sin BD, sin red): recibe parámetros del usuario y devuelve
toneladas de CO₂ equivalente por año, desglosadas por categoría.

Fuentes de factores de emisión:
- Transporte terrestre: EPA (2023) https://www.epa.gov/greenvehicles/greenhouse-gas-emissions-typical-passenger-vehicle
- Vuelos: ICAO Carbon Emissions Calculator methodology
- Electricidad Colombia: XM / UPME factor de emisión SIN ~0.189 tCO₂/MWh (2023)
- Gas natural: EPA 0.18 kgCO₂/kWh_gas
- Dieta: Poore & Nemecek (2018), Science 360:987-992
  https://doi.org/10.1126/science.aaq0216
- Compras: UK DEFRA 2023 conversion factors
"""
from __future__ import annotations

from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Factores de emisión (tCO₂eq por unidad)
# ---------------------------------------------------------------------------

# Transporte — tCO₂eq por km
_FACTOR_AUTO_GASOLINA = 0.000192   # EPA: ~192 gCO₂/km vehículo promedio
_FACTOR_AUTO_DIESEL   = 0.000171   # EPA
_FACTOR_AUTO_HIBRIDO  = 0.000100   # EPA estimado híbrido compacto
_FACTOR_AUTO_ELECTRICO = 0.000036  # Con mix eléctrico colombiano (~189 gCO₂/kWh × eficiencia EV)
_FACTOR_MOTO          = 0.000113   # EPA motorcycle
_FACTOR_BUS           = 0.000089   # DEFRA local bus por pasajero-km
_FACTOR_METRO_MIO     = 0.000041   # Transmilenio/MIO (electricidad colombiana)

# Vuelos — tCO₂eq por km (incluye factor de forzamiento radiativo ×1.9)
_FACTOR_VUELO_CORTO   = 0.000255   # < 1500 km (economy, ICAO)
_FACTOR_VUELO_LARGO   = 0.000195   # ≥ 1500 km (economy, ICAO, mayor eficiencia por km)

# Hogar — electricidad: tCO₂eq por kWh
_FACTOR_ELECTRICIDAD_CO = 0.000189  # UPME factor de emisión SIN Colombia 2023

# Hogar — gas natural: tCO₂eq por m³ quemado
_FACTOR_GAS_M3 = 0.00202           # EPA: 2.02 kgCO₂/m³ gas natural

# Dieta — tCO₂eq/año por tipo de dieta (Poore & Nemecek 2018)
_FACTOR_DIETA = {
    "carnivor_alto": 3.30,     # > 100g carne/día
    "carnivor_medio": 2.50,    # 50-100g carne/día
    "carnivor_bajo": 1.70,     # < 50g carne/día
    "pescatariano": 1.40,
    "vegetariano": 1.20,
    "vegano": 0.85,
}

# Bienes y servicios — tCO₂eq/año por nivel de gasto (DEFRA 2023 household)
_FACTOR_BIENES = {
    "bajo": 0.50,     # Gasto mínimo en ropa, electrónicos, etc.
    "medio": 1.20,
    "alto": 2.50,
}

# Promedio colombiano de referencia (tCO₂eq/año/persona)
# Fuente: Our World in Data / Global Carbon Project 2023
PROMEDIO_COLOMBIA = 2.3


# ---------------------------------------------------------------------------
# Modelo de entrada
# ---------------------------------------------------------------------------

@dataclass
class EntradaHuella:
    # Transporte personal (km/año)
    km_auto_gasolina: float = 0.0
    km_auto_diesel: float = 0.0
    km_auto_hibrido: float = 0.0
    km_auto_electrico: float = 0.0
    km_moto: float = 0.0
    km_bus: float = 0.0
    km_metro_mio: float = 0.0

    # Vuelos (km/año, ida y vuelta ya sumado)
    km_vuelos_cortos: float = 0.0   # < 1500 km por tramo
    km_vuelos_largos: float = 0.0   # ≥ 1500 km por tramo

    # Hogar
    kwh_electricidad_mes: float = 0.0   # Consumo eléctrico mensual del hogar
    personas_hogar: int = 1             # Para dividir el consumo
    m3_gas_mes: float = 0.0             # Gas natural mensual

    # Dieta
    tipo_dieta: str = "carnivor_medio"  # Ver _FACTOR_DIETA

    # Bienes y servicios
    nivel_consumo: str = "medio"        # "bajo", "medio", "alto"


# ---------------------------------------------------------------------------
# Cálculo
# ---------------------------------------------------------------------------

def calcular_huella(entrada: EntradaHuella) -> dict:
    """
    Calcula la huella de carbono anual en tCO₂eq.

    Returns:
        {
            "total_tco2": float,
            "desglose": {
                "transporte_personal": float,
                "vuelos": float,
                "hogar": float,
                "dieta": float,
                "bienes_servicios": float,
            },
            "porcentajes": {...},
            "comparacion": {
                "vs_colombia": float,      # ratio: 1.0 = igual al promedio
                "equivalencias": {...},
            },
            "tips": [str],
        }
    """
    # Transporte personal
    t_auto_gasolina = entrada.km_auto_gasolina * _FACTOR_AUTO_GASOLINA
    t_auto_diesel   = entrada.km_auto_diesel   * _FACTOR_AUTO_DIESEL
    t_auto_hibrido  = entrada.km_auto_hibrido  * _FACTOR_AUTO_HIBRIDO
    t_auto_electrico= entrada.km_auto_electrico* _FACTOR_AUTO_ELECTRICO
    t_moto          = entrada.km_moto          * _FACTOR_MOTO
    t_bus           = entrada.km_bus           * _FACTOR_BUS
    t_metro         = entrada.km_metro_mio     * _FACTOR_METRO_MIO
    transporte_personal = (
        t_auto_gasolina + t_auto_diesel + t_auto_hibrido +
        t_auto_electrico + t_moto + t_bus + t_metro
    )

    # Vuelos
    t_vuelos_cortos = entrada.km_vuelos_cortos * _FACTOR_VUELO_CORTO
    t_vuelos_largos = entrada.km_vuelos_largos * _FACTOR_VUELO_LARGO
    vuelos = t_vuelos_cortos + t_vuelos_largos

    # Hogar
    personas = max(1, entrada.personas_hogar)
    t_electricidad = (
        entrada.kwh_electricidad_mes * 12 * _FACTOR_ELECTRICIDAD_CO / personas
    )
    t_gas = entrada.m3_gas_mes * 12 * _FACTOR_GAS_M3 / personas
    hogar = t_electricidad + t_gas

    # Dieta
    dieta = _FACTOR_DIETA.get(entrada.tipo_dieta, _FACTOR_DIETA["carnivor_medio"])

    # Bienes y servicios
    bienes = _FACTOR_BIENES.get(entrada.nivel_consumo, _FACTOR_BIENES["medio"])

    total = transporte_personal + vuelos + hogar + dieta + bienes

    desglose = {
        "transporte_personal": round(transporte_personal, 3),
        "vuelos": round(vuelos, 3),
        "hogar": round(hogar, 3),
        "dieta": round(dieta, 3),
        "bienes_servicios": round(bienes, 3),
    }

    # Porcentajes (evitar división por cero)
    porcentajes = {
        k: round(v / total * 100, 1) if total > 0 else 0.0
        for k, v in desglose.items()
    }

    # Equivalencias visuales
    equivalencias = {
        "km_auto_gasolina": round(total / _FACTOR_AUTO_GASOLINA),
        "arboles_absorcion_anual": round(total / 0.021),   # ~21 kgCO₂/árbol/año
        "vuelta_bogota_sm": round(total / (_FACTOR_VUELO_CORTO * 950 * 2)),
        # Bogotá-Santa Marta ~950 km ida
    }

    return {
        "total_tco2": round(total, 2),
        "desglose": desglose,
        "porcentajes": porcentajes,
        "comparacion": {
            "vs_colombia": round(total / PROMEDIO_COLOMBIA, 2),
            "promedio_colombia": PROMEDIO_COLOMBIA,
            "equivalencias": equivalencias,
        },
        "tips": _generar_tips(desglose, entrada),
    }


def _generar_tips(desglose: dict, entrada: EntradaHuella) -> list[str]:
    """Genera 2-3 recomendaciones personalizadas según el perfil del usuario."""
    tips = []
    mayor = max(desglose, key=lambda k: desglose[k])

    if mayor == "transporte_personal":
        if entrada.km_auto_gasolina > 5000:
            tips.append(
                "🚌 Reemplazar 2 viajes semanales en auto por bus o MIO puede ahorrar "
                f"~{entrada.km_auto_gasolina * 0.1 * (_FACTOR_AUTO_GASOLINA - _FACTOR_BUS):.2f} tCO₂/año."
            )
        tips.append(
            "🚶 Los trayectos menores a 3 km en auto son los menos eficientes. "
            "Caminar o ir en bici elimina esa parte de la huella."
        )

    if mayor == "vuelos":
        tips.append(
            "✈️ Los vuelos representan tu mayor impacto. Un vuelo transatlántico "
            "puede generar más CO₂ que un mes entero de uso de auto."
        )

    if mayor == "dieta":
        if entrada.tipo_dieta in ("carnivor_alto", "carnivor_medio"):
            tips.append(
                "🥗 Reemplazar 3 comidas de carne roja por semana por pollo, pescado "
                "o legumbres puede reducir tu huella alimentaria hasta un 40%."
            )

    if mayor == "hogar":
        tips.append(
            "💡 La red eléctrica colombiana es bastante limpia. Pero reducir el uso de "
            "aire acondicionado y calentador de agua tiene el mayor impacto en el hogar."
        )

    if not tips:
        tips.append(
            "🌿 Tu huella está distribuida de forma equilibrada. "
            "Enfocarte en la dieta y el transporte suele dar el mayor retorno."
        )

    return tips[:3]
