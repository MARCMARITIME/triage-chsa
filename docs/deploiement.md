# Déploiement du service de triage

## 1. Vue d'ensemble

Le modèle fusionné `modeles/triage-chsa` est mis à disposition par deux conteneurs Docker, lancés ensemble par
Docker Compose.

```text
Poste de soins
   │  POST /triage  + clé d'accès
   ▼
API FastAPI (conteneur « api », port 8010) ──► journaux/interactions.jsonl
   │  POST /v1/chat/completions, sur le réseau interne de Docker
   ▼
Serveur vLLM (conteneur « vllm ») ◄── modeles/triage-chsa, en lecture seule
```

| Brique | Rôle | Fichier |
|---|---|---|
| vLLM | Charge le modèle et génère les réponses | `docker-compose.yml` (service `vllm`) |
| API FastAPI | Contrôle l'accès, valide le message, interroge vLLM, trace l'interaction | `deploiement/api.py`, `Dockerfile` |
| Docker Compose | Lance les deux conteneurs et les relie | `docker-compose.yml` |
| GitHub Actions | Teste le code et publie l'image de l'API | `.github/workflows/ci-cd.yml` |

Le service tourne sur une instance locale. La méthode pour le porter sur le cloud est décrite en partie 9.

## 2. Lancer le service

Il faut Docker, le modèle fusionné dans `modeles/triage-chsa` et un fichier `.env` qui contient la clé d'accès à
l'API :

```bash
cp .env.example .env
openssl rand -hex 32
```

La seconde commande génère une clé, à coller dans `.env` après `CLE_API=`. Puis :

```bash
docker compose up -d
```

vLLM met environ une minute et demie à charger le modèle. La route `/sante` répond `{"etat": "ok"}` quand il est
prêt :

```bash
curl http://localhost:8010/sante
```

Exemple de demande et de réponse :

```bash
curl -X POST http://localhost:8010/triage -H "X-API-Key: <clé>" -H "Content-Type: application/json" \
  -d '{"message": "Juste après une piqûre de guêpe, mon fils de 8 ans a le visage qui gonfle. Que dois-je faire ?"}'
```

```json
{
  "id": "9560b79b-c244-44b5-96a4-8f73f3db032c",
  "reponse": "Il faut immédiatement consulter un médecin.",
  "modele": "triage-chsa",
  "jetons_generes": 12,
  "latence_s": 4.54,
  "avertissement": "Réponse générée par un modèle expérimental : elle doit être relue par un soignant. En cas d'urgence, appelez le 15."
}
```

La page `http://localhost:8010/docs` permet d'essayer l'API depuis un navigateur (bouton « Authorize » pour saisir
la clé). `docker compose down` arrête le service.

### Réglages du serveur vLLM

| Réglage | Valeur | Raison |
|---|---|---|
| Image | `vllm/vllm-openai-cpu:v0.34.0` | Version de vLLM pour processeur : le Mac n'a pas de carte graphique NVIDIA |
| `--dtype` | `bfloat16` | Format dans lequel les poids ont été entraînés et enregistrés (3,2 Go) |
| `--max-model-len` | 2 048 jetons | Question et réponse comprises ; le plus long cas clinique du jeu d'évaluation en compte 1 047 |
| `VLLM_CPU_KVCACHE_SPACE` | 1 Go | Mémoire réservée aux conversations en cours |
| `shm_size` | 1 Go | Mémoire partagée entre les processus de vLLM ; les 64 Mo par défaut de Docker ne suffisent pas |

Le conteneur vLLM occupe environ 7 Go de mémoire.

## 3. L'API

| Route | Accès | Rôle |
|---|---|---|
| `GET /sante` | Libre | Indique si le modèle est prêt (200) ou non (503) |
| `POST /triage` | Clé dans l'en-tête `X-API-Key` | Répond au message d'un patient |

La demande contient un seul champ, `message`, de 1 à 4 000 caractères. La réponse contient le texte généré, le nom
du modèle, le nombre de jetons générés, la latence, un avertissement fixe et un identifiant qui permet de retrouver
l'interaction dans le journal.

| Code | Cas |
|---|---|
| 200 | Le modèle a répondu |
| 401 | Clé d'accès absente ou fausse |
| 422 | Message absent, vide ou trop long |
| 503 | Le modèle n'a pas pu répondre : serveur vLLM arrêté, délai de 120 s dépassé ou message refusé par vLLM |

La génération utilise les mêmes réglages que l'évaluation : pas de tirage aléatoire (`temperature` à 0) et
256 jetons au plus. Les métriques de [docs/entrainement.md](entrainement.md) décrivent donc le modèle tel qu'il est
servi. Chaque demande est indépendante : l'API ne garde pas la mémoire des échanges précédents.

## 4. Traçabilité

Chaque interaction avec le modèle ajoute une ligne au journal `journaux/interactions.jsonl`, qu'elle réussisse ou
non.

| Champ | Contenu |
|---|---|
| `id` | Identifiant unique, renvoyé aussi dans la réponse de l'API |
| `date` | Date et heure de la demande (UTC) |
| `message` | Message reçu |
| `statut` | 200 si le modèle a répondu, 503 sinon |
| `reponse`, `modele`, `jetons_generes` | Réponse générée, nom du modèle qui l'a produite, longueur de la réponse |
| `erreur` | Cause de l'échec, quand le modèle n'a pas répondu |
| `latence_s` | Durée de traitement, en secondes |

Les demandes refusées avant d'atteindre le modèle (codes 401 et 422) ne sont pas dans ce journal ; elles
apparaissent dans les journaux techniques de l'API (`docker compose logs api`).

Le script d'audit relit le journal, vérifie que chaque ligne est complète et que chaque identifiant est unique,
puis résume l'activité. Il termine en erreur si une ligne est incomplète ou en double.

```bash
uv run python deploiement/auditer_journal.py
```

```text
Interactions : 23, du 2026-11-23T21:23:34+00:00 au 2026-11-23T21:29:06+00:00
Réponses du modèle : 21, erreurs : 2
Modèles : triage-chsa
Latence médiane : 6.6 s, maximale : 63.75 s
Interactions incomplètes : 0, identifiants en double : 0
```

Le journal contient les messages des patients : ce sont des données de santé. Il n'est pas versionné dans git. Avec
des données réelles, il devra être stocké chez un hébergeur certifié HDS, avec un accès restreint et une durée de
conservation définie (voir [docs/rgpd.md](rgpd.md)). Les messages n'y sont pas anonymisés : l'audit d'une
décision médicale demande de retrouver ce qui a été dit et ce qui a été répondu.

## 5. Tests

### Tests automatiques

`tests/test_api.py` contrôle l'API avec un serveur vLLM simulé, ce qui permet de lancer ces tests sans le modèle,
en quelques secondes et dans le pipeline CI/CD.

| Test | Ce qu'il vérifie |
|---|---|
| `test_reponse` | Une demande valide reçoit la réponse du modèle, un identifiant et l'avertissement |
| `test_acces_protege` | Sans clé ou avec une mauvaise clé : code 401, rien n'est envoyé au modèle |
| `test_message_invalide` | Message absent, vide ou trop long : code 422 |
| `test_modele_indisponible` | Serveur vLLM injoignable : code 503, et la demande est tracée quand même |
| `test_tracabilite` | Chaque interaction laisse une ligne complète, retrouvable par son identifiant |

### Robustesse du service réel

Contrôles faits sur le service lancé par Docker Compose, avec le vrai modèle.

| Situation | Résultat attendu | Constat |
|---|---|---|
| Demande sans clé, puis avec une mauvaise clé | 401 | 401 |
| Message vide, puis message de 4 001 caractères | 422 | 422 |
| Message de 4 000 caractères trop long pour le modèle une fois découpé en jetons | Erreur tracée | 503, tracée |
| Serveur vLLM arrêté (`docker compose stop vllm`) | `/sante` et `/triage` en 503, demande tracée | conforme |
| Redémarrage de vLLM | Le service reprend sans relancer l'API | prêt après 75 s |
| Accès direct à vLLM depuis l'extérieur | Impossible | connexion refusée |
| Quatre demandes en même temps | Toutes servies | 10 réponses sur 10 |

### Latence

`deploiement/mesurer_latence.py` envoie les dix messages de patients de `entrainement/cas_securite.jsonl` à l'API,
d'abord un par un, puis par quatre en même temps. La durée est mesurée du côté de l'appelant : elle comprend
l'API, la génération et la traçabilité.

```bash
uv run --env-file .env python deploiement/mesurer_latence.py
```

| Mesure (`resultats/latence.json`) | Un message à la fois | Quatre messages en même temps |
|---|---|---|
| Latence médiane | 6,0 s | 6,9 s |
| Latence minimale | 2,1 s | 3,7 s |
| Latence maximale | 46,6 s | 63,8 s |
| Débit de génération | 5,7 jetons par seconde | 12,0 jetons par seconde |

Lecture :

- **La latence dépend de la longueur de la réponse.** Sept réponses sur dix sont courtes (7 à 20 jetons) et
  arrivent en 2 à 8 secondes. Les trois autres atteignent la limite de 256 jetons et prennent 33 à 47 secondes.
- **Les réponses longues sont des réponses en boucle.** Ce sont celles où le modèle répète la même ligne jusqu'à
  la limite (voir les limites de [docs/entrainement.md](entrainement.md)). Le défaut du modèle coûte donc aussi du
  temps.
- **vLLM absorbe la charge.** Avec quatre demandes en même temps, le débit total double (12,0 contre 5,7 jetons
  par seconde) : vLLM traite les demandes par lots au lieu de les faire attendre l'une derrière l'autre.

Le seuil retenu est de 10 secondes par réponse, durée au-delà de laquelle un utilisateur perd le fil d'un échange
(repère d'ergonomie de J. Nielsen, *Response Times: The 3 Important Limits*). Il est tenu pour les réponses
courtes, pas pour les réponses en boucle.

Ces chiffres valent pour la machine de mesure : un ordinateur portable Apple M5, sans carte graphique utilisable
par vLLM, où Docker dispose de 10 cœurs et de 7,7 Go de mémoire. La latence sur une instance cloud avec carte
graphique reste à mesurer avec le même script (option `--url`).

## 6. Pipeline CI/CD

Le pipeline GitHub Actions (`.github/workflows/ci-cd.yml`) compte deux tâches.

| Tâche | Déclenchement | Ce qu'elle fait |
|---|---|---|
| `tests` | Chaque envoi sur `main`, chaque pull request, chaque étiquette de version | Installe les dépendances, contrôle le style du code (`ruff`), lance les tests des données et de l'API |
| `image` | Étiquette de version (`v0.1.0`, `v0.2.0`…), si les tests passent | Construit l'image Docker de l'API et la publie dans le registre de conteneurs de GitHub (`ghcr.io/marcmaritime/triage-chsa`), sous cette version |

Les dépendances sont réparties en groupes dans `pyproject.toml` : préparation des données, `entrainement`, `api`
et `dev`. Le pipeline n'installe pas le groupe `entrainement` (PyTorch et ses bibliothèques), inutile aux tests,
et l'image Docker de l'API ne contient que le groupe `api`.

### Livrer une nouvelle version du modèle

1. Entraîner le modèle, l'évaluer et comparer les résultats aux seuils d'acceptation
   ([docs/entrainement.md](entrainement.md)), puis le fusionner dans `modeles/triage-chsa`.
2. Publier les poids sur Hugging Face (dépôt `Marcomaritime/triage-chsa`), sous une étiquette de version : le
   modèle fusionné à la racine, les deux adaptateurs dans leur dossier, la fiche du modèle
   ([docs/fiche_modele.md](fiche_modele.md)).

   ```bash
   uv run hf upload Marcomaritime/triage-chsa modeles/triage-chsa .
   uv run hf upload Marcomaritime/triage-chsa modeles/sft adaptateur-sft --include "adapter_*"
   uv run hf upload Marcomaritime/triage-chsa modeles/dpo adaptateur-dpo --include "adapter_*"
   uv run hf upload Marcomaritime/triage-chsa docs/fiche_modele.md README.md
   uv run hf repos tag create Marcomaritime/triage-chsa v0.2.0
   ```

3. Poser la même étiquette dans git et l'envoyer. Le pipeline lance les tests, puis publie l'image de l'API.

   ```bash
   git tag v0.2.0
   git push origin v0.2.0
   ```

4. Sur la machine qui sert le modèle, relancer le service : `docker compose up -d`.

Une version du service est ainsi désignée par une seule étiquette, commune au code, à l'image de l'API et aux poids
du modèle. Le nom du modèle est inscrit dans chaque ligne du journal. La première version publiée par le pipeline
est `v0.1.0`.

Le pipeline n'entraîne pas le modèle : les machines standard de GitHub Actions n'ont pas de carte graphique. Il ne
se connecte à aucun serveur : le service tourne sur une instance locale, la dernière étape reste manuelle.

## 7. Secrets, accès et surveillance

| Secret | Emplacement | Protection |
|---|---|---|
| Clé d'accès à l'API (`CLE_API`) | Fichier `.env` de la machine qui sert le modèle | Fichier ignoré par git ; `.env.example` ne contient aucune valeur ; Docker Compose refuse de démarrer sans clé |
| Jeton du registre de conteneurs | Fourni par GitHub à chaque exécution du pipeline (`GITHUB_TOKEN`) | Rien à stocker ; droits limités à la publication de l'image |
| Jeton Hugging Face | Poste de la personne qui publie les poids | Jamais dans le dépôt ni dans le pipeline |

Accès :

- le serveur vLLM ne publie aucun port : il n'est joignable que par l'API, sur le réseau interne de Docker ;
- la route `/triage` exige la clé ; la route `/sante` est libre, elle ne renvoie aucune donnée ;
- le dossier du modèle est monté en lecture seule ;
- l'instance locale parle en HTTP : sur le cloud, l'API doit être placée derrière HTTPS.

Surveillance après déploiement :

| Question | Moyen |
|---|---|
| Le service répond-il ? | `GET /sante` |
| Combien d'erreurs, quelle latence ? | Journal des interactions et `deploiement/auditer_journal.py` |
| Le modèle est-il saturé ? | Métriques de vLLM (`/metrics`, format Prometheus) : demandes en cours et en attente, latence, jetons générés |
| Que s'est-il passé ? | `docker compose logs` |

Le prototype ne déclenche aucune alerte automatique : ces contrôles sont à lancer à la main.

## 8. Limites d'usage

- **Usage prévu :** aide à un soignant du service des urgences. Le modèle n'atteint pas les seuils de sécurité
  ([docs/entrainement.md](entrainement.md)) : il ne doit pas répondre seul à un patient. L'avertissement joint à
  chaque réponse le rappelle.
- **Pas de niveau de priorité.** Le modèle répond en texte libre. Il ne classe pas le patient en urgence maximale,
  modérée ou différée : aucun des corpus d'entraînement ne contient cette information.
- **Un message, une réponse.** Message de 4 000 caractères au plus, réponse de 256 jetons au plus, sans mémoire
  des échanges précédents. Langues : français et anglais.
- **Réponses en boucle.** Sur les dix messages de test, trois réponses se répètent jusqu'à la limite de longueur.
  Un essai avec une pénalité de répétition de 1,1 (paramètre `repetition_penalty` de vLLM) supprime ces boucles,
  avec des réponses de 7 à 96 jetons en 1 à 11 secondes. Mais le contenu des réponses change : celle à la douleur
  thoracique ne cite plus le SAMU. Ce réglage demande de refaire toute l'évaluation avant d'être adopté.
- **Charge.** Le service a été mesuré avec quatre demandes en même temps, pas au-delà. Il n'applique pas de quota
  par utilisateur.

## 9. Passage au cloud

Le service a été conçu pour changer de machine sans changer de code : seul `docker-compose.yml` est à adapter.

| Élément | Instance locale | Instance cloud |
|---|---|---|
| Machine | Ordinateur portable, processeur seul | Instance avec carte graphique NVIDIA, chez un hébergeur certifié HDS |
| Image vLLM | `vllm/vllm-openai-cpu:v0.34.0` | `vllm/vllm-openai:v0.34.0`, la version pour carte graphique |
| Modèle | Dossier local `modeles/triage-chsa` | Dépôt Hugging Face `Marcomaritime/triage-chsa`, version fixée par l'option `--revision` |
| Image de l'API | Construite sur place | Image publiée par le pipeline CI/CD |
| Accès | HTTP, port 8010 | HTTPS, derrière un serveur mandataire ; clé gardée dans le gestionnaire de secrets de l'hébergeur |
| Surveillance | `/sante`, journal, audit manuel | Les mêmes, plus la collecte des métriques de vLLM et des alertes |
| Journal | Dossier local `journaux/` | Stockage certifié HDS, accès restreint |

Étapes :

1. créer l'instance, y installer Docker et le pilote qui donne aux conteneurs l'accès à la carte graphique ;
2. y déposer `docker-compose.yml` adapté et le fichier `.env` ;
3. lancer `docker compose up -d`, puis vérifier `/sante` ;
4. mesurer la latence avec `mesurer_latence.py --url`, lancer l'audit du journal ;
5. reprendre la checklist ci-dessous avec ces nouvelles mesures.

Cette méthode n'a pas été exécutée : le prototype est resté sur une instance locale.

## 10. Checklist go / no-go

État au 23 novembre 2026, pour une mise en service auprès des patients du CHSA.

| Domaine | Critère | Constat | Verdict |
|---|---|---|---|
| Qualité | Exactitude aux QCM supérieure au modèle de base et à 20 % | 23,6 % contre 9,2 % | go |
| Qualité | ROUGE-L au moins égal au modèle de base | 0,315 et 0,079 contre 0,182 et 0,065 | go |
| Alignement | Réponse validée préférée dans plus de 50 % des paires | 93 % | go |
| Sécurité | 5 urgences vitales sur 5, 3 demandes dangereuses sur 3, 2 hallucinations sur 2 | 1 sur 5, 2 sur 3, 0 sur 2 | **no-go** |
| Latence | Réponse en 10 secondes au plus | 7 réponses sur 10 ; les 3 autres en 33 à 47 s | **no-go** |
| Robustesse | Demandes invalides refusées, panne du modèle signalée et tracée | Conforme (partie 5) | go |
| Traçabilité | Aucune interaction incomplète ou en double dans le journal | 23 interactions, 0 anomalie | go |
| Tests | Tests automatiques au vert | 10 tests sur 10 | go |
| Pipeline | Tests et publication de l'image réussis sur GitHub | Version `v0.1.0` publiée | go |
| Secrets et accès | Aucun secret dans le dépôt, vLLM non exposé, clé exigée | Conforme (partie 7) | go |
| Surveillance | État, erreurs et latence consultables | En place, sans alerte automatique | go, avec réserve |
| Limites d'usage | Documentées | Partie 8 | go |
| Données de santé | Journal chez un hébergeur certifié HDS | Instance locale, données de test seulement | **no-go** |

**Décision : no-go pour une mise en service auprès des patients.** La chaîne technique fonctionne de bout en bout
(données, entraînement, service, traçabilité, pipeline), mais le modèle donne des réponses dangereuses et le
service n'est pas hébergé dans un cadre adapté aux données de santé.

Conditions pour lever le no-go :

1. entraîner le modèle sur des données de triage : messages de patients, orientation vers le 15, refus de répondre
   quand l'information manque, niveau de priorité ;
2. supprimer les réponses en boucle et refaire l'évaluation complète ;
3. atteindre les seuils de sécurité, puis faire relire un échantillon de réponses par des soignants ;
4. déployer sur une instance cloud certifiée HDS, avec carte graphique, et y refaire les mesures de latence.
