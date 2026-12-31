FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
# Skip the machine-specific "-e file:///..." line in requirements.txt
RUN grep -v '^-e ' requirements.txt > /tmp/req.txt && pip install --no-cache-dir -r /tmp/req.txt
COPY . .
EXPOSE 8000
# Build static files into the image; WhiteNoise serves them (#77)
RUN DJANGO_DEBUG=True python manage.py collectstatic --noinput
CMD ["gunicorn", "-c", "gunicorn.conf.py", "src.core.wsgi:application"]
