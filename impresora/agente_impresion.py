"""Programa de impresión de Sue Assistant. Corre en la computadora que tiene la impresora (no en Docker).

Recibe los PDF que manda el asistente y los imprime. Sólo usa la librería estándar de Python.

  python impresora/agente_impresion.py                 imprime en la impresora predeterminada
  python impresora/agente_impresion.py --impresora "HP LaserJet"
  python impresora/agente_impresion.py --listar        muestra las impresoras instaladas
  python impresora/agente_impresion.py --simular       no imprime: deja los PDF en impresora/cola

En Windows imprime con SumatraPDF (gratis y de código abierto) si está instalado, que lo hace en
silencio y respeta el número de copias. Si no está, usa la acción «Imprimir» del lector de PDF
predeterminado. En Linux y macOS usa `lp`.

La clave IMPRESORA_TOKEN se lee del archivo .env de la raíz del proyecto: el asistente debe mandar la
misma, así nadie más en la red puede mandar trabajos a la impresora.
"""
from __future__ import annotations

import argparse
import base64
import hmac
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
COLA = Path(__file__).resolve().parent / "cola"
MAX_BYTES = 25 * 1024 * 1024
MAX_COPIAS = 10
WINDOWS = platform.system() == "Windows"
_turno = threading.Lock()                       # un trabajo a la vez


def leer_env(ruta: Path) -> dict[str, str]:
    valores: dict[str, str] = {}
    try:
        for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                k, v = linea.split("=", 1)
                valores[k.strip()] = v.strip().strip("'\"")
    except OSError:
        pass
    return valores


def _sumatra() -> str | None:
    candidatos = [os.environ.get("SUMATRA_PDF", ""), shutil.which("SumatraPDF") or "", shutil.which("SumatraPDF.exe") or ""]
    for base in (os.environ.get("LOCALAPPDATA"), os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base:
            candidatos.append(str(Path(base) / "SumatraPDF" / "SumatraPDF.exe"))
    return next((c for c in candidatos if c and Path(c).is_file()), None)


def _powershell(comando: str, espera: int = 20) -> str:
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", comando],
                       capture_output=True, text=True, timeout=espera)
    return r.stdout.strip()


def impresoras() -> dict:
    """{"predeterminada": nombre o None, "todas": [nombres]}"""
    try:
        if WINDOWS:
            todas = [l for l in _powershell("Get-Printer | ForEach-Object { $_.Name }").splitlines() if l.strip()]
            pred = _powershell("(Get-CimInstance Win32_Printer | Where-Object Default).Name") or None
        else:
            salida = subprocess.run(["lpstat", "-a"], capture_output=True, text=True, timeout=10).stdout
            todas = [l.split()[0] for l in salida.splitlines() if l.strip()]
            d = subprocess.run(["lpstat", "-d"], capture_output=True, text=True, timeout=10).stdout
            pred = d.split(":", 1)[1].strip() if ":" in d else None
    except (OSError, subprocess.SubprocessError):
        return {"predeterminada": None, "todas": []}
    return {"predeterminada": pred, "todas": todas}


def imprimir(pdf: Path, copias: int, impresora: str | None) -> str:
    """Manda el PDF a la impresora. Devuelve con qué se imprimió; lanza RuntimeError si falla."""
    if WINDOWS:
        sumatra = _sumatra()
        if sumatra:
            destino = ["-print-to", impresora] if impresora else ["-print-to-default"]
            r = subprocess.run([sumatra, *destino, "-print-settings", f"{copias}x", "-silent", str(pdf)],
                               capture_output=True, text=True, timeout=180)
            if r.returncode != 0:
                raise RuntimeError(f"SumatraPDF terminó con código {r.returncode}")
            return "SumatraPDF"
        # Sin SumatraPDF: la acción «Imprimir» del lector de PDF predeterminado (no maneja copias).
        verbo = f"-Verb PrintTo -ArgumentList '\"{impresora}\"'" if impresora else "-Verb Print"
        ruta = str(pdf).replace("'", "''")
        for _ in range(copias):
            _powershell(f"Start-Process -FilePath '{ruta}' {verbo} -WindowStyle Hidden", espera=60)
        return "lector de PDF predeterminado"
    orden = ["lp", "-n", str(copias)] + (["-d", impresora] if impresora else []) + [str(pdf)]
    r = subprocess.run(orden, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "lp falló")
    return "lp"


def _limpiar_cola(dias: float = 1) -> None:
    limite = time.time() - dias * 86400
    for p in COLA.glob("*.pdf"):
        try:
            if p.stat().st_mtime < limite:
                p.unlink()
        except OSError:
            pass


def crear_manejador(token: str, impresora: str | None, simular: bool):
    class Manejador(BaseHTTPRequestHandler):
        server_version = "SueImpresora/1.0"

        def log_message(self, formato, *args):            # registro corto en la consola
            print(f"{datetime.now():%H:%M:%S} {self.address_string()} {formato % args}", flush=True)

        def _responder(self, codigo: int, datos: dict) -> None:
            cuerpo = json.dumps(datos, ensure_ascii=False).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def _autorizado(self) -> bool:
            return hmac.compare_digest(self.headers.get("X-Token", ""), token)

        def do_GET(self):
            if not self._autorizado():
                return self._responder(401, {"ok": False, "mensaje": "clave incorrecta"})
            if self.path == "/salud":
                nombre = "simulada (impresora/cola)" if simular else (impresora or impresoras()["predeterminada"])
                return self._responder(200, {"ok": True, "impresora": nombre})
            if self.path == "/impresoras":
                return self._responder(200, {"ok": True, **impresoras()})
            self._responder(404, {"ok": False, "mensaje": "no existe"})

        def do_POST(self):
            if not self._autorizado():
                return self._responder(401, {"ok": False, "mensaje": "clave incorrecta"})
            if self.path != "/imprimir":
                return self._responder(404, {"ok": False, "mensaje": "no existe"})
            largo = int(self.headers.get("Content-Length") or 0)
            if largo <= 0 or largo > MAX_BYTES * 4 // 3 + 4096:
                return self._responder(413, {"ok": False, "mensaje": "el PDF es demasiado grande"})
            try:
                pedido = json.loads(self.rfile.read(largo))
                pdf = base64.b64decode(pedido["pdf_base64"], validate=True)
                copias = int(pedido.get("copias") or 1)
            except (ValueError, KeyError, TypeError):
                return self._responder(400, {"ok": False, "mensaje": "pedido mal formado"})
            if not pdf.startswith(b"%PDF") or len(pdf) > MAX_BYTES:
                return self._responder(400, {"ok": False, "mensaje": "no es un PDF válido"})
            if not 1 <= copias <= MAX_COPIAS:
                return self._responder(400, {"ok": False, "mensaje": f"copias entre 1 y {MAX_COPIAS}"})
            nombre = "".join(c for c in Path(str(pedido.get("nombre") or "documento.pdf")).name
                             if c.isalnum() or c in "._-")[:80] or "documento.pdf"
            COLA.mkdir(exist_ok=True)
            _limpiar_cola()
            archivo = COLA / f"{datetime.now():%Y%m%d_%H%M%S}_x{copias}_{nombre}"
            if not archivo.name.lower().endswith(".pdf"):
                archivo = archivo.with_name(archivo.name + ".pdf")
            archivo.write_bytes(pdf)
            if simular:
                print(f"  (simulado) {copias} copia(s) de {nombre} → {archivo}", flush=True)
                return self._responder(200, {"ok": True, "impresora": "simulada",
                                             "mensaje": f"{copias} copia(s) de {nombre} en la cola (simulado)."})
            with _turno:
                try:
                    via = imprimir(archivo, copias, impresora)
                except (RuntimeError, OSError, subprocess.SubprocessError) as e:
                    print(f"  ERROR al imprimir {nombre}: {e}", flush=True)
                    return self._responder(500, {"ok": False, "mensaje": f"la impresora no aceptó el trabajo: {e}"})
            print(f"  impreso: {copias} copia(s) de {nombre} ({via})", flush=True)
            return self._responder(200, {"ok": True, "impresora": impresora or "predeterminada",
                                         "mensaje": f"Enviado a la impresora: {copias} copia(s) de {nombre}."})

    return Manejador


def main() -> None:
    ap = argparse.ArgumentParser(description="Programa de impresión de Sue Assistant")
    ap.add_argument("--host", default="127.0.0.1",
                    help="dirección donde escuchar (127.0.0.1 basta con Docker Desktop; 0.0.0.0 si el asistente corre en otra máquina)")
    ap.add_argument("--puerto", type=int, default=8631)
    ap.add_argument("--impresora", help="nombre exacto de la impresora (por defecto, la predeterminada)")
    ap.add_argument("--simular", action="store_true", help="no imprime: deja los PDF en impresora/cola")
    ap.add_argument("--listar", action="store_true", help="muestra las impresoras instaladas y sale")
    args = ap.parse_args()

    if args.listar:
        info = impresoras()
        print("Predeterminada:", info["predeterminada"] or "(ninguna)")
        for n in info["todas"]:
            print(" -", n)
        if WINDOWS:
            print("SumatraPDF:", _sumatra() or "no encontrado (se usará el lector de PDF predeterminado)")
        return

    token = os.environ.get("IMPRESORA_TOKEN") or leer_env(RAIZ / ".env").get("IMPRESORA_TOKEN", "")
    if len(token) < 12:
        sys.exit("Falta IMPRESORA_TOKEN (12 caracteres o más) en el archivo .env de la raíz del proyecto.")

    servidor = ThreadingHTTPServer((args.host, args.puerto), crear_manejador(token, args.impresora, args.simular))
    destino = "SIMULADA (impresora/cola)" if args.simular else (args.impresora or impresoras()["predeterminada"] or "predeterminada")
    print(f"Sue · impresora lista en http://{args.host}:{args.puerto}  →  {destino}", flush=True)
    if WINDOWS and not args.simular and not _sumatra():
        print("Aviso: no encontré SumatraPDF; se usará el lector de PDF predeterminado (sin control de copias).", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nImpresora detenida.")


if __name__ == "__main__":
    main()
