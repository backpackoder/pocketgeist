"""Les appels qui portent un jeton ou une clé : une redirection n'est jamais suivie (elle emporterait l'en-tête
Authorization vers une autre adresse) ; elle devient une erreur HTTP 3xx."""
from __future__ import annotations

import urllib.request


class SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


ouvreur = urllib.request.build_opener(SansRedirection)
