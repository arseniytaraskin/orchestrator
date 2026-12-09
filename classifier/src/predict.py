from pathlib import Path
from typing import Union

import joblib

DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "appeal_classifier.joblib"


def classify_appeal(
    text: str,
    model_path: Union[str, Path] = DEFAULT_MODEL_PATH,
) -> dict:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Текст обращения не может быть пустым.")

    model = joblib.load(model_path)

    prediction = model.predict([text.strip()])[0]
    probabilities = model.predict_proba([text.strip()])[0]
    classes = model.named_steps["classifier"].classes_

    proba = {
        cls: round(float(prob), 4)
        for cls, prob in zip(classes, probabilities)
    }
    confidence = max(proba.values())

    return {
        "text": text.strip(),
        "predicted_class": prediction,
        "confidence": confidence,
        "probabilities": proba,
    }


if __name__ == "__main__":
    result = classify_appeal(
        "Не отображается услуга в личном кабинете пользователя"
    )
    print(result)