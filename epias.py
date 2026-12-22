"""
epias.py — Accès à l'API de la plateforme de transparence EPİAŞ.

Authentification en 2 temps :
  1. identifiant + mot de passe -> TGT (Ticket Granting Ticket), valable 2 h ;
  2. le TGT est joint à chaque requête (en-tête "TGT").
Le TGT est obtenu par 00_login.py (saisie masquée) et gardé dans
data/raw/.epias_tgt ; aucun mot de passe n'est écrit nulle part.
"""
import os
import sys
import time

import pandas as pd
import requests

from config import DATA_RAW

TGT_URL = "https://giris.epias.com.tr/cas/v1/tickets"
API = "https://seffaflik.epias.com.tr/electricity-service"
TGT_FILE = DATA_RAW / ".epias_tgt"
TGT_MAX_AGE = 110          # minutes (le ticket expire à 120 min)


def request_tgt(username, password):
    """Demande un ticket (TGT) ; ne l'écrit nulle part. Le mot de passe n'est jamais affiché."""
    r = requests.post(TGT_URL, data={"username": username, "password": password},
                      headers={"Accept": "text/plain"}, timeout=30)
    if r.status_code != 201:                 # 201 Created = ticket délivré
        sys.exit(f"EPİAŞ authentication failed (HTTP {r.status_code})")
    return r.text.strip()


def login(username, password):
    TGT_FILE.write_text(request_tgt(username, password), encoding="utf-8")


def tgt_from_env_or_file():
    """Automatisation (GitHub Actions) : identifiants dans les variables
    d'environnement EPIAS_USERNAME / EPIAS_PASSWORD (Secrets GitHub).
    Sinon (sur ton PC) : ticket obtenu avant avec 00_login.py."""
    user, pwd = os.environ.get("EPIAS_USERNAME"), os.environ.get("EPIAS_PASSWORD")
    if user and pwd:
        return request_tgt(user, pwd)
    return get_tgt()


def get_tgt():
    if TGT_FILE.exists():
        age = (time.time() - TGT_FILE.stat().st_mtime) / 60
        if age < TGT_MAX_AGE:
            return TGT_FILE.read_text(encoding="utf-8").strip()
    sys.exit("Ticket EPİAŞ absent ou expiré : lance d'abord  python 00_login.py")


def fetch(path, start, end, tgt):
    """Appelle un service de données entre deux dates (incluses), heure turque."""
    body = {"startDate": f"{start}T00:00:00+03:00", "endDate": f"{end}T00:00:00+03:00"}
    r = requests.post(f"{API}{path}", json=body,
                      headers={"TGT": tgt, "Accept": "application/json"}, timeout=180)
    if r.status_code != 200:
        sys.exit(f"Erreur {path} {start}->{end} (HTTP {r.status_code}) : {r.text[:300]}")
    return pd.DataFrame(r.json().get("items", []))
