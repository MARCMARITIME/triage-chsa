# Conformité RGPD des données

## 1. Nature des données

Le jeu de données est construit à partir de quatre corpus publics. Aucune donnée de patient du CHSA n'est utilisée.

| Source | Contenu | Risque de donnée personnelle |
|---|---|---|
| MediQAl, FrenchMedMCQA | Annales d'examens de médecine et de pharmacie | Patients fictifs désignés par une civilité et une initiale ou un nom (« Mme B. », « Monsieur DURAND ») |
| MedQuAD | Fiches d'information des instituts de santé américains | Coordonnées d'organismes publics (e-mails, numéros d'appel) |
| UltraMedical-Preference | Questions médicales et réponses de modèles de langage | Aucune donnée personnelle trouvée dans les paires retenues |

Une donnée de santé rattachée à une personne identifiable est une donnée sensible (RGPD, article 9). Le procédé
ci-dessous retire ce qui permettrait ce rattachement. Il est appliqué à tous les textes avant leur enregistrement,
y compris aux corpus déjà publics, parce qu'il devra l'être tel quel aux données réelles du CHSA.

## 2. Principes appliqués

- **Minimisation** (article 5) : seuls les champs utiles à l'entraînement sont conservés. Les réponses d'origine
  des forums de patients et les commentaires d'annotation d'UltraMedical-Preference ne sont pas repris.
- **Protection dès la conception** (article 25) : l'anonymisation fait partie des scripts de construction, qui
  n'enregistrent les exemples qu'une fois anonymisés.
- **Traçabilité** (article 5, responsabilité) : chaque construction est inscrite dans
  `donnees/journal_preparation.log` (graine, filtres, nombre d'exemples par source, nombre de masquages). Le journal
  ne contient que des décomptes, jamais la valeur masquée.
- **Licences** : l'origine et la licence de chaque source sont documentées dans `donnees/README.md`.

## 3. Procédé d'anonymisation

L'anonymisation utilise Presidio (`preparation/anonymisation.py`) :

1. le moteur d'analyse (`AnalyzerEngine`) détecte les données personnelles ;
2. le moteur d'anonymisation (`AnonymizerEngine`) les remplace par une balise.

| Donnée | Balise | Détection |
|---|---|---|
| Personne | `<PERSONNE>` | Motif « civilité + nom » ; modèles linguistiques `fr_core_news_md` et `en_core_web_md` confirmés par le contexte |
| Adresse e-mail | `<EMAIL>` | Reconnaisseur d'e-mails de Presidio |
| Numéro de téléphone | `<TELEPHONE>` | Reconnaisseur de téléphones de Presidio, formats français et américains |

Presidio attribue un score de confiance à chaque détection. Une détection est masquée quand son score atteint le
seuil de 0,4.

| Détection | Score | Masquée |
|---|---|---|
| E-mail | 1,0 | oui |
| Civilité suivie d'un nom (« Mme B. », « Dr. Martin ») | 0,85 | oui |
| Personne vue par le modèle linguistique, accompagnée du mot « âgé(e) » (« Amina, âgée de 7 mois ») | 0,2 + 0,35 = 0,55 | oui |
| Numéro de téléphone | 0,4 | oui |
| Personne vue par le modèle linguistique seul | 0,2 | non |

### Pourquoi le modèle linguistique seul ne suffit pas

Les modèles `fr_core_news_md` et `en_core_web_md` sont entraînés sur des textes généraux. Sur du texte médical, ils
prennent pour des noms de personnes les maladies qui portent le nom d'un médecin (Parkinson, Cushing, Babinski), des
termes techniques (Méningite, Hémoglobine) et des noms de bactéries (Haemophilus). Sur les 5 000 paires du jeu SFT,
le modèle seul signale 5 992 personnes que rien ne confirme. Les masquer détruirait le contenu médical des
questions et des réponses.

Le modèle n'est donc cru que lorsqu'un indice de contexte confirme qu'il s'agit d'un patient. Le motif « civilité +
nom » complète le modèle, qui ne reconnaît pas toujours une simple initiale (« Monsieur B. »).

## 4. Stratégie de masquage

Les trois stratégies de Presidio ont été comparées (`preparation/comparer_masquages.py`) :

| Stratégie | Résultat |
|---|---|
| Texte d'origine | Monsieur DURAND, 54 ans, est adressé aux urgences par le Dr. Martin (martin@chsa.fr, 01 44 55 66 77). |
| `replace` | `<PERSONNE>`, 54 ans, est adressé aux urgences par le `<PERSONNE>` (`<EMAIL>`, `<TELEPHONE>`). |
| `mask` | `***************`, 54 ans, est adressé aux urgences par le `**********` (`**************`, `**************`). |
| `redact` | , 54 ans, est adressé aux urgences par le  (, ). |

La stratégie retenue est `replace` : la phrase reste lisible et la balise indique au modèle ce qui se trouvait à cet
endroit. `mask` laisse deviner la longueur du nom et `redact` produit des phrases incorrectes, que le modèle
apprendrait à imiter.

## 5. Contrôle de la qualité du masquage

| Jeu | Exemples | Personnes | E-mails | Téléphones | Exemples modifiés |
|---|---|---|---|---|---|
| SFT | 5 000 | 327 | 3 | 9 | 265 |
| Évaluation clinique | 109 | 99 | 0 | 0 | 57 |
| DPO | 1 200 | 0 | 0 | 1 | 1 |

Ces chiffres proviennent du journal de préparation.

- **Rien de détectable ne subsiste** : le test `test_aucune_donnee_personnelle_detectee` repasse l'anonymisation
  sur tous les fichiers produits et vérifie qu'elle ne trouve plus rien à masquer.
- **Ce qui est masqué est bien une donnée personnelle** : la liste des valeurs masquées a été relue pendant la
  mise au point. Elle ne contient que des désignations de patients ou de médecins et des coordonnées d'organismes.
  Aucun terme médical n'est masqué.

### Limites connues

- Un prénom répété plus loin dans le même cas, sans civilité ni âge, n'est pas masqué : « Marion B., âgée de
  10 mois » est masqué, « Marion a une rhinorrhée » ne l'est pas. Sept occurrences ont été relevées dans le jeu SFT
  (prénoms Denise, Jacqueline, Marion et Nicolas). Ce sont des prénoms seuls de patients fictifs : ils ne permettent
  d'identifier personne.
- En anglais, un nom sans civilité n'est pas masqué. Aucun cas n'a été trouvé dans les paires retenues.
- Un faux positif est connu : dans une question du jeu DPO, la ligne de total d'un tableau (« 500 800 1300 ») est
  prise pour un numéro de téléphone.
- Les dates, les âges et les lieux ne sont pas masqués : ils portent une information clinique (âge du patient,
  séjour en zone tropicale).

## 6. Passage aux données réelles du CHSA

Le procédé est une base technique. Avant d'utiliser des dossiers de patients réels, il faudra :

- mener une analyse d'impact relative à la protection des données (article 35), le traitement portant sur des
  données de santé ;
- faire valider le procédé par le délégué à la protection des données et inscrire le traitement au registre
  (article 30) ;
- ajouter les identifiants propres à l'hôpital (numéro de dossier, numéro de sécurité sociale, date de naissance,
  adresse) et revoir le choix de conserver dates et lieux ;
- faire relire un échantillon par un professionnel et mesurer le taux de données oubliées ;
- héberger les données chez un hébergeur certifié « hébergeur de données de santé » (HDS).
