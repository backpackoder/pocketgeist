FROM python:3.12-slim
RUN pip install --no-cache-dir playwright==1.55.0
# un Chromium caché pour l'aperçu téléphone (apercu_telephone), lancé seulement le temps d'un aperçu (18/11/2026)
RUN playwright install --with-deps chromium-headless-shell && chmod -R a+rX /root/.cache/ms-playwright && mv /root/.cache/ms-playwright /ms-playwright
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN mkdir -p /app && chmod 755 /app
COPY --chmod=644 serveur.py /app/serveur.py
WORKDIR /app
USER 1001:100
CMD ["python", "-u", "serveur.py"]
