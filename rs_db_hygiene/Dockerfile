# Basis direkt im Dockerfile statt build.yaml (laut HA-Doku deprecated; seit Supervisor 2026.04.0
# wird BUILD_FROM nicht mehr übergeben). Multi-Arch-Image für amd64 und aarch64, per Index-Digest festgelegt
# (base:3.24, Stand 29.11.2026); zum Aktualisieren neuen Digest eintragen.
ARG BUILD_FROM=ghcr.io/home-assistant/base:3.24@sha256:5021aac8a4b7f2a1397e23a9749dfe9f736463ffa471df6b200216c68d530fe6
FROM ${BUILD_FROM}

# Alpine-Pakete statt pip: keine Kompilierung, keine Fremdquellen
RUN apk add --no-cache python3 py3-aiohttp py3-cryptography py3-pynacl

# securetar (liest die Backups von Home Assistant) gibt es nicht als Alpine-Paket: reines Python von PyPI, per Prüfsumme festgelegt.
# pip wird danach wieder entfernt.
RUN apk add --no-cache --virtual .pip py3-pip \
  && echo "securetar==2026.12.2 --hash=sha256:0ce0b7ca9b3e2958b37ffa476ecaabedbb2b69298f9eddacba22f9d3db4046e8" > /tmp/pakete.txt \
  && pip install --no-cache-dir --no-deps --require-hashes --break-system-packages -r /tmp/pakete.txt \
  && rm /tmp/pakete.txt \
  && apk del .pip

COPY app /app
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD ["/run.sh"]
