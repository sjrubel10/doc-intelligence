FROM python:3.12-slim

# libgl1/libglib2.0-0: required by OpenCV, which RapidOCR pulls in
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

# Uploads, the SQLite file and the search index live here: mount a volume.
ENV DATA_DIR=/data DATABASE_URL=sqlite:////data/app.db
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health')"

# One process: the job queue is in-process, so several workers would each run their own queue.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
