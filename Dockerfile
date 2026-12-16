FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system evcharge \
    && useradd --system --gid evcharge evcharge
COPY *.py ./
COPY database/sessions.py database/sessions.py
COPY templates templates
COPY static static
USER evcharge
EXPOSE 8000
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-8000} --workers 2 --access-logfile - --error-logfile - 'main:create_app()'"]
