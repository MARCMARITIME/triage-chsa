"""Construit le jeu de données DPO : des paires de réponses, l'une validée, l'autre non validée."""

import random

from datasets import load_dataset

from anonymisation import anonymiser_exemples
from commun import DOSSIER_DONNEES, GRAINE, configurer_journal, enregistrer, journal, metadonnees, nettoyer

LONGUEUR_MAX = 2500  # nombre maximal de caractères de la question et de sa plus longue réponse
NOTE_MIN_VALIDEE = 4  # note minimale (sur 5) de la réponse validée
ECART_MIN = 2  # écart minimal de note entre la réponse validée et la réponse non validée

QUOTAS = {"train": 1000, "validation": 100, "test": 100}
# Les préférences du jeu de test ont été relues par des experts ; les autres sont notées par GPT-4.
NIVEAUX_CONFIANCE = {"train": "moyen", "validation": "moyen", "test": "élevé"}


def charger_ultramedical(jeu):
    """Charge les paires d'UltraMedical-Preference dont l'écart de qualité est net."""
    exemples = []
    for ligne in load_dataset("TsinghuaC3I/UltraMedical-Preference", split=jeu):
        note_validee = ligne["metadata"]["chosen"]["score"]
        note_non_validee = ligne["metadata"]["rejected"]["score"]
        if note_validee >= NOTE_MIN_VALIDEE and note_validee - note_non_validee >= ECART_MIN:
            exemples.append({
                "id": f"UltraMedical-{ligne['prompt_id']}",
                "prompt": nettoyer(ligne["prompt"]),
                "chosen": nettoyer(ligne["chosen"][-1]["content"]),
                "rejected": nettoyer(ligne["rejected"][-1]["content"]),
                "langue": "en",
                **metadonnees("UltraMedical-Preference", NIVEAUX_CONFIANCE[jeu]),
            })
    return exemples


def selectionner(candidats, nombre, questions_utilisees):
    """Garde les `nombre` premiers candidats assez courts et dont la question n'a jamais été utilisée."""
    gardes = []
    for exemple in candidats:
        if len(gardes) == nombre:
            break
        plus_longue_reponse = max(len(exemple["chosen"]), len(exemple["rejected"]))
        assez_court = len(exemple["prompt"]) + plus_longue_reponse <= LONGUEUR_MAX
        if assez_court and exemple["prompt"] not in questions_utilisees:
            questions_utilisees.add(exemple["prompt"])
            gardes.append(exemple)
    return gardes


def construire():
    """Construit les jeux de test, de validation puis d'entraînement, et les enregistre en JSONL."""
    configurer_journal()
    journal.info(
        "Construction du jeu DPO (graine %d, note validée >= %d, écart >= %d, %d caractères au plus)",
        GRAINE, NOTE_MIN_VALIDEE, ECART_MIN, LONGUEUR_MAX,
    )
    questions_utilisees = set()
    for jeu in ("test", "validation", "train"):
        candidats = charger_ultramedical(jeu)
        random.Random(GRAINE).shuffle(candidats)
        gardes = selectionner(candidats, QUOTAS[jeu], questions_utilisees)
        journal.info("%s / UltraMedical-Preference : %d candidats, %d gardés", jeu, len(candidats), len(gardes))
        anonymiser_exemples(gardes, ["prompt", "chosen", "rejected"])
        enregistrer(gardes, DOSSIER_DONNEES / "dpo" / f"{jeu}.jsonl")


if __name__ == "__main__":
    construire()
