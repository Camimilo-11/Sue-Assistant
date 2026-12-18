"""Las pruebas corren con carpetas temporales: nunca tocan hermes/ ni datos/ reales."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="sue_pruebas_"))
os.environ["HERMES_DATOS"] = str(_TMP / "hermes")
os.environ["SUE_DATOS"] = str(_TMP / "datos")
for k in ("IMPRESORA_URL", "IMPRESORA_TOKEN", "SMTP_HOST", "SMTP_USUARIO", "SMTP_CLAVE"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "impresora"))
