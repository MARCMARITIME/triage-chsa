---
language:
- fr
- en
license:
- cc-by-4.0
- apache-2.0
- mit
task_categories:
- question-answering
- text-generation
tags:
- medical
pretty_name: Corpus médical bilingue pour le triage (SFT et DPO)
configs:
- config_name: sft
  data_files:
  - split: train
    path: sft/train.jsonl
  - split: validation
    path: sft/validation.jsonl
  - split: test
    path: sft/test.jsonl
- config_name: dpo
  data_files:
  - split: train
    path: dpo/train.jsonl
  - split: validation
    path: dpo/validation.jsonl
  - split: test
    path: dpo/test.jsonl
- config_name: evaluation_clinique
  data_files:
  - split: test
    path: evaluation_clinique/test.jsonl
---

# Corpus médical bilingue pour le triage (SFT et DPO)

Corpus médical en français et en anglais, nettoyé et anonymisé, préparé pour spécialiser un modèle de langage sur
le triage médical : un jeu pour le fine-tuning supervisé (SFT), un jeu de préférences pour l'alignement (DPO) et un
jeu d'évaluation clinique séparé.

## Contenu

| Jeu | Usage | Entraînement | Validation | Test |
|---|---|---|---|---|
| `sft` | Paires instruction-réponse | 4 000 | 500 | 500 |
| `dpo` | Paires réponse validée / réponse non validée | 1 000 | 100 | 100 |
| `evaluation_clinique` | Questions ouvertes de médecine d'urgence | | | 109 |

Le jeu `sft` compte 5 000 paires, dont 2 500 en français et 2 500 en anglais.

| Source | Langue | Type de question | Entraînement | Validation | Test |
|---|---|---|---|---|---|
| MediQAl-QCU | français | Choix unique | 700 | 125 | 125 |
| MediQAl-QCM | français | Choix multiple | 300 | 75 | 75 |
| MediQAl-QO | français | Question ouverte | 600 | | |
| FrenchMedMCQA | français | Choix unique | 400 | 50 | 50 |
| MedQuAD | anglais | Question ouverte | 2 000 | 250 | 250 |

Le jeu `dpo` est en anglais et provient d'UltraMedical-Preference.

## Sources et licences

| Source | Dépôt Hugging Face | Origine | Licence |
|---|---|---|---|
| MediQAl | `ANR-MALADES/MediQAl` | Examens nationaux de médecine français | CC BY 4.0 |
| FrenchMedMCQA | `nthngdy/frenchmedmcqa` | Examens du diplôme de spécialisation en pharmacie (Labrak et al., 2022) | Apache 2.0 |
| MedQuAD | `keivalya/MedQuad-MedicalQnADataset` | Sites des instituts de santé américains (Ben Abacha et Demner-Fushman, 2019) | CC BY 4.0 |
| UltraMedical-Preference | `TsinghuaC3I/UltraMedical-Preference` | Réponses de modèles de langage classées par préférence | MIT |

Les dépôts de FrenchMedMCQA et de MedQuAD utilisés ici sont des copies qui n'indiquent pas de licence : la licence
citée est celle de la publication d'origine. Chaque exemple garde la licence de sa source.

## Construction

| Étape | Règle |
|---|---|
| Nettoyage | Espaces en trop et lignes vides supprimés |
| Longueur | Paire SFT de 1 500 caractères au plus ; question DPO et sa plus longue réponse de 2 500 caractères au plus |
| Qualité des préférences | Réponse validée notée au moins 4 sur 5, avec au moins 2 points d'écart sur la réponse non validée |
| Tirage | Aléatoire, graine 42 |
| Séparation des jeux | Un cas clinique ou une question ne figure que dans un seul jeu |
| Anonymisation | Noms de personnes, adresses e-mail et numéros de téléphone remplacés par `<PERSONNE>`, `<EMAIL>`, `<TELEPHONE>` |

Les jeux de test sont construits en premier, puis la validation, puis l'entraînement : un cas clinique déjà utilisé
n'est jamais repris. Les découpages d'origine de MediQAl ne suffisent pas à garantir cette séparation, car un même
cas clinique y figure à la fois en entraînement et en test.

Les 109 questions de médecine d'urgence de MediQAl forment le jeu d'évaluation clinique. Aucune question de cette
spécialité n'est utilisée pour l'entraînement.

Le fichier `journal_preparation.log` retrace la construction : graine, filtres, nombre d'exemples par source et
nombre de masquages.

## Champs

Chaque exemple porte un identifiant, sa langue et cinq métadonnées : `source`, `niveau_confiance`, `symptomes`,
`antecedents`, `constantes`.

| Jeu | Champs de contenu |
|---|---|
| `sft`, `evaluation_clinique` | `instruction`, `reponse` |
| `dpo` | `prompt`, `chosen`, `rejected` |

## Limites

- Les réponses aux questions à choix sont courtes : la ou les propositions exactes, sans explication.
- Le jeu `dpo` est uniquement en anglais, et ses préférences d'entraînement sont notées par GPT-4, sans relecture
  humaine.
- Les champs `symptomes`, `antecedents` et `constantes` sont vides : les sources ne les fournissent pas sous forme
  structurée.
- Ce corpus sert à l'entraînement d'un prototype. Il ne constitue pas un référentiel médical.
