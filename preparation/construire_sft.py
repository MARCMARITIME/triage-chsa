"""Construit le jeu de données SFT : 5 000 paires instruction-réponse, moitié en français, moitié en anglais."""

import random

from datasets import load_dataset

from anonymisation import anonymiser_exemples
from commun import DOSSIER_DONNEES, GRAINE, configurer_journal, enregistrer, journal, metadonnees, nettoyer

LONGUEUR_MAX = 1500  # nombre maximal de caractères d'une paire (instruction + réponse)

# Nombre de paires gardées par source et par jeu : 4 000 en entraînement, 500 en validation, 500 en test.
QUOTAS = {
    "MediQAl-QCU": {"train": 700, "validation": 125, "test": 125},
    "MediQAl-QCM": {"train": 300, "validation": 75, "test": 75},
    "MediQAl-QO": {"train": 600, "validation": 0, "test": 0},
    "FrenchMedMCQA": {"train": 400, "validation": 50, "test": 50},
    "MedQuAD": {"train": 2000, "validation": 250, "test": 250},
}

LETTRES = "abcde"
CONSIGNE_UNE_REPONSE = "Indiquez la bonne réponse."
CONSIGNE_PLUSIEURS_REPONSES = "Indiquez la ou les bonnes réponses."


def formuler_qcm(cas_clinique, question, propositions, bonnes_lettres, consigne):
    """Renvoie l'instruction et la réponse d'une question à choix multiple."""
    lignes = [f"{lettre.upper()}. {propositions[lettre]}" for lettre in LETTRES if propositions[lettre]]
    instruction = nettoyer("\n".join([cas_clinique or "", question, *lignes, consigne]))
    reponse = nettoyer("\n".join(f"{lettre.upper()}. {propositions[lettre]}" for lettre in bonnes_lettres))
    return instruction, reponse


def charger_mediqal_qcm(sous_ensemble, source, consigne, jeu):
    """Charge les questions à choix unique (mcqu) ou multiple (mcqm) de MediQAl."""
    exemples = []
    for ligne in load_dataset("ANR-MALADES/MediQAl", sous_ensemble, split=jeu):
        propositions = {lettre: ligne[f"answer_{lettre}"] for lettre in LETTRES}
        bonnes_lettres = ligne["correct_answers"].lower().split(",")
        instruction, reponse = formuler_qcm(ligne["clinical_case"], ligne["question"], propositions, bonnes_lettres, consigne)
        exemples.append({
            "id": f"{source}-{ligne['id']}",
            "instruction": instruction,
            "reponse": reponse,
            "langue": "fr",
            **metadonnees(source, "élevé"),
            "cle": nettoyer(ligne["clinical_case"] or instruction),
        })
    return exemples


def charger_mediqal_qcu(jeu):
    """Charge les questions à choix unique de MediQAl."""
    return charger_mediqal_qcm("mcqu", "MediQAl-QCU", CONSIGNE_UNE_REPONSE, jeu)


def charger_mediqal_qcm_multiple(jeu):
    """Charge les questions à choix multiple de MediQAl."""
    return charger_mediqal_qcm("mcqm", "MediQAl-QCM", CONSIGNE_PLUSIEURS_REPONSES, jeu)


def charger_mediqal_questions_ouvertes(jeu):
    """Charge les questions ouvertes de MediQAl, sauf la médecine d'urgence réservée à l'évaluation clinique."""
    exemples = []
    for ligne in load_dataset("ANR-MALADES/MediQAl", "oeq", split="test"):
        if ligne["medical_subject"] == "Emergency Medicine":
            continue
        instruction = nettoyer(f"{ligne['clinical_case'] or ''}\n{ligne['question']}")
        exemples.append({
            "id": f"MediQAl-QO-{ligne['id']}",
            "instruction": instruction,
            "reponse": nettoyer(ligne["answer"]),
            "langue": "fr",
            **metadonnees("MediQAl-QO", "élevé"),
            "cle": nettoyer(ligne["clinical_case"] or instruction),
        })
    return exemples


def charger_frenchmedmcqa(jeu):
    """Charge les questions à choix unique de FrenchMedMCQA."""
    exemples = []
    for ligne in load_dataset("nthngdy/frenchmedmcqa", split=jeu):
        propositions = {lettre: ligne[f"answer_{lettre}"] for lettre in LETTRES}
        bonnes_lettres = [LETTRES[ligne["correct_answers"]]]
        instruction, reponse = formuler_qcm(None, ligne["question"], propositions, bonnes_lettres, CONSIGNE_UNE_REPONSE)
        exemples.append({
            "id": f"FrenchMedMCQA-{ligne['id']}",
            "instruction": instruction,
            "reponse": reponse,
            "langue": "fr",
            **metadonnees("FrenchMedMCQA", "élevé"),
            "cle": instruction,
        })
    return exemples


def charger_medquad(jeu):
    """Charge les paires question-réponse de MedQuAD (la source n'a qu'un seul jeu)."""
    exemples = []
    for numero, ligne in enumerate(load_dataset("keivalya/MedQuad-MedicalQnADataset", split="train")):
        instruction = nettoyer(ligne["Question"])
        exemples.append({
            "id": f"MedQuAD-{numero}",
            "instruction": instruction,
            "reponse": nettoyer(ligne["Answer"]),
            "langue": "en",
            **metadonnees("MedQuAD", "élevé"),
            "cle": instruction,
        })
    return exemples


CHARGEURS = {
    "MediQAl-QCU": charger_mediqal_qcu,
    "MediQAl-QCM": charger_mediqal_qcm_multiple,
    "MediQAl-QO": charger_mediqal_questions_ouvertes,
    "FrenchMedMCQA": charger_frenchmedmcqa,
    "MedQuAD": charger_medquad,
}


def selectionner(candidats, nombre, cles_utilisees):
    """Garde les `nombre` premiers candidats complets, assez courts et dont la clé n'a jamais été utilisée.

    La clé d'un exemple est son cas clinique ou, à défaut, son instruction : un même cas clinique
    ou une même question ne peut donc pas se retrouver dans deux jeux différents.
    """
    gardes = []
    for exemple in candidats:
        if len(gardes) == nombre:
            break
        complet = exemple["instruction"] and exemple["reponse"]
        assez_court = len(exemple["instruction"]) + len(exemple["reponse"]) <= LONGUEUR_MAX
        if complet and assez_court and exemple["cle"] not in cles_utilisees:
            cles_utilisees.add(exemple["cle"])
            gardes.append({champ: valeur for champ, valeur in exemple.items() if champ != "cle"})
    return gardes


def construire():
    """Construit les jeux de test, de validation puis d'entraînement, et les enregistre en JSONL."""
    configurer_journal()
    journal.info("Construction du jeu SFT (graine %d, %d caractères au plus par paire)", GRAINE, LONGUEUR_MAX)
    cles_utilisees = set()
    for jeu in ("test", "validation", "train"):
        exemples = []
        for source, charger in CHARGEURS.items():
            nombre = QUOTAS[source][jeu]
            if nombre == 0:
                continue
            candidats = charger(jeu)
            random.Random(GRAINE).shuffle(candidats)
            gardes = selectionner(candidats, nombre, cles_utilisees)
            journal.info("%s / %s : %d candidats, %d gardés", jeu, source, len(candidats), len(gardes))
            exemples += gardes
        random.Random(GRAINE).shuffle(exemples)
        anonymiser_exemples(exemples, ["instruction", "reponse"])
        enregistrer(exemples, DOSSIER_DONNEES / "sft" / f"{jeu}.jsonl")


if __name__ == "__main__":
    construire()
