"""Alignement par préférences (DPO) du modèle issu du SFT, sur les paires réponse validée / non validée."""

import argparse
from pathlib import Path

import mlflow
import torch
from datasets import load_dataset
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from trl import DPOConfig, DPOTrainer

RACINE = Path(__file__).resolve().parent.parent
MODELE_DE_BASE = "Qwen/Qwen3-1.7B-Base"
GRAINE = 42


def lire_arguments():
    """Lit les hyperparamètres donnés en ligne de commande."""
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--nom", default="dpo", help="nom de l'entraînement (dossier de sortie et suivi MLflow)")
    arguments.add_argument("--adaptateur-sft", default="modeles/sft", help="dossier de l'adaptateur LoRA issu du SFT")
    arguments.add_argument("--exemples", type=int, help="nombre de paires d'entraînement (toutes par défaut)")
    arguments.add_argument("--epoques", type=float, default=1, help="nombre de passages sur les données")
    arguments.add_argument("--taux-apprentissage", type=float, default=5e-5)
    arguments.add_argument("--beta", type=float, default=0.1, help="force du rappel vers le modèle de référence")
    arguments.add_argument("--reprendre", action="store_true", help="reprend au dernier checkpoint enregistré")
    return arguments.parse_args()


def en_conversation(exemple):
    """Met une paire au format attendu par TRL : la question, la réponse validée et la réponse non validée."""
    return {
        "prompt": [{"role": "user", "content": exemple["prompt"]}],
        "chosen": [{"role": "assistant", "content": exemple["chosen"]}],
        "rejected": [{"role": "assistant", "content": exemple["rejected"]}],
    }


def charger_jeux(nombre_exemples):
    """Charge les jeux d'entraînement, de validation et de test, mis au format conversation."""
    jeux = load_dataset(str(RACINE / "donnees"), "dpo")
    jeux = jeux.map(en_conversation, remove_columns=jeux["train"].column_names)
    entrainement = jeux["train"]
    if nombre_exemples:
        entrainement = entrainement.select(range(nombre_exemples))
    return entrainement, jeux["validation"], jeux["test"]


def entrainer(arguments):
    """Poursuit l'entraînement de l'adaptateur SFT avec la perte DPO et l'enregistre dans modeles/<nom>."""
    sortie = RACINE / "modeles" / arguments.nom
    adaptateur_sft = RACINE / arguments.adaptateur_sft
    entrainement, validation, test = charger_jeux(arguments.exemples)
    modele = AutoModelForCausalLM.from_pretrained(MODELE_DE_BASE, dtype=torch.bfloat16)
    # Le modèle de référence de DPO est une copie figée de cet adaptateur, créée par le DPOTrainer.
    modele = PeftModel.from_pretrained(modele, adaptateur_sft, is_trainable=True)
    tokenizer = AutoTokenizer.from_pretrained(adaptateur_sft)

    configuration = DPOConfig(
        output_dir=str(sortie),
        beta=arguments.beta,
        max_length=768,
        # Optimisation : 1 paire par passe, poids mis à jour toutes les 16 passes
        num_train_epochs=arguments.epoques,
        learning_rate=arguments.taux_apprentissage,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=16,
        # Économie de mémoire (gradient checkpointing) : les calculs intermédiaires sont refaits au lieu d'être gardés
        activation_checkpointing=True,
        # Validation et checkpoints toutes les 20 mises à jour ; le meilleur checkpoint est rechargé à la fin
        eval_strategy="steps",
        eval_steps=20,
        per_device_eval_batch_size=1,
        save_strategy="steps",
        save_steps=20,
        save_total_limit=2,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        # Suivi et reproductibilité
        logging_steps=5,
        report_to="mlflow",
        run_name=arguments.nom,
        seed=GRAINE,
    )
    entraineur = DPOTrainer(
        model=modele,
        args=configuration,
        train_dataset=entrainement,
        eval_dataset=validation,
        processing_class=tokenizer,
    )

    mlflow.set_experiment("dpo")
    with mlflow.start_run(run_name=arguments.nom):
        mlflow.log_params({"paires_entrainement": len(entrainement), "adaptateur_sft": arguments.adaptateur_sft})
        entraineur.train(resume_from_checkpoint=arguments.reprendre)
        # Mesure finale sur le jeu de test : part des paires où le modèle préfère la réponse validée, et écart moyen
        mesures = entraineur.evaluate(test)
        mlflow.log_metrics(
            {
                "test_exactitude_preferences": mesures["eval_rewards/accuracies"],
                "test_marge_preferences": mesures["eval_rewards/margins"],
            }
        )
        entraineur.save_model(str(sortie))


if __name__ == "__main__":
    entrainer(lire_arguments())
