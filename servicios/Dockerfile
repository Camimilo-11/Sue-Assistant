# Servicios de Sue Assistant: fotos a PDF, impresión y correo (servidor MCP para Hermes).
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY archivos.py correo.py impresion.py pdf_docs.py pendientes.py servidor.py ./
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/salud', timeout=4)"
CMD ["python", "servidor.py"]
