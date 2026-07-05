from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd
from pystac_client import Client

from .config import STAC_ENDPOINT


@dataclass
class SearchParams:
    lat: float
    lon: float
    start_date: str
    end_date: str
    collection: str
    max_cloud: float = 100.0
    max_items: int = 100


def _mgrs_tile_from_properties(props: dict[str, Any]) -> str | None:
    zone = props.get("mgrs:utm_zone")
    band = props.get("mgrs:latitude_band")
    square = props.get("mgrs:grid_square")
    if zone and band and square:
        return f"T{zone}{band}{square}"
    return props.get("s2:mgrs_tile") or props.get("MGRS_TILE")


def _item_to_row(item: Any) -> dict[str, Any]:
    props = item.properties or {}
    assets = item.assets or {}
    thumbnail = None
    for key in ["thumbnail", "rendered_preview", "overview", "visual"]:
        if key in assets:
            thumbnail = assets[key].href
            break

    return {
        "item_id": item.id,
        "collection": item.collection_id,
        "datetime": props.get("datetime"),
        "date": str(props.get("datetime", ""))[:10],
        "cloud_cover": props.get("eo:cloud_cover"),
        "platform": props.get("platform"),
        "constellation": props.get("constellation"),
        "mgrs_tile": _mgrs_tile_from_properties(props),
        "bbox": item.bbox,
        "geometry": item.geometry,
        "thumbnail": thumbnail,
        "raw_properties": props,
    }


def search_scenes(params: SearchParams) -> pd.DataFrame:
    """Search STAC items and return a normalized DataFrame.

    Cloud-cover filtering is attempted at the API level. If a STAC API does not
    support the Query extension, results are filtered locally after download.
    """
    catalog = Client.open(STAC_ENDPOINT)
    point = {"type": "Point", "coordinates": [params.lon, params.lat]}
    dt_range = f"{params.start_date}/{params.end_date}"

    search_kwargs = dict(
        collections=[params.collection],
        intersects=point,
        datetime=dt_range,
        max_items=params.max_items,
    )

    try:
        search = catalog.search(
            **search_kwargs,
            query={"eo:cloud_cover": {"lte": params.max_cloud}},
        )
        items = list(search.items())
    except Exception:
        search = catalog.search(**search_kwargs)
        items = list(search.items())

    rows = [_item_to_row(item) for item in items]
    df = pd.DataFrame(rows)
    if df.empty:
        return df

    if "cloud_cover" in df.columns:
        df["cloud_cover"] = pd.to_numeric(df["cloud_cover"], errors="coerce")
        df = df[(df["cloud_cover"].isna()) | (df["cloud_cover"] <= params.max_cloud)]

    df = df.sort_values(["cloud_cover", "datetime"], na_position="last").reset_index(drop=True)
    return df
