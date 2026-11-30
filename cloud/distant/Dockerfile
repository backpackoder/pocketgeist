FROM python:3.12-slim
RUN pip install --no-cache-dir playwright==1.55.0
RUN playwright install --with-deps chromium-headless-shell && chmod -R a+rX /root/.cache/ms-playwright && mv /root/.cache/ms-playwright /ms-playwright
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN mkdir -p /app && chmod 755 /app
COPY --chmod=644 serveur.pyc /app/serveur.pyc
WORKDIR /app
USER 1000:1000
CMD ["python", "-u", "serveur.pyc"]
