# Prepara Sue Assistant en esta computadora. Se corre una vez (y después de cambiar la plantilla).
#   .\scripts\preparar.ps1                                  carpetas, plantillas y clave de la impresora
#   .\scripts\preparar.ps1 -Desde ..\bot_asistente          además reutiliza la clave del modelo y la
#                                                           sesión de WhatsApp de otro proyecto con Hermes
#   .\scripts\preparar.ps1 -Forzar                          vuelve a copiar config.yaml y SOUL.md
param(
  [string]$Desde = "",
  [switch]$Forzar
)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz
New-Item -ItemType Directory -Force -Path hermes, datos | Out-Null

# 1. Configuración de Hermes desde la plantilla
foreach ($f in "config.yaml", "SOUL.md") {
  if ($Forzar -or -not (Test-Path "hermes\$f")) {
    Copy-Item "plantilla\$f" "hermes\$f" -Force
    Write-Host "  hermes\$f  <- plantilla"
  }
}
# Las skills de Sue se copian siempre (son parte del proyecto)
New-Item -ItemType Directory -Force -Path "hermes\skills" | Out-Null
Copy-Item "plantilla\skills\sue" "hermes\skills\" -Recurse -Force
Write-Host "  hermes\skills\sue  <- plantilla (4 skills)"

# 2. Claves de Hermes y sesión de WhatsApp
if ($Desde) {
  $otro = Join-Path (Resolve-Path $Desde) "hermes"
  if (-not (Test-Path "$otro\.env")) { throw "No encuentro $otro\.env" }
  if ($Forzar -or -not (Test-Path "hermes\.env")) {
    Copy-Item "$otro\.env" "hermes\.env" -Force
    Write-Host "  hermes\.env  <- $otro"
  }
  if (Test-Path "$otro\whatsapp\session") {
    New-Item -ItemType Directory -Force -Path "hermes\whatsapp" | Out-Null
    Copy-Item "$otro\whatsapp\session" "hermes\whatsapp\" -Recurse -Force
    Write-Host "  hermes\whatsapp\session  <- $otro (mismo número de WhatsApp)"
    Write-Host "  OJO: apaga el otro bot antes de arrancar este; una sesión no puede estar en dos lugares." -ForegroundColor Yellow
  }
} elseif (-not (Test-Path "hermes\.env")) {
  Copy-Item "plantilla\hermes.env.ejemplo" "hermes\.env"
  Write-Host "  hermes\.env  <- plantilla: pon ANTHROPIC_API_KEY y WHATSAPP_ALLOWED_USERS" -ForegroundColor Yellow
}

# 3. .env de los servicios, con una clave nueva para la impresora
if (-not (Test-Path ".env")) {
  $bytes = New-Object byte[] 18
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $clave = [Convert]::ToBase64String($bytes).Replace("+", "A").Replace("/", "B").Replace("=", "")
  $texto = (Get-Content ".env.ejemplo" -Raw) -replace "(?m)^IMPRESORA_TOKEN=[ \t]*(?=\r?$)", "IMPRESORA_TOKEN=$clave"
  # Sin BOM: Docker Compose lee este archivo
  [System.IO.File]::WriteAllText((Join-Path $raiz ".env"), $texto, (New-Object System.Text.UTF8Encoding($false)))
  Write-Host "  .env  <- .env.ejemplo (clave de impresora generada; impresión y correo en modo de prueba)"
}
if (-not (Test-Path "datos\contactos.json")) {
  Copy-Item "datos\contactos.ejemplo.json" "datos\contactos.json"
  Write-Host "  datos\contactos.json  <- ejemplo: cambia los correos por los reales"
}

Write-Host ""
Write-Host "Listo. Siguientes pasos:" -ForegroundColor Green
Write-Host "  docker compose up -d --build"
Write-Host "  .\scripts\instalar_puente.ps1        (sólo la primera vez: librerías del puente de WhatsApp)"
Write-Host "  .\impresora\iniciar_impresora.ps1    (para imprimir de verdad; ver README)"
