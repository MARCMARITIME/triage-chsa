# Schéma des données et des métadonnées

Tous les jeux de données sont au format JSONL : un exemple par ligne, encodé en UTF-8.

## Champs de contenu

| Jeu | Champ | Contenu |
|---|---|---|
| `sft`, `evaluation_clinique` | `instruction` | Question posée au modèle, précédée du cas clinique quand il y en a un |
| `sft`, `evaluation_clinique` | `reponse` | Réponse attendue |
| `dpo` | `prompt` | Question posée au modèle |
| `dpo` | `chosen` | Réponse validée |
| `dpo` | `rejected` | Réponse non validée |

Les noms `prompt`, `chosen` et `rejected` sont ceux du format standard des jeux de préférences.

## Métadonnées

Chaque exemple, quel que soit le jeu, porte les sept champs suivants.

| Champ | Type | Contenu |
|---|---|---|
| `id` | texte | Source et identifiant d'origine, par exemple `MediQAl-QCU-7543` : permet de retrouver l'exemple dans sa source |
| `langue` | `fr` ou `en` | Langue de l'exemple |
| `source` | texte | Corpus d'origine : `MediQAl-QCU`, `MediQAl-QCM`, `MediQAl-QO`, `FrenchMedMCQA`, `MedQuAD`, `UltraMedical-Preference` |
| `niveau_confiance` | `élevé` ou `moyen` | Fiabilité de la réponse de référence (règle ci-dessous) |
| `symptomes` | liste de textes, ou vide | Symptômes du patient, par exemple `["douleur thoracique", "dyspnée"]` |
| `antecedents` | liste de textes, ou vide | Antécédents médicaux, par exemple `["BPCO", "diabète de type 2"]` |
| `constantes` | objet, ou vide | Constantes vitales : `frequence_cardiaque` (battements/min), `pression_arterielle` (mmHg), `frequence_respiratoire` (cycles/min), `saturation_oxygene` (%), `temperature` (°C) |

### Niveau de confiance

| Valeur | Règle | Sources concernées |
|---|---|---|
| `élevé` | Réponse rédigée ou relue par des professionnels de santé | MediQAl et FrenchMedMCQA (annales d'examens corrigées), MedQuAD (fiches des instituts de santé américains), jeu de test d'UltraMedical-Preference (préférences relues par des experts) |
| `moyen` | Réponse notée automatiquement, sans relecture humaine | Jeux d'entraînement et de validation d'UltraMedical-Preference (préférences notées par GPT-4) |

### Symptômes, antécédents et constantes

Ces trois champs décrivent le patient sous une forme structurée. Les quatre corpus publics utilisés ne les
fournissent pas : quand un cas clinique existe, il est rédigé en texte libre dans l'instruction. Les champs sont
donc présents dans chaque exemple mais vides (`null`). Ils sont destinés aux données de triage du CHSA, où ces
informations sont saisies séparément.

## Exemple

```json
{
  "id": "FrenchMedMCQA-74f1159254f1...",
  "instruction": "Une anémie macrocytaire arégénérative peut révéler :\nA. Une maladie de Vaquez\nB. Un syndrome myélodysplasique\nC. Un syndrome inflammatoire chronique\nD. Une carence en cuivre\nE. Une incompatibilité transfusionnelle\nIndiquez la bonne réponse.",
  "reponse": "B. Un syndrome myélodysplasique",
  "langue": "fr",
  "source": "FrenchMedMCQA",
  "niveau_confiance": "élevé",
  "symptomes": null,
  "antecedents": null,
  "constantes": null
}
```
