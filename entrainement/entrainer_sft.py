"""Fine-tuning supervisé (SFT) de Qwen3-1.7B-Base avec LoRA sur les paires instruction-réponse."""

import argparse
from pathlib import Path

import mlflow
import torch
from datasets import load_dataset
from peft import LoraConfig
from transformers import AutoModelForCausalLM, AutoTokenizer
from trl import SFTConfig, SFTTrainer

RACINE = Path(__file__).resolve().parent.parent
MODELE_DE_BASE = "Qwen/Qwen3-1.7B-Base"
GABARIT = Path(__file__).resolve().parent / "gabarit_conversation.jinja"
GRAINE = 42


def lire_arguments():
    """Lit les hyperparamètres donnés en ligne de commande."""
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--nom", default="sft", help="nom de l'entraînement (dossier de sortie et suivi MLflow)")
    arguments.add_argument("--exemples", type=int, help="nombre d'exemples d'entraînement (tous par défaut)")
    arguments.add_argument("--epoques", type=float, default=2, help="nombre de passages sur les données")
    arguments.add_argument("--taux-apprentissage", type=float, default=5e-4)
    arguments.add_argument("--rang", type=int, default=16, help="rang des matrices LoRA")
    arguments.add_argument("--reprendre", action="store_true", help="reprend au dernier checkpoint enregistré")
    return arguments.parse_args()


def en_conversation(exemple):
    """Met une paire au format attendu par TRL : la question de l'utilisateur, puis la réponse de l'assistant."""
    return {
        "prompt": [{"role": "user", "content": exemple["instruction"]}],
        "completion": [{"role": "assistant", "content": exemple["reponse"]}],
    }


def charger_jeux(nombre_exemples):
    """Charge les jeux d'entraînement et de validation, mis au format conversation."""
    jeux = load_dataset(str(RACINE / "donnees"), "sft")
    jeux = jeux.map(en_conversation, remove_columns=jeux["train"].column_names)
    entrainement = jeux["train"]
    if nombre_exemples:
        entrainement = entrainement.select(range(nombre_exemples))
    return entrainement, jeux["validation"]


def entrainer(arguments):
    """Entraîne un adaptateur LoRA, garde le meilleur checkpoint et l'enregistre dans modeles/<nom>."""
    sortie = RACINE / "modeles" / arguments.nom
    entrainement, validation = charger_jeux(arguments.exemples)
    modele = AutoModelForCausalLM.from_pretrained(MODELE_DE_BASE, dtype=torch.bfloat16)
    tokenizer = AutoTokenizer.from_pretrained(MODELE_DE_BASE)

    lora = LoraConfig(
        r=arguments.rang,
        lora_alpha=2 * arguments.rang,
        lora_dropout=0.05,
        target_modules="all-linear",
        task_type="CAUSAL_LM",
    )
    configuration = SFTConfig(
        output_dir=str(sortie),
        # Format de conversation en texte clair : la réponse se termine par le jeton de fin du modèle, <|endoftext|>
        chat_template_path=str(GABARIT),
        max_length=640,
        # Optimisation : 2 exemples par passe, poids mis à jour toutes les 8 passes (16 exemples)
        num_train_epochs=arguments.epoques,
        learning_rate=arguments.taux_apprentissage,
        per_device_train_batch_size=2,
        gradient_accumulation_steps=8,
        # Économie de mémoire (gradient checkpointing) : les calculs intermédiaires sont refaits au lieu d'être gardés
        activation_checkpointing=True,
        # Validation et checkpoints toutes les 50 mises à jour ; le meilleur checkpoint est rechargé à la fin
        eval_strategy="steps",
        eval_steps=50,
        per_device_eval_batch_size=2,
        save_strategy="steps",
        save_steps=50,
        save_total_limit=2,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        # Suivi et reproductibilité
        logging_steps=10,
        report_to="mlflow",
        run_name=arguments.nom,
        seed=GRAINE,
    )
    entraineur = SFTTrainer(
        model=modele,
        args=configuration,
        train_dataset=entrainement,
        eval_dataset=validation,
        processing_class=tokenizer,
        peft_config=lora,
    )

    mlflow.set_experiment("sft")
    with mlflow.start_run(run_name=arguments.nom):
        mlflow.log_params({"rang_lora": arguments.rang, "exemples_entrainement": len(entrainement)})
        entraineur.train(resume_from_checkpoint=arguments.reprendre)
        entraineur.evaluate()
        entraineur.save_model(str(sortie))


if __name__ == "__main__":
    entrainer(lire_arguments())
