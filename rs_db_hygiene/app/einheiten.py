"""Einheiten der Langzeitstatistik umrechnen, mit denselben Faktoren wie Home Assistant.

Home Assistant rechnet beim Import nicht um und übernähme sogar die fremde Einheit. Deshalb bringt die App die Werte vorher auf die Einheit des Ziels.
Nicht enthalten sind Umrechnungen, die mehr als Faktor und Versatz brauchen (Beaufort, Verbrauch je Strecke), und Werte ohne Einheit.
Der Test tests/test_einheiten.py vergleicht die Tabellen mit denen von Home Assistant.
"""
from __future__ import annotations

# Je Klasse (unit_class) die Einheiten und wie viele davon auf dieselbe Grundmenge kommen
KLASSEN: dict[str, dict[str, float]] = {
    "apparent_power": {"mVA": 1000.0, "VA": 1.0, "kVA": 0.001},
    "area": {"m²": 1.0, "cm²": 10000.0, "mm²": 1000000.0, "km²": 1e-06, "in²": 1550.0031000062002, "ft²": 10.763910416709725,
        "yd²": 1.1959900463010806, "mi²": 3.861021585424459e-07, "ac": 0.0002471053814671654, "ha": 0.0001},
    "blood_glucose_concentration": {"mg/dL": 18.016, "mmol/L": 1.0},
    "conductivity": {"μS/cm": 1.0, "mS/cm": 0.001, "S/cm": 1e-06},
    "data_rate": {"bit/s": 1.0, "kbit/s": 0.001, "Mbit/s": 1e-06, "Gbit/s": 1e-09, "B/s": 0.125, "kB/s": 0.000125, "MB/s": 1.25e-07,
        "GB/s": 1.25e-10, "KiB/s": 0.0001220703125, "MiB/s": 1.1920928955078125e-07, "GiB/s": 1.1641532182693481e-10},
    "distance": {"m": 1.0, "mm": 1000.0, "cm": 100.0, "km": 0.001, "in": 39.37007874015748, "ft": 3.280839895013124, "yd": 1.093613298337708,
        "mi": 0.000621371192237334, "nmi": 0.0005399568034557236},
    "duration": {"μs": 1000000.0, "ms": 1000.0, "s": 1.0, "min": 0.016666666666666666, "h": 0.0002777777777777778, "d": 1.1574074074074073e-05,
        "w": 1.6534391534391535e-06},
    "electric_current": {"A": 1.0, "mA": 1000.0, "μA": 1000000.0},
    "voltage": {"V": 1.0, "mV": 1000.0, "μV": 1000000.0, "kV": 0.001, "MV": 1e-06},
    "energy": {"J": 3600000.0, "kJ": 3600.0, "MJ": 3.6, "GJ": 0.0036, "mWh": 1000000.0, "Wh": 1000.0, "kWh": 1.0, "MWh": 0.001, "GWh": 1e-06,
        "TWh": 1e-09, "cal": 860420.6500956023, "kcal": 860.4206500956022, "Mcal": 0.8604206500956022, "Gcal": 0.0008604206500956022,
        "thm": 0.03412956340704055},
    "frequency": {"mHz": 1000.0, "Hz": 1.0, "kHz": 0.001, "MHz": 1e-06, "GHz": 1e-09},
    "information": {"bit": 1.0, "kbit": 0.001, "Mbit": 1e-06, "Gbit": 1e-09, "B": 0.125, "kB": 0.000125, "MB": 1.25e-07, "GB": 1.25e-10,
        "TB": 1.25e-13, "PB": 1.25e-16, "EB": 1.25e-19, "ZB": 1.25e-22, "YB": 1.2500000000000001e-25, "KiB": 0.0001220703125,
        "MiB": 1.1920928955078125e-07, "GiB": 1.1641532182693481e-10, "TiB": 1.1368683772161603e-13, "PiB": 1.1102230246251565e-16,
        "EiB": 1.0842021724855044e-19, "ZiB": 1.0587911840678754e-22, "YiB": 1.0339757656912846e-25},
    "mass": {"μg": 1000000.0, "mg": 1000.0, "g": 1.0, "kg": 0.001, "oz": 0.035273961949580414, "lb": 0.002204622621848776,
        "st": 0.0001574730444177697},
    "concentration": {"μg/m³": 1000000.0, "mg/m³": 1000.0, "g/m³": 1.0},
    "power": {"mW": 1000.0, "W": 1.0, "kW": 0.001, "MW": 1e-06, "GW": 1e-09, "TW": 1e-12, "BTU/h": 3.4121416351330756},
    "pressure": {"mPa": 1000.0, "Pa": 1.0, "hPa": 0.01, "kPa": 0.001, "bar": 1e-05, "cbar": 0.001, "mbar": 0.01, "inHg": 0.00029529983301010095,
        "inH₂O": 0.0040146307866177, "psi": 0.00014503774389728312, "mmHg": 0.007500615758456563, "atm": 9.869232667160129e-06},
    "radiation_concentration": {"Bq/m³": 1.0, "pCi/L": 0.02702702702702703},
    "reactive_energy": {"varh": 1.0, "kvarh": 0.001},
    "reactive_power": {"mvar": 1000.0, "var": 1.0, "kvar": 0.001},
    "speed": {"in/d": 3401574.8031496066, "in/h": 141732.28346456692, "mm/d": 86400000.0, "mm/h": 3600000.0, "ft/s": 3.280839895013124,
        "in/s": 39.37007874015748, "km/h": 3.6, "kn": 1.9438444924406046, "m/min": 60.0, "m/s": 1.0, "mm/s": 1000.0, "mph": 2.2369362920544025},
    "temperature": {"°C": 1.0, "°F": 1.8, "K": 1.0},
    "unitless": {"ppb": 1000000000.0, "ppm": 1000000.0, "%": 100.0},
    "volume": {"L": 1000.0, "mL": 1000000.0, "gal": 264.17205235814845, "fl. oz.": 33814.022701843, "m³": 1.0, "ft³": 35.3146667214886,
        "CCF": 0.353146667214886, "MCF": 0.0353146667214886},
    "volume_flow_rate": {"m³/h": 1.0, "m³/min": 0.016666666666666666, "m³/s": 0.0002777777777777778, "ft³/min": 0.5885777786914768, "L/h": 1000.0,
        "L/min": 16.666666666666668, "L/s": 0.2777777777777778, "gal/h": 264.17205235814845, "gal/min": 4.402867539302474,
        "gal/d": 6340.129256595563, "mL/s": 277.77777777777777},
}
# Dieselben Einheiten wie oben, aber mit anderem Faktor
NUR_MIT_KLASSE: dict[str, dict[str, float]] = {
    "carbon_monoxide": {"ppb": 1000000000.0, "ppm": 1000000.0, "mg/m³": 1164409.225500478, "μg/m³": 1164409225.500478},
    "nitrogen_dioxide": {"ppb": 1000000000.0, "ppm": 1000000.0, "μg/m³": 1912503699.5273914},
    "nitrogen_monoxide": {"ppb": 1000000000.0, "μg/m³": 1247389491.6561904},
    "ozone": {"ppb": 1000000000.0, "ppm": 1000000.0, "μg/m³": 1995417451.7680452},
    "sulphur_dioxide": {"ppb": 1000000000.0, "μg/m³": 2663300301.3535743},
    "temperature_delta": {"°C": 1.0, "°F": 1.8, "K": 1.0},
}

VERSATZ = {"°C": 0.0, "°F": 32.0, "K": 273.15}      # nur für Temperaturen, nicht für Temperaturdifferenzen


def gleichen(einheit: str | None) -> str:
    """Das Mikro-Zeichen gibt es zweimal in Unicode, ältere Statistiken nutzen die andere Form."""
    return (einheit or "").replace("\u00b5", "\u03bc")


def klasse_von(einheit: str | None) -> str | None:
    """Klasse, die Home Assistant ohne weitere Angabe zu dieser Einheit annimmt."""
    return next((k for k, einheiten in KLASSEN.items() if gleichen(einheit) in einheiten), None)


def umrechnung(von: str | None, nach: str | None, klasse: str | None = None) -> tuple[float, float] | None:
    """(Faktor, Versatz): neuer Wert = Wert * Faktor + Versatz. None, wenn sich die Einheiten nicht umrechnen lassen.
    klasse: unit_class des Ziels; bei Gasen hängt der Faktor davon ab."""
    a, b = gleichen(von), gleichen(nach)
    if a == b:
        return 1.0, 0.0
    alle = {**KLASSEN, **NUR_MIT_KLASSE}
    for name in dict.fromkeys((klasse, klasse_von(nach))):
        einheiten = alle.get(name or "", {})
        if a in einheiten and b in einheiten:
            faktor = einheiten[b] / einheiten[a]
            return faktor, VERSATZ[b] - VERSATZ[a] * faktor if name == "temperature" else 0.0
    return None
