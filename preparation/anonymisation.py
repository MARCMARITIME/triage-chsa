"""Anonymisation des textes avec Presidio : détection puis masquage des données personnelles."""

import re
from collections import Counter

from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerRegistry
from presidio_analyzer.context_aware_enhancers import LemmaContextAwareEnhancer
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_analyzer.predefined_recognizers import EmailRecognizer, PhoneRecognizer, SpacyRecognizer
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig

from commun import journal

LANGUES = ["fr", "en"]
MODELES = [
    {"lang_code": "fr", "model_name": "fr_core_news_md"},
    {"lang_code": "en", "model_name": "en_core_web_md"},
]

# Score minimal pour qu'une détection soit masquée. C'est le score que Presidio donne à un numéro de téléphone.
SEUIL = 0.4
# Score d'une personne détectée par le modèle linguistique seul. Il est volontairement sous le seuil :
# sur du texte médical, le modèle prend très souvent un terme médical pour un nom de personne.
SCORE_MODELE = 0.2
# Mot qui signale un patient. Placé à côté d'une personne détectée par le modèle (« Amina, âgée de 7 mois »),
# il augmente son score de 0,35 : la détection dépasse alors le seuil. Presidio compare les lemmes, donc « âgé »
# vaut aussi pour « âgée » et « âgés ».
MOTS_PATIENT = ["âgé"]
# Motif qui reconnaît à coup sûr une civilité suivie d'un nom ou d'une initiale (« Mme B. », « Monsieur DURAND »),
# et le prénom qui suit quand il précède une virgule (« Monsieur B. Abderrahmane, 29 ans »).
CIVILITES = r"Monsieur|Madame|Mademoiselle|monsieur|madame|mademoiselle|M\.|Mme|Mlle|Melle|Mr|Mrs|Ms|Miss|Dr"
NOM = r"[A-ZÀ-Ý][\w.…'’-]*"
MOTIF_CIVILITE_NOM = Pattern(name="civilité suivie d'un nom", regex=rf"\b(?:{CIVILITES})\.? {NOM}(?: {NOM}(?=,))?", score=0.85)

MASQUES = {
    "PERSON": OperatorConfig("replace", {"new_value": "<PERSONNE>"}),
    "EMAIL_ADDRESS": OperatorConfig("replace", {"new_value": "<EMAIL>"}),
    "PHONE_NUMBER": OperatorConfig("replace", {"new_value": "<TELEPHONE>"}),
}

moteur_nlp = NlpEngineProvider(nlp_configuration={
    "nlp_engine_name": "spacy",
    "models": MODELES,
    "ner_model_configuration": {"default_score": SCORE_MODELE},
}).create_engine()

registre = RecognizerRegistry(supported_languages=LANGUES)
for langue in LANGUES:
    registre.add_recognizer(SpacyRecognizer(supported_language=langue, supported_entities=["PERSON"], context=MOTS_PATIENT))
    registre.add_recognizer(PatternRecognizer(
        supported_entity="PERSON",
        supported_language=langue,
        patterns=[MOTIF_CIVILITE_NOM],
        global_regex_flags=re.MULTILINE,  # sans IGNORECASE : le nom doit commencer par une majuscule
    ))
    registre.add_recognizer(EmailRecognizer(supported_language=langue))
    # Numéros français et américains, au format strict pour ne pas masquer une valeur biologique (« 3/100 000 »).
    registre.add_recognizer(PhoneRecognizer(supported_language=langue, supported_regions=["FR", "US"], leniency=2))

analyseur = AnalyzerEngine(
    nlp_engine=moteur_nlp,
    registry=registre,
    supported_languages=LANGUES,
    context_aware_enhancer=LemmaContextAwareEnhancer(
        context_prefix_count=2, context_suffix_count=2, context_matching_mode="whole_word"
    ),
)
anonymiseur = AnonymizerEngine()


def anonymiser(texte, langue):
    """Remplace chaque donnée personnelle détectée par une balise.

    Renvoie le texte anonymisé, les types des données masquées et le nombre de détections écartées
    parce que leur score est sous le seuil.
    """
    detections = analyseur.analyze(text=texte, language=langue)
    retenues = [detection for detection in detections if detection.score >= SEUIL]
    resultat = anonymiseur.anonymize(text=texte, analyzer_results=retenues, operators=MASQUES)
    return resultat.text, [masquage.entity_type for masquage in resultat.items], len(detections) - len(retenues)


def anonymiser_exemples(exemples, champs):
    """Anonymise les champs de texte d'une liste d'exemples et inscrit le décompte des masquages au journal."""
    masquages = Counter()
    ecartees = 0
    for exemple in exemples:
        for champ in champs:
            exemple[champ], types_masques, nombre_ecartees = anonymiser(exemple[champ], exemple["langue"])
            masquages.update(types_masques)
            ecartees += nombre_ecartees
    journal.info(
        "Anonymisation de %d exemples : masquages %s, %d détections sous le seuil écartées",
        len(exemples), dict(masquages), ecartees,
    )
