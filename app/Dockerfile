# Contenedor de APLICACIÓN: API REST (Flask + gunicorn) e interfaz web
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

# Dependencias primero: Docker reutiliza esta capa si solo cambia el código
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./

# Usuario sin privilegios (buena práctica de seguridad en contenedores)
RUN useradd --create-home --uid 1000 nexus \
 && mkdir -p static/uploads/avatars static/uploads/portfolio static/uploads/resumes static/uploads/posts \
 && chown -R nexus:nexus /app
USER nexus

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/api/salud', timeout=4).status == 200 else 1)"

# gunicorn: servidor WSGI de producción (el servidor de Flask es solo para desarrollo)
CMD ["gunicorn", "--workers", "2", "--threads", "4", "--bind", "0.0.0.0:8000", "--access-logfile", "-", "app:create_app()"]
