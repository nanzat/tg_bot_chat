FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

# Установка системных зависимостей (включая необходимые для pocketsphinx)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    python3-dev \
    libxml2-dev \
    libxslt1-dev \
    antiword \
    unrtf \
    poppler-utils \
    tesseract-ocr \
    flac \
    ffmpeg \
    lame \
    libmad0 \
    libsox-fmt-mp3 \
    sox \
    libjpeg-dev \
    swig \
    build-essential \
    libpulse-dev \
    swig \
    libasound2-dev \
    portaudio19-dev && \
    rm -rf /var/lib/apt/lists/*

# Установка Python зависимостей с возможностью пропуска ошибок
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt || \
    echo "Some packages failed to install, continuing..."

RUN pip install --upgrade python-pptx

COPY . .

CMD ["python", "bot.py"]