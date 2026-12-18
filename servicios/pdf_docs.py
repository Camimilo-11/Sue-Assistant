"""Fotos de documentos → PDF listo para imprimir.

Cada foto se recorta al borde del documento (si se encuentra), se endereza y se coloca en una hoja A4
como si se hubiera escaneado. Todo corre en esta máquina: las fotos no se mandan a ningún servicio.

Tipos de hoja («auto» elige solo: si todas las fotos son tarjetas, «cedula»):
  cedula       cédula, certificado de votación, licencia, carné: a tamaño real aproximado (10 cm de
               ancho), uno debajo del otro, dos por hoja.
  comprobante  recibo, comprobante o captura de pago: centrado y lo más grande que quepa, uno por hoja.
  documento    hoja completa (contrato, certificado, receta): ocupa la página, uno por hoja.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

try:                                  # fotos HEIC de iPhone
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

DPI = 300
A4_MM = (210, 297)
MM = DPI / 25.4                       # píxeles por milímetro a 300 dpi
MARGEN_MM = 15
SEPARACION_MM = 12


@dataclass
class Recorte:
    imagen: Image.Image
    metodo: str                       # "bordes", "contorno", "contraste" o "sin_recorte"


def _ordenar(p: np.ndarray) -> np.ndarray:
    """Esquinas en orden: arriba-izq, arriba-der, abajo-der, abajo-izq."""
    s, d = p.sum(1), np.diff(p, axis=1).ravel()
    return np.array([p[np.argmin(s)], p[np.argmin(d)], p[np.argmax(s)], p[np.argmax(d)]], dtype="float32")


def _enderezar(img: np.ndarray, esquinas: np.ndarray) -> np.ndarray:
    tl, tr, br, bl = esquinas
    ancho = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    alto = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    destino = np.array([[0, 0], [ancho - 1, 0], [ancho - 1, alto - 1], [0, alto - 1]], dtype="float32")
    return cv2.warpPerspective(img, cv2.getPerspectiveTransform(esquinas, destino), (ancho, alto),
                               flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def _mascaras(gris: np.ndarray, color: np.ndarray):
    """Máscaras binarias donde buscar el documento, de la más precisa a la más tolerante."""
    suave = cv2.GaussianBlur(gris, (5, 5), 0)
    bordes = cv2.Canny(suave, 30, 120)
    yield "bordes", cv2.morphologyEx(cv2.dilate(bordes, np.ones((3, 3), np.uint8), iterations=2),
                                     cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    # Documento sobre un fondo de otro tono: se separa por brillo o por saturación.
    for canal in (suave, cv2.cvtColor(color, cv2.COLOR_BGR2HSV)[:, :, 1]):
        _, m = cv2.threshold(canal, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        for mm in (m, 255 - m):
            yield "contraste", cv2.morphologyEx(mm, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    yield "contenido", None                     # se calcula aparte: ver _contenido


def _candidatos(peq: np.ndarray):
    """Cuadriláteros posibles del documento: (método, esquinas en la imagen reducida, área relativa)."""
    gris = cv2.cvtColor(peq, cv2.COLOR_BGR2GRAY)
    area_total = peq.shape[0] * peq.shape[1]
    for metodo, mascara in _mascaras(gris, peq):
        if mascara is None:
            caja = _contenido(gris, peq)
            if caja is not None:
                yield "contenido", caja, 0.0
            continue
        contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in sorted(contornos, key=cv2.contourArea, reverse=True)[:5]:
            area = cv2.contourArea(c)
            if not 0.08 * area_total < area < 0.98 * area_total:
                continue
            x, y, w, h = cv2.boundingRect(c)
            if x <= 1 and y <= 1 and w >= peq.shape[1] - 2 and h >= peq.shape[0] - 2:
                continue                                                  # es el marco de la foto
            casco = cv2.convexHull(c)
            aprox = cv2.approxPolyDP(casco, 0.02 * cv2.arcLength(casco, True), True)
            if metodo != "contenido" and len(aprox) == 4 and cv2.contourArea(aprox) > 0.85 * cv2.contourArea(casco):
                yield metodo, _ordenar(aprox.reshape(4, 2).astype("float32")), area / area_total
                continue
            rect = cv2.minAreaRect(casco)
            (cx, cy), (rw, rh), ang = rect
            if cv2.contourArea(casco) < 0.75 * rw * rh:
                continue
            if metodo == "contenido":                                     # margen blanco alrededor del contenido
                rect = ((cx, cy), (rw * 1.04 + 6, rh * 1.04 + 6), ang)
            yield (metodo if metodo == "contenido" else "contorno"), _ordenar(cv2.boxPoints(rect).astype("float32")), area / area_total


def _contenido(gris: np.ndarray, color: np.ndarray) -> np.ndarray | None:
    """Documento blanco sobre papel o mesa blanca: no hay borde visible, pero sí contenido (colores,
    foto, texto). Se toma el rectángulo (girado) que encierra todo ese contenido, más un margen.
    Se descartan las manchas que tocan el borde de la foto (dedos, sombras, la mesa)."""
    hsv = cv2.cvtColor(color, cv2.COLOR_BGR2HSV)
    suave = cv2.GaussianBlur(gris, (5, 5), 0)
    m = ((hsv[:, :, 1] > 45) | (suave < 120)).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, etiquetas, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    alto, ancho = m.shape
    minimo = 0.0004 * alto * ancho
    puntos = []
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        if a < minimo or x <= 2 or y <= 2 or x + w >= ancho - 2 or y + h >= alto - 2:
            continue
        ys, xs = np.nonzero(etiquetas == i)
        puntos.append(np.column_stack([xs, ys]))
    if not puntos:
        return None
    rect = cv2.minAreaRect(np.concatenate(puntos).astype(np.float32))
    (cx, cy), (rw, rh), ang = rect
    if not 0.05 < (rw * rh) / (alto * ancho) < 0.92:
        return None
    margen = 0.05 * min(rw, rh)
    return _ordenar(cv2.boxPoints(((cx, cy), (rw + 2 * margen, rh + 2 * margen), ang)).astype("float32"))


def _proporcion(esquinas: np.ndarray) -> float:
    tl, tr, br, bl = esquinas
    a = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
    b = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
    return max(a, b) / max(1.0, min(a, b))


def recortar(ruta: str | Path, tarjeta: bool = False) -> Recorte:
    """Recorta la foto al documento. Con `tarjeta`, prefiere un recorte con forma de tarjeta
    (cédula, certificado). Si no lo encuentra con seguridad, deja la foto entera."""
    pil = ImageOps.exif_transpose(Image.open(ruta)).convert("RGB")      # respeta la rotación del teléfono
    color = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    alto, ancho = color.shape[:2]
    escala = 1000 / max(alto, ancho) if max(alto, ancho) > 1000 else 1.0
    peq = cv2.resize(color, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA) if escala < 1 else color
    candidatos = list(_candidatos(peq))
    candidatos = [c for c in candidatos if _proporcion(c[1]) <= 2.6]      # una tira delgada no es un documento
    if tarjeta:
        forma = [c for c in candidatos if 1.3 <= _proporcion(c[1]) <= 1.85]
        candidatos = forma or candidatos
    if not candidatos:
        return Recorte(pil, "sin_recorte")
    metodo, esquinas, _ = candidatos[0]
    esquinas = np.clip(esquinas / escala, 0, [ancho - 1, alto - 1]).astype("float32")
    return Recorte(_a_pil(_enderezar(color, esquinas)), metodo)


def es_tarjeta(img: Image.Image) -> bool:
    r = max(img.size) / min(img.size)
    return 1.3 <= r <= 1.85


def _a_pil(bgr: np.ndarray) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def mejorar(img: Image.Image) -> Image.Image:
    """Aspecto de escaneado: estira el contraste sin quemar los blancos ni cambiar colores."""
    return ImageOps.autocontrast(img, cutoff=(0.5, 0.5), preserve_tone=True)


def _escalar(img: Image.Image, ancho_mm: float, alto_max_mm: float) -> Image.Image:
    f = min(ancho_mm * MM / img.width, alto_max_mm * MM / img.height)
    return img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))), Image.LANCZOS)


def armar_paginas(imagenes: list[Image.Image], tipo: str) -> list[Image.Image]:
    hoja = (round(A4_MM[0] * MM), round(A4_MM[1] * MM))
    util_ancho, util_alto = A4_MM[0] - 2 * MARGEN_MM, A4_MM[1] - 2 * MARGEN_MM
    paginas: list[Image.Image] = []
    if tipo == "cedula":
        piezas = []
        for im in imagenes:
            if im.height > im.width * 1.15:       # una tarjeta se imprime acostada
                im = im.rotate(90, expand=True)
            piezas.append(_escalar(im, 100, 120))
        for i in range(0, len(piezas), 2):
            p = Image.new("RGB", hoja, "white")
            y = round(25 * MM)
            for pieza in piezas[i:i + 2]:
                p.paste(pieza, ((hoja[0] - pieza.width) // 2, y))
                y += pieza.height + round(SEPARACION_MM * 2 * MM)
            paginas.append(p)
    else:
        alto_max = util_alto if tipo == "documento" else util_alto * 0.8
        ancho = util_ancho if tipo == "documento" else min(util_ancho, 150)
        for im in imagenes:
            pieza = _escalar(im, ancho, alto_max)
            p = Image.new("RGB", hoja, "white")
            p.paste(pieza, ((hoja[0] - pieza.width) // 2, round(MARGEN_MM * MM)))
            paginas.append(p)
    return paginas


def crear_pdf(rutas: list[str | Path], tipo: str, salida: str | Path, recortar_fotos: bool = True) -> dict:
    """Arma el PDF. Devuelve {"pdf", "paginas", "recortes": [método por foto]}."""
    if tipo not in {"auto", "cedula", "comprobante", "documento"}:
        raise ValueError("tipo debe ser auto, cedula, comprobante o documento")
    if not rutas:
        raise ValueError("no hay imágenes")
    if not recortar_fotos:
        recortes = [Recorte(ImageOps.exif_transpose(Image.open(r)).convert("RGB"), "sin_recorte") for r in rutas]
    else:
        recortes = [recortar(r, tarjeta=tipo in {"auto", "cedula", "documento"}) for r in rutas]
        if tipo == "documento" and all(es_tarjeta(r.imagen) and r.metodo != "sin_recorte" for r in recortes):
            tipo = "auto"                     # eran tarjetas (cédula, certificado): van como cédula
        if tipo == "auto" and not all(es_tarjeta(r.imagen) and r.metodo != "sin_recorte" for r in recortes):
            recortes = [recortar(r) for r in rutas]
    if tipo == "auto":
        if all(es_tarjeta(r.imagen) and r.metodo != "sin_recorte" for r in recortes):
            tipo = "cedula"
        else:
            tipo = "comprobante" if all(r.imagen.height > r.imagen.width * 1.3 for r in recortes) else "documento"
    paginas = armar_paginas([mejorar(r.imagen) for r in recortes], tipo)
    salida = Path(salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    paginas[0].save(salida, "PDF", resolution=DPI, save_all=True, append_images=paginas[1:], quality=88)
    return {"pdf": str(salida), "paginas": len(paginas), "recortes": [r.metodo for r in recortes], "tipo": tipo}
