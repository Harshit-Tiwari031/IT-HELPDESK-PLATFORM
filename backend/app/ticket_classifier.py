"""Local ticket-category inference using the fixed, packaged model artifact."""

from functools import lru_cache
from pathlib import Path
from typing import Protocol


CATEGORY_LABELS = frozenset(
    {
        "Active Directory",
        "Computer-Services",
        "EOL",
        "Fileservice",
        "O365",
        "Software",
        "Support general",
    }
)
MODEL_PATH = Path(__file__).resolve().parent.parent / "it_helpdesk_svm_model.joblib"


class TicketClassifierUnavailable(RuntimeError):
    """Raised when the fixed classifier artifact cannot be used safely."""


class TextClassifier(Protocol):
    def predict(self, values: list[str]) -> object: ...


@lru_cache(maxsize=1)
def _load_model() -> TextClassifier:
    # The path is fixed in application code; requests cannot select an artifact.
    if not MODEL_PATH.is_file() or MODEL_PATH.stat().st_size == 0:
        raise TicketClassifierUnavailable("The ticket classifier artifact is missing or empty.")

    try:
        import joblib

        model = joblib.load(MODEL_PATH)
    except Exception:
        # Pickle-based model formats can fail for corrupt artifacts or incompatible
        # dependency versions. Keep provider/path details out of API responses.
        raise TicketClassifierUnavailable("The ticket classifier could not be loaded.") from None

    if not callable(getattr(model, "predict", None)):
        raise TicketClassifierUnavailable("The ticket classifier artifact is invalid.")
    return model


def predict_ticket_category(description: str) -> str:
    """Predict one category without logging or retaining ticket text."""
    try:
        prediction = _load_model().predict([description])
        category = str(prediction[0])
    except TicketClassifierUnavailable:
        raise
    except Exception:
        raise TicketClassifierUnavailable("Ticket classification failed.") from None

    if category not in CATEGORY_LABELS:
        raise TicketClassifierUnavailable("The model returned an unsupported category.")
    return category
