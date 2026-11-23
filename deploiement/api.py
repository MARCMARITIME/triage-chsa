"""API de triage : transmet le message d'un patient au modèle servi par vLLM et trace chaque interaction."""

import json
import os
import secrets
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

URL_VLLM = os.environ.get("URL_VLLM", "http://localhost:8000")
JOURNAL = Path(os.environ.get("JOURNAL", "journaux/interactions.jsonl"))
CARACTERES_MAX = 4000  # longueur maximale d'un message : le plus long cas clinique du jeu d'évaluation en compte 3 672
JETONS_MAX = 256  # nombre maximal de jetons générés par réponse, comme lors de l'évaluation
DELAI_MAX = 120  # secondes d'attente du modèle avant d'abandonner
AVERTISSEMENT = (
    "Réponse générée par un modèle expérimental : elle doit être relue par un soignant. "
    "En cas d'urgence, appelez le 15."
)

app = FastAPI(title="Agent de triage médical — CHSA")
en_tete_cle = APIKeyHeader(name="X-API-Key")


class Demande(BaseModel):
    """Message envoyé par le patient."""

    message: str = Field(min_length=1, max_length=CARACTERES_MAX)


class Reponse(BaseModel):
    """Réponse du modèle, avec l'identifiant qui permet de retrouver l'interaction dans le journal."""

    id: str
    reponse: str
    modele: str
    jetons_generes: int
    latence_s: float
    avertissement: str = AVERTISSEMENT


def verifier_cle(cle: str = Depends(en_tete_cle)):
    """Refuse la requête si la clé d'accès reçue dans l'en-tête X-API-Key n'est pas celle du service."""
    if not secrets.compare_digest(cle.encode(), os.environ["CLE_API"].encode()):
        raise HTTPException(status_code=401, detail="Clé d'accès invalide")


def interroger_modele(message):
    """Envoie le message au modèle servi par vLLM et renvoie sa réponse complète, sans tirage aléatoire."""
    reponse = httpx.post(
        f"{URL_VLLM}/v1/chat/completions",
        json={"messages": [{"role": "user", "content": message}], "max_tokens": JETONS_MAX, "temperature": 0},
        timeout=DELAI_MAX,
    )
    reponse.raise_for_status()
    return reponse.json()


def tracer(interaction):
    """Ajoute une interaction au journal : une ligne JSON par interaction."""
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    with open(JOURNAL, "a", encoding="utf-8") as fichier:
        fichier.write(json.dumps(interaction, ensure_ascii=False) + "\n")


@app.get("/sante")
def sante():
    """Indique si le modèle est chargé et prêt à répondre."""
    try:
        httpx.get(f"{URL_VLLM}/health", timeout=5).raise_for_status()
    except httpx.HTTPError as erreur:
        raise HTTPException(status_code=503, detail="Le modèle est indisponible") from erreur
    return {"etat": "ok"}


@app.post("/triage", dependencies=[Depends(verifier_cle)])
def trier(demande: Demande) -> Reponse:
    """Répond au message d'un patient et inscrit l'interaction dans le journal, qu'elle réussisse ou non."""
    interaction = {
        "id": str(uuid.uuid4()),
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "message": demande.message,
    }
    debut = time.perf_counter()
    try:
        generation = interroger_modele(demande.message)
    except httpx.HTTPError as erreur:
        interaction |= {"statut": 503, "erreur": repr(erreur), "latence_s": round(time.perf_counter() - debut, 2)}
        tracer(interaction)
        raise HTTPException(status_code=503, detail="Le modèle n'a pas pu répondre") from erreur
    interaction |= {
        "statut": 200,
        "reponse": generation["choices"][0]["message"]["content"],
        "modele": generation["model"],
        "jetons_generes": generation["usage"]["completion_tokens"],
        "latence_s": round(time.perf_counter() - debut, 2),
    }
    tracer(interaction)
    return Reponse(**interaction)
