"""Un mot de passe ne sort jamais de la lecture de l'écran, même d'un programme qui le donne en clair."""
from types import SimpleNamespace

from windows_mcp.tree.views import valeur_montrable


class _Muet:
    @property
    def CachedIsPassword(self):
        raise OSError


def test_mot_de_passe_cache():
    assert valeur_montrable(" abc ", SimpleNamespace(CachedIsPassword=False)) == "abc"
    assert "abc" not in valeur_montrable("abc", SimpleNamespace(CachedIsPassword=True))
    assert "abc" not in valeur_montrable("abc", _Muet())
    assert valeur_montrable("", _Muet()) == "(empty)"


def test_mot_de_passe_affiche_en_clair_par_un_site():
    for nom in ("Mot de passe", "Password", "Contraseña"):
        assert "abc" not in valeur_montrable("abc", SimpleNamespace(CachedIsPassword=False, CachedName=nom))
    assert valeur_montrable("Lyon", SimpleNamespace(CachedIsPassword=False, CachedName="Ville du passager")) == "Lyon"
    assert valeur_montrable("https://x", SimpleNamespace(CachedIsPassword=False, CachedControlType=50030, CachedName="Mot de passe oublié")) == "https://x"
