from __future__ import annotations

import math
import random
import geopandas as gpd
import matplotlib.pyplot as plt
import streamlit as st

from city_facts_game import (
    MAX_FACTS,
    advance_to_next_round,
    build_city_coordinates_map,
    create_game_state,
    load_cities_facts,
    normalize_name,
    submit_city_guess,
)

st.set_page_config(page_title="Slovakia Geography App", layout="centered")

DIRECTION_ANGLES_DEG = {
    "E": 0.0,
    "NE": 45.0,
    "N": 90.0,
    "NW": 135.0,
    "W": 180.0,
    "SW": 225.0,
    "S": 270.0,
    "SE": 315.0,
}


@st.cache_data
def load_districts_data() -> gpd.GeoDataFrame:
    return gpd.read_file("data/GeoJSON/epsg_3395/districts_epsg_3395.geojson")


@st.cache_data
def load_facts_data() -> list[dict]:
    return load_cities_facts("data/cities_facts.json")


@st.cache_data
def get_city_coords_map(
    _gdf: gpd.GeoDataFrame,
    cities_data: list[dict],
) -> dict[str, dict[str, tuple[float, float]]]:
    return build_city_coordinates_map(_gdf, cities_data)


def init_districts_game(
    gdf: gpd.GeoDataFrame,
    num_rounds: int,
    custom_indices: list[int] | None = None,
) -> None:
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


def render_city_feedback_map(
    gdf: gpd.GeoDataFrame,
    target_city: dict,
    guess_history: list[dict],
    city_to_district: dict[str, str],
    reveal_target: bool,
    round_won: bool,
) -> None:
    target_district = target_city.get("district_nm3") or target_city["name"]
    norm_target_district = normalize_name(target_district)

    guessed_districts = set()
    for entry in guess_history:
        guessed_city_name = str(entry.get("Tipované mesto", ""))
        mapped = city_to_district.get(guessed_city_name, guessed_city_name)
        norm_mapped = normalize_name(mapped)
        if norm_mapped and (not reveal_target or norm_mapped != norm_target_district):
            guessed_districts.add(norm_mapped)

    norm_col = gdf["NM3"].astype(str).apply(normalize_name)
    guessed_mask = norm_col.isin(guessed_districts)
    target_mask = norm_col == norm_target_district

    fig, ax = plt.subplots(figsize=(8, 6))
    gdf.plot(ax=ax, color="lightgray", edgecolor="white", linewidth=0.5)

    if guessed_mask.any():
        gdf[guessed_mask].plot(ax=ax, color="indianred",
                               edgecolor="white", linewidth=0.8)

    if reveal_target and target_mask.any():
        target_color = "seagreen" if round_won else "gold"
        gdf[target_mask].plot(ax=ax, color=target_color,
                              edgecolor="black", linewidth=1.0)

    # Krátka šípka (6,5 % šírky mapy), aby počas kola neprezradila presný bod cieľa
    minx, _, maxx, _ = gdf.total_bounds
    arrow_len = (maxx - minx) * 0.065

    for entry in guess_history:
        g_coords = entry.get("_guess_coords")
        t_coords = entry.get("_target_coords")
        dist = entry.get("Vzdialenosť (km)")
        direction = entry.get("Smer")
        attempt_num = entry.get("Pokus")
        is_wrong_guess = isinstance(dist, (int, float)) and dist > 0

        if g_coords is not None and is_wrong_guess:
            ax.scatter(
                [g_coords[0]],
                [g_coords[1]],
                color="darkred",
                s=45,
                zorder=5,
            )

        if g_coords is not None and is_wrong_guess and direction in DIRECTION_ANGLES_DEG:
            if reveal_target and t_coords is not None:
                ax.annotate(
                    "",
                    xy=t_coords,
                    xytext=g_coords,
                    arrowprops=dict(arrowstyle="->",
                                    color="black", lw=1.2, ls="--"),
                    zorder=4,
                )
            else:
                rad = math.radians(DIRECTION_ANGLES_DEG[direction])
                ux, uy = math.cos(rad), math.sin(rad)
                end_x = g_coords[0] + ux * arrow_len
                end_y = g_coords[1] + uy * arrow_len

                ax.annotate(
                    "",
                    xy=(end_x, end_y),
                    xytext=g_coords,
                    arrowprops=dict(arrowstyle="->", color="black", lw=1.8),
                    zorder=5,
                )

                ha = "left" if ux > 0.1 else (
                    "right" if ux < -0.1 else "center")
                va = "bottom" if uy > 0.1 else (
                    "top" if uy < -0.1 else "center")
                label_text = f"#{attempt_num}: {dist} km ({direction})"
                ax.text(
                    end_x,
                    end_y,
                    label_text,
                    fontsize=8,
                    fontweight="bold",
                    ha=ha,
                    va=va,
                    bbox=dict(
                        boxstyle="round,pad=0.2",
                        facecolor="white",
                        edgecolor="gray",
                        alpha=0.9,
                    ),
                    zorder=6,
                )

    if reveal_target:
        for entry in guess_history:
            t_coords = entry.get("_target_coords")
            if t_coords is not None:
                ax.scatter(
                    [t_coords[0]],
                    [t_coords[1]],
                    color="forestgreen" if round_won else "darkorange",
                    s=80,
                    marker="*",
                    zorder=6,
                )
                break

    ax.set_axis_off()
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)


def render_city_facts_mode(gdf: gpd.GeoDataFrame, cities_data: list[dict]) -> None:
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

    coords_map = get_city_coords_map(gdf, cities_data)
    city_to_district = {
        city["name"]: (city.get("district_nm3") or city["name"]) for city in cities_data
    }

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

    if state["guess_history"]:
        st.subheader("Guess History")
        clean_history = [
            {
                "Pokus": row["Pokus"],
                "Tipované mesto": row["Tipované mesto"],
                "Vzdialenosť (km)": row["Vzdialenosť (km)"],
                "Smer": row["Smer"],
            }
            for row in state["guess_history"]
        ]
        st.dataframe(clean_history, use_container_width=True, hide_index=True)

        st.subheader("Distance & Direction Map")
        render_city_feedback_map(
            gdf=gdf,
            target_city=city,
            guess_history=state["guess_history"],
            city_to_district=city_to_district,
            reveal_target=state["round_finished"],
            round_won=state["round_won"],
        )

    already_guessed = set(state["attempts"])
    available_cities = sorted(
        c["name"] for c in cities_data if c["name"] not in already_guessed
    )
    select_options = [""] + available_cities

    if not state["round_finished"]:
        with st.form(key=f"facts_form_{city['name']}_{revealed}", clear_on_submit=True):
            selected_guess = st.selectbox(
                "Select a Slovak city:",
                options=select_options,
                index=0,
                format_func=lambda val: "-- Choose a city --" if val == "" else val,
            )
            submitted = st.form_submit_button("Guess City")
            if submitted:
                outcome = submit_city_guess(state, selected_guess, coords_map)
                if outcome == "empty":
                    st.warning("Please select a city before submitting.")
                else:
                    st.rerun()
    else:
        if state["round_won"]:
            st.success(f"Correct. The city is {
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
        render_city_facts_mode(gdf, cities_data)


if __name__ == "__main__":
    main()
