"""Correos en dos pasos: primero un borrador que el usuario revisa, después el envío.

  SMTP_HOST vacío → modo de prueba: el correo se guarda como .eml en datos/correos/ y no sale.
  SMTP_HOST con datos (por ejemplo Gmail con una contraseña de aplicación) → se envía de verdad.

Los contactos frecuentes («contabilidad», «el proveedor») se leen de datos/contactos.json.
"""
from __future__ import annotations

import json
import os
import re
import smtplib
import ssl
import time
import uuid
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from archivos import DATOS

BORRADORES = DATOS / "borradores"
BANDEJA = DATOS / "correos"
CONTACTOS = DATOS / "contactos.json"
VIGENCIA_MIN = 30
MAX_DESTINOS = 5
MAX_ADJUNTOS_BYTES = 20 * 1024 * 1024
CORREO_RE = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _remitente() -> str:
    return (os.environ.get("SMTP_REMITENTE") or os.environ.get("SMTP_USUARIO") or "sue@localhost").strip()


def contactos() -> dict[str, str]:
    try:
        datos = json.loads(CONTACTOS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k).strip().lower(): str(v).strip() for k, v in datos.items() if isinstance(v, str)}


def resolver(destinos: list[str] | str) -> tuple[list[str], list[str]]:
    """Convierte nombres de contactos en correos. Devuelve (correos válidos, lo que no se entendió)."""
    if isinstance(destinos, str):
        destinos = re.split(r"[;,]", destinos)
    agenda = contactos()
    bien, mal = [], []
    for d in (x.strip() for x in destinos):
        if not d:
            continue
        correo = agenda.get(d.lower(), d)
        (bien if CORREO_RE.match(correo) else mal).append(correo if CORREO_RE.match(correo) else d)
    return list(dict.fromkeys(bien)), mal


def preparar(para: list[str] | str, asunto: str, cuerpo: str, adjuntos: list[Path]) -> dict:
    correos, mal = resolver(para)
    if mal:
        return {"ok": False, "mensaje": f"No reconozco estos destinatarios: {', '.join(mal)}. "
                                        "Pide el correo completo o agrégalos a contactos.json."}
    if not correos:
        return {"ok": False, "mensaje": "Falta a quién enviar el correo."}
    if len(correos) > MAX_DESTINOS:
        return {"ok": False, "mensaje": f"Son demasiados destinatarios (máximo {MAX_DESTINOS})."}
    if not (asunto or "").strip() or not (cuerpo or "").strip():
        return {"ok": False, "mensaje": "Faltan el asunto o el texto del correo."}
    if sum(a.stat().st_size for a in adjuntos) > MAX_ADJUNTOS_BYTES:
        return {"ok": False, "mensaje": "Los adjuntos pasan de 20 MB."}
    BORRADORES.mkdir(parents=True, exist_ok=True)
    ident = uuid.uuid4().hex[:6]
    borrador = {"id": ident, "creado": time.time(), "para": correos, "asunto": asunto.strip(),
                "cuerpo": cuerpo.strip(), "adjuntos": [str(a) for a in adjuntos]}
    (BORRADORES / f"{ident}.json").write_text(json.dumps(borrador, ensure_ascii=False, indent=1), encoding="utf-8")
    nombres = ", ".join(a.name for a in adjuntos) or "ninguno"
    vista = (f"Para: {', '.join(correos)}\nAsunto: {borrador['asunto']}\nAdjuntos: {nombres}\n\n{borrador['cuerpo']}")
    return {"ok": True, "borrador": ident, "vista_previa": vista,
            "mensaje": "Borrador listo. Muéstrale la vista previa al usuario y pregúntale si lo envías. "
                       "Sólo después de un sí, llama a enviar_correo con este borrador."}


def _leer(ident: str) -> dict | None:
    if not re.fullmatch(r"[0-9a-f]{6}", ident or ""):
        return None
    try:
        return json.loads((BORRADORES / f"{ident}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _mensaje(b: dict) -> EmailMessage:
    m = EmailMessage()
    m["From"] = _remitente()
    m["To"] = ", ".join(b["para"])
    m["Subject"] = b["asunto"]
    m["Date"] = formatdate(localtime=True)
    m["Message-ID"] = make_msgid(domain=_remitente().split("@")[-1] or "localhost")
    m.set_content(b["cuerpo"])
    for ruta in b["adjuntos"]:
        p = Path(ruta)
        m.add_attachment(p.read_bytes(), maintype="application", subtype="pdf", filename=p.name)
    return m


def enviar(ident: str) -> dict:
    b = _leer(ident)
    if not b:
        return {"ok": False, "mensaje": "No encuentro ese borrador. Prepara el correo de nuevo."}
    if time.time() - b["creado"] > VIGENCIA_MIN * 60:
        return {"ok": False, "mensaje": "El borrador venció (más de 30 minutos). Prepáralo de nuevo y vuelve a confirmar."}
    faltan = [Path(a).name for a in b["adjuntos"] if not Path(a).is_file()]
    if faltan:
        return {"ok": False, "mensaje": f"Ya no encuentro el adjunto {', '.join(faltan)}."}
    m = _mensaje(b)
    host = os.environ.get("SMTP_HOST", "").strip()
    if not host:                                               # modo de prueba
        BANDEJA.mkdir(parents=True, exist_ok=True)
        archivo = BANDEJA / f"{datetime.now():%Y%m%d_%H%M%S}_{ident}.eml"
        archivo.write_bytes(bytes(m))
        modo, texto = "prueba", f"Correo listo para {', '.join(b['para'])} (modo de prueba: quedó en datos/correos, no salió)."
    else:
        puerto = int(os.environ.get("SMTP_PUERTO", "587"))
        usuario, clave = os.environ.get("SMTP_USUARIO", ""), os.environ.get("SMTP_CLAVE", "")
        try:
            if puerto == 465:
                s = smtplib.SMTP_SSL(host, puerto, context=ssl.create_default_context(), timeout=30)
            else:
                s = smtplib.SMTP(host, puerto, timeout=30)
                if os.environ.get("SMTP_TLS", "si").lower() not in {"no", "0", "false"}:
                    s.starttls(context=ssl.create_default_context())
            with s:
                if usuario:
                    s.login(usuario, clave)
                s.send_message(m)
        except (smtplib.SMTPException, OSError) as e:
            return {"ok": False, "mensaje": f"No se pudo enviar el correo ({type(e).__name__}). Revisa los datos SMTP."}
        modo, texto = "smtp", f"Correo enviado a {', '.join(b['para'])}."
    (BORRADORES / f"{ident}.json").unlink(missing_ok=True)   # un borrador se envía una sola vez
    return {"ok": True, "modo": modo, "mensaje": texto}
