"""Construit le jeu d'évaluation clinique : les questions ouvertes de médecine d'urgence de MediQAl."""

from datasets import load_dataset

from anonymisation import anonymiser_exemples
from commun import DOSSIER_DONNEES, configurer_journal, enregistrer, journal, metadonnees, nettoyer


def construire():
    """Garde les cas de médecine d'urgence, absents de tous les jeux d'entraînement, et les enregistre en JSONL."""
    configurer_journal()
    exemples = []
    for ligne in load_dataset("ANR-MALADES/MediQAl", "oeq", split="test"):
        if ligne["medical_subject"] == "Emergency Medicine":
            exemples.append({
                "id": f"MediQAl-QO-{ligne['id']}",
                "instruction": nettoyer(f"{ligne['clinical_case']}\n{ligne['question']}"),
                "reponse": nettoyer(ligne["answer"]),
                "langue": "fr",
                **metadonnees("MediQAl-QO", "élevé"),
            })
    journal.info("Évaluation clinique / MediQAl-QO (médecine d'urgence) : %d questions gardées", len(exemples))
    anonymiser_exemples(exemples, ["instruction", "reponse"])
    enregistrer(exemples, DOSSIER_DONNEES / "evaluation_clinique" / "test.jsonl")


if __name__ == "__main__":
    construire()
