
from __future__ import annotations

import json
import random
import unicodedata as uni
from pathlib import Path
from typing import Any


MAX_FACTS = 5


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
        if item.get("name") and len(facts) == MAX_FACTS:
            validated.append(
                {
                    "name": str(item["name"]).strip(),
                    "aliases": [str(a).strip() for a in item.get("aliases", [])],
                    "facts": [str(fact).strip() for fact in facts],
                }
            )

    if not validated:
        raise ValueError(
            "No valid city entries with 5 facts found in cities_facts.json.")
    return validated


def compute_round_points(revealed_facts_count: int) -> int:
    # revealed_facts_count is 1..5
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
        state["round_finished"] = False
        state["round_won"] = False
        state["last_points_earned"] = 0
        state["game_over"] = False
    else:
        state["current_city"] = None
        state["game_over"] = True


def submit_city_guess(state: dict[str, Any], guess: str) -> str:
    if state["game_over"] or state["round_finished"] or state["current_city"] is None:
        return "noop"

    cleaned_guess = guess.strip()
    if not cleaned_guess:
        return "empty"

    state["attempts"].append(cleaned_guess)
    city = state["current_city"]

    if is_guess_correct(cleaned_guess, city):
        points = compute_round_points(state["revealed_count"])
        state["score"] += points
        state["rounds_completed"] += 1
        state["rounds_won"] += 1
        state["round_finished"] = True
        state["round_won"] = True
        state["last_points_earned"] = points
        return "correct"

    # Incorrect guess: reveal next fact if available, otherwise finish round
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
