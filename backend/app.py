import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
from flask import Flask, jsonify, request
from flask_cors import CORS


BACKEND_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BACKEND_DIR / "water_quality.db"
MODEL_PATH = BACKEND_DIR.parent / "ml_model" / "water_model.pkl"


def init_db():
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tds REAL NOT NULL,
                ph REAL NOT NULL,
                prediction TEXT NOT NULL,
                alert BOOLEAN NOT NULL,
                timestamp TEXT NOT NULL
            )
            """
        )


def load_model():
    if MODEL_PATH.is_file():
        return joblib.load(MODEL_PATH)
    return None


def predict_potability(model, ph, tds):
    if model is None:
        return "Potable" if 6.5 <= ph <= 8.5 and tds <= 500 else "Non-Potable"

    result = model.predict(np.array([[ph, tds]], dtype=float))[0]
    if hasattr(result, "item"):
        result = result.item()

    if isinstance(result, str):
        normalized = result.strip().lower().replace("_", "-")
        if normalized == "potable":
            return "Potable"
        if normalized in {"non-potable", "nonpotable"}:
            return "Non-Potable"
    elif isinstance(result, (bool, int, float)) and result in (0, 1):
        return "Potable" if result == 1 else "Non-Potable"

    raise ValueError(f"Unsupported model prediction label: {result!r}")


def serialize_reading(row):
    return {
        "id": row["id"],
        "tds": row["tds"],
        "ph": row["ph"],
        "prediction": row["prediction"],
        "alert": bool(row["alert"]),
        "timestamp": row["timestamp"],
    }


def create_app():
    app = Flask(__name__)
    CORS(app)
    app.config["WATER_MODEL"] = load_model()
    init_db()

    @app.post("/api/readings")
    def create_reading():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be a JSON object"}), 400

        values = {}
        for field in ("tds", "ph"):
            value = payload.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return jsonify({"error": f"{field} must be a number"}), 400
            value = float(value)
            if not math.isfinite(value):
                return jsonify({"error": f"{field} must be finite"}), 400
            values[field] = value

        if values["tds"] < 0:
            return jsonify({"error": "tds must be greater than or equal to 0"}), 400
        if not 0 <= values["ph"] <= 14:
            return jsonify({"error": "ph must be between 0 and 14"}), 400

        try:
            prediction = predict_potability(
                app.config["WATER_MODEL"], values["ph"], values["tds"]
            )
        except ValueError as error:
            app.logger.exception("Unable to interpret water model prediction")
            return jsonify({"error": str(error)}), 500

        alert = prediction == "Non-Potable"
        timestamp = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(DATABASE_PATH) as connection:
            connection.row_factory = sqlite3.Row
            cursor = connection.execute(
                """
                INSERT INTO readings (tds, ph, prediction, alert, timestamp)
                VALUES (?, ?, ?, ?, ?)
                """,
                (values["tds"], values["ph"], prediction, alert, timestamp),
            )
            row = connection.execute(
                "SELECT * FROM readings WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()

        return jsonify(serialize_reading(row)), 201

    @app.get("/api/readings/latest")
    def get_latest_reading():
        with sqlite3.connect(DATABASE_PATH) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT * FROM readings ORDER BY id DESC LIMIT 1"
            ).fetchone()

        if row is None:
            return jsonify({"error": "No readings found"}), 404
        return jsonify(serialize_reading(row))

    @app.get("/api/readings/history")
    def get_reading_history():
        raw_limit = request.args.get("limit", "30")
        try:
            limit = int(raw_limit)
        except ValueError:
            return jsonify({"error": "limit must be an integer between 1 and 1000"}), 400
        if not 1 <= limit <= 1000:
            return jsonify({"error": "limit must be an integer between 1 and 1000"}), 400

        with sqlite3.connect(DATABASE_PATH) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT * FROM (
                    SELECT * FROM readings ORDER BY id DESC LIMIT ?
                ) ORDER BY id ASC
                """,
                (limit,),
            ).fetchall()

        return jsonify([serialize_reading(row) for row in rows])

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
