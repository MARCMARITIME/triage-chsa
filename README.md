# Agent de triage médical — CHSA

Prototype d'un agent d'aide au triage pour le service des urgences du Centre Hospitalier Saint-Aurélien. Le modèle
de langage `Qwen/Qwen3-1.7B-Base` est spécialisé sur un corpus médical en français et en anglais par fine-tuning
supervisé (SFT) avec LoRA, puis aligné par préférences (DPO).

## Installation

Le projet utilise [uv](https://docs.astral.sh/uv/) et Python 3.12.

```bash
uv sync
```

## Préparation des données

Trois scripts construisent les jeux de données à partir de quatre corpus publics (MediQAl, FrenchMedMCQA, MedQuAD,
UltraMedical-Preference). Chacun nettoie les textes, sélectionne les exemples, les anonymise avec Presidio et les
enregistre au format JSONL dans `donnees/`.

```bash
uv run python preparation/construire_sft.py
uv run python preparation/construire_dpo.py
uv run python preparation/construire_evaluation_clinique.py
```

| Jeu | Contenu | Entraînement | Validation | Test |
|---|---|---|---|---|
| `donnees/sft` | Paires instruction-réponse, moitié en français, moitié en anglais | 4 000 | 500 | 500 |
| `donnees/dpo` | Paires réponse validée / réponse non validée | 1 000 | 100 | 100 |
| `donnees/evaluation_clinique` | Questions ouvertes de médecine d'urgence | | | 109 |

Chaque construction est inscrite dans `donnees/journal_preparation.log`. Le jeu de données est publié sur Hugging
Face : [Marcomaritime/triage-medical-chsa](https://huggingface.co/datasets/Marcomaritime/triage-medical-chsa).

Documentation :

- [Sources, licences et règles de construction](donnees/README.md)
- [Schéma des données et des métadonnées](docs/schema_metadonnees.md)
- [Conformité RGPD et anonymisation](docs/rgpd.md)

## Entraînement

L'entraînement se fait en deux temps, à partir du modèle `Qwen/Qwen3-1.7B-Base` :

1. le fine-tuning supervisé (SFT) apprend au modèle à répondre aux questions médicales, avec un adaptateur LoRA ;
2. l'alignement par préférences (DPO) poursuit l'entraînement de cet adaptateur pour qu'il préfère les réponses
   validées aux réponses non validées.

```bash
uv run python entrainement/entrainer_sft.py --nom sft
uv run python entrainement/entrainer_dpo.py --nom dpo --adaptateur-sft modeles/sft
uv run python entrainement/fusionner.py --adaptateur modeles/dpo --sortie modeles/triage-chsa
```

Chaque script accepte `--help`. L'option `--exemples` limite le nombre d'exemples pour un essai rapide et
`--reprendre` repart du dernier checkpoint. Les adaptateurs et leurs checkpoints sont enregistrés dans `modeles/`.

Le modèle fusionné et les deux adaptateurs sont publiés sur Hugging Face :
[Marcomaritime/triage-chsa](https://huggingface.co/Marcomaritime/triage-chsa).

Les hyperparamètres, la graine et les courbes de chaque entraînement sont suivis avec MLflow :

```bash
uv run mlflow ui --port 5001
```

## Évaluation

```bash
uv run python entrainement/evaluer.py --nom base
uv run python entrainement/evaluer.py --nom sft --adaptateur modeles/sft
uv run python entrainement/evaluer.py --nom dpo --adaptateur modeles/dpo
```

Le script mesure l'exactitude aux questions à choix, le recouvrement ROUGE-L aux questions ouvertes et dix cas de
sécurité. Les métriques et les réponses générées sont enregistrées dans `resultats/`.

La méthode, les seuils d'acceptation et les résultats sont décrits dans [docs/entrainement.md](docs/entrainement.md).

## Déploiement

Le modèle fusionné est servi par [vLLM](https://docs.vllm.ai/). Une API FastAPI contrôle l'accès, lui transmet les
messages et trace chaque interaction. Docker Compose lance les deux conteneurs.

Le service lit le modèle dans `modeles/triage-chsa`. Sans refaire l'entraînement, ce dossier se télécharge depuis
Hugging Face (3,5 Go) :

```bash
uv run hf download Marcomaritime/triage-chsa --revision v0.1.0 --exclude "adaptateur-*" --local-dir modeles/triage-chsa
```

```bash
cp .env.example .env
docker compose up -d
```

La clé d'accès `CLE_API` est à renseigner dans `.env` avant le lancement. L'API répond sur le port 8010 dès que le
modèle est chargé, après une minute et demie environ :

```bash
curl http://localhost:8010/sante
curl -X POST http://localhost:8010/triage -H "X-API-Key: <clé>" -H "Content-Type: application/json" \
  -d '{"message": "Mon père a une douleur qui serre dans la poitrine depuis 30 minutes. Que dois-je faire ?"}'
```

Deux scripts contrôlent le service en fonctionnement : le premier mesure sa latence, le second audite le journal des
interactions.

```bash
uv run --env-file .env python deploiement/mesurer_latence.py
uv run python deploiement/auditer_journal.py
```

L'architecture, les tests, le pipeline CI/CD, la méthode de passage au cloud et la checklist go / no-go sont décrits
dans [docs/deploiement.md](docs/deploiement.md).

La synthèse du projet, la décision go / no-go et la feuille de route sont réunies dans le
[rapport technique](docs/rapport_technique.pdf).

## Tests

```bash
uv run pytest
```

Les tests des données vérifient la taille des jeux, l'équilibre entre les deux langues, l'absence de question
commune à deux jeux, la présence des métadonnées et l'absence de donnée personnelle détectable. Les tests de l'API
vérifient la protection par clé, le refus des messages invalides, le comportement quand le modèle est indisponible
et la traçabilité de chaque interaction.

Le pipeline GitHub Actions (`.github/workflows/ci-cd.yml`) lance ces tests à chaque envoi de code et publie l'image
de l'API à chaque étiquette de version.

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| `preparation/` | Scripts de construction et d'anonymisation des jeux de données |
| `donnees/` | Jeux de données produits et journal de préparation |
| `entrainement/` | Scripts de fine-tuning (SFT), d'alignement (DPO), d'évaluation et de fusion |
| `resultats/` | Métriques et réponses générées lors des évaluations |
| `deploiement/` | API de triage, mesure de latence et audit du journal des interactions |
| `docs/` | Schéma des métadonnées, conformité RGPD, entraînement et évaluation, fiche du modèle, déploiement, rapport technique |
| `tests/` | Contrôles automatiques des jeux de données et de l'API |
