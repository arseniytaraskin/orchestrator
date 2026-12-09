import json

import joblib
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)

from config import METRICS_PATH, MODEL_PATH, TEST_PATH
from data_utils import load_dataset


def evaluate() -> None:
    df = load_dataset(TEST_PATH)
    model = joblib.load(MODEL_PATH)

    y_true = df["label"]
    y_pred = model.predict(df["text"])

    metrics = {
        "accuracy": accuracy_score(y_true, y_pred),
        "macro_f1": f1_score(y_true, y_pred, average="macro"),
        "weighted_f1": f1_score(y_true, y_pred, average="weighted"),
        "classification_report": classification_report(
            y_true,
            y_pred,
            output_dict=True,
            zero_division=0,
        ),
        "confusion_matrix": confusion_matrix(
            y_true,
            y_pred,
            labels=model.named_steps["classifier"].classes_,
        ).tolist(),
        "labels": model.named_steps["classifier"].classes_.tolist(),
    }

    METRICS_PATH.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Accuracy: {metrics['accuracy']:.3f}")
    print(f"Macro F1: {metrics['macro_f1']:.3f}")
    print(f"Weighted F1: {metrics['weighted_f1']:.3f}")


if __name__ == "__main__":
    evaluate()