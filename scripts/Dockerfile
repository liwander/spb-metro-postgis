FROM debian:bookworm-slim
ENV QT_QPA_PLATFORM=offscreen LANG=C.UTF-8
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3-qgis python3-reportlab fonts-dejavu-core python3-psycopg2 poppler-utils && rm -rf /var/lib/apt/lists/*
WORKDIR /work
