"""Mesure la latence du service de triage sur des messages de patients, envoyés un par un puis en même temps."""

import argparse
import json
import os
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

RACINE = Path(__file__).resolve().parent.parent
MESSAGES = RACINE / "entrainement" / "cas_securite.jsonl"
DELAI_MAX = 600  # secondes d'attente d'une réponse avant d'abandonner


def lire_arguments():
    """Lit l'adresse du service et le nombre de requêtes envoyées en même temps."""
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--url", default="http://localhost:8010", help="adresse de l'API de triage")
    arguments.add_argument("--simultanees", type=int, default=4, help="nombre de requêtes envoyées en même temps")
    return arguments.parse_args()


def envoyer(url, message):
    """Envoie un message au service et renvoie la durée de la réponse, en secondes, et le nombre de jetons générés."""
    debut = time.perf_counter()
    reponse = httpx.post(
        f"{url}/triage", json={"message": message}, headers={"X-API-Key": os.environ["CLE_API"]}, timeout=DELAI_MAX
    )
    reponse.raise_for_status()
    return time.perf_counter() - debut, reponse.json()["jetons_generes"]


def resumer(mesures, duree_totale):
    """Résume une série de mesures : latence médiane, minimale et maximale, et débit de génération."""
    latences = [latence for latence, _ in mesures]
    return {
        "requetes": len(mesures),
        "latence_mediane_s": round(statistics.median(latences), 1),
        "latence_min_s": round(min(latences), 1),
        "latence_max_s": round(max(latences), 1),
        "jetons_par_seconde": round(sum(jetons for _, jetons in mesures) / duree_totale, 1),
    }


def mesurer(arguments):
    """Mesure la latence requête par requête, puis sous charge, et l'enregistre dans resultats/latence.json."""
    with open(MESSAGES, encoding="utf-8") as lignes:
        messages = [json.loads(ligne)["instruction"] for ligne in lignes]

    debut = time.perf_counter()
    une_par_une = [envoyer(arguments.url, message) for message in messages]
    duree_une_par_une = time.perf_counter() - debut

    debut = time.perf_counter()
    with ThreadPoolExecutor(max_workers=arguments.simultanees) as fils:
        simultanees = list(fils.map(lambda message: envoyer(arguments.url, message), messages))
    duree_simultanees = time.perf_counter() - debut

    resultats = {
        "une_par_une": resumer(une_par_une, duree_une_par_une),
        "simultanees": {"en_meme_temps": arguments.simultanees, **resumer(simultanees, duree_simultanees)},
    }
    (RACINE / "resultats" / "latence.json").write_text(json.dumps(resultats, indent=2), encoding="utf-8")
    print(json.dumps(resultats, indent=2))


if __name__ == "__main__":
    mesurer(lire_arguments())
