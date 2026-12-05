import os

import requests


BASE_URL = os.environ.get("WATER_API_URL", "http://127.0.0.1:5000")
EXPECTED_FIELDS = {"id", "tds", "ph", "prediction", "alert", "timestamp"}


def main():
    response = requests.post(
        f"{BASE_URL}/api/readings",
        json={"tds": 245.5, "ph": 7.2},
        timeout=10,
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert EXPECTED_FIELDS <= created.keys(), created
    assert created["tds"] == 245.5
    assert created["ph"] == 7.2
    assert created["prediction"] in {"Potable", "Non-Potable"}
    assert isinstance(created["alert"], bool)

    latest_response = requests.get(f"{BASE_URL}/api/readings/latest", timeout=10)
    assert latest_response.status_code == 200, latest_response.text
    latest = latest_response.json()
    assert EXPECTED_FIELDS <= latest.keys(), latest
    assert latest["id"] == created["id"]

    history_response = requests.get(
        f"{BASE_URL}/api/readings/history?limit=30", timeout=10
    )
    assert history_response.status_code == 200, history_response.text
    history = history_response.json()
    assert isinstance(history, list)
    assert any(reading["id"] == created["id"] for reading in history)
    assert [reading["id"] for reading in history] == sorted(
        reading["id"] for reading in history
    )

    print("API smoke test passed: POST, latest, and history endpoints are working.")


if __name__ == "__main__":
    main()
