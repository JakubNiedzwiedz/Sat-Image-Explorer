from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import ee

from .config import GEE_S2_SR_COLLECTION


def initialize_ee(project: str | None = None) -> None:
    """
    Inicjalizuje Google Earth Engine.

    Przy nowszej konfiguracji Earth Engine Python API często wymagane jest
    podanie Google Cloud Project ID. Można je przekazać argumentem project
    albo ustawić globalnie komendą:

        earthengine set_project TWOJ_PROJECT_ID
    """
    try:
        if project:
            ee.Initialize(project=project)
        else:
            ee.Initialize()

    except Exception as exc:
        message = str(exc).lower()

        if "no project found" in message:
            raise RuntimeError(
                "Google Earth Engine wymaga podania Google Cloud Project ID. "
                "Wpisz Project ID w panelu bocznym aplikacji albo ustaw je komendą: "
                "earthengine set_project TWOJ_PROJECT_ID"
            ) from exc

        ee.Authenticate(force=True)

        if project:
            ee.Initialize(project=project)
        else:
            ee.Initialize()


def _parse_datetime(value: str) -> datetime:
    """
    Zamienia datę/czas ze STAC na datetime.

    STAC zwykle zwraca czas z końcówką Z, np.:
    2024-09-18T10:05:31.024000Z
    """
    cleaned = value.replace("Z", "+00:00")
    return datetime.fromisoformat(cleaned)


def _gee_date_window(stac_datetime: str, hours: int = 18) -> tuple[str, str]:
    """
    Tworzy okno czasowe wokół daty sceny STAC.

    Nie zakładamy, że scena STAC i scena w GEE mają identyczny identyfikator,
    dlatego w GEE szukamy obrazu w oknie +/- kilkanaście godzin.
    """
    dt = _parse_datetime(stac_datetime)
    start = (dt - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
    end = (dt + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
    return start, end


def s2_image_from_stac_row(
    row: dict[str, Any],
    lat: float,
    lon: float,
    buffer_m: int = 1000,
) -> ee.Image:
    """
    Wyszukuje w GEE obraz Sentinel-2 odpowiadający scenie STAC.

    Dopasowanie odbywa się po:
    - lokalizacji użytkownika,
    - dacie/czasie sceny,
    - kaflu MGRS, jeżeli jest dostępny,
    - najmniejszym zachmurzeniu w kolekcji GEE.
    """
    roi = ee.Geometry.Point([lon, lat]).buffer(buffer_m)
    start, end = _gee_date_window(row["datetime"])

    col = (
        ee.ImageCollection(GEE_S2_SR_COLLECTION)
        .filterBounds(roi)
        .filterDate(start, end)
        .sort("CLOUDY_PIXEL_PERCENTAGE")
    )

    mgrs_tile = row.get("mgrs_tile")
    if mgrs_tile:
        tile_no_t = str(mgrs_tile).replace("T", "", 1)
        col = col.filter(ee.Filter.eq("MGRS_TILE", tile_no_t))

    image = ee.Image(col.first())
    return image


def add_ndvi(image: ee.Image) -> ee.Image:
    """Dodaje pasmo NDVI: (B8 - B4) / (B8 + B4)."""
    ndvi = image.normalizedDifference(["B8", "B4"]).rename("NDVI")
    return image.addBands(ndvi)


def add_ndwi(image: ee.Image) -> ee.Image:
    """Dodaje pasmo NDWI: (B3 - B8) / (B3 + B8)."""
    ndwi = image.normalizedDifference(["B3", "B8"]).rename("NDWI")
    return image.addBands(ndwi)


def add_ee_layer(
    folium_map: Any,
    ee_object: ee.Image,
    vis_params: dict[str, Any],
    name: str,
) -> None:
    """
    Dodaje warstwę Google Earth Engine do mapy Folium.

    Dzięki temu nie trzeba używać geemap.foliumap.
    """
    import folium

    map_id = ee.Image(ee_object).getMapId(vis_params)

    folium.raster_layers.TileLayer(
        tiles=map_id["tile_fetcher"].url_format,
        attr="Google Earth Engine",
        name=name,
        overlay=True,
        control=True,
    ).add_to(folium_map)


def generate_gee_js_code(
    row: dict[str, Any],
    lat: float,
    lon: float,
    buffer_m: int = 1500,
) -> str:
    """
    Generuje kod JavaScript do Google Earth Engine Code Editor.

    Kod nie opiera się bezpośrednio na STAC item_id, ponieważ ID sceny w STAC
    i system:index w GEE nie zawsze muszą być identyczne. Zamiast tego używa
    lokalizacji, daty/czasu i kafla MGRS.
    """
    start, end = _gee_date_window(row["datetime"])

    item_id = str(row.get("item_id", "brak_id"))
    cloud_cover = row.get("cloud_cover", "brak danych")
    mgrs_tile = row.get("mgrs_tile")
    platform = row.get("platform", "brak danych")

    tile_filter = ""
    tile_comment = "// Brak kafla MGRS w metadanych STAC - filtr MGRS nie został użyty."

    if mgrs_tile:
        tile_no_t = str(mgrs_tile).replace("T", "", 1)
        tile_filter = f"  .filter(ee.Filter.eq('MGRS_TILE', '{tile_no_t}'))\n"
        tile_comment = f"// Kafel MGRS ze STAC: {mgrs_tile}; w GEE użyty filtr: {tile_no_t}."

    return f"""// Kod wygenerowany automatycznie w aplikacji STAC + GEE + Open-Meteo.
// Wybrana scena STAC: {item_id}
// Platforma: {platform}
// Zachmurzenie STAC: {cloud_cover}
// Data/czas STAC: {row.get('datetime', 'brak danych')}
{tile_comment}

var point = ee.Geometry.Point([{lon:.8f}, {lat:.8f}]);
var roi = point.buffer({int(buffer_m)});

var startDate = '{start}';
var endDate = '{end}';

var collection = ee.ImageCollection('{GEE_S2_SR_COLLECTION}')
  .filterBounds(roi)
  .filterDate(startDate, endDate)
{tile_filter}  .sort('CLOUDY_PIXEL_PERCENTAGE');

print('Kolekcja po filtrach', collection);
print('Liczba obrazów po filtrach', collection.size());

var image = ee.Image(collection.first()).clip(roi);
print('Wybrany obraz GEE', image);

var ndvi = image.normalizedDifference(['B8', 'B4']).rename('NDVI');
var ndwi = image.normalizedDifference(['B3', 'B8']).rename('NDWI');

Map.centerObject(point, 12);
Map.addLayer(roi, {{color: 'red'}}, 'ROI', false);
Map.addLayer(
  image,
  {{bands: ['B4', 'B3', 'B2'], min: 0, max: 3000}},
  'Sentinel-2 RGB'
);
Map.addLayer(
  ndvi,
  {{min: -0.2, max: 0.8, palette: ['brown', 'yellow', 'green']}},
  'NDVI'
);
Map.addLayer(
  ndwi,
  {{min: -0.5, max: 0.7, palette: ['white', 'blue']}},
  'NDWI',
  false
);

// Przykładowy eksport wybranego obrazu do Google Drive.
// Odkomentuj, jeśli chcesz zapisać RGB jako GeoTIFF.
/*
Export.image.toDrive({{
  image: image.select(['B4', 'B3', 'B2']),
  description: 'sentinel2_rgb_selected_scene',
  folder: 'GEE_exports',
  region: roi,
  scale: 10,
  maxPixels: 1e13
}});
*/
"""