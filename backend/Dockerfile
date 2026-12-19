FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libcairo2 fontconfig \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
# The illustrator draws text through fontconfig; register the bundled OFL fonts.
RUN mkdir -p /usr/share/fonts/truetype/timemachine && cp app/assets/fonts/*.ttf /usr/share/fonts/truetype/timemachine/ && fc-cache -f

ENV MEDIA_ROOT=/data/media
VOLUME ["/data"]
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
