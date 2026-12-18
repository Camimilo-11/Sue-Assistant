"""Mandar un PDF a la impresora.

El asistente corre en Docker y desde ahí no se ve la impresora de la computadora. Por eso hay un
programa pequeño que corre en la propia computadora (impresora/agente_impresion.py) y recibe los PDF.

  IMPRESORA_URL vacío  → modo de prueba: el PDF se copia a datos/impresiones/ en lugar de imprimirse.
  IMPRESORA_URL=http://host.docker.internal:8631 → se envía al programa de impresión de la computadora.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from archivos import DATOS

MAX_COPIAS = 10
MAX_BYTES = 25 * 1024 * 1024


def _url() -> str:
    return os.environ.get("IMPRESORA_URL", "").strip().rstrip("/")


def _token() -> str:
    return os.environ.get("IMPRESORA_TOKEN", "").strip()


def _pedir(ruta: str, cuerpo: dict | None = None, espera: float = 60) -> dict:
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    pedido = urllib.request.Request(f"{_url()}{ruta}", data=datos, method="POST" if datos else "GET",
                                    headers={"Content-Type": "application/json", "X-Token": _token()})
    with urllib.request.urlopen(pedido, timeout=espera) as r:
        return json.loads(r.read().decode() or "{}")


def estado() -> dict:
    if not _url():
        return {"ok": True, "modo": "prueba",
                "mensaje": "Impresión en modo de prueba: los PDF se guardan en la carpeta datos/impresiones."}
    try:
        r = _pedir("/salud", espera=5)
    except (urllib.error.URLError, OSError, ValueError):
        return {"ok": False, "modo": "impresora",
                "mensaje": "El programa de impresión de la computadora no responde. Hay que abrirlo "
                           "(impresora/iniciar_impresora.ps1)."}
    return {"ok": True, "modo": "impresora", "impresora": r.get("impresora"),
            "mensaje": f"Impresora lista: {r.get('impresora') or 'la predeterminada'}."}


def imprimir(pdf: Path, copias: int = 1) -> dict:
    copias = int(copias or 1)
    if not 1 <= copias <= MAX_COPIAS:
        return {"ok": False, "mensaje": f"Las copias deben ser entre 1 y {MAX_COPIAS}."}
    if pdf.stat().st_size > MAX_BYTES:
        return {"ok": False, "mensaje": "El PDF es demasiado grande para imprimirlo desde el chat."}

    if not _url():                                            # modo de prueba
        bandeja = DATOS / "impresiones"
        bandeja.mkdir(parents=True, exist_ok=True)
        destino = bandeja / f"{datetime.now():%Y%m%d_%H%M%S}_x{copias}_{pdf.name}"
        shutil.copy2(pdf, destino)
        return {"ok": True, "modo": "prueba", "archivo": pdf.name, "copias": copias,
                "mensaje": f"Listo, {copias} copia(s) de {pdf.name} (modo de prueba: quedó en datos/impresiones)."}

    try:
        r = _pedir("/imprimir", {"nombre": pdf.name, "copias": copias,
                                 "pdf_base64": base64.b64encode(pdf.read_bytes()).decode()})
    except urllib.error.HTTPError as e:
        detalle = e.read().decode(errors="ignore")[:200]
        if e.code == 401:
            return {"ok": False, "mensaje": "La impresora rechazó el pedido: la clave IMPRESORA_TOKEN no coincide."}
        return {"ok": False, "mensaje": f"La impresora respondió con un error ({e.code}). {detalle}"}
    except (urllib.error.URLError, OSError, ValueError):
        return {"ok": False, "mensaje": "No pude llegar a la impresora: el programa de impresión de la "
                                        "computadora no está abierto."}
    return {"ok": bool(r.get("ok")), "modo": "impresora", "archivo": pdf.name, "copias": copias,
            "impresora": r.get("impresora"), "mensaje": r.get("mensaje") or "Enviado a la impresora."}
