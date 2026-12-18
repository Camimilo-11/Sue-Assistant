---
name: documentos-a-pdf
description: "Convierte fotos de cédulas, planillas, comprobantes y hojas en un PDF A4 para imprimir."
version: 1.0.0
author: Camilo Vasquez (Sue Assistant)
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Documentos, PDF, Oficina, Secretaria]
    related_skills: [imprimir, correos]
---

# Documentos a PDF

## Cuándo usarla
- «Pásalo a PDF», «escanéalo», «para imprimir», o fotos de documentos con un pedido.
- Si mandan fotos sin decir nada, pregunta: «¿Te lo paso a PDF?».

## Procedimiento
1. Junta TODAS las fotos del pedido, aunque hayan llegado en mensajes separados (frente y reverso de una cédula van en la misma hoja). Usa las rutas que aparecen como image_url, en el orden en que llegaron. Si no las tienes, deja `imagenes` vacío y se toman las fotos recientes.
2. Elige el tipo:
   - `cedula`: cédula, certificado de votación, licencia, carné.
   - `comprobante`: planilla de luz, agua o teléfono, factura, recibo, comprobante o captura de pago.
   - `documento`: hoja completa (contrato, certificado, oficio).
   - `auto` si no estás seguro. Nunca uses `documento` para una cédula.
3. Si llega una sola cara de una cédula, pregunta si falta la otra, salvo que digan que es sólo esa.
4. Llama a `mcp__secretaria__armar_pdf` con un `nombre` corto y claro (por ejemplo `planilla_luz_diciembre`).
5. Responde con una frase corta y, en una línea aparte, la línea `MEDIA:` exacta.

## Si algo sale mal
- Si avisa que una foto no se recortó bien: sugiere tomarla sobre una mesa de otro color, con buena luz.
- No describas los datos del documento.
