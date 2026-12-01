FROM python:3.12-slim-bookworm

# DejaVu fonts (render.py expects /usr/share/fonts/truetype/dejavu)
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Pillow ships manylinux wheels -> no build toolchain needed
RUN pip install --no-cache-dir "Pillow==10.4.0" \
    "icalendar==7.3.2" "recurring-ical-events==3.8.2" "tzdata"

WORKDIR /app
COPY app/ /app/

EXPOSE 8099
CMD ["python3", "-u", "server.py"]
