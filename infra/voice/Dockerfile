# Voice of the phone line (ADR 0011): Piper, GPL-3.0, as its own service. The Italian voice "paola"
# was trained on CC0 recordings. Nothing is downloaded when it runs, and no port is published.
FROM public.ecr.aws/docker/library/python:3.12-slim
RUN pip install --no-cache-dir "piper-tts[http]==1.9.2" && mkdir /voice
ARG VOICE=https://huggingface.co/rhasspy/piper-voices/resolve/main/it/it_IT/paola/medium/it_IT-paola-medium.onnx
ADD --checksum=sha256:f9b8658aa8c01f8280aa88488f6e7643a639b6225a81514c40440a01f6364a20 --chmod=444 \
    ${VOICE} /voice/it_IT-paola-medium.onnx
ADD --chmod=444 ${VOICE}.json /voice/it_IT-paola-medium.onnx.json
RUN useradd --create-home --uid 10001 app
USER app
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD python -c "import urllib.request as u; u.urlopen('http://localhost:5000/health', timeout=3)"
CMD ["python", "-m", "piper_tts.http_server", "--model", "/voice/it_IT-paola-medium.onnx"]
