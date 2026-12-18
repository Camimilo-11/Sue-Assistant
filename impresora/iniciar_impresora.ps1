# Abre el programa de impresión de Sue Assistant en esta computadora.
# Déjalo abierto mientras quieras imprimir desde WhatsApp.
#   .\impresora\iniciar_impresora.ps1                         impresora predeterminada
#   .\impresora\iniciar_impresora.ps1 -Impresora "HP LaserJet" otra impresora
#   .\impresora\iniciar_impresora.ps1 -Simular                 prueba sin imprimir (deja los PDF en impresora\cola)
param(
  [string]$Impresora = "",
  [switch]$Simular,
  [switch]$Listar
)
$ErrorActionPreference = "Stop"
$agente = Join-Path $PSScriptRoot "agente_impresion.py"
$python = (Get-Command py -ErrorAction SilentlyContinue)
if ($python) { $exe = "py"; $pre = @("-3") } else { $exe = "python"; $pre = @() }

$argumentos = $pre + @($agente)
if ($Listar)    { $argumentos += "--listar" }
if ($Simular)   { $argumentos += "--simular" }
if ($Impresora) { $argumentos += @("--impresora", $Impresora) }
& $exe @argumentos
