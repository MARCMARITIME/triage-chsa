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

Chaque construction est inscrite dans `donnees/journal_preparation.log`.

Documentation :

- [Sources, licences et règles de construction](donnees/README.md)
- [Schéma des données et des métadonnées](docs/schema_metadonnees.md)
- [Conformité RGPD et anonymisation](docs/rgpd.md)

## Tests

```bash
uv run pytest
```

Les tests vérifient la taille des jeux, l'équilibre entre les deux langues, l'absence de question commune à deux
jeux, la présence des métadonnées et l'absence de donnée personnelle détectable.

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| `preparation/` | Scripts de construction et d'anonymisation des jeux de données |
| `donnees/` | Jeux de données produits et journal de préparation |
| `docs/` | Schéma des métadonnées et conformité RGPD |
| `tests/` | Contrôles automatiques des jeux de données |
