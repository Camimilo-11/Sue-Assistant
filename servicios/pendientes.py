"""Lista de pendientes de la oficina, guardada en datos/pendientes.json (dura entre conversaciones).

Los avisos a una hora concreta no van aquí: son tareas programadas de Hermes (cronjob).
"""
from __future__ import annotations

import json
import threading
from datetime import datetime

from archivos import DATOS

ARCHIVO = DATOS / "pendientes.json"
_candado = threading.Lock()


def _leer() -> list[dict]:
    try:
        datos = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        return datos if isinstance(datos, list) else []
    except (OSError, ValueError):
        return []


def _guardar(lista: list[dict]) -> None:
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    temporal = ARCHIVO.with_suffix(".tmp")
    temporal.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
    temporal.replace(ARCHIVO)


def anotar(texto: str, para: str | None = None) -> dict:
    texto = (texto or "").strip()
    if not texto:
        return {"ok": False, "mensaje": "Falta qué anotar."}
    with _candado:
        lista = _leer()
        numero = max((p["n"] for p in lista), default=0) + 1
        lista.append({"n": numero, "texto": texto[:300], "para": (para or "").strip()[:40] or None,
                      "creado": f"{datetime.now():%Y-%m-%d %H:%M}", "hecho": None})
        _guardar(lista)
    return {"ok": True, "n": numero, "mensaje": f"Anotado (n.º {numero}): {texto}"}


def ver(incluir_hechos: bool = False) -> dict:
    lista = [p for p in _leer() if incluir_hechos or not p.get("hecho")]
    if not lista:
        return {"ok": True, "pendientes": [], "mensaje": "No hay pendientes."}
    return {"ok": True, "pendientes": lista}


def completar(numero: int) -> dict:
    with _candado:
        lista = _leer()
        for p in lista:
            if p["n"] == int(numero):
                if p.get("hecho"):
                    return {"ok": True, "mensaje": f"El n.º {numero} ya estaba hecho."}
                p["hecho"] = f"{datetime.now():%Y-%m-%d %H:%M}"
                _guardar(lista)
                return {"ok": True, "mensaje": f"Hecho: {p['texto']}"}
    return {"ok": False, "mensaje": f"No encuentro el pendiente n.º {numero}."}
