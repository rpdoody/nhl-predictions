import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Betting Recommendations", page_icon="🏒", layout="wide")

DATA_PATH = Path(__file__).resolve().parents[1] / "data_files" / "best_bets_today.json"


def load_recommendations(path: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    if not path.exists():
        return pd.DataFrame(), {}

    try:
        with path.open("r", encoding="utf-8") as source:
            payload = json.load(source)
    except (OSError, json.JSONDecodeError) as exc:
        st.error(f"Unable to read recommendations: {exc}")
        return pd.DataFrame(), {}

    metadata: dict[str, Any] = {}
    rows: Any = payload
    if isinstance(payload, dict):
        for key in ("recommendations", "best_bets", "bets", "picks", "data", "results"):
            if isinstance(payload.get(key), list):
                rows = payload[key]
                metadata = {name: value for name, value in payload.items() if name != key}
                break
        else:
            rows = [payload]

    if not isinstance(rows, list):
        return pd.DataFrame(), metadata

    return pd.json_normalize(rows), metadata


def first_column(columns: list[str], candidates: list[str]) -> str | None:
    normalized = {column.lower().replace(" ", "_"): column for column in columns}
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    return None


def format_probability(value: Any) -> str:
    try:
        probability = float(value)
    except (TypeError, ValueError):
        return str(value)
    if 0 <= probability <= 1:
        return f"{probability:.1%}"
    return f"{probability:.1f}%"


st.title("🏒 Betting Recommendations")
st.caption("Model-generated NHL opportunities from the latest available best-bets file. Review lines and availability before placing any wager.")

recommendations, metadata = load_recommendations(DATA_PATH)

if not DATA_PATH.exists():
    st.info("No recommendation file is available yet. This page will populate after the daily pipeline writes data_files/best_bets_today.json.")
    st.stop()

updated_at = datetime.fromtimestamp(DATA_PATH.stat().st_mtime, tz=timezone.utc).astimezone()
st.caption(f"Data file updated: {updated_at.strftime('%Y-%m-%d %I:%M %p %Z')}")

if metadata:
    with st.expander("Recommendation metadata"):
        st.json(metadata)

if recommendations.empty:
    st.warning("The best-bets file was found, but it does not contain a list of recommendations in a recognized format.")
    with st.expander("Raw file preview"):
        try:
            st.code(DATA_PATH.read_text(encoding="utf-8"), language="json")
        except OSError:
            st.write("Raw file preview is unavailable.")
    st.stop()

recommendations.columns = [str(column).replace("_", " ").title() for column in recommendations.columns]
columns = recommendations.columns.tolist()
market_column = first_column(columns, ["market", "bet_type", "bet type", "wager", "category"])
confidence_column = first_column(columns, ["confidence", "model_probability", "model probability", "probability", "win_probability", "win probability"])
edge_column = first_column(columns, ["edge", "expected_value", "expected value", "ev", "value"])

filters = st.columns(3)
filtered = recommendations.copy()
if market_column:
    markets = sorted(filtered[market_column].dropna().astype(str).unique().tolist())
    selected_markets = filters[0].multiselect("Market", markets, default=markets)
    if selected_markets:
        filtered = filtered[filtered[market_column].astype(str).isin(selected_markets)]

if confidence_column:
    confidence_values = pd.to_numeric(filtered[confidence_column], errors="coerce")
    valid_confidence = confidence_values.dropna()
    if not valid_confidence.empty:
        threshold = filters[1].slider("Minimum confidence", float(valid_confidence.min()), float(valid_confidence.max()), float(valid_confidence.min()))
        filtered = filtered[pd.to_numeric(filtered[confidence_column], errors="coerce").fillna(-float("inf")) >= threshold]

filters[2].metric("Recommendations shown", len(filtered))

if confidence_column:
    filtered[confidence_column] = filtered[confidence_column].map(format_probability)
if edge_column:
    filtered[edge_column] = filtered[edge_column].map(format_probability)

st.dataframe(filtered, use_container_width=True, hide_index=True)

with st.expander("Responsible-use note"):
    st.write("These are informational model outputs, not guarantees. Odds move, inputs can change, and you should use only a stake size you can afford to lose.")
