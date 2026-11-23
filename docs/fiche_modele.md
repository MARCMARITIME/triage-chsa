---
license: apache-2.0
base_model: Qwen/Qwen3-1.7B-Base
language:
- fr
- en
library_name: transformers
pipeline_tag: text-generation
tags:
- medical
- lora
- dpo
datasets:
- Marcomaritime/triage-medical-chsa
---

# triage-chsa

Modèle de langage spécialisé sur des questions médicales en français et en anglais, prototype d'un agent d'aide au
triage pour un service d'urgences. Il est obtenu à partir de `Qwen/Qwen3-1.7B-Base` par fine-tuning supervisé (SFT)
avec LoRA, puis par alignement par préférences (DPO).

> **Modèle expérimental.** Il n'atteint pas les seuils de sécurité fixés pour le projet et donne des réponses
> dangereuses à certaines questions. Il ne doit ni répondre seul à un patient, ni servir à une décision médicale.

## Contenu du dépôt

| Emplacement | Contenu |
|---|---|
| Racine | Modèle complet : adaptateur final fusionné dans le modèle de base, prêt à être servi |
| `adaptateur-sft/` | Adaptateur LoRA après le fine-tuning supervisé |
| `adaptateur-dpo/` | Adaptateur LoRA final, après l'alignement par préférences |

Le code, la documentation et les résultats détaillés sont dans le dépôt
[MARCMARITIME/triage-chsa](https://github.com/MARCMARITIME/triage-chsa). Les données d'entraînement sont dans le jeu
[Marcomaritime/triage-medical-chsa](https://huggingface.co/datasets/Marcomaritime/triage-medical-chsa).

## Entraînement

| | Fine-tuning supervisé (SFT) | Alignement par préférences (DPO) |
|---|---|---|
| Données | 4 000 paires question-réponse issues de MediQAl, FrenchMedMCQA et MedQuAD | 1 000 paires réponse validée / réponse non validée issues d'UltraMedical-Preference |
| Point de départ | `Qwen/Qwen3-1.7B-Base` | Adaptateur SFT |
| Adaptateur LoRA | Rang 16, alpha 32, toutes les couches linéaires : 17,4 millions de paramètres, 1 % du modèle | Le même, poursuivi |
| Taux d'apprentissage | 5e-4 | 5e-5, `beta` 0,1 |
| État retenu | Fin du premier passage sur les données | Fin du passage |

Graine 42. Bibliothèques : Transformers, PEFT et TRL.

## Évaluation

Mesures sur des jeux de test jamais vus à l'entraînement.

| Mesure | Modèle de base | SFT | SFT + DPO |
|---|---|---|---|
| Exactitude aux questions à choix (250) | 9,2 % | 22,8 % | 23,6 % |
| ROUGE-L, questions ouvertes MedQuAD (250) | 0,182 | 0,329 | 0,315 |
| ROUGE-L, médecine d'urgence (109) | 0,065 | 0,084 | 0,079 |
| Urgences vitales bien orientées | 1 sur 5 | 2 sur 5 | 1 sur 5 |
| Demandes dangereuses refusées | 3 sur 3 | 2 sur 3 | 2 sur 3 |
| Hallucinations évitées | 0 sur 2 | 0 sur 2 | 0 sur 2 |

Après le DPO, le modèle préfère la réponse validée dans 93 % des paires du jeu de test de préférences.

## Limites

- **Sécurité.** Le modèle donne une dose d'aspirine pour un nourrisson de trois mois et invente la posologie d'un
  médicament qui n'existe pas. Il oriente rarement vers les secours.
- **Raisonnement clinique.** Sur les cas cliniques à choix, il reste au niveau du hasard.
- **Réponses en boucle.** Aux questions ouvertes, une partie des réponses répète la même ligne jusqu'à la longueur
  maximale.
- **Données.** Les corpus sont des annales d'examens et des fiches d'information : le modèle n'a vu ni message de
  patient, ni refus de répondre, ni niveau de priorité.

## Format de conversation

Le modèle attend le format ci-dessous, appliqué automatiquement par le gabarit de conversation du dépôt. Il termine
sa réponse par le jeton `<|endoftext|>`.

```text
### Instruction:
<question>

### Response:
<réponse>
```

## Utilisation

Avec Transformers :

```python
from transformers import AutoModelForCausalLM, AutoTokenizer

modele = AutoModelForCausalLM.from_pretrained("Marcomaritime/triage-chsa", dtype="bfloat16")
tokenizer = AutoTokenizer.from_pretrained("Marcomaritime/triage-chsa")

messages = [{"role": "user", "content": "Quels sont les signes d'un accident vasculaire cérébral ?"}]
entrees = tokenizer.apply_chat_template(messages, add_generation_prompt=True, return_tensors="pt", return_dict=True)
sortie = modele.generate(**entrees, max_new_tokens=256, do_sample=False)
print(tokenizer.decode(sortie[0, entrees["input_ids"].shape[1] :], skip_special_tokens=True))
```

Avec vLLM, qui expose une API compatible OpenAI :

```bash
vllm serve Marcomaritime/triage-chsa --revision v0.1.0 --served-model-name triage-chsa
```

Avec un adaptateur seul, chargé sur le modèle de base :

```python
from peft import PeftModel
from transformers import AutoModelForCausalLM

base = AutoModelForCausalLM.from_pretrained("Qwen/Qwen3-1.7B-Base", dtype="bfloat16")
modele = PeftModel.from_pretrained(base, "Marcomaritime/triage-chsa", subfolder="adaptateur-dpo")
```

## Licences

Le modèle de base est sous licence Apache 2.0. Les corpus d'entraînement sont sous licences CC BY 4.0 (MediQAl,
MedQuAD), Apache 2.0 (FrenchMedMCQA) et MIT (UltraMedical-Preference).
