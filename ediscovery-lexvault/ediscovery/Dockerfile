FROM python:3.11-slim

# System dependencies for document processing
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    tesseract-ocr-eng \
    libreoffice \
    libpoppler-cpp-dev \
    poppler-utils \
    libmagic1 \
    antiword \
    unrtf \
    catdoc \
    libpst-dev \
    readpst \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Java for Apache Tika
RUN apt-get update && apt-get install -y default-jre-headless && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Download Apache Tika
RUN mkdir -p /opt/tika && \
    curl -L "https://archive.apache.org/dist/tika/2.9.1/tika-server-standard-2.9.1.jar" \
    -o /opt/tika/tika-server.jar

COPY app/ ./app/
COPY templates/ ./templates/
COPY static/ ./static/

EXPOSE 5000

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--timeout", "300", "app.main:app"]
