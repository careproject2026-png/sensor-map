import time
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium
import folium
from folium.plugins import MarkerCluster
import branca.colormap as cm

# -------------------------------
# Page settings
# -------------------------------
st.set_page_config(
    page_title="Sensor Map",
    page_icon="🗺️",
    layout="wide"
)

st.title("🗺️ Sensor Map — Color‑coded Pins by Value")

# -------------------------------
# Sidebar controls
# -------------------------------
st.sidebar.header("Data Source")

data_source = st.sidebar.radio(
    "Choose data source",
    ["Local CSV (uploaded)", "From URL", "Use example (data/sensors.csv)"],
    index=2
)

uploaded_file = None
data_url = None

if data_source == "Local CSV (uploaded)":
    uploaded_file = st.sidebar.file_uploader("Upload CSV", type=["csv"])
elif data_source == "From URL":
    data_url = st.sidebar.text_input(
        "Enter CSV URL (direct link)", 
        value="", 
        placeholder="https://example.com/sensors.csv"
    )

st.sidebar.header("Map & Display")
tiles = st.sidebar.selectbox(
    "Basemap",
    [
        "OpenStreetMap",
        "CartoDB positron",
        "CartoDB dark_matter",
        "Stamen Terrain",
        "Stamen Toner"
    ],
    index=0
)

cluster_markers = st.sidebar.checkbox("Cluster markers", value=False)
show_tooltips = st.sidebar.checkbox("Show tooltip on hover", value=True)
show_legend = st.sidebar.checkbox("Show color legend", value=True)

st.sidebar.header("Value & Colors")
value_column = st.sidebar.text_input("Value column name", value="value")
min_val = st.sidebar.number_input("Min value (for color scale)", value=0.0)
max_val = st.sidebar.number_input("Max value (for color scale)", value=100.0)
color_scheme = st.sidebar.selectbox(
    "Color scheme",
    ["YlGn", "YlOrRd", "RdYlGn", "Viridis", "Plasma", "Inferno", "Magma"],
    index=1
)

marker_size = st.sidebar.slider("Marker radius (pixels)", 4, 16, 8)
line_weight = st.sidebar.slider("Marker border thickness", 0, 5, 1)

st.sidebar.header("Auto Refresh")
auto_refresh = st.sidebar.checkbox("Auto-refresh", value=False)
refresh_sec = st.sidebar.slider("Refresh interval (seconds)", 5, 300, 30)

# -------------------------------
# Data loading with caching
# -------------------------------
@st.cache_data(ttl=refresh_sec if auto_refresh else None, show_spinner=False)
def load_data(source_type, file, url):
    if source_type == "Local CSV (uploaded)":
        if file is None:
            return None, "Please upload a CSV."
        try:
            df = pd.read_csv(file)
        except Exception as e:
            return None, f"Error reading CSV: {e}"
        return df, None
    elif source_type == "From URL":
        if not url:
            return None, "Enter a CSV URL."
        try:
            df = pd.read_csv(url)
        except Exception as e:
            return None, f"Error fetching CSV: {e}"
        return df, None
    else:
        try:
            df = pd.read_csv("data/sensors.csv")
        except Exception as e:
            return None, f"Example CSV missing or unreadable: {e}"
        return df, None

df, err = load_data(data_source, uploaded_file, data_url)

if auto_refresh:
    st.sidebar.info(f"Auto refresh every {refresh_sec} seconds")
    st.experimental_rerun() if st.session_state.get("_last_refresh", 0) + refresh_sec <= time.time() else None
    st.session_state["_last_refresh"] = time.time()

# -------------------------------
# Validate data
# -------------------------------
if err:
    st.warning(err)
elif df is None or df.empty:
    st.warning("No data loaded yet.")
else:
    # Make sure essential columns exist
    required_cols = {"lat", "lon", value_column}
    if not required_cols.issubset(df.columns):
        st.error(f"CSV must have columns: {', '.join(required_cols)}. Found: {', '.join(df.columns)}")
        st.stop()

    # Drop rows with missing coords/values
    df = df.dropna(subset=["lat", "lon", value_column]).copy()

    # Clamp values for color mapping
    val_series = df[value_column].astype(float)
    vmin = min_val if min_val is not None else float(val_series.min())
    vmax = max_val if max_val is not None else float(val_series.max())
    if vmin == vmax:
        vmax = vmin + 1e-6  # avoid division by zero

    # Build a colormap (continuous)
    colormap = cm.linear.__getattr__(color_scheme).scale(vmin, vmax)
    colormap.caption = f"{value_column} scale"

    # Compute view (fit to bounds)
    min_lat, max_lat = df["lat"].min(), df["lat"].max()
    min_lon, max_lon = df["lon"].min(), df["lon"].max()
    center_lat = (min_lat + max_lat) / 2.0
    center_lon = (min_lon + max_lon) / 2.0

    # Create Folium map
    m = folium.Map(location=[center_lat, center_lon], zoom_start=12, tiles=tiles)

    # Optionally cluster
    marker_group = MarkerCluster() if cluster_markers else folium.FeatureGroup(name="Sensors")
    m.add_child(marker_group)

    # Add markers
    for _, row in df.iterrows():
        value = float(row[value_column])
        color = colormap(value)
        tooltip = None
        if show_tooltips:
            tooltip = f"Value: {value:.2f}"
            if "sensor_id" in row:
                tooltip = f"{row['sensor_id']} — {tooltip}"

        popup_lines = []
        if "sensor_id" in row:
            popup_lines.append(f"<b>Sensor:</b> {row['sensor_id']}")
        popup_lines.append(f"<b>{value_column}:</b> {value:.2f}")
        popup_lines.append(f"<b>Lat/Lon:</b> {row['lat']:.5f}, {row['lon']:.5f}")
        popup_html = "<br>".join(popup_lines)

        folium.CircleMarker(
            location=[row["lat"], row["lon"]],
            radius=marker_size,
            color=color,
            weight=line_weight,
            fill=True,
            fill_color=color,
            fill_opacity=0.85,
            tooltip=tooltip,
            popup=folium.Popup(popup_html, max_width=300)
        ).add_to(marker_group)

    # Fit map to data bounds if span is reasonable
    try:
        m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])
    except Exception:
        pass

    # Add legend
    if show_legend:
        colormap.add_to(m)

    # Layer control (if you extend later)
    folium.LayerControl().add_to(m)

    # Render
    st.markdown("### Map")
    st_map = st_folium(m, width=None, height=700, returned_objects=[])

    # Show data preview
    with st.expander("Preview data"):
        st.dataframe(df.head(50))