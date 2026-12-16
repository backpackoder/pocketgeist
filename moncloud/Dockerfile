# Mon cloud : la page et l'API du kit cloud de Pocketgeist (Python sans dépendance).
FROM python:3.12-alpine
RUN mkdir -p /app && chmod 755 /app
COPY --chmod=644 serveur.py logique.py compte.py tunnel.py copies.py page.html /app/
WORKDIR /app
USER 1000:1000
EXPOSE 8045
CMD ["python", "-u", "serveur.py"]
