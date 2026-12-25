# Контейнер обработки файлов. Запускается без сети (network_mode: none):
# запросы приходят только через unix-сокет на общем томе.
FROM ubuntu:24.04

RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      python3 python3-venv tini \
      libreoffice-writer-nogui libreoffice-calc-nogui libreoffice-impress-nogui \
      tesseract-ocr tesseract-ocr-rus tesseract-ocr-kaz tesseract-ocr-eng \
      ghostscript qpdf \
      fonts-dejavu-core fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea fonts-noto-core \
 && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /opt/venv
COPY requirements.txt /tmp/requirements.txt
RUN /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt

RUN useradd --uid 10002 --user-group --no-create-home --shell /usr/sbin/nologin worker \
 && install -d -o worker -g worker /run/aqy

COPY . /srv/worker
WORKDIR /srv
ENV PATH=/opt/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WORK_DIR=/work WORKER_ISOLATED=1
USER worker
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD ["python", "-m", "worker.healthcheck"]
ENTRYPOINT ["tini", "--"]
CMD ["python", "-m", "worker.server"]
