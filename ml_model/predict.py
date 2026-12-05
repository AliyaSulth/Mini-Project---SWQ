from pathlib import Path

import joblib


MODEL_PATH = Path(__file__).with_name("water_model.pkl")
_model = joblib.load(MODEL_PATH)


def predict_potability(tds: float, ph: float) -> str:
    """Classify water using the model's [ph, tds] feature order."""
    prediction = _model.predict([[ph, tds]])[0]
    return "Potable" if int(prediction) == 1 else "Non-Potable"


if __name__ == "__main__":
    samples = [
        ("Tap water", 210, 7.2),
        ("Salty water", 950, 7.1),
        ("Acidic water", 180, 4.8),
    ]
    for name, tds, ph in samples:
        print(f"{name} (tds={tds}, ph={ph}): {predict_potability(tds, ph)}")
