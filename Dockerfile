FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 chi
COPY --chown=chi:chi . .
RUN mkdir -p /var/data && chown chi:chi /var/data
USER chi
ENV PORT=10000 CHI_DB_DIR=/var/data
EXPOSE 10000
CMD ["python", "server.py"]
