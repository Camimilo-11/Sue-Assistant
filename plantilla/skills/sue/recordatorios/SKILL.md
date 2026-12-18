---
name: recordatorios
description: "Recordatorios a una hora (cronjob) y lista de pendientes de la oficina por WhatsApp."
version: 1.0.0
author: Camilo Vasquez (Sue Assistant)
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Recordatorios, Agenda, Pendientes, Secretaria]
---

# Recordatorios y pendientes

## Cuándo usarla
- «Recuérdame el lunes a las 9 pagar la luz», «cada día 5 avísame del arriendo», «¿qué recordatorios tengo?», «anota que falta llamar al técnico».

## Procedimiento
1. La hora es la de Ecuador (America/Guayaquil). Si falta el día o la hora, pregunta una sola vez.
2. Crea la tarea con `cronjob` (action="create"): una sola vez o repetida, con entrega a este mismo chat. El texto de la tarea debe pedir que se envíe el recordatorio tal cual, por ejemplo: «Envía este recordatorio: pagar la planilla de luz».
3. Confirma en una frase: «Listo, te aviso el lunes 21 a las 9:00 para pagar la luz».
4. Para ver, pausar o borrar recordatorios usa `cronjob` con list, pause o remove.
5. Pendientes sin hora («anota que falta…», «¿qué falta hacer?», «ya llamé al técnico»): usa `mcp__secretaria__anotar_pendiente`, `mcp__secretaria__ver_pendientes` y `mcp__secretaria__completar_pendiente`. Esa lista dura entre conversaciones.
