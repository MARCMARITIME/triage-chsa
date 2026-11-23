"""Fusionne un adaptateur LoRA dans le modèle de base et enregistre le modèle complet, prêt à être servi."""

import argparse
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

RACINE = Path(__file__).resolve().parent.parent
MODELE_DE_BASE = "Qwen/Qwen3-1.7B-Base"


def lire_arguments():
    """Lit le dossier de l'adaptateur à fusionner et le dossier du modèle complet à produire."""
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--adaptateur", default="modeles/dpo", help="dossier de l'adaptateur LoRA final")
    arguments.add_argument("--sortie", default="modeles/triage-chsa", help="dossier du modèle complet")
    return arguments.parse_args()


def fusionner(arguments):
    """Ajoute les poids de l'adaptateur à ceux du modèle de base, puis enregistre le modèle et son tokenizer."""
    adaptateur = RACINE / arguments.adaptateur
    sortie = RACINE / arguments.sortie
    modele = AutoModelForCausalLM.from_pretrained(MODELE_DE_BASE, dtype=torch.bfloat16)
    modele = PeftModel.from_pretrained(modele, adaptateur).merge_and_unload()
    modele.save_pretrained(sortie)
    AutoTokenizer.from_pretrained(adaptateur).save_pretrained(sortie)


if __name__ == "__main__":
    fusionner(lire_arguments())
