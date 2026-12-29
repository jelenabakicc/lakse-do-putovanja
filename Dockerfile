FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 1000 app && mkdir data && chown app data
COPY putovanja putovanja
USER app
CMD ["python", "-m", "putovanja.server"]
