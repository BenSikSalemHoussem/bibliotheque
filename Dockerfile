# Image de l'application BiblioTech (portabilité : ISO 25010 §6.8)
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /srv/bibliotech
RUN useradd --create-home --uid 1000 bibliotech

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts ./scripts

# Exécution sans privilèges root
USER bibliotech
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/sante', timeout=2)" || exit 1

# Crée les tables et les données de démonstration si la base est vide, puis démarre.
CMD ["sh", "-c", "python -m scripts.seed && exec python -m app"]
