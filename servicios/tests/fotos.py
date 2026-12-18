"""Fotos sintéticas: una tarjeta tipo cédula y un recibo, sobre una mesa oscura, algo giradas."""
from pathlib import Path

import cv2
import numpy as np


def _foto(ancho_doc: int, alto_doc: int, angulo: float, ruta: Path, lineas: int) -> Path:
    mesa = np.full((1200, 1600, 3), (60, 45, 35), np.uint8)
    mesa = cv2.add(mesa, np.random.default_rng(1).integers(0, 18, mesa.shape, dtype=np.uint8))
    doc = np.full((alto_doc, ancho_doc, 3), 235, np.uint8)
    cv2.rectangle(doc, (30, 30), (ancho_doc // 3, alto_doc // 2), (120, 90, 60), -1)   # «foto» o logo
    for i in range(lineas):
        y = 60 + i * (alto_doc - 100) // max(1, lineas)
        cv2.line(doc, (ancho_doc // 3 + 30, y), (ancho_doc - 40, y), (40, 40, 40), 4)
    h, w = mesa.shape[:2]
    m = cv2.getRotationMatrix2D((ancho_doc / 2, alto_doc / 2), angulo, 1.0)
    m[:, 2] += [(w - ancho_doc) / 2, (h - alto_doc) / 2]
    capa = cv2.warpAffine(doc, m, (w, h), borderValue=(0, 0, 0))
    mascara = cv2.warpAffine(np.full(doc.shape[:2], 255, np.uint8), m, (w, h))
    mesa[mascara > 0] = capa[mascara > 0]
    ruta.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(ruta), mesa)
    return ruta


def cedula(ruta: Path, angulo: float = 7) -> Path:
    return _foto(856, 540, angulo, ruta, 6)


def recibo(ruta: Path, angulo: float = -4) -> Path:
    return _foto(500, 1000, angulo, ruta, 14)
