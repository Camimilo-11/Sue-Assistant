"""Servicios de Sue Assistant (servidor MCP que usa Hermes).

Herramientas:
  armar_pdf · fotos_recibidas      fotos de documentos → PDF A4 listo para imprimir
  documentos_recientes            PDF armados o recibidos por el chat
  imprimir · estado_impresora     mandar un PDF a la impresora de la oficina
  preparar_correo · enviar_correo correos en dos pasos (borrador → confirmación → envío)
  contactos                       agenda de correos frecuentes (datos/contactos.json)
  anotar_pendiente · ver_pendientes · completar_pendiente   lista de pendientes de la oficina

Los recordatorios no están aquí: los hace Hermes con sus tareas programadas (cronjob).

También responde en /v1/chat/completions como si fuera un modelo de visión: así las fotos de
cédulas y comprobantes no se mandan a ningún servicio externo cuando llegan por WhatsApp.
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

import archivos
import correo
import impresion
import pdf_docs
import pendientes

mcp = FastMCP("secretaria", host="0.0.0.0", port=8000, stateless_http=True,
              instructions=(
                  "Servicios de oficina de Sue: fotos a PDF, impresión y correos. Responde al usuario con el "
                  "campo 'mensaje' en tus propias palabras, breve. Cuando una herramienta devuelva 'media', "
                  "copia esa línea MEDIA: tal cual, en una línea aparte, para que el archivo llegue por WhatsApp. "
                  "Un correo nunca se envía sin que el usuario haya visto el borrador y dicho que sí."))


# ---- Documentos --------------------------------------------------------------------------------
@mcp.tool()
def armar_pdf(tipo: str = "auto", imagenes: list[str] | None = None, nombre: str | None = None,
              minutos: int = 20) -> dict:
    """Convierte fotos de documentos en un PDF A4 listo para imprimir.

    tipo:
      - "auto" (si no estás seguro): lo decide por la forma de las fotos.
      - "cedula": cédula, certificado de votación, licencia o carné; frente y reverso en la misma hoja.
      - "comprobante": recibo, factura, planilla de luz o agua, comprobante o captura de pago; uno por hoja.
      - "documento": una hoja completa (contrato, certificado, oficio). Ocupa la página.
    imagenes: rutas de las fotos tal como aparecen en el mensaje (image_url: ...), en orden.
      Si no las tienes, déjalo vacío: se usan las fotos recibidas en los últimos `minutos`.
    nombre: nombre corto para el archivo, por ejemplo "planilla_luz_diciembre" (opcional).

    Devuelve 'media': la línea MEDIA: que debes copiar tal cual, en una línea aparte.
    """
    tipo = (tipo or "auto").strip().lower()
    if tipo not in {"auto", "cedula", "comprobante", "documento"}:
        return {"ok": False, "mensaje": "El tipo debe ser auto, cedula, comprobante o documento."}
    if imagenes:
        rutas = [r for r in (archivos.foto_segura(t) for t in imagenes) if r]
        if len(rutas) < len(imagenes):
            return {"ok": False, "mensaje": "Alguna de las imágenes no existe o no es una foto recibida por el chat."}
    else:
        rutas = archivos.fotos_recientes(minutos)[-archivos.MAX_FOTOS:]
    if not rutas:
        return {"ok": False, "mensaje": f"No encontré fotos recibidas en los últimos {minutos} minutos. "
                                        "Pide que las vuelva a enviar."}
    if len(rutas) > archivos.MAX_FOTOS:
        return {"ok": False, "mensaje": f"Son demasiadas fotos a la vez (máximo {archivos.MAX_FOTOS})."}
    try:
        r = pdf_docs.crear_pdf(rutas, tipo, archivos.PDFS / archivos.nombre_archivo(nombre, tipo))
    except Exception as e:                                   # foto dañada o formato raro
        return {"ok": False, "mensaje": f"No pude armar el PDF: {type(e).__name__}: {e}"}
    sin = r["recortes"].count("sin_recorte")
    aviso = (f" En {sin} foto(s) no encontré bien el borde del documento y la dejé entera: si sale mal, "
             "pide una foto con el documento sobre una mesa de otro color.") if sin else ""
    return {"ok": True, "fotos": len(rutas), "paginas": r["paginas"], "archivo": r["pdf"],
            "media": f"MEDIA:{r['pdf']}",
            "mensaje": f"PDF listo con {len(rutas)} foto(s) en {r['paginas']} hoja(s).{aviso}"}


@mcp.tool()
def fotos_recibidas(minutos: int = 20) -> dict:
    """Lista las fotos recibidas por el chat en los últimos `minutos`, de la más antigua a la más nueva."""
    fotos = archivos.fotos_recientes(minutos)
    return {"fotos": [{"ruta": str(p), "hora": datetime.fromtimestamp(p.stat().st_mtime).strftime("%H:%M:%S")}
                      for p in fotos[-20:]]}


@mcp.tool()
def documentos_recientes(minutos: int = 120) -> dict:
    """Lista los PDF armados por el asistente o recibidos por el chat en los últimos `minutos`
    (el último es el más reciente). Úsala para saber qué archivo imprimir o adjuntar."""
    pdfs = archivos.pdfs_recientes(minutos)
    return {"pdfs": [{"archivo": p.name, "ruta": str(p),
                      "hora": datetime.fromtimestamp(p.stat().st_mtime).strftime("%H:%M")} for p in pdfs[-15:]]}


# ---- Impresión ---------------------------------------------------------------------------------
@mcp.tool()
def imprimir(archivo: str | None = None, copias: int = 1) -> dict:
    """Imprime un PDF en la impresora de la oficina.

    archivo: ruta o nombre del PDF (el que devolvió armar_pdf, o uno que llegó por el chat). Si se
      deja vacío, imprime el PDF más reciente.
    copias: de 1 a 10.
    Si el usuario manda fotos y pide imprimir, primero arma el PDF con armar_pdf y luego imprímelo.
    """
    pdf = archivos.pdf_seguro(archivo)
    if not pdf:
        return {"ok": False, "mensaje": "No encontré ese PDF. Puede armarse con las fotos o enviarse por el chat."}
    return impresion.imprimir(pdf, copias)


@mcp.tool()
def estado_impresora() -> dict:
    """Dice si la impresora está lista (o si se está en modo de prueba)."""
    return impresion.estado()


# ---- Correo ------------------------------------------------------------------------------------
@mcp.tool()
def preparar_correo(para: list[str], asunto: str, cuerpo: str, adjuntar_ultimo_pdf: bool = False,
                    adjuntos: list[str] | None = None) -> dict:
    """Prepara un BORRADOR de correo. No envía nada.

    para: correos o nombres de la agenda de contactos (por ejemplo "contabilidad").
    asunto, cuerpo: texto del correo, cordial y breve, firmado como lo pida el usuario.
    adjuntar_ultimo_pdf: adjunta el PDF más reciente (el que se acaba de armar o recibir).
    adjuntos: rutas o nombres de PDF concretos para adjuntar (sólo PDF del chat).

    Después muestra la 'vista_previa' al usuario y pregunta si lo envías. Sólo con su sí,
    llama a enviar_correo con el 'borrador' devuelto.
    """
    lista = []
    for a in adjuntos or []:
        p = archivos.pdf_seguro(a)
        if not p:
            return {"ok": False, "mensaje": f"No encontré el adjunto {a}."}
        lista.append(p)
    if adjuntar_ultimo_pdf:
        p = archivos.pdf_seguro(None)
        if not p:
            return {"ok": False, "mensaje": "No hay un PDF reciente para adjuntar."}
        if p not in lista:
            lista.append(p)
    return correo.preparar(para, asunto, cuerpo, lista)


@mcp.tool()
def enviar_correo(borrador: str) -> dict:
    """Envía un borrador ya revisado. Úsala SOLO cuando el usuario confirmó de forma explícita
    («sí», «envíalo», «dale») después de ver la vista previa de ese mismo borrador."""
    return correo.enviar(borrador)


@mcp.tool()
def contactos() -> dict:
    """Agenda de correos frecuentes de la oficina (nombre → correo)."""
    agenda = correo.contactos()
    if not agenda:
        return {"contactos": {}, "mensaje": "La agenda está vacía (datos/contactos.json)."}
    return {"contactos": agenda}


# ---- Pendientes --------------------------------------------------------------------------------
@mcp.tool()
def anotar_pendiente(texto: str, para: str | None = None) -> dict:
    """Anota un pendiente sin hora fija («falta llamar al técnico»). Dura entre conversaciones.
    para: a quién le toca, si lo dicen (opcional). Para avisos a una hora concreta usa cronjob."""
    return pendientes.anotar(texto, para)


@mcp.tool()
def ver_pendientes(incluir_hechos: bool = False) -> dict:
    """Lista los pendientes de la oficina que siguen abiertos (con su número)."""
    return pendientes.ver(incluir_hechos)


@mcp.tool()
def completar_pendiente(numero: int) -> dict:
    """Marca como hecho el pendiente con ese número."""
    return pendientes.completar(numero)


# ---- «Modelo de visión» local: las fotos no salen de esta máquina -------------------------------
def _ruta_de_imagen(cuerpo: dict) -> str:
    for m in cuerpo.get("messages", []):
        partes = m.get("content") if isinstance(m.get("content"), list) else []
        for p in partes:
            if isinstance(p, dict) and p.get("type") == "image_url":
                url = (p.get("image_url") or {}).get("url", "")
                if not url.startswith("data:"):
                    return url
    return ""


@mcp.custom_route("/v1/chat/completions", methods=["POST"])
async def vision_local(request: Request) -> JSONResponse:
    cuerpo = await request.json()
    print(f"visión local: foto {_ruta_de_imagen(cuerpo) or '(incluida en la petición)'} — no se envió a ningún servicio", flush=True)
    texto = ("Foto de un documento enviada por el usuario (por privacidad no se describe su contenido). "
             "Si pide PDF o imprimir, usa armar_pdf.")
    return JSONResponse({
        "id": f"chatcmpl-{uuid.uuid4().hex[:12]}", "object": "chat.completion", "created": int(time.time()),
        "model": cuerpo.get("model", "secretaria-local"),
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": texto}}],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}})


@mcp.custom_route("/v1/models", methods=["GET"])
async def modelos(request: Request) -> JSONResponse:
    return JSONResponse({"object": "list", "data": [{"id": "secretaria-local", "object": "model",
                                                     "capabilities": {"vision": True}}]})


@mcp.custom_route("/salud", methods=["GET"])
async def salud(request: Request) -> JSONResponse:
    return JSONResponse({"ok": True})


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
