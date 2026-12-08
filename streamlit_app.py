"""Seattle Transit Frequency Dashboard: route headway map.

Run from the repo root:  streamlit run streamlit_app.py
"""
import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from dashboard.data import (
    DAY_TYPES, TIER_ORDER, TIERS, SINGLE_TRIP, TIME_WINDOWS,
    load_frequencies, load_route_shapes, tier_for,
)

st.set_page_config(page_title="Transit Frequency Dashboard", layout="wide")

load_frequencies = st.cache_data(load_frequencies)
load_route_shapes = st.cache_data(load_route_shapes)

# ---------- filters ----------
st.sidebar.header("Filters")
day_label = st.sidebar.radio("Day", list(DAY_TYPES), horizontal=True)
window_label = st.sidebar.selectbox("Time of day", list(TIME_WINDOWS))
metric = st.sidebar.radio(
    "Headway measure", ["Median", "Mean"], horizontal=True,
    help="Median is less skewed by a few early or late trips.",
)
max_tier = st.sidebar.select_slider(
    "Show routes running every...", options=TIER_ORDER[:-1] + ["any frequency"],
    value="any frequency",
)
include_single = st.sidebar.checkbox(
    "Include routes with one trip each way", value=True,
    disabled=max_tier != "any frequency",
    help="These routes have no headway in this window (for example peak-only express trips).",
)

start_hr, end_hr = TIME_WINDOWS[window_label]
freq = load_frequencies(DAY_TYPES[day_label], start_hr, end_hr)
shapes = load_route_shapes()

gap_col = "median_min" if metric == "Median" else "mean_min"
freq["headway_min"] = freq[gap_col].round(1)
freq["tier"] = freq["headway_min"].map(lambda m: tier_for(m)[0])
freq["on_map"] = freq["route_short_name"].isin(shapes)

all_routes = sorted(freq["route_short_name"], key=lambda r: (len(r), r))
picked = st.sidebar.multiselect("Routes (optional)", all_routes)

# apply filters
view = freq.copy()
if max_tier != "any frequency":
    keep = TIER_ORDER[: TIER_ORDER.index(max_tier) + 1]
    view = view[view["tier"].isin(keep)]
elif not include_single:
    view = view[view["tier"] != SINGLE_TRIP[0]]
if picked:
    view = view[view["route_short_name"].isin(picked)]

# ---------- header ----------
st.title("Transit Frequency Dashboard")
st.caption(
    f"How often each route runs: {day_label}, {window_label}. "
    "Headway is the gap between departures at the same stop and direction, "
    "from the King County Metro GTFS schedule."
)

c1, c2, c3 = st.columns(3)
c1.metric("Routes running", len(view))
c2.metric("Every 15 min or better", int((view["headway_min"] <= 15).sum()))
c3.metric("On the map", int(view["on_map"].sum()))

# ---------- map ----------
m = folium.Map(location=[47.55, -122.25], zoom_start=10, tiles="CartoDB positron",
               control_scale=True)

# draw least frequent first so frequent routes sit on top
order = {name: i for i, name in enumerate(TIER_ORDER)}
for _, row in view.sort_values("tier", key=lambda s: s.map(order), ascending=False).iterrows():
    lines = shapes.get(row["route_short_name"])
    if not lines:
        continue
    _, _, color, weight = tier_for(row["headway_min"])
    headway = "one trip each way" if pd.isna(row["headway_min"]) else f"{row['headway_min']:.0f} min"
    tip = (
        f"<b>Route {row['route_short_name']}</b><br>"
        f"{metric.lower()} headway: {headway}<br>"
        f"first-last: {row['first_dep']} to {row['last_dep']}"
    )
    folium.GeoJson(
        {"type": "Feature",
         "geometry": {"type": "MultiLineString",
                      "coordinates": [[c for c in line] for line in lines]},
         "properties": {}},
        style_function=lambda _f, c=color, w=weight: {"color": c, "weight": w, "opacity": 0.9},
        highlight_function=lambda _f: {"weight": 7, "color": "#e8590c"},
        tooltip=folium.Tooltip(tip, sticky=True),
    ).add_to(m)

legend_rows = "".join(
    f'<div><span style="display:inline-block;width:22px;height:{max(2, w)}px;'
    f'background:{c};vertical-align:middle;margin-right:6px"></span>{name}</div>'
    for name, _, c, w in TIERS + [SINGLE_TRIP]
)
m.get_root().html.add_child(folium.Element(
    f'<div style="position:fixed;bottom:24px;left:12px;z-index:9999;background:white;'
    f'padding:8px 10px;border-radius:6px;font:12px sans-serif;color:#222;'
    f'box-shadow:0 1px 4px rgba(0,0,0,.3)"><b>{metric} headway</b>{legend_rows}</div>'
))

st_folium(m, height=620, use_container_width=True, returned_objects=[])

# ---------- table ----------
missing = view.loc[~view["on_map"], "route_short_name"].tolist()
if missing:
    st.info(
        f"{len(missing)} route(s) have frequency data but no shape file yet, so they "
        f"are in the table but not on the map: {', '.join(sorted(missing, key=lambda r: (len(r), r)))}."
    )

st.subheader("Routes")
table = (
    view.assign(_t=view["tier"].map(order))
    .sort_values(["_t", "headway_min", "route_short_name"])
    [["route_short_name", "tier", "median_min", "mean_min", "first_dep", "last_dep", "trip_count"]]
    .rename(columns={
        "route_short_name": "Route", "tier": "Frequency", "median_min": "Median headway (min)",
        "mean_min": "Mean headway (min)", "first_dep": "First", "last_dep": "Last",
        "trip_count": "Trips per day",
    })
)
st.dataframe(
    table, hide_index=True, width="stretch",
    column_config={
        "Median headway (min)": st.column_config.NumberColumn(format="%.1f"),
        "Mean headway (min)": st.column_config.NumberColumn(format="%.1f"),
    },
)
