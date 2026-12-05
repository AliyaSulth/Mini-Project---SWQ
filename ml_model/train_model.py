from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier


DATA_PATH = Path(__file__).with_name("water_potability.csv")
MODEL_PATH = Path(__file__).with_name("water_model.pkl")
FEATURE_COLUMNS = ["ph", "tds"]
TARGET_COLUMN = "Potability"
RANDOM_STATE = 42


def generate_synthetic_data(row_count=2000, random_state=RANDOM_STATE):
    """Create realistic water measurements with noisy labels near standard limits."""
    rng = np.random.default_rng(random_state)
    ph = np.clip(rng.normal(7.2, 1.05, row_count), 4.0, 10.5)
    tds = np.clip(rng.lognormal(np.log(360), 0.62, row_count), 30, 1800)

    potable = (ph >= 6.5) & (ph <= 8.5) & (tds <= 500)
    near_boundary = (
        (np.abs(ph - 6.5) <= 0.25)
        | (np.abs(ph - 8.5) <= 0.25)
        | (np.abs(tds - 500) <= 75)
    )
    boundary_noise = near_boundary & (rng.random(row_count) < 0.12)
    potable[boundary_noise] = ~potable[boundary_noise]

    return pd.DataFrame(
        {"ph": ph, "Solids": tds, "Potability": potable.astype(int)}
    )


def load_data():
    if DATA_PATH.exists():
        data = pd.read_csv(DATA_PATH)
    else:
        print(f"{DATA_PATH.name} not found; generating 2,000 synthetic rows.")
        data = generate_synthetic_data()

    data = data[["ph", "Solids", "Potability"]].rename(
        columns={"Solids": "tds"}
    )
    data[TARGET_COLUMN] = data[TARGET_COLUMN].astype(int)
    return data


def main():
    data = load_data()
    features = data[FEATURE_COLUMNS].to_numpy()
    target = data[TARGET_COLUMN]

    x_train, x_test, y_train, y_test = train_test_split(
        features,
        target,
        test_size=0.2,
        random_state=RANDOM_STATE,
        stratify=target,
    )

    classifiers = {
        "Decision Tree": DecisionTreeClassifier(max_depth=6, random_state=RANDOM_STATE),
        "Random Forest": RandomForestClassifier(
            n_estimators=100, max_depth=8, random_state=RANDOM_STATE
        ),
    }
    results = []
    candidates = {}

    for name, classifier in classifiers.items():
        model = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("classifier", classifier),
            ]
        )
        model.fit(x_train, y_train)
        predictions = model.predict(x_test)
        metrics = {
            "Model": name,
            "Accuracy": accuracy_score(y_test, predictions),
            "Precision": precision_score(y_test, predictions, zero_division=0),
            "Recall": recall_score(y_test, predictions, zero_division=0),
            "F1-Score": f1_score(y_test, predictions, zero_division=0),
        }
        results.append(metrics)
        candidates[name] = model

    comparison = pd.DataFrame(results).set_index("Model")
    print("\nModel Comparison (test set)")
    print(comparison.to_string(float_format=lambda value: f"{value:.4f}"))

    best_name = max(
        results,
        key=lambda result: (result["F1-Score"], result["Accuracy"]),
    )["Model"]
    joblib.dump(candidates[best_name], MODEL_PATH)
    print(f"\nBest model: {best_name} (selected by F1-Score, then Accuracy)")
    print(f"Saved model to {MODEL_PATH}")


if __name__ == "__main__":
    main()
