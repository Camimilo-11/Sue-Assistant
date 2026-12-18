"""Carpetas y reglas de qué archivos puede tocar el asistente.

Hermes guarda lo que llega por WhatsApp en su carpeta de datos (/opt/data). Sólo los archivos de
sus carpetas de caché se pueden devolver por el chat, así que los PDF se escriben ahí.
Nada fuera de estas carpetas se imprime ni se adjunta a un correo.
"""
from __future__ import annotations

import os
import re
import time
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

HERMES = Path(os.environ.get("HERMES_DATOS", "/opt/data"))
DATOS = Path(os.environ.get("SUE_DATOS", "/datos"))

PDFS = HERMES / "cache" / "documents" / "pdfs"          # PDF que arma el asistente (se entregan por WhatsApp)
RECIBIDOS = HERMES / "cache" / "documents"               # documentos que llegan por el chat
CARPETAS_FOTOS = [HERMES / "cache" / "images", HERMES / "image_cache", HERMES / "cache" / "documents"]

FOTOS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
MAX_FOTOS = 8


def _dentro(p: Path, raiz: Path) -> bool:
    try:
        p.resolve().relative_to(raiz.resolve())
        return True
    except ValueError:
        return False


def fotos_recientes(minutos: int) -> list[Path]:
    limite = time.time() - minutos * 60
    fotos = [p for c in CARPETAS_FOTOS if c.exists() for p in c.rglob("*")
             if p.is_file() and p.suffix.lower() in FOTOS and p.stat().st_mtime >= limite
             and not _dentro(p, PDFS)]
    return sorted(set(fotos), key=lambda p: p.stat().st_mtime)


def foto_segura(texto: str) -> Path | None:
    """Ruta de una foto recibida por el chat, o None si no existe o está fuera de lugar."""
    p = Path(texto.strip().strip("`'\"")).resolve()
    if not _dentro(p, HERMES) or not p.is_file() or p.suffix.lower() not in FOTOS:
        return None
    return p


def pdfs_recientes(minutos: int = 120) -> list[Path]:
    """PDF armados por el asistente o recibidos por el chat, del más antiguo al más nuevo."""
    limite = time.time() - minutos * 60
    vistos = [p for c in (PDFS, RECIBIDOS) if c.exists() for p in c.rglob("*.pdf")
              if p.is_file() and p.stat().st_mtime >= limite]
    return sorted(set(vistos), key=lambda p: p.stat().st_mtime)


def pdf_seguro(texto: str | None, minutos: int = 120) -> Path | None:
    """El PDF pedido (por ruta o por nombre) o, si no se indica, el más reciente.
    Sólo PDF armados por el asistente o recibidos por el chat."""
    if not texto:
        recientes = pdfs_recientes(minutos)
        return recientes[-1] if recientes else None
    t = texto.strip().strip("`'\"")
    if t.upper().startswith("MEDIA:"):
        t = t[6:].strip()
    p = Path(t)
    if not p.is_absolute():                                    # sólo el nombre: se busca entre los recientes
        coincide = [x for x in pdfs_recientes(24 * 60) if x.name == p.name]
        return coincide[-1] if coincide else None
    p = p.resolve()
    if p.suffix.lower() != ".pdf" or not p.is_file():
        return None
    if not (_dentro(p, PDFS) or _dentro(p, RECIBIDOS)):
        return None
    return p


def nombre_archivo(nombre: str | None, respaldo: str, extension: str = ".pdf") -> str:
    base = nombre or respaldo
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    base = re.sub(r"[^A-Za-z0-9]+", "_", base).strip("_")[:40] or respaldo
    return f"{base}_{datetime.now():%Y%m%d_%H%M}_{uuid.uuid4().hex[:4]}{extension}"
