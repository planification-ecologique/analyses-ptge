FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Europe/Paris

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# L'application tourne sans droits root ; elle n'écrit que dans etat/ (registre local, quand Grist n'est pas configuré).
RUN useradd --create-home territeau && mkdir -p etat && chown territeau:territeau etat
USER territeau

EXPOSE 8000

# Un seul processus : le registre est mis en cache en mémoire et écrit sous verrou (même commande que render.yaml).
CMD ["gunicorn", "app:app", "--workers", "1", "--threads", "4", "--timeout", "120", "--bind", "0.0.0.0:8000"]
