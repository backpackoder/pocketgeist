# Pocketgeist, kit cloud : l'écran du téléphone virtuel dans le navigateur, ws-scrcpy (github.com/NetrisTV/ws-scrcpy,
# licence MIT), version fixée par son commit. Joignable seulement par Mon cloud (/ecran-telephone/, avec le jeton) :
# aucun port publié. adb parle au téléphone dans le réseau Docker du kit (telephone:5555).
FROM node:20-bookworm AS construction
ARG WS_SCRCPY_COMMIT=cd6cea6ebde17af6685c2b325183fc24bef9d52b
COPY adapter.sh apres.sh /
RUN git clone https://github.com/NetrisTV/ws-scrcpy.git /src && cd /src && git checkout $WS_SCRCPY_COMMIT \
 && sh /adapter.sh && npm ci && npm run dist && sh /apres.sh && cd dist && npm install --omit=dev

FROM node:20-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends adb && rm -rf /var/lib/apt/lists/*
COPY --from=construction /src/dist /app
COPY demarrer.sh /demarrer.sh
WORKDIR /app
EXPOSE 8000
CMD ["/bin/sh", "/demarrer.sh"]
