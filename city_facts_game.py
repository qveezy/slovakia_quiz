from __future__ import annotations

import json
import math
import random
import unicodedata as uni
from pathlib import Path
from typing import Any

import geopandas as gpd


MAX_FACTS = 5
DIRECTIONS_8 = ("E", "NE", "N", "NW", "W", "SW", "S", "SE")

# Približný stred Slovenska (fallback, ak sa názov okresu nenájde v GeoJSONe)
FALLBACK_CENTER_MAP = (2_180_000.0, 6_210_000.0)       # EPSG:3395
FALLBACK_CENTER_METRIC = (-400_000.0, -1_220_000.0)    # EPSG:5514 (S-JTSK)


def normalize_name(text: str) -> str:
    decomposed = uni.normalize("NFD", text)
    clean_chars = [char for char in decomposed if uni.category(char) != "Mn"]
    clean_str = "".join(clean_chars).lower()
    clean_str = clean_str.replace("-", " ")
    return " ".join(clean_str.split())


def load_cities_facts(filepath: str | Path = "data/cities_facts.json") -> list[dict[str, Any]]:
    path = Path(filepath)
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    validated: list[dict[str, Any]] = []
    for item in data:
        facts = item.get("facts", [])
        name = str(item.get("name", "")).strip()
        if name and len(facts) == MAX_FACTS:
            district_nm3 = str(item.get("district_nm3") or name).strip()
            validated.append(
                {
                    "name": name,
                    "district_nm3": district_nm3,
                    "aliases": [str(a).strip() for a in item.get("aliases", [])],
                    "facts": [str(fact).strip() for fact in facts],
                }
            )

    if not validated:
        raise ValueError(
            "No valid city entries with 5 facts found in cities_facts.json.")
    return validated


def build_city_coordinates_map(
    gdf: gpd.GeoDataFrame,
    cities_data: list[dict[str, Any]],
    name_col: str = "NM3",
) -> dict[str, dict[str, tuple[float, float]]]:
    """
    Vráti pre každé mesto dve súradnice:
      - 'map': (x, y) v projekcii GeoDataFrame (EPSG:3395) na vykreslenie na mapu
      - 'metric': (x, y) v EPSG:5514 (S-JTSK) na presný výpočet vzdialenosti v km a smeru
    """
    minx, _, maxx, _ = gdf.total_bounds
    if abs(minx) > 180 or abs(maxx) > 180:
        gdf_source = gdf.set_crs("EPSG:3395", allow_override=True)
    elif gdf.crs is None:
        gdf_source = gdf.set_crs("EPSG:4326")
    else:
        gdf_source = gdf

    gdf_metric = gdf_source.to_crs("EPSG:5514")

    map_centroids: dict[str, tuple[float, float]] = {}
    metric_centroids: dict[str, tuple[float, float]] = {}

    for idx, row in gdf.iterrows():
        raw_district = str(row.get(name_col, "")).strip()
        if not raw_district:
            continue
        key = normalize_name(raw_district)
        map_c = row.geometry.centroid
        metric_c = gdf_metric.loc[idx].geometry.centroid
        map_centroids[key] = (float(map_c.x), float(map_c.y))
        metric_centroids[key] = (float(metric_c.x), float(metric_c.y))

    coords_map: dict[str, dict[str, tuple[float, float]]] = {}
    for city in cities_data:
        city_name = city["name"]
        district_key = normalize_name(city.get("district_nm3") or city_name)
        city_key = normalize_name(city_name)

        if district_key in map_centroids:
            coords_map[city_name] = {
                "map": map_centroids[district_key],
                "metric": metric_centroids[district_key],
            }
        elif city_key in map_centroids:
            coords_map[city_name] = {
                "map": map_centroids[city_key],
                "metric": metric_centroids[city_key],
            }
        else:
            coords_map[city_name] = {
                "map": FALLBACK_CENTER_MAP,
                "metric": FALLBACK_CENTER_METRIC,
            }

    return coords_map


def compute_distance_km(
    origin: tuple[float, float],
    target: tuple[float, float],
) -> float:
    dx = target[0] - origin[0]
    dy = target[1] - origin[1]
    return math.hypot(dx, dy) / 1000.0


def compute_direction_8(
    origin: tuple[float, float],
    target: tuple[float, float],
) -> str:
    dx = target[0] - origin[0]
    dy = target[1] - origin[1]
    if math.isclose(dx, 0.0, abs_tol=1e-6) and math.isclose(dy, 0.0, abs_tol=1e-6):
        return "-"

    angle_deg = math.degrees(math.atan2(dy, dx)) % 360.0
    index = int((angle_deg + 22.5) // 45.0) % 8
    return DIRECTIONS_8[index]


def compute_round_points(revealed_facts_count: int) -> int:
    clamped = max(1, min(MAX_FACTS, revealed_facts_count))
    return max(20, 100 - 20 * (clamped - 1))


def is_guess_correct(guess: str, city_entry: dict[str, Any]) -> bool:
    normalized_guess = normalize_name(guess)
    if not normalized_guess:
        return False

    candidates = [city_entry["name"], *city_entry.get("aliases", [])]
    return any(normalize_name(candidate) == normalized_guess for candidate in candidates)


def create_game_state(cities_data: list[dict[str, Any]], num_rounds: int) -> dict[str, Any]:
    rounds_count = max(1, min(len(cities_data), num_rounds))
    queue = random.sample(cities_data, rounds_count)
    state: dict[str, Any] = {
        "queue": queue,
        "current_city": None,
        "revealed_count": 1,
        "attempts": [],
        "guess_history": [],
        "score": 0,
        "rounds_completed": 0,
        "rounds_won": 0,
        "round_finished": False,
        "round_won": False,
        "last_points_earned": 0,
        "game_over": False,
    }
    _load_next_city(state)
    return state


def _load_next_city(state: dict[str, Any]) -> None:
    if state["queue"]:
        state["current_city"] = state["queue"].pop()
        state["revealed_count"] = 1
        state["attempts"] = []
        state["guess_history"] = []
        state["round_finished"] = False
        state["round_won"] = False
        state["last_points_earned"] = 0
        state["game_over"] = False
    else:
        state["current_city"] = None
        state["game_over"] = True


def submit_city_guess(
    state: dict[str, Any],
    guess: str,
    coords_map: dict[str, dict[str, tuple[float, float]]],
) -> str:
    if state["game_over"] or state["round_finished"] or state["current_city"] is None:
        return "noop"

    cleaned_guess = guess.strip()
    if not cleaned_guess:
        return "empty"

    city = state["current_city"]
    target_name = city["name"]
    attempt_number = len(state["guess_history"]) + 1
    state["attempts"].append(cleaned_guess)

    guess_entry = coords_map.get(cleaned_guess)
    target_entry = coords_map.get(target_name)
    guess_map_coords = guess_entry["map"] if guess_entry else None
    target_map_coords = target_entry["map"] if target_entry else None

    if is_guess_correct(cleaned_guess, city):
        points = compute_round_points(state["revealed_count"])
        state["score"] += points
        state["rounds_completed"] += 1
        state["rounds_won"] += 1
        state["round_finished"] = True
        state["round_won"] = True
        state["last_points_earned"] = points
        state["guess_history"].append(
            {
                "Pokus": attempt_number,
                "Tipované mesto": cleaned_guess,
                "Vzdialenosť (km)": 0.0,
                "Smer": "-",
                "_guess_coords": guess_map_coords,
                "_target_coords": target_map_coords,
            }
        )
        return "correct"

    if guess_entry is not None and target_entry is not None:
        distance_km = round(compute_distance_km(
            guess_entry["metric"], target_entry["metric"]), 1)
        direction = compute_direction_8(
            guess_entry["metric"], target_entry["metric"])
    else:
        distance_km = None
        direction = "-"

    state["guess_history"].append(
        {
            "Pokus": attempt_number,
            "Tipované mesto": cleaned_guess,
            "Vzdialenosť (km)": distance_km if distance_km is not None else "N/A",
            "Smer": direction,
            "_guess_coords": guess_map_coords,
            "_target_coords": target_map_coords,
        }
    )

    if state["revealed_count"] < MAX_FACTS:
        state["revealed_count"] += 1
        return "next_fact"

    state["rounds_completed"] += 1
    state["round_finished"] = True
    state["round_won"] = False
    state["last_points_earned"] = 0
    return "out_of_facts"


def advance_to_next_round(state: dict[str, Any]) -> None:
    if state["round_finished"]:
        _load_next_city(state)
