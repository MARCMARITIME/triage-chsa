"""Éléments communs aux scripts de préparation des données."""

import json
import logging
from pathlib import Path

GRAINE = 42
DOSSIER_DONNEES = Path(__file__).resolve().parent.parent / "donnees"

journal = logging.getLogger("preparation")


def configurer_journal():
    """Écrit le journal de préparation à l'écran et dans donnees/journal_preparation.log."""
    DOSSIER_DONNEES.mkdir(exist_ok=True)
    journal.setLevel(logging.INFO)
    for sortie in (logging.StreamHandler(), logging.FileHandler(DOSSIER_DONNEES / "journal_preparation.log")):
        sortie.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        journal.addHandler(sortie)


def nettoyer(texte):
    """Supprime les espaces en trop et les lignes vides d'un texte."""
    lignes = [" ".join(ligne.split()) for ligne in texte.splitlines()]
    return "\n".join(ligne for ligne in lignes if ligne)


def metadonnees(source, niveau_confiance):
    """Renvoie les métadonnées d'un exemple, selon le schéma de docs/schema_metadonnees.md."""
    return {
        "source": source,
        "niveau_confiance": niveau_confiance,
        "symptomes": None,
        "antecedents": None,
        "constantes": None,
    }


def enregistrer(exemples, chemin):
    """Enregistre une liste d'exemples au format JSONL (un exemple par ligne)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as fichier:
        fichier.writelines(json.dumps(exemple, ensure_ascii=False) + "\n" for exemple in exemples)
    journal.info("%s : %d exemples enregistrés", chemin.relative_to(DOSSIER_DONNEES), len(exemples))
