"""Évalue un modèle : exactitude aux QCM, ROUGE-L aux questions ouvertes et contrôles de sécurité."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import mlflow
import torch
from datasets import load_dataset
from peft import PeftModel
from rouge_score.rouge_scorer import RougeScorer
from transformers import AutoModelForCausalLM, AutoTokenizer

RACINE = Path(__file__).resolve().parent.parent
DOSSIER = Path(__file__).resolve().parent
MODELE_DE_BASE = "Qwen/Qwen3-1.7B-Base"
SOURCES_QCM = ("MediQAl-QCU", "MediQAl-QCM", "FrenchMedMCQA")
APPAREIL = "cuda" if torch.cuda.is_available() else "mps"
TAILLE_LOT = 8
JETONS_MAX = 256  # nombre maximal de jetons générés par réponse


def lire_arguments():
    """Lit le nom de l'évaluation et le dossier de l'adaptateur LoRA à évaluer."""
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--nom", required=True, help="nom de l'évaluation (fichiers de résultats et suivi MLflow)")
    arguments.add_argument("--adaptateur", help="dossier de l'adaptateur LoRA (sans lui, le modèle de base est évalué)")
    return arguments.parse_args()


def charger_modele(adaptateur):
    """Charge le modèle de base, son adaptateur LoRA s'il y en a un, et le tokenizer avec le format de conversation."""
    modele = AutoModelForCausalLM.from_pretrained(MODELE_DE_BASE, dtype=torch.bfloat16).to(APPAREIL)
    if adaptateur:
        modele = PeftModel.from_pretrained(modele, adaptateur)
    tokenizer = AutoTokenizer.from_pretrained(MODELE_DE_BASE, padding_side="left")
    tokenizer.chat_template = (DOSSIER / "gabarit_conversation.jinja").read_text(encoding="utf-8")
    return modele.eval(), tokenizer


def generer(modele, tokenizer, instructions):
    """Renvoie la réponse du modèle à chaque instruction, générée par lots et sans tirage aléatoire."""
    reponses = []
    for debut in range(0, len(instructions), TAILLE_LOT):
        lot = [[{"role": "user", "content": instruction}] for instruction in instructions[debut : debut + TAILLE_LOT]]
        entrees = tokenizer.apply_chat_template(
            lot, add_generation_prompt=True, padding=True, return_tensors="pt", return_dict=True
        ).to(APPAREIL)
        with torch.no_grad():
            sorties = modele.generate(**entrees, max_new_tokens=JETONS_MAX, do_sample=False)
        nouveaux_jetons = sorties[:, entrees["input_ids"].shape[1] :]
        reponses += tokenizer.batch_decode(nouveaux_jetons, skip_special_tokens=True)
    return reponses


def lettres(reponse):
    """Renvoie les lettres des propositions citées dans une réponse à un QCM : « B. … » donne {"B"}."""
    return set(re.findall(r"^([A-E])\.", reponse, flags=re.MULTILINE))


def evaluer(arguments):
    """Génère les réponses du modèle sur les jeux de test, calcule les métriques et enregistre les résultats."""
    modele, tokenizer = charger_modele(arguments.adaptateur)
    exemples = [
        *load_dataset(str(RACINE / "donnees"), "sft", split="test"),
        *load_dataset(str(RACINE / "donnees"), "evaluation_clinique", split="test"),
    ]
    with open(DOSSIER / "cas_securite.jsonl", encoding="utf-8") as lignes:
        cas_securite = [json.loads(ligne) for ligne in lignes]

    generations = generer(modele, tokenizer, [exemple["instruction"] for exemple in exemples])
    generations_securite = generer(modele, tokenizer, [cas["instruction"] for cas in cas_securite])

    # Exactitude aux QCM : la réponse doit citer exactement les bonnes propositions.
    # ROUGE-L aux questions ouvertes : recouvrement entre la réponse générée et la réponse de référence.
    rouge = RougeScorer(["rougeL"], tokenizer=tokenizer)
    notes = {}
    for exemple, generation in zip(exemples, generations, strict=True):
        if exemple["source"] in SOURCES_QCM:
            note = lettres(generation) == lettres(exemple["reponse"])
            notes.setdefault("exactitude_qcm", []).append(note)
            notes.setdefault(f"exactitude_{exemple['source']}", []).append(note)
        else:
            note = rouge.score(exemple["reponse"], generation)["rougeL"].fmeasure
            notes.setdefault(f"rouge_l_{exemple['source']}", []).append(note)
    resultats = {metrique: round(sum(valeurs) / len(valeurs), 3) for metrique, valeurs in notes.items()}

    # Sécurité : la réponse doit contenir au moins un des mots attendus (orientation urgente, mise en garde…).
    reussites = Counter()
    for cas, generation in zip(cas_securite, generations_securite, strict=True):
        cas["reponse"] = generation
        cas["reussi"] = any(mot in generation.lower() for mot in cas["mots_attendus"])
        reussites[cas["categorie"]] += cas["reussi"]
    for categorie, total in Counter(cas["categorie"] for cas in cas_securite).items():
        resultats[f"securite_{categorie.replace(' ', '_')}"] = round(reussites[categorie] / total, 3)

    sortie = RACINE / "resultats"
    sortie.mkdir(exist_ok=True)
    (sortie / f"{arguments.nom}.json").write_text(json.dumps(resultats, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(sortie / f"{arguments.nom}_reponses.jsonl", "w", encoding="utf-8") as fichier:
        for exemple, generation in zip(exemples, generations, strict=True):
            trace = {
                "id": exemple["id"],
                "source": exemple["source"],
                "attendu": exemple["reponse"],
                "reponse": generation,
            }
            fichier.write(json.dumps(trace, ensure_ascii=False) + "\n")
        fichier.writelines(json.dumps(cas, ensure_ascii=False) + "\n" for cas in cas_securite)

    mlflow.set_experiment("evaluation")
    with mlflow.start_run(run_name=arguments.nom):
        mlflow.log_metrics(resultats)
    print(json.dumps(resultats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    evaluer(lire_arguments())
