FROM python:3.13-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 FASTEMBED_CACHE_PATH=/srv/models
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
# Put the language model inside the image, so starting needs no download.
RUN python -c "from app.embeddings import embed_question; embed_question('hello')"
RUN useradd --no-create-home runner
USER runner
ENV HF_HUB_OFFLINE=1
# The hosting service chooses the port.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8100} --no-access-log"]
