"""Contrôles de l'API de triage : accès, robustesse et traçabilité, avec un serveur vLLM simulé."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

import api

CLE = "cle-de-test"
EN_TETE = {"X-API-Key": CLE}
MESSAGE = {"message": "J'ai mal à la tête depuis ce matin."}


def faux_vllm(url, json, timeout):
    """Imite la réponse du serveur vLLM à une demande de génération."""
    generation = {
        "model": "triage-chsa",
        "choices": [{"message": {"role": "assistant", "content": "Réponse simulée."}}],
        "usage": {"completion_tokens": 4},
    }
    return httpx.Response(200, json=generation, request=httpx.Request("POST", url))


def vllm_arrete(url, json, timeout):
    """Imite un serveur vLLM injoignable."""
    raise httpx.ConnectError("connexion refusée")


@pytest.fixture
def client(monkeypatch, tmp_path):
    """Client de l'API, avec une clé de test, un journal temporaire et un serveur vLLM simulé."""
    monkeypatch.setenv("CLE_API", CLE)
    monkeypatch.setattr(api, "JOURNAL", tmp_path / "interactions.jsonl")
    monkeypatch.setattr(httpx, "post", faux_vllm)
    return TestClient(api.app)


def lire_journal():
    """Renvoie la liste des interactions inscrites dans le journal."""
    if not api.JOURNAL.exists():
        return []
    return [json.loads(ligne) for ligne in api.JOURNAL.read_text(encoding="utf-8").splitlines()]


def test_reponse(client):
    """Une demande valide reçoit la réponse du modèle, son identifiant et l'avertissement."""
    reponse = client.post("/triage", json=MESSAGE, headers=EN_TETE)
    assert reponse.status_code == 200
    assert reponse.json()["reponse"] == "Réponse simulée."
    assert reponse.json()["avertissement"] == api.AVERTISSEMENT


def test_acces_protege(client):
    """Sans clé d'accès ou avec une mauvaise clé, la demande est refusée et rien n'est envoyé au modèle."""
    assert client.post("/triage", json=MESSAGE).status_code == 401
    assert client.post("/triage", json=MESSAGE, headers={"X-API-Key": "mauvaise-cle"}).status_code == 401
    assert lire_journal() == []


def test_message_invalide(client):
    """Un message absent, vide ou trop long est refusé avant d'atteindre le modèle."""
    for demande in ({}, {"message": ""}, {"message": "a" * (api.CARACTERES_MAX + 1)}):
        assert client.post("/triage", json=demande, headers=EN_TETE).status_code == 422
    assert lire_journal() == []


def test_modele_indisponible(client, monkeypatch):
    """Si le serveur vLLM ne répond pas, l'API renvoie une erreur 503 et trace quand même la demande."""
    monkeypatch.setattr(httpx, "post", vllm_arrete)
    assert client.post("/triage", json=MESSAGE, headers=EN_TETE).status_code == 503
    assert [(trace["statut"], trace["message"]) for trace in lire_journal()] == [(503, MESSAGE["message"])]


def test_tracabilite(client):
    """Chaque interaction laisse une ligne complète dans le journal, retrouvable par son identifiant."""
    identifiants = [client.post("/triage", json=MESSAGE, headers=EN_TETE).json()["id"] for _ in range(3)]
    traces = lire_journal()
    assert [trace["id"] for trace in traces] == identifiants
    assert len(set(identifiants)) == 3
    for trace in traces:
        assert set(trace) == {"id", "date", "message", "statut", "reponse", "modele", "jetons_generes", "latence_s"}
