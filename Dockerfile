FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .

RUN apt-get install python-dev libxml2-dev libxslt1-dev antiword unrtf poppler-utils pstotext tesseract-ocr \
flac ffmpeg lame libmad0 libsox-fmt-mp3 sox libjpeg-dev swig

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "bot.py"]