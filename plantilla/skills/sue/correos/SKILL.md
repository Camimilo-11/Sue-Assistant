---
name: correos
description: "Redacta y envía correos de la oficina, siempre con borrador y confirmación del usuario."
version: 1.0.0
author: Camilo Vasquez (Sue Assistant)
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Correo, Email, Oficina, Secretaria]
    related_skills: [documentos-a-pdf]
---

# Correos

## Cuándo usarla
- «Mándale el PDF a contabilidad», «escríbele al proveedor que…», «envía la planilla a …».

## Procedimiento (siempre en dos pasos)
1. Si falta el destinatario o el propósito, pregunta. Los nombres frecuentes están en `mcp__secretaria__contactos`.
2. Redacta un correo cordial y breve, en español, con saludo y despedida. Firma como pida el usuario o con «Saludos cordiales».
3. Llama a `mcp__secretaria__preparar_correo` (`adjuntar_ultimo_pdf: true` si piden enviar el PDF que se acaba de armar).
4. Muestra al usuario la vista previa: para, asunto, adjuntos y texto. Pregunta «¿Lo envío?».
5. SOLO si responde que sí, llama a `mcp__secretaria__enviar_correo` con el `borrador`. Nunca en la misma respuesta en que mostraste el borrador.
6. Si pide cambios, prepara un borrador nuevo y vuelve a preguntar.

## Reglas
- Nunca inventes direcciones de correo.
- Un borrador vence a los 30 minutos.
