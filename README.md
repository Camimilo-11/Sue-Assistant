# Sue Assistant

Una asistente de oficina que vive en WhatsApp. Le mandas fotos, notas de voz o mensajes y hace lo que
haría una secretaria: pasar documentos a PDF, imprimirlos, enviar correos y recordarte pendientes.

Corre en tu propia computadora con [Hermes Agent](https://github.com/NousResearch/hermes-agent) y un
servidor de herramientas propio. Nació de lo que armé para la hackathon CompuFest 2026 (Minus-One),
pero más simple: sin modelo predictivo ni n8n, todo pasa por Hermes.

```
Tú:   [foto frente] [foto reverso] imprímela dos veces y mándasela a contabilidad
Sue:  Listo, 2 copias de la cédula en la impresora. 📄
      Este es el correo:
      Para: contabilidad@empresa.com · Asunto: Cédula del cliente · Adjunto: cedula_cliente.pdf
      «Buenas tardes, adjunto la cédula del cliente. Saludos cordiales.»
      ¿Lo envío?
Tú:   dale
Sue:  Enviado ✅
Tú:   🎤 «recuérdame el lunes a las 9 pagar la planilla de luz»
Sue:  Listo, te aviso el lunes 21 a las 9:00.
```

## Qué sabe hacer

| Servicio | Cómo |
|---|---|
| **Fotos a PDF** | Cédulas (frente y reverso en una hoja), planillas, comprobantes, facturas u hojas completas. Recorta el documento, lo endereza y arma un A4 listo para imprimir. |
| **Imprimir** | Manda el PDF a la impresora de la oficina, con número de copias. |
| **Correos** | Redacta, adjunta el PDF y **siempre muestra el borrador y pregunta antes de enviar**. Agenda de contactos frecuentes. |
| **Recordatorios** | «Recuérdame…» a una hora o repetido (tareas programadas de Hermes), y una lista de pendientes que dura entre conversaciones. |
| **Notas de voz** | Se transcriben en la propia máquina (faster-whisper). |

## Cómo funciona

```mermaid
flowchart LR
    W[WhatsApp] <--> H[Hermes Agent<br/>conversa, voz, recordatorios]
    H -- MCP --> S[servicios<br/>PDF · impresión · correo · pendientes]
    S -- HTTP + clave --> I[programa de impresión<br/>en la computadora]
    I --> P[(Impresora)]
    S -- SMTP --> C[(Correo)]
    H -. modelo de lenguaje .-> M[Claude Haiku]
```

| Carpeta | Qué es |
|---|---|
| `servicios/` | Servidor MCP en Python con 11 herramientas (`armar_pdf`, `imprimir`, `preparar_correo`, `enviar_correo`, `anotar_pendiente`…). |
| `impresora/` | Programa pequeño que corre **fuera de Docker**, en la computadora que tiene la impresora. Recibe los PDF y los imprime (SumatraPDF en Windows, `lp` en Linux y macOS). |
| `plantilla/` | Configuración de Hermes: `config.yaml`, la personalidad (`SOUL.md`) y 4 skills de secretaria. |
| `hermes_imagen/` | Imagen de Hermes con transcripción de voz local. |
| `scripts/` | Preparación e instalación del puente de WhatsApp. |
| `hermes/`, `datos/`, `.env` | Claves, sesión de WhatsApp, contactos y archivos. **No se suben a GitHub.** |

### Mensajes limpios en WhatsApp

Por defecto Hermes avisa en el chat cada herramienta que usa (`🔧 mcp__secretaria__armar_pdf…`) y
comenta lo que va haciendo. Sue sólo responde con el resultado. Esto está en `plantilla/config.yaml`:

```yaml
display:
  platforms:
    whatsapp:
      tool_progress: 'off'               # sin avisos de herramientas
      interim_assistant_messages: false  # sin comentarios a mitad del trabajo
      long_running_notifications: false
      busy_ack_detail: false
whatsapp:
  reply_prefix: ''                       # sin el encabezado «Hermes Agent»
stt:
  echo_transcripts: false                # no repite la transcripción de cada nota de voz
```

Además, `SOUL.md` le pide no narrar lo que hace ni mencionar herramientas, rutas o modelos.

### Privacidad

- Las fotos **no salen de la máquina**: el recorte y el PDF se hacen en local, y Hermes usa como
  «modelo de visión» un servicio propio que no mira la imagen. El modelo de lenguaje sólo recibe texto.
- Sólo responde a los números de `WHATSAPP_ALLOWED_USERS`.
- Sólo imprime o adjunta PDF que se armaron o llegaron por el chat; nada más de la computadora.
- El programa de impresión exige una clave compartida (`IMPRESORA_TOKEN`).

## Ponerlo a andar (Windows)

Necesitas Docker Desktop y Python 3.10 o superior (para el programa de impresión).

```powershell
# 1. Carpetas, plantillas y clave de la impresora.
.\scripts\preparar.ps1
#    Si ya tienes otro proyecto con Hermes y WhatsApp vinculado, reutiliza su clave y su número:
#    .\scripts\preparar.ps1 -Desde ..\bot_asistente      (apaga ese bot antes de arrancar este)

# 2. Revisa hermes\.env: ANTHROPIC_API_KEY y WHATSAPP_ALLOWED_USERS.

# 3. Arranca.
docker compose up -d --build
.\scripts\instalar_puente.ps1          # sólo la primera vez
docker compose logs --tail 30 hermes
```

Si el número aún no está vinculado, vincúlalo con `hermes whatsapp` dentro del contenedor
(`docker compose exec hermes hermes whatsapp`) y escanea el QR, como indica la
[guía de WhatsApp de Hermes](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/whatsapp).

Sin configurar nada más, la impresión y el correo funcionan en **modo de prueba**: los PDF «impresos»
quedan en `datos\impresiones` y los correos en `datos\correos` como `.eml`. Así se puede probar todo
sin impresora ni cuenta de correo.

### Imprimir de verdad

1. Instala [SumatraPDF](https://www.sumatrapdfreader.org) (gratis): imprime en silencio y respeta las copias.
2. En `.env` descomenta `IMPRESORA_URL=http://host.docker.internal:8631`.
3. Abre el programa de impresión y déjalo abierto:
   ```powershell
   .\impresora\iniciar_impresora.ps1 -Listar                 # ver impresoras
   .\impresora\iniciar_impresora.ps1                         # usa la predeterminada
   .\impresora\iniciar_impresora.ps1 -Impresora "HP LaserJet"
   ```
4. `docker compose up -d servicios` para que tome el cambio.

### Enviar correos de verdad

En `.env` llena `SMTP_HOST`, `SMTP_USUARIO`, `SMTP_CLAVE` y `SMTP_REMITENTE`. Con Gmail:
`SMTP_HOST=smtp.gmail.com`, puerto 587 y una
[contraseña de aplicación](https://myaccount.google.com/apppasswords). Los contactos frecuentes van en
`datos\contactos.json`.

## Pruebas

```bash
cd servicios
pip install -r requirements.txt pytest aiosmtpd
python -m pytest -q tests
```

12 pruebas con fotos sintéticas: recorte y PDF, rutas no permitidas, impresión en modo de prueba y con
el programa de impresión real (en modo simulado, con clave correcta e incorrecta), correo en dos pasos
(modo de prueba y SMTP contra un servidor local), borradores vencidos y pendientes.

## Límites conocidos

- **La confirmación de correos depende del modelo.** El envío está separado del borrador y las
  instrucciones exigen un «sí», pero el modelo podría saltarse la pregunta. Para algo crítico, revisa
  `datos\correos` en modo de prueba antes de activar SMTP.
- **La impresora tiene que estar en la misma computadora que Docker** (o en la red, abriendo el
  programa con `--host 0.0.0.0`). Si Sue corre en la nube, no llega a una impresora de la oficina.
- Los recordatorios usan las tareas programadas de Hermes: llegan mientras el asistente esté encendido.
- Lo probado: el servidor de servicios completo por MCP y el programa de impresión en modo simulado
  (Linux). Hermes con WhatsApp, la impresión física en Windows y los ajustes de mensajes limpios se
  prueban en la máquina real.

## Lo que sigue

Repartir el trabajo entre modelos abiertos de Hugging Face, cada uno especialista en una tarea, que
quepan en una GTX 1050 Ti (4 GB): por ejemplo uno pequeño para entender el pedido y Whisper para la
voz, dejando el modelo grande sólo para redactar.
