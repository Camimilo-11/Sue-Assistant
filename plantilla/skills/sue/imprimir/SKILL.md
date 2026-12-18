---
name: imprimir
description: "Imprime en la impresora de la oficina un PDF armado o recibido por el chat."
version: 1.0.0
author: Camilo Vasquez (Sue Assistant)
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Impresión, PDF, Oficina, Secretaria]
    related_skills: [documentos-a-pdf]
---

# Imprimir

## Cuándo usarla
- «Imprímelo», «sácame dos copias», «imprime el PDF que te mandé».

## Procedimiento
1. Si el pedido trae fotos, primero arma el PDF con la skill documentos-a-pdf.
2. Llama a `mcp__secretaria__imprimir`:
   - `archivo`: el PDF que se acaba de armar (su ruta) o el que llegó por el chat. Vacío = el más reciente.
   - `copias`: lo que pidan (1 por defecto, máximo 10). Si no queda claro cuál PDF, usa `mcp__secretaria__documentos_recientes` y pregunta.
3. Confirma en una frase: cuántas copias y de qué documento.

## Si algo sale mal
- «El programa de impresión no está abierto»: dilo así y pide que abran el programa de impresión en la computadora de la oficina.
- Para saber si la impresora está lista: `mcp__secretaria__estado_impresora`.
- En modo de prueba, aclara que no se imprimió en papel.
