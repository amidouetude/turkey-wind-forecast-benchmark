"""
00_login.py — Connexion à EPİAŞ : à lancer TOI-MÊME dans PowerShell.

    python 00_login.py

Le mot de passe est saisi de façon masquée et n'est enregistré nulle part.
Seul le ticket d'accès (TGT, valable 2 h) est gardé dans data/raw/.epias_tgt.
"""
from getpass import getpass

from epias import TGT_MAX_AGE, login

user = input("Identifiant EPİAŞ (e-mail) : ").strip()
pwd = getpass("Mot de passe (masqué) : ")
login(user, pwd)
print(f"Connexion réussie. Ticket valable ~{TGT_MAX_AGE} min.")
