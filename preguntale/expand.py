"""Add the code's own words to everyday Chilean questions.

The Codigo del Trabajo says "feriado" where people say "vacaciones",
"remuneración" where people say "sueldo", and so on. BM25 only matches words,
so a question in everyday words can miss the right article. This table adds
the legal term next to the everyday one. It never removes words.
"""
from __future__ import annotations

import re

from .parse import fold

# everyday word or phrase (accent-free, lowercase) -> words the code uses
TERMS: dict[str, str] = {
    "vacaciones": "feriado anual",
    "vacacion": "feriado anual",
    "sueldo": "remuneracion sueldo",
    "salario": "remuneracion sueldo",
    "pago": "remuneracion",
    "plata": "remuneracion",
    "horas extra": "horas extraordinarias",
    "horas extras": "horas extraordinarias",
    "sobretiempo": "horas extraordinarias",
    "almuerzo": "colacion",
    "despido": "termino contrato despido",
    "despidieron": "termino contrato despido",
    "despedir": "termino contrato despido",
    "echaron": "termino contrato despido",
    "echar": "termino contrato despido",
    "carta de despido": "comunicarlo por escrito causal",
    "jefe": "empleador",
    "patron": "empleador",
    "empresa": "empleador empresa",
    "pega": "trabajo",
    "embarazada": "maternidad embarazo fuero",
    "embarazo": "maternidad embarazo",
    "prenatal": "descanso maternidad antes del parto",
    "postnatal": "descanso maternidad despues del parto",
    "guagua": "hijo menor",
    "licencia medica": "licencia enfermedad",
    "teletrabajo": "teletrabajo trabajo a distancia",
    "home office": "teletrabajo trabajo a distancia",
    "casarse": "matrimonio",
    "me caso": "matrimonio",
    "menor de edad": "menores dieciocho anos",
    "menores de edad": "menores dieciocho anos",
    "plazo fijo": "plazo fijo duracion",
    "contrato indefinido": "duracion indefinida",
    "acoso": "acoso laboral sexual",
    "liquidacion de sueldo": "remuneracion liquidacion",
    "nana": "trabajadores de casa particular",
    "asesora del hogar": "trabajadores de casa particular",
    "subcontrato": "subcontratacion",
    "contratista": "subcontratacion contratista",
}

_PATTERNS = sorted(TERMS, key=len, reverse=True)


def expand(question: str) -> str:
    folded = fold(question)
    extra = []
    for phrase in _PATTERNS:
        if re.search(r"\b" + re.escape(phrase) + r"\b", folded):
            extra.append(TERMS[phrase])
    return question if not extra else question + " " + " ".join(extra)
