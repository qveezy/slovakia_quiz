from __future__ import annotations

import random
import geopandas as gpd
import matplotlib.pyplot as plt
import streamlit as st

from city_facts_game import (
    MAX_FACTS,
    advance_to_next_round,
    create_game_state,
    load_cities_facts,
    normalize_name,
    submit_city_guess,
)

st.set_page_config(page_title="Slovakia Geography App", layout="centered")


@st.cache_data
def load_districts_data() -> gpd.GeoDataFrame:
    return gpd.read_file("data/GeoJSON/epsg_3395/districts_epsg_3395.geojson")


@st.cache_data
def load_facts_data() -> list[dict]:
    return load_cities_facts("data/cities_facts.json")


def init_districts_game(gdf: gpd.GeoDataFrame, num_rounds: int, custom_indices: list[int] | None = None) -> None:
    total = len(gdf)
    if custom_indices is not None:
        st.session_state.dist_indices = list(custom_indices)
        random.shuffle(st.session_state.dist_indices)
    else:
        count = max(1, min(total, num_rounds))
        st.session_state.dist_indices = random.sample(range(total), count)
        st.session_state.dist_correct = []
        st.session_state.dist_score = 0

    st.session_state.dist_wrong = []
    st.session_state.dist_feedback = None
    _next_district_turn(gdf)


def _next_district_turn(gdf: gpd.GeoDataFrame) -> None:
    all_names = gdf["NM3"].tolist()
    if st.session_state.dist_indices:
        target = st.session_state.dist_indices.pop()
        name = gdf.iloc[target]["NM3"]
        wrong_pool = [n for n in all_names if n != name]
        variants = random.sample(wrong_pool, 3) + [name]
        random.shuffle(variants)
        st.session_state.dist_target = target
        st.session_state.dist_variants = variants
        st.session_state.dist_show_hint = False
    else:
        st.session_state.dist_target = None


def _submit_district_guess(gdf: gpd.GeoDataFrame, guess: str) -> None:
    target = st.session_state.dist_target
    if target is None:
        return
    name = gdf.iloc[target]["NM3"]
    if normalize_name(guess) == normalize_name(name):
        st.session_state.dist_score += 1
        st.session_state.dist_correct.append(target)
        st.session_state.dist_feedback = (
            "success", f"Correct. It was {name}.")
    else:
        st.session_state.dist_wrong.append(target)
        st.session_state.dist_feedback = (
            "error", f"Incorrect. It was {name}.")
    _next_district_turn(gdf)


def render_districts_mode(gdf: gpd.GeoDataFrame) -> None:
    st.title("Slovakia Districts Quiz")

    total_districts = len(gdf)
    with st.sidebar:
        st.subheader("Districts Quiz Settings")
        mode = st.radio(
            "Input Mode", ["Text Input", "4 Variants"], key="dist_mode")
        num_rounds = st.slider(
            "Number of rounds (Max = All)",
            min_value=1,
            max_value=total_districts,
            value=total_districts,
            key="dist_rounds",
        )
        if st.button("Start / Restart Districts Quiz", key="dist_restart"):
            init_districts_game(gdf, num_rounds)
            st.rerun()

    if "dist_indices" not in st.session_state:
        init_districts_game(gdf, num_rounds)

    if st.session_state.dist_feedback:
        kind, text = st.session_state.dist_feedback
        if kind == "success":
            st.success(text)
        else:
            st.error(text)

    target = st.session_state.dist_target
    if target is not None:
        name = gdf.iloc[target]["NM3"]
        left_count = len(st.session_state.dist_indices) + 1

        c1, c2, c3 = st.columns(3)
        c1.metric("Score", st.session_state.dist_score)
        c2.metric("Remaining", left_count)
        c3.metric("Mistakes", len(st.session_state.dist_wrong))

        fig, ax = plt.subplots(figsize=(8, 6))
        gdf.plot(ax=ax, color="lightgray", edgecolor="white", linewidth=0.5)
        if st.session_state.dist_correct:
            gdf.iloc[st.session_state.dist_correct].plot(
                ax=ax, color="seagreen", edgecolor="white", linewidth=0.8
            )
        if st.session_state.dist_wrong:
            gdf.iloc[st.session_state.dist_wrong].plot(
                ax=ax, color="indianred", edgecolor="white", linewidth=0.8
            )
        gdf.iloc[[target]].plot(ax=ax, color="gold",
                                edgecolor="black", linewidth=0.8)

        target_area = gdf.iloc[[target]].area.iloc[0]
        if target_area < 150_000_000:
            minx, miny, maxx, maxy = gdf.iloc[[target]].total_bounds
            pad = 15000
            ax.set_xlim(minx - pad, maxx + pad)
            ax.set_ylim(miny - pad, maxy + pad)

        ax.set_axis_off()
        fig.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

        if st.button("Show First Letter Hint", key="dist_hint_btn"):
            st.session_state.dist_show_hint = True
        if st.session_state.dist_show_hint:
            st.info(f"Starts with: {name[0]}")

        if mode == "Text Input":
            with st.form(key=f"dist_form_{target}", clear_on_submit=True):
                guess = st.text_input("District name:")
                submitted = st.form_submit_button("Submit")
                if submitted and guess.strip():
                    _submit_district_guess(gdf, guess.strip())
                    st.rerun()
        else:
            st.write("Choose the highlighted district:")
            cols = st.columns(2)
            for idx, option in enumerate(st.session_state.dist_variants):
                if cols[idx % 2].button(option, key=f"dist_opt_{target}_{idx}", use_container_width=True):
                    _submit_district_guess(gdf, option)
                    st.rerun()
    else:
        st.subheader("Game Over")
        st.write(
            f"Correct: {len(st.session_state.dist_correct)} | "
            f"Wrong: {len(st.session_state.dist_wrong)}"
        )
        if st.session_state.dist_wrong:
            wrong_names = gdf.iloc[st.session_state.dist_wrong]["NM3"].tolist()
            st.write("Mistakes in:", ", ".join(wrong_names))
            if st.button("Retry Mistakes Only", key="dist_retry"):
                init_districts_game(gdf, len(wrong_names),
                                    custom_indices=st.session_state.dist_wrong)
                st.rerun()


def render_city_facts_mode(cities_data: list[dict]) -> None:
    st.title("5 Facts About a City")

    max_cities = len(cities_data)
    with st.sidebar:
        st.subheader("5 Facts Settings")
        rounds = st.slider(
            "Number of cities (Max = All)",
            min_value=1,
            max_value=max_cities,
            value=min(10, max_cities),
            key="facts_rounds",
        )
        if st.button("Start / Restart City Mode", key="facts_restart"):
            st.session_state.facts_state = create_game_state(
                cities_data, rounds)
            st.rerun()

    if "facts_state" not in st.session_state:
        st.session_state.facts_state = create_game_state(cities_data, rounds)

    state = st.session_state.facts_state
    remaining_including_current = len(
        state["queue"]) + (0 if state["game_over"] else 1)

    m1, m2, m3 = st.columns(3)
    m1.metric("Score", state["score"])
    m2.metric("Solved", f"{state['rounds_won']}/{state['rounds_completed']}")
    m3.metric("Cities Left", remaining_including_current)

    if state["game_over"]:
        st.subheader("Session Finished")
        st.write(
            f"Final Score: {state['score']} | "
            f"Guessed Cities: {state['rounds_won']} of {
                state['rounds_completed']}"
        )
        if st.button("Play Again", key="facts_play_again"):
            st.session_state.facts_state = create_game_state(
                cities_data, rounds)
            st.rerun()
        return

    city = state["current_city"]
    revealed = state["revealed_count"]

    st.subheader(f"Clues ({revealed} of {MAX_FACTS})")
    for i in range(revealed):
        st.write(f"{i + 1}. {city['facts'][i]}")

    if state["attempts"]:
        st.caption("Previous guesses this round: " +
                   ", ".join(state["attempts"]))

    if not state["round_finished"]:
        with st.form(key=f"facts_form_{city['name']}_{revealed}", clear_on_submit=True):
            user_guess = st.text_input("Which Slovak city is this?")
            submitted = st.form_submit_button("Guess City")
            if submitted:
                outcome = submit_city_guess(state, user_guess)
                if outcome == "empty":
                    st.warning("Please enter a city name before submitting.")
                else:
                    st.rerun()
    else:
        if state["round_won"]:
            st.success(f"Correct! The city is {
                       city['name']} (+{state['last_points_earned']} points).")
        else:
            st.error(f"Out of clues. The city was {city['name']}.")

        if st.button("Next City", key=f"next_city_{city['name']}_{state['rounds_completed']}"):
            advance_to_next_round(state)
            st.rerun()


def main() -> None:
    gdf = load_districts_data()
    cities_data = load_facts_data()

    with st.sidebar:
        st.header("Navigation")
        selected_game = st.radio(
            "Select Game Mode",
            ["Districts Quiz", "5 Facts About a City"],
            key="main_nav_mode",
        )
        st.divider()

    if selected_game == "Districts Quiz":
        render_districts_mode(gdf)
    else:
        render_city_facts_mode(cities_data)


if __name__ == "__main__":
    main()
