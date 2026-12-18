# Hermes con transcripción local de notas de voz (faster-whisper).
# La imagen oficial no la trae; aquí se instala una sola vez al construir.
ARG HERMES_VERSION=stable
FROM nousresearch/hermes-agent:${HERMES_VERSION}
USER root
RUN set -e; PY=/opt/hermes/.venv/bin/python; \
    UV=$(ls /opt/hermes/tools/uv-*/uv 2>/dev/null | head -1); \
    [ -n "$UV" ] || UV=$(find /opt /usr -xdev -type f -name uv -perm -u+x 2>/dev/null | head -1); \
    "$UV" pip install --python "$PY" faster-whisper; \
    AUDIO=$("$PY" -c "import faster_whisper, os; print(os.path.join(os.path.dirname(faster_whisper.__file__), 'audio.py'))"); \
    sed -i 's/, metadata_errors="ignore"//' "$AUDIO"; \
    "$PY" -c "import faster_whisper; print('faster-whisper', faster_whisper.__version__)"
