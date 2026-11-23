"""Compare les trois stratégies de masquage de Presidio (replace, mask, redact) sur un exemple."""

from presidio_anonymizer.entities import OperatorConfig

from anonymisation import MASQUES, analyseur, anonymiseur

EXEMPLE = "Monsieur DURAND, 54 ans, est adressé aux urgences par le Dr. Martin (martin@chsa.fr, 01 44 55 66 77)."

STRATEGIES = {
    "replace": MASQUES,
    "mask": {"DEFAULT": OperatorConfig("mask", {"masking_char": "*", "chars_to_mask": 100, "from_end": False})},
    "redact": {"DEFAULT": OperatorConfig("redact")},
}


def comparer():
    """Affiche l'exemple d'origine puis son anonymisation par chacune des trois stratégies."""
    detections = analyseur.analyze(text=EXEMPLE, language="fr")
    print(f"{'original':8} : {EXEMPLE}")
    for nom, strategie in STRATEGIES.items():
        resultat = anonymiseur.anonymize(text=EXEMPLE, analyzer_results=detections, operators=strategie)
        print(f"{nom:8} : {resultat.text}")


if __name__ == "__main__":
    comparer()
