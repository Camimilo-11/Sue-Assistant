# Instala las librerías del puente de WhatsApp dentro del volumen de Docker (sólo la primera vez,
# o si Hermes avisa que el puente no arrancó). Requiere que el asistente ya esté levantado.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
docker compose exec -u root hermes sh -c "chmod 777 /opt/data/scripts/whatsapp-bridge/node_modules && cd /opt/data/scripts/whatsapp-bridge && npm install --no-audit --no-fund"
docker compose restart hermes
Write-Host "Esperando a que conecte..."
Start-Sleep -Seconds 20
docker compose logs --tail 40 hermes | Select-String -Pattern "whatsapp" -SimpleMatch
