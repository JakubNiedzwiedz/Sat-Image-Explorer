from __future__ import annotations

import json
from typing import Any

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from src.config import SUPPORTED_COLLECTIONS
from src.gee_client import (
    add_ee_layer,
    add_ndvi,
    add_ndwi,
    generate_gee_js_code,
    initialize_ee,
    s2_image_from_stac_row,
)
from src.scoring import score_scenes
from src.stac_client import SearchParams, search_scenes
from src.weather_client import attach_weather_to_scenes


st.set_page_config(page_title="STAC + GEE + pogoda", layout="wide")


WEATHER_COLUMNS = [
    "temp_mean_c",
    "humidity_mean_pct",
    "precipitation_sum_mm",
    "weather_cloud_mean_pct",
    "shortwave_radiation_sum",
]


def is_missing(value: Any) -> bool:
    if value is None:
        return True

    try:
        return bool(pd.isna(value))
    except Exception:
        return False


def fmt_value(value: Any, suffix: str = "", digits: int = 1) -> str:
    if is_missing(value):
        return "brak"

    if isinstance(value, (int, float)):
        return f"{value:.{digits}f}{suffix}"

    return f"{value}{suffix}"


def scene_label(row: pd.Series | dict[str, Any]) -> str:
    date = row.get("date", "brak daty")
    tile = row.get("mgrs_tile") or "brak kafla"
    cloud = fmt_value(row.get("cloud_cover"), "%", 1)

    item_id = str(row.get("item_id", "brak ID"))
    short_id = item_id if len(item_id) <= 28 else item_id[:28] + "..."

    return f"{date} | {tile} | chmury {cloud} | {short_id}"


def weather_short(row: pd.Series | dict[str, Any]) -> str:
    if not any(
        col in row and not is_missing(row.get(col))
        for col in WEATHER_COLUMNS
    ):
        return "brak danych"

    temp = fmt_value(row.get("temp_mean_c"), "°C", 1)
    rain = fmt_value(row.get("precipitation_sum_mm"), " mm", 1)
    hum = fmt_value(row.get("humidity_mean_pct"), "%", 0)

    return f"T {temp}, opad {rain}, wilg. {hum}"


def ranking_table(scenes: pd.DataFrame) -> pd.DataFrame:
    """
    Przygotowuje uproszczoną tabelę rankingu scen.

    Dzięki temu użytkownik nie musi przewijać bardzo szerokiej tabeli,
    żeby zobaczyć najważniejsze informacje o scenie i pogodzie.
    """
    df = pd.DataFrame()

    df["Scena"] = scenes.apply(scene_label, axis=1)

    if "score" in scenes.columns:
        df["Ocena"] = pd.to_numeric(
            scenes["score"],
            errors="coerce",
        ).round(3)

    if "date" in scenes.columns:
        df["Data"] = scenes["date"]

    if "cloud_cover" in scenes.columns:
        df["Chmury sceny [%]"] = pd.to_numeric(
            scenes["cloud_cover"],
            errors="coerce",
        ).round(1)

    if "temp_mean_c" in scenes.columns:
        df["Temp. [°C]"] = pd.to_numeric(
            scenes["temp_mean_c"],
            errors="coerce",
        ).round(1)

    if "precipitation_sum_mm" in scenes.columns:
        df["Opad [mm]"] = pd.to_numeric(
            scenes["precipitation_sum_mm"],
            errors="coerce",
        ).round(1)

    if "humidity_mean_pct" in scenes.columns:
        df["Wilgotność [%]"] = pd.to_numeric(
            scenes["humidity_mean_pct"],
            errors="coerce",
        ).round(0)

    if "weather_cloud_mean_pct" in scenes.columns:
        df["Zachm. pogodowe [%]"] = pd.to_numeric(
            scenes["weather_cloud_mean_pct"],
            errors="coerce",
        ).round(0)

    df["Pogoda - skrót"] = scenes.apply(weather_short, axis=1)

    return df


def show_selected_weather(row: dict[str, Any]) -> None:
    """
    Pokazuje dane pogodowe dla wybranej sceny w czytelnej formie.
    """
    st.markdown("#### Warunki pogodowe dla wybranej sceny")

    has_weather = any(
        col in row and not is_missing(row.get(col))
        for col in WEATHER_COLUMNS
    )

    if not has_weather:
        st.info(
            "Dla tej sceny nie ma pobranych danych pogodowych. "
            "Włącz opcję Open-Meteo i ponów wyszukiwanie."
        )
        return

    c1, c2, c3, c4, c5 = st.columns(5)

    c1.metric(
        "Temp. średnia",
        fmt_value(row.get("temp_mean_c"), "°C", 1),
    )

    c2.metric(
        "Opad",
        fmt_value(row.get("precipitation_sum_mm"), " mm", 1),
    )

    c3.metric(
        "Wilgotność",
        fmt_value(row.get("humidity_mean_pct"), "%", 0),
    )

    c4.metric(
        "Zachm. pogodowe",
        fmt_value(row.get("weather_cloud_mean_pct"), "%", 0),
    )

    c5.metric(
        "Prom. krótkofalowe",
        fmt_value(row.get("shortwave_radiation_sum"), "", 0),
    )

    with st.expander("Szczegóły pogodowe w tabeli"):
        weather_details = pd.DataFrame(
            [
                {
                    "Parametr": "Temperatura średnia",
                    "Wartość": fmt_value(row.get("temp_mean_c"), "°C", 2),
                },
                {
                    "Parametr": "Suma opadów",
                    "Wartość": fmt_value(row.get("precipitation_sum_mm"), " mm", 2),
                },
                {
                    "Parametr": "Wilgotność średnia",
                    "Wartość": fmt_value(row.get("humidity_mean_pct"), "%", 1),
                },
                {
                    "Parametr": "Zachmurzenie pogodowe średnie",
                    "Wartość": fmt_value(row.get("weather_cloud_mean_pct"), "%", 1),
                },
                {
                    "Parametr": "Suma promieniowania krótkofalowego",
                    "Wartość": fmt_value(row.get("shortwave_radiation_sum"), "", 2),
                },
            ]
        )

        st.dataframe(
            weather_details,
            hide_index=True,
            use_container_width=True,
        )


st.title("STAC + Google Earth Engine + Open-Meteo")
st.caption(
    "Wyszukiwanie scen satelitarnych, ocena warunków pogodowych "
    "i wizualizacja w GEE."
)


with st.sidebar:
    st.header("Parametry wyszukiwania")

    lat = st.number_input(
        "Szerokość geograficzna",
        value=50.473,
        format="%.6f",
    )

    lon = st.number_input(
        "Długość geograficzna",
        value=17.334,
        format="%.6f",
    )

    start_date = st.date_input("Data od")
    end_date = st.date_input("Data do")

    max_cloud = st.slider(
        "Maks. zachmurzenie sceny [%]",
        min_value=0,
        max_value=100,
        value=40,
    )

    max_items = st.slider(
        "Maks. liczba wyników STAC",
        min_value=10,
        max_value=200,
        value=80,
        step=10,
    )

    collection_label = st.selectbox(
        "Kolekcja STAC",
        list(SUPPORTED_COLLECTIONS.keys()),
    )

    add_weather = st.checkbox(
        "Dołącz dane pogodowe Open-Meteo",
        value=True,
    )

    search_button = st.button("Szukaj scen", type="primary")


if "scenes" not in st.session_state:
    st.session_state.scenes = pd.DataFrame()

if "selected_scene" not in st.session_state:
    st.session_state.selected_scene = None

if "show_gee_code" not in st.session_state:
    st.session_state.show_gee_code = False


if search_button:
    if start_date > end_date:
        st.error("Data początkowa nie może być późniejsza niż końcowa.")
        st.stop()

    st.session_state.show_gee_code = False

    with st.spinner("Wyszukiwanie scen w STAC..."):
        params = SearchParams(
            lat=float(lat),
            lon=float(lon),
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            collection=SUPPORTED_COLLECTIONS[collection_label],
            max_cloud=float(max_cloud),
            max_items=int(max_items),
        )

        scenes = search_scenes(params)

    if scenes.empty:
        st.warning("Nie znaleziono scen dla podanych parametrów.")
        st.stop()

    if add_weather:
        with st.spinner("Pobieranie danych pogodowych z Open-Meteo..."):
            scenes = attach_weather_to_scenes(
                scenes,
                lat=float(lat),
                lon=float(lon),
            )

    scenes = score_scenes(scenes)
    scenes["scene_label"] = scenes.apply(scene_label, axis=1)

    st.session_state.scenes = scenes
    st.session_state.selected_scene = scenes.iloc[0].to_dict()


scenes = st.session_state.scenes

left, right = st.columns([1.35, 1])


with left:
    st.subheader("Ranking scen")

    if scenes.empty:
        st.info("Ustaw parametry po lewej stronie i kliknij „Szukaj scen”.")
    else:
        st.dataframe(
            ranking_table(scenes),
            use_container_width=True,
            hide_index=True,
            column_config={
                "Scena": st.column_config.TextColumn(width="large"),
                "Pogoda - skrót": st.column_config.TextColumn(width="medium"),
            },
        )

        selected_label = st.selectbox(
            "Wybierz scenę do podglądu",
            scenes["scene_label"].tolist(),
        )

        selected = scenes.loc[
            scenes["scene_label"] == selected_label
        ].iloc[0].to_dict()

        st.session_state.selected_scene = selected

        show_selected_weather(selected)


with right:
    st.subheader("Lokalizacja i footprint sceny")

    m = folium.Map(
        location=[lat, lon],
        zoom_start=11,
        tiles="OpenStreetMap",
    )

    folium.Marker(
        [lat, lon],
        tooltip="Punkt użytkownika",
    ).add_to(m)

    selected = st.session_state.get("selected_scene")

    if selected and selected.get("geometry"):
        folium.GeoJson(
            selected["geometry"],
            name="Footprint sceny",
            tooltip=selected.get("item_id", "scena"),
        ).add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)

    st_folium(
        m,
        height=420,
        use_container_width=True,
    )

    st.markdown("#### Kod do Google Earth Engine")

    if not selected:
        st.info("Najpierw wybierz scenę z rankingu.")
    else:
        if st.button("Pokaż kod GEE dla wybranej sceny"):
            st.session_state.show_gee_code = True

        gee_code = generate_gee_js_code(
            selected,
            lat=float(lat),
            lon=float(lon),
            buffer_m=1500,
        )

        st.download_button(
            "Pobierz kod jako .js",
            data=gee_code,
            file_name=f"gee_scene_{selected.get('date', 'selected')}.js",
            mime="text/javascript",
        )

        if st.session_state.show_gee_code:
            st.code(
                gee_code,
                language="javascript",
            )


st.divider()

st.subheader("Podgląd i prosta analiza w Google Earth Engine")

selected = st.session_state.get("selected_scene")

if not selected:
    st.info("Najpierw wybierz scenę z rankingu.")
else:
    col1, col2, col3 = st.columns(3)

    show_rgb = col1.checkbox("RGB", value=True)
    show_ndvi = col2.checkbox("NDVI", value=True)
    show_ndwi = col3.checkbox("NDWI", value=False)

    try:
        initialize_ee()

        image = s2_image_from_stac_row(
            selected,
            lat=float(lat),
            lon=float(lon),
            buffer_m=1500,
        )

        image = add_ndvi(add_ndwi(image))

        gee_map = folium.Map(
            location=[lat, lon],
            zoom_start=12,
            tiles="OpenStreetMap",
        )

        folium.TileLayer(
            tiles="Esri.WorldImagery",
            name="Esri World Imagery",
            control=True,
        ).add_to(gee_map)

        folium.Marker(
            [lat, lon],
            tooltip="Punkt użytkownika",
        ).add_to(gee_map)

        if show_rgb:
            add_ee_layer(
                folium_map=gee_map,
                ee_object=image,
                vis_params={
                    "bands": ["B4", "B3", "B2"],
                    "min": 0,
                    "max": 3000,
                },
                name="Sentinel-2 RGB",
            )

        if show_ndvi:
            add_ee_layer(
                folium_map=gee_map,
                ee_object=image.select("NDVI"),
                vis_params={
                    "min": -0.2,
                    "max": 0.8,
                    "palette": ["brown", "yellow", "green"],
                },
                name="NDVI",
            )

        if show_ndwi:
            add_ee_layer(
                folium_map=gee_map,
                ee_object=image.select("NDWI"),
                vis_params={
                    "min": -0.5,
                    "max": 0.7,
                    "palette": ["white", "blue"],
                },
                name="NDWI",
            )

        folium.LayerControl(collapsed=False).add_to(gee_map)

        st_folium(
            gee_map,
            height=650,
            use_container_width=True,
        )

    except Exception as exc:
        st.error(
            "Nie udało się zainicjalizować GEE albo znaleźć "
            "odpowiadającej sceny w GEE."
        )
        st.exception(exc)


with st.expander("Pełne metadane wybranej sceny"):
    selected = st.session_state.get("selected_scene")

    if selected:
        st.json(
            json.loads(
                json.dumps(
                    selected,
                    default=str,
                )
            )
        )