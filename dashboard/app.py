import math
import time
from datetime import datetime, timedelta

import pandas as pd
import requests
import streamlit as st


API_BASE_URL = "http://10.104.52.11:5000"
HISTORY_LIMIT = 30
REQUEST_TIMEOUT_SECONDS = 4

st.set_page_config(
    page_title="Smart Water Quality Monitoring",
    page_icon="W",
    layout="wide",
)

st.markdown(
    """
    <style>
    :root {
        --ink: #19333a;
        --muted: #62777b;
        --line: #dce8e5;
        --surface: #ffffff;
        --canvas: #f3f8f6;
        --teal: #087f75;
        --green: #2f7c53;
        --red: #b33232;
    }
    .stApp { background: var(--canvas); color: var(--ink); }
    [data-testid="stHeader"] { background: rgba(243, 248, 246, 0.88); }
    .block-container { max-width: 1440px; padding-top: 2rem; padding-bottom: 3rem; }
    h1, h2, h3 { color: var(--ink); letter-spacing: 0; }
    h1 { font-size: 2rem; font-weight: 720; line-height: 1.15; }
    h2 { font-size: 1.2rem; font-weight: 680; }
    [data-testid="stMetric"] {
        background: var(--surface);
        border: 1px solid var(--line);
        border-radius: 7px;
        padding: 1.1rem 1.25rem;
        min-height: 142px;
    }
    [data-testid="stMetricLabel"] { color: var(--muted); font-weight: 600; }
    [data-testid="stMetricValue"] { color: var(--ink); }
    [data-testid="stMetricDelta"] { font-size: 0.85rem; }
    .connection-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        border: 1px solid var(--line);
        border-radius: 99px;
        background: var(--surface);
        color: var(--ink);
        font-size: 0.88rem;
        font-weight: 650;
        padding: 0.45rem 0.8rem;
        white-space: nowrap;
    }
    .connection-dot { width: 0.55rem; height: 0.55rem; border-radius: 50%; display: inline-block; }
    .connected-dot { background: #238653; }
    .offline-dot { background: #c23e3e; }
    .section-kicker {
        color: var(--muted);
        font-size: 0.76rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        margin: 0.4rem 0 0.65rem;
    }
    div[data-testid="stAlert"] { border-radius: 6px; }
    </style>
    """,
    unsafe_allow_html=True,
)


def make_mock_readings():
    now = datetime.now().replace(microsecond=0)
    readings = []
    for offset in range(29, -1, -1):
        minutes_ago = offset * 3
        tds = 286 + 20 * math.sin(offset / 3.7) + 8 * math.cos(offset / 2.8)
        ph = 7.2 + 0.24 * math.sin(offset / 5.2) + 0.08 * math.cos(offset / 2.4)
        readings.append(
            {
                "id": 30 - offset,
                "tds": round(tds, 1),
                "ph": round(ph, 2),
                "prediction": "Potable",
                "alert": False,
                "timestamp": (now - timedelta(minutes=minutes_ago)).isoformat(
                    timespec="seconds"
                ),
            }
        )
    return readings


def fetch_readings():
    try:
        latest_response = requests.get(
            f"{API_BASE_URL}/api/readings/latest",
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        latest_response.raise_for_status()
        latest = latest_response.json()

        history_response = requests.get(
            f"{API_BASE_URL}/api/readings/history",
            params={"limit": HISTORY_LIMIT},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        history_response.raise_for_status()
        history = history_response.json()

        if not isinstance(latest, dict) or not latest or not isinstance(history, list) or not history:
            return None, None, "The backend has no readings yet. Showing sample data."
        return latest, history, None
    except (requests.RequestException, ValueError):
        return None, None, "Backend unavailable. Showing sample data until the API reconnects."


def display_timestamp(value):
    try:
        return pd.to_datetime(value).strftime("%b %d, %Y · %H:%M:%S")
    except (TypeError, ValueError):
        return str(value) if value else "Timestamp unavailable"


latest, history, fallback_message = fetch_readings()
connected = fallback_message is None
if not connected:
    history = make_mock_readings()
    latest = history[-1]

latest_tds = float(latest.get("tds", 0))
latest_ph = float(latest.get("ph", 0))
prediction = str(latest.get("prediction", "Non-Potable"))
alert = bool(latest.get("alert", False))
last_updated = display_timestamp(latest.get("timestamp"))

title_col, status_col, refresh_col = st.columns([6.2, 1.5, 1.7], vertical_alignment="center")
with title_col:
    st.title("Smart Water Quality Monitoring System")
with status_col:
    status_text = "Connected" if connected else "Offline"
    dot_class = "connected-dot" if connected else "offline-dot"
    st.markdown(
        f'<span class="connection-badge"><span class="connection-dot {dot_class}"></span>{status_text}</span>',
        unsafe_allow_html=True,
    )
with refresh_col:
    auto_refresh = st.toggle("Auto-refresh", value=False)

if fallback_message:
    st.warning(fallback_message)

if alert or prediction == "Non-Potable":
    st.error(
        "Water parameters have breached safe thresholds. Do not treat this water as potable until it has been checked."
    )
else:
    st.success("Water quality is within the reported potable status.")

st.markdown('<div class="section-kicker">Current readings</div>', unsafe_allow_html=True)
tds_col, ph_col, status_metric_col = st.columns(3)
with tds_col:
    st.metric("TDS Level", f"{latest_tds:,.1f} ppm")
    st.caption("Safe: < 500 ppm")
with ph_col:
    st.metric("pH Level", f"{latest_ph:.2f}")
    st.caption("Safe: 6.5–8.5")
with status_metric_col:
    st.metric("Water Potability Status", prediction)
    st.caption(f"Last updated: {last_updated}")

chart_data = pd.DataFrame(history)
if "timestamp" not in chart_data.columns:
    chart_data["timestamp"] = range(len(chart_data))
chart_data["timestamp"] = chart_data["timestamp"].map(display_timestamp)
for column in ("tds", "ph"):
    if column not in chart_data.columns:
        chart_data[column] = pd.NA
    chart_data[column] = pd.to_numeric(chart_data[column], errors="coerce")

st.markdown('<div class="section-kicker">Live parameter trends</div>', unsafe_allow_html=True)
tds_chart_col, ph_chart_col = st.columns(2)
with tds_chart_col:
    st.subheader("TDS over time")
    st.line_chart(chart_data.set_index("timestamp")[["tds"]], y_label="TDS (ppm)", height=300)
with ph_chart_col:
    st.subheader("pH over time")
    st.line_chart(chart_data.set_index("timestamp")[["ph"]], y_label="pH", height=300)

with st.expander("Recent Sensor Logs", expanded=False):
    log_columns = [column for column in ("timestamp", "tds", "ph", "prediction") if column in chart_data]
    logs = chart_data[log_columns].tail(10).iloc[::-1].copy()
    logs["timestamp"] = logs["timestamp"].astype(str)
    logs = logs.rename(
        columns={
            "timestamp": "Timestamp",
            "tds": "TDS (ppm)",
            "ph": "pH",
            "prediction": "Prediction",
        }
    )
    st.dataframe(logs, use_container_width=True, hide_index=True)

if auto_refresh:
    time.sleep(3)
    st.rerun()