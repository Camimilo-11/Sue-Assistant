import base64
import json
import threading
import urllib.request
from email import policy
from email.parser import BytesParser
from pathlib import Path

import pytest

import archivos
import correo
import servidor
from fotos import cedula, recibo


@pytest.fixture()
def fotos_cedula():
    carpeta = archivos.HERMES / "cache" / "images"
    return [cedula(carpeta / "frente.jpg", 7), cedula(carpeta / "reverso.jpg", -5)]


def test_armar_pdf_cedula_frente_y_reverso(fotos_cedula):
    r = servidor.armar_pdf("cedula", [str(p) for p in fotos_cedula], "cedula prueba")
    assert r["ok"], r
    assert r["paginas"] == 1 and r["fotos"] == 2
    assert r["media"].startswith("MEDIA:") and r["media"].endswith(".pdf")
    pdf = Path(r["media"][6:])
    assert pdf.is_file() and pdf.read_bytes().startswith(b"%PDF")
    assert archivos.PDFS in pdf.parents                     # en la caché: Hermes puede entregarlo
    assert "no encontré bien el borde" not in r["mensaje"]   # la tarjeta se recortó


def test_armar_pdf_auto_reconoce_recibo():
    foto = recibo(archivos.HERMES / "cache" / "images" / "recibo.jpg")
    r = servidor.armar_pdf("auto", [str(foto)], "planilla luz")
    assert r["ok"], r
    assert r["paginas"] == 1


def test_armar_pdf_rechaza_rutas_fuera_del_chat(tmp_path):
    ajena = cedula(tmp_path / "ajena.jpg")
    r = servidor.armar_pdf("cedula", [str(ajena)])
    assert not r["ok"]
    r = servidor.armar_pdf("cedula", ["/etc/passwd"])
    assert not r["ok"]


def test_imprimir_modo_prueba(fotos_cedula):
    r = servidor.armar_pdf("cedula", [str(p) for p in fotos_cedula])
    r = servidor.imprimir(None, 2)                            # sin archivo: el PDF más reciente
    assert r["ok"] and r["modo"] == "prueba" and r["copias"] == 2, r
    assert list((archivos.DATOS / "impresiones").glob("*_x2_*.pdf"))
    assert not servidor.imprimir(None, 50)["ok"]                    # demasiadas copias
    assert not servidor.imprimir("/etc/hosts")["ok"]                 # no es un PDF del chat
    assert servidor.estado_impresora()["modo"] == "prueba"


def test_imprimir_por_nombre_o_linea_media(fotos_cedula):
    r = servidor.armar_pdf("cedula", [str(p) for p in fotos_cedula], "por_nombre")
    nombre = Path(r["media"][6:]).name
    assert servidor.imprimir(nombre)["ok"]
    assert servidor.imprimir(r["media"])["ok"]


@pytest.fixture()
def agente(tmp_path, monkeypatch):
    """El programa de impresión real, en modo simulado, en un puerto libre."""
    import agente_impresion as ag
    from http.server import ThreadingHTTPServer
    monkeypatch.setattr(ag, "COLA", tmp_path / "cola")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), ag.crear_manejador("clave-de-prueba-123", None, True))
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", tmp_path / "cola"
    srv.shutdown()


def test_imprimir_con_el_programa_de_impresion(agente, fotos_cedula, monkeypatch):
    url, cola = agente
    monkeypatch.setenv("IMPRESORA_URL", url)
    monkeypatch.setenv("IMPRESORA_TOKEN", "clave-de-prueba-123")
    assert servidor.estado_impresora()["ok"]
    servidor.armar_pdf("cedula", [str(p) for p in fotos_cedula])
    r = servidor.imprimir(None, 3)
    assert r["ok"] and r["modo"] == "impresora", r
    assert len(list(cola.glob("*_x3_*.pdf"))) == 1
    monkeypatch.setenv("IMPRESORA_TOKEN", "otra-clave-incorrecta")
    r = servidor.imprimir(None, 1)
    assert not r["ok"] and "clave" in r["mensaje"]


def test_programa_de_impresion_rechaza_lo_que_no_es_pdf(agente):
    url, _ = agente
    cuerpo = json.dumps({"nombre": "x.pdf", "copias": 1, "pdf_base64": base64.b64encode(b"hola").decode()}).encode()
    pedido = urllib.request.Request(f"{url}/imprimir", data=cuerpo, method="POST",
                                    headers={"Content-Type": "application/json", "X-Token": "clave-de-prueba-123"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(pedido, timeout=5)
    assert e.value.code == 400


def test_impresora_apagada(monkeypatch, fotos_cedula):
    monkeypatch.setenv("IMPRESORA_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("IMPRESORA_TOKEN", "x" * 12)
    servidor.armar_pdf("cedula", [str(p) for p in fotos_cedula])
    r = servidor.imprimir()
    assert not r["ok"] and "no está abierto" in r["mensaje"]


def test_correo_en_dos_pasos_modo_prueba(fotos_cedula):
    archivos.DATOS.mkdir(parents=True, exist_ok=True)
    correo.CONTACTOS.write_text(json.dumps({"contabilidad": "conta@ejemplo.com"}), encoding="utf-8")
    servidor.armar_pdf("cedula", [str(p) for p in fotos_cedula], "adjunto")
    b = servidor.preparar_correo(["contabilidad"], "Cédula del cliente", "Buenas tardes,\nadjunto la cédula.\nSaludos",
                                 adjuntar_ultimo_pdf=True)
    assert b["ok"], b
    assert "conta@ejemplo.com" in b["vista_previa"] and "adjunto_" in b["vista_previa"]
    assert not list((archivos.DATOS / "correos").glob("*.eml"))     # preparar no envía nada
    e = servidor.enviar_correo(b["borrador"])
    assert e["ok"] and e["modo"] == "prueba", e
    eml = next((archivos.DATOS / "correos").glob("*.eml"))
    m = BytesParser(policy=policy.default).parse(eml.open("rb"))
    assert m["To"] == "conta@ejemplo.com" and m["Subject"] == "Cédula del cliente"
    assert [a.get_filename() for a in m.iter_attachments()][0].startswith("adjunto_")
    assert not servidor.enviar_correo(b["borrador"])["ok"]          # un borrador se envía una sola vez


def test_correo_rechaza_destinos_desconocidos_y_borradores_vencidos():
    r = servidor.preparar_correo(["el señor de la esquina"], "Hola", "Texto")
    assert not r["ok"] and "No reconozco" in r["mensaje"]
    b = servidor.preparar_correo(["a@b.com"], "Hola", "Texto")
    ruta = correo.BORRADORES / f"{b['borrador']}.json"
    datos = json.loads(ruta.read_text())
    datos["creado"] -= 31 * 60
    ruta.write_text(json.dumps(datos))
    assert "venció" in servidor.enviar_correo(b["borrador"])["mensaje"]
    assert not servidor.enviar_correo("../../etc")["ok"]


def test_correo_por_smtp(monkeypatch):
    """Envío real por SMTP contra un servidor de correo local de pruebas."""
    aiosmtpd = pytest.importorskip("aiosmtpd.controller")
    recibidos = []

    class Manejador:
        async def handle_DATA(self, server, session, envelope):
            recibidos.append(envelope)
            return "250 OK"

    import socket
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        puerto = sk.getsockname()[1]
    ctl = aiosmtpd.Controller(Manejador(), hostname="127.0.0.1", port=puerto)
    ctl.start()
    try:
        monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
        monkeypatch.setenv("SMTP_PUERTO", str(puerto))
        monkeypatch.setenv("SMTP_TLS", "no")
        monkeypatch.setenv("SMTP_REMITENTE", "sue@oficina.com")
        b = servidor.preparar_correo(["cliente@ejemplo.com"], "Prueba", "Hola")
        e = servidor.enviar_correo(b["borrador"])
        assert e["ok"] and e["modo"] == "smtp", e
        assert recibidos and recibidos[0].rcpt_tos == ["cliente@ejemplo.com"]
    finally:
        ctl.stop()


def test_pendientes():
    a = servidor.anotar_pendiente("Llamar al técnico de la copiadora", "Camilo")
    b = servidor.anotar_pendiente("Pagar la planilla de agua")
    assert a["ok"] and b["n"] == a["n"] + 1
    assert len(servidor.ver_pendientes()["pendientes"]) >= 2
    assert servidor.completar_pendiente(a["n"])["ok"]
    abiertos = [p["n"] for p in servidor.ver_pendientes()["pendientes"]]
    assert a["n"] not in abiertos and b["n"] in abiertos
    assert not servidor.completar_pendiente(999)["ok"]
