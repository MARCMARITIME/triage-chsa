"""Audit de traçabilité : contrôle que chaque interaction du journal est complète et résume l'activité du service."""

import argparse
import json
import statistics
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
CHAMPS = {"id", "date", "message", "statut", "latence_s"}  # présents dans toute interaction
CHAMPS_REPONSE = {"reponse", "modele", "jetons_generes"}  # présents en plus quand le modèle a répondu


def lire_arguments():
    """Lit le chemin du journal à contrôler."""
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--journal", default="journaux/interactions.jsonl", help="journal des interactions")
    return arguments.parse_args()


def est_complete(trace):
    """Indique si une interaction contient tous les champs attendus, selon qu'elle a réussi ou non."""
    attendus = CHAMPS | CHAMPS_REPONSE if trace.get("statut") == 200 else CHAMPS | {"erreur"}
    return attendus <= set(trace)


def auditer(arguments):
    """Affiche le bilan du journal et termine en erreur s'il contient une interaction incomplète ou en double."""
    with open(RACINE / arguments.journal, encoding="utf-8") as lignes:
        traces = [json.loads(ligne) for ligne in lignes]
    incompletes = sum(not est_complete(trace) for trace in traces)
    doublons = len(traces) - len({trace.get("id") for trace in traces})
    reponses = [trace for trace in traces if trace.get("statut") == 200]

    print(f"Interactions : {len(traces)}, du {traces[0]['date']} au {traces[-1]['date']}")
    print(f"Réponses du modèle : {len(reponses)}, erreurs : {len(traces) - len(reponses)}")
    print(f"Modèles : {', '.join(sorted({trace['modele'] for trace in reponses}))}")
    latences = [trace["latence_s"] for trace in reponses]
    print(f"Latence médiane : {statistics.median(latences)} s, maximale : {max(latences)} s")
    print(f"Interactions incomplètes : {incompletes}, identifiants en double : {doublons}")
    sys.exit(1 if incompletes or doublons else 0)


if __name__ == "__main__":
    auditer(lire_arguments())
