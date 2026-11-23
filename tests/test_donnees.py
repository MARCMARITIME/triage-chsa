"""Contrôles des jeux de données produits par les scripts du dossier preparation."""

import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from anonymisation import anonymiser

DONNEES = Path(__file__).resolve().parent.parent / "donnees"
JEUX = ("train", "validation", "test")
METADONNEES = {"source", "niveau_confiance", "symptomes", "antecedents", "constantes"}
# Champs de texte de chaque fichier
FICHIERS = {
    **{f"sft/{jeu}.jsonl": ("instruction", "reponse") for jeu in JEUX},
    **{f"dpo/{jeu}.jsonl": ("prompt", "chosen", "rejected") for jeu in JEUX},
    "evaluation_clinique/test.jsonl": ("instruction", "reponse"),
}


def lire(fichier):
    """Renvoie la liste des exemples d'un fichier JSONL."""
    with open(DONNEES / fichier, encoding="utf-8") as lignes:
        return [json.loads(ligne) for ligne in lignes]


def test_tailles():
    """Le jeu SFT compte 5 000 paires et le jeu DPO 1 200 paires, réparties comme prévu."""
    assert [len(lire(f"sft/{jeu}.jsonl")) for jeu in JEUX] == [4000, 500, 500]
    assert [len(lire(f"dpo/{jeu}.jsonl")) for jeu in JEUX] == [1000, 100, 100]


def test_sft_bilingue():
    """Chaque jeu SFT contient autant de paires en français qu'en anglais."""
    for jeu in JEUX:
        langues = Counter(exemple["langue"] for exemple in lire(f"sft/{jeu}.jsonl"))
        assert langues["fr"] == langues["en"]


def test_jeux_separes():
    """Aucune question n'est présente dans deux jeux différents."""
    questions_sft = {jeu: {exemple["instruction"] for exemple in lire(f"sft/{jeu}.jsonl")} for jeu in JEUX}
    questions_sft["evaluation_clinique"] = {exemple["instruction"] for exemple in lire("evaluation_clinique/test.jsonl")}
    questions_dpo = {jeu: {exemple["prompt"] for exemple in lire(f"dpo/{jeu}.jsonl")} for jeu in JEUX}
    for questions in (questions_sft, questions_dpo):
        for premier, second in combinations(questions, 2):
            assert not questions[premier] & questions[second], f"questions communes entre {premier} et {second}"


def test_metadonnees():
    """Chaque exemple porte un identifiant, une langue et les cinq champs du schéma de métadonnées."""
    for fichier in FICHIERS:
        for exemple in lire(fichier):
            assert {"id", "langue"} | METADONNEES <= set(exemple)


def test_aucune_donnee_personnelle_detectee():
    """Repasser l'anonymisation sur les fichiers produits ne trouve plus rien à masquer."""
    for fichier, champs in FICHIERS.items():
        for exemple in lire(fichier):
            for champ in champs:
                assert anonymiser(exemple[champ], exemple["langue"])[1] == [], f"{fichier} : {exemple['id']}"
