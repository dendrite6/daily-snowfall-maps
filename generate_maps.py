from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import os
import re
import time
import urllib.error
import urllib.request
import warnings
import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.colors as mcolors
import matplotlib.dates as mdates
from matplotlib.lines import Line2D
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

START_YEAR = 2008
END_YEAR = 2025
M_TO_INCHES = 39.3701
MIN_CLIMO_INCHES = 0.5         # Mask out trace-snow regions on % and percentile maps
TRACE_THRESHOLD_INCHES = 0.01  # Below this is unshaded (NaN) on total accumulation maps

SEASON_START_MD = (9, 30)
SEASON_END_MD = (6, 1)

SID_CACHE_PATH = "threadex_sid_cache.json"
DEPARTURE_BOUNDS = [0.1, 1, 3, 6, 12, 18, 24, 36, 48]

# Uniform basemap colors across all maps
BASEMAP_LAND_COLOR = "#f1f5f9"
BASEMAP_WATER_COLOR = "#e2e8f0"
BASEMAP_LAKE_EDGE_COLOR = "#334155"


def get_current_season_start_year(now_utc: datetime | None = None) -> int:
    """Returns the winter season start year (July–Dec -> Y, Jan–Jun -> Y-1)."""
    dt = now_utc or datetime.now(timezone.utc)
    return dt.year if dt.month >= 7 else dt.year - 1


def resolve_season_years(now_utc: datetime | None = None) -> tuple[int, int]:
    """Resolves (CURRENT_SEASON_START, CURRENT_SEASON_YEAR) with env override."""
    dt = now_utc or datetime.now(timezone.utc)
    env_override = os.environ.get("SEASON_START_YEAR")
    season_start = int(env_override) if env_override else get_current_season_start_year(dt)
    return season_start, season_start


now_utc = datetime.now(timezone.utc)
CURRENT_SEASON_START, CURRENT_SEASON_YEAR = resolve_season_years(now_utc)

# --- Snowfall Departure Color Curve Constants ---
DIFF_BOUNDS = [
    -60, -48, -36, -30, -24, -18, -12, -6, -3, -1, -0.5, -0.1,
    0,
    0.1, 0.5, 1, 3, 6, 12, 18, 24, 30, 36, 48, 60
]
DIFF_COLORS = [
    "#dc2626",  # -60" to -48" (Red)
    "#ea580c",  # -48" to -36" (Orange)
    "#f97316",  # -36" to -30" (Orange)
    "#fb923c",  # -30" to -24" (Orange)
    "#543005",  # -24" to -18" (Brown)
    "#7c3f08",  # -18" to -12" (Brown)
    "#9c5714",  # -12" to -6"  (Brown)
    "#bf7e38",  # -6"  to -3"  (Brown)
    "#d9a76a",  # -3"  to -1"  (Brown)
    "#e5be8d",  # -1"  to -0.5" (Light Brown)
    "#edd0a8",  # -0.5" to -0.1" (Light Brown)
    "#f5e2c6",  # -0.1" to 0" (Pale Light Brown)
    "#ebf5ff",  # 0"   to 0.1" (Light Blue)
    "#d6ebff",  # 0.1" to 0.5" (Light Blue)
    "#badcff",  # 0.5" to 1.0" (Light Blue)
    "#93c5fd",  # 1.0" to 3.0" (Blue)
    "#60a5fa",  # 3.0" to 6.0" (Blue)
    "#2563eb",  # 6.0" to 12.0" (Blue)
    "#1e40af",  # 12.0" to 18.0" (Blue)
    "#172554",  # 18.0" to 24.0" (Blue)
    "#c084fc",  # 24.0" to 30.0" (Purple)
    "#9333ea",  # 30.0" to 36.0" (Purple)
    "#6b21a8",  # 36.0" to 48.0" (Purple)
    "#f472b6",  # 48.0" to 60.0" (Pink)
]
DIFF_UNDER_COLOR = "#7f1d1d"  # < -60" (Dark Red)
DIFF_OVER_COLOR = "#ff1493"   # > +60" (Hot Pink)

# --- ACIS Station First-Snow Timing Constants ---
MEASURABLE_THRESHOLD = 0.1
ONE_INCH_THRESHOLD = 1.0
NEAR_RECORD_DAYS = 7
MIN_MISSING_CALENDAR_DAYS_SINCE_2024 = 365
MISSING_DATA_CUTOFF_DATE = "2024-01-01"
MAX_MISSING_BEFORE_FIRST_SNOW = 2

# Override benchmark starting season year (e.g., 1940 for the 1940/1941 season)
STATION_MIN_SEASON_OVERRIDES = {
    "KCAR": 1940,
    "KCARthr": 1940,
}

# Optional per-station bad seasons to exclude from historical record comparisons
STATION_EXCLUDED_SEASONS: dict[str, set[int]] = {
    # "KCAR": {1940},
}

# Decoupled recent / current-season fallback when primary (ThreadEx) SID has
# >= 365 missing calendar days since 2024-01-01.
RECENT_DATA_FALLBACK_SIDS: dict[str, str] = {
    "DLHthr": "KDLH",
    "UNRS2thr": "KRAP",
}

# Major CONUS metropolitan areas ordered by population (highest first): (Name, lat, lon)
MAJOR_CONUS_METROS = [
    ("New York", 40.7128, -74.0060),
    ("Los Angeles", 34.0522, -118.2437),
    ("Chicago", 41.8781, -87.6298),
    ("Dallas–Fort Worth", 32.7767, -96.7970),
    ("Houston", 29.7604, -95.3698),
    ("Washington, D.C.", 38.9072, -77.0369),
    ("Philadelphia", 39.9526, -75.1652),
    ("Miami", 25.7617, -80.1918),
    ("Atlanta", 33.7490, -84.3880),
    ("Boston", 42.3601, -71.0589),
    ("Phoenix", 33.4484, -112.0740),
    ("San Francisco", 37.7749, -122.4194),
    ("Riverside–San Bernardino", 33.9806, -117.3755),
    ("Detroit", 42.3314, -83.0458),
    ("Seattle", 47.6062, -122.3321),
    ("Minneapolis–St. Paul", 44.9778, -93.2650),
    ("San Diego", 32.7157, -117.1611),
    ("Tampa", 27.9506, -82.4572),
    ("Denver", 39.7392, -104.9903),
    ("Baltimore", 39.2904, -76.6122),
    ("St. Louis", 38.6270, -90.1994),
    ("Orlando", 28.5383, -81.3792),
    ("Charlotte", 35.2271, -80.8431),
    ("San Antonio", 29.4241, -98.4936),
    ("Portland", 45.5152, -122.6784),
    ("Sacramento", 38.5816, -121.4944),
    ("Pittsburgh", 40.4406, -79.9959),
    ("Las Vegas", 36.1699, -115.1398),
    ("Cincinnati", 39.1031, -84.5120),
    ("Kansas City", 39.0997, -94.5786),
    ("Columbus", 39.9612, -82.9988),
    ("Indianapolis", 39.7684, -86.1581),
    ("Cleveland", 41.4993, -81.6944),
    ("Nashville", 36.1627, -86.7816),
    ("Salt Lake City", 40.7608, -111.8910),
    ("Milwaukee", 43.0389, -87.9065),
    ("Raleigh", 35.7796, -78.6382),
    ("Buffalo", 42.8864, -78.8784),
    ("Hartford", 41.7658, -72.6734),
    ("Rochester", 43.1566, -77.6088),
    ("Omaha", 41.2565, -95.9345),
    ("Grand Rapids", 42.9634, -85.6681),
    ("Boise", 43.6150, -116.2023),
]

# --- Target Weather Stations (ACIS): ThreadEx ('thr') & Auto-Resolved Sites ---
# Format: "City, ST": (historical_por_sid_or_None, lat, lon)
STATIONS = {
    # --- Maryland & Washington, D.C. ---
    "Baltimore, MD": ("BWIthr", 39.1754, -76.6683),
    "Washington, DC": ("DCAthr", 38.8472, -77.0344),
    "Salisbury, MD": (None, 38.3406, -75.5103),
    "Hagerstown, MD": (None, 39.7078, -77.7294),
    "Ocean City, MD": (None, 38.3365, -75.0849),

    # --- Kentucky ---
    "Louisville, KY": (None, 38.1811, -85.7392),
    "Lexington, KY": (None, 38.0408, -84.6058),
    "Bowling Green, KY": (None, 36.9642, -86.4197),
    "Paducah, KY": (None, 37.0608, -88.7739),
    "Jackson, KY": (None, 37.5914, -83.3144),
    "Covington, KY": (None, 39.0837, -84.5086),

    # --- Minnesota & Upper Midwest ---
    "Minneapolis-St Paul, MN": (None, 44.8831, -93.2289),
    "Duluth, MN": ("DLHthr", 46.8369, -92.1833),
    "Rochester, MN": (None, 43.9083, -92.5000),
    "St. Cloud, MN": (None, 45.5464, -94.0597),
    "International Falls, MN": (None, 48.5661, -93.4031),
    "Fargo, ND": (None, 46.9253, -96.8150),
    "Bismarck, ND": ("BISthr", 46.7825, -100.7572),
    "Grand Forks, ND": (None, 47.9492, -97.1761),
    "Sioux Falls, SD": (None, 43.5778, -96.7519),
    "Rapid City, SD": ("UNRS2thr", 44.0453, -103.0572),
    "Aberdeen, SD": ("ABRthr", 45.4492, -98.4217),
    "Omaha, NE": (None, 41.3103, -95.8992),
    "Lincoln, NE": (None, 40.8508, -96.7592),
    "North Platte, NE": (None, 41.1261, -100.6836),
    "Wichita, KS": (None, 37.6475, -97.4300),
    "Topeka, KS": (None, 39.0725, -95.6261),
    "Dodge City, KS": (None, 37.7633, -99.9656),

    # --- Great Lakes & Midwest ---
    "Chicago, IL": ("CHIthr", 41.9742, -87.9073),
    "Peoria, IL": (None, 40.6675, -89.6839),
    "Rockford, IL": (None, 42.1953, -89.0972),
    "Springfield, IL": (None, 39.8442, -89.6778),
    "Milwaukee, WI": (None, 42.9467, -87.8969),
    "Madison, WI": (None, 43.1406, -89.3450),
    "Green Bay, WI": (None, 44.4850, -88.1294),
    "La Crosse, WI": (None, 43.8794, -91.2561),
    "Des Moines, IA": (None, 41.5339, -93.6531),
    "Cedar Rapids, IA": (None, 41.8847, -91.7108),
    "Davenport, IA": (None, 41.6108, -90.5881),
    "St. Louis, MO": (None, 38.7525, -90.3736),
    "Kansas City, MO": (None, 39.2975, -94.7308),
    "Springfield, MO": (None, 37.2397, -93.3897),
    "Detroit, MI": ("DTWthr", 42.2078, -83.3561),
    "Grand Rapids, MI": (None, 42.8808, -85.5228),
    "Marquette, MI": (None, 46.3536, -87.3953),
    "Sault Ste. Marie, MI": (None, 46.2508, -84.4725),
    "Alpena, MI": ("APNthr", 45.0781, -83.5603),
    "Indianapolis, IN": (None, 39.7072, -86.2803),
    "Fort Wayne, IN": (None, 40.9689, -85.1856),
    "South Bend, IN": (None, 41.7089, -86.3172),
    "Cleveland, OH": (None, 41.4050, -81.8528),
    "Columbus, OH": (None, 39.9914, -82.8808),
    "Cincinnati, OH": (None, 39.0489, -84.6678),
    "Toledo, OH": (None, 41.5886, -83.8078),
    "Akron-Canton, OH": ("CAKthr", 40.9161, -81.4422),

    # --- Mid-Atlantic, Northeast & New England ---
    "New York Central Park, NY": ("NYCthr", 40.7789, -73.9692),
    "Buffalo, NY": ("BUFthr", 42.9408, -78.7322),
    "Albany, NY": ("ALBthr", 42.7483, -73.8017),
    "Rochester, NY": ("ROCthr", 43.1189, -77.6725),
    "Syracuse, NY": (None, 43.1111, -76.1064),
    "Binghamton, NY": ("BGMthr", 42.2086, -75.9797),
    "Pittsburgh, PA": (None, 40.4847, -80.2144),
    "Philadelphia, PA": (None, 39.8733, -75.2267),
    "Harrisburg, PA": (None, 40.2172, -76.7633),
    "Erie, PA": (None, 42.0822, -80.1739),
    "Allentown, PA": ("ABEthr", 40.6522, -75.4408),
    "Scranton/Wilkes-Barre, PA": ("AVPthr", 41.3383, -75.7233),
    "Newark, NJ": (None, 40.6895, -74.1745),
    "Atlantic City, NJ": ("ACYthr", 39.4489, -74.5761),
    "Wilmington, DE": (None, 39.6744, -75.6056),
    "Boston, MA": ("BOSthr", 42.3606, -71.0097),
    "Worcester, MA": (None, 42.2706, -71.8731),
    "Hartford, CT": (None, 41.9381, -72.6825),
    "Providence, RI": (None, 41.7222, -71.4283),
    "Burlington, VT": (None, 44.4681, -73.1503),
    "Concord, NH": (None, 43.2053, -71.5022),
    "Portland, ME": (None, 43.6456, -70.3086),
    "Caribou, ME": (None, 46.8689, -68.0175),
    "Bangor, ME": ("BGRthr", 44.8075, -68.8281),

    # --- Southeast, Appalachians & South Central ---
    "Charleston, WV": (None, 38.3731, -81.5936),
    "Beckley, WV": ("BKWthr", 37.7872, -81.1242),
    "Elkins, WV": (None, 38.8894, -79.8572),
    "Richmond, VA": (None, 37.5052, -77.3197),
    "Roanoke, VA": (None, 37.3256, -79.9753),
    "Norfolk, VA": (None, 36.9033, -76.1922),
    "Charlotte, NC": (None, 35.2225, -80.9544),
    "Raleigh-Durham, NC": (None, 35.8922, -78.7819),
    "Asheville, NC": ("AVLthr", 35.4361, -82.5417),
    "Greenville-Spartanburg, SC": (None, 34.8956, -82.2189),
    "Columbia, SC": (None, 33.9419, -81.1181),
    "Atlanta, GA": ("ATLthr", 33.6300, -84.4419),
    "Augusta, GA": ("AGSthr", 33.3692, -81.9644),
    "Nashville, TN": (None, 36.1189, -86.6892),
    "Knoxville, TN": (None, 35.8111, -83.9942),
    "Chattanooga, TN": (None, 35.0353, -85.2039),
    "Memphis, TN": (None, 35.0564, -89.9864),
    "Birmingham, AL": ("BHMthr", 33.5656, -86.7503),
    "Huntsville, AL": ("HSVthr", 34.6372, -86.7861),
    "Little Rock, AR": (None, 34.7269, -92.2397),
    "Dallas-Fort Worth, TX": ("DFWthr", 32.7767, -96.7970),
    "Baton Rouge, LA": ("BTRthr", 30.5328, -91.1506),
    "Miami, FL": ("MIAthr", 25.7881, -80.3169),

    # --- Northern Plains / Select Western ---
    "Denver, CO": ("DENthr", 39.8561, -104.6737),
    "Cheyenne, WY": (None, 41.1525, -104.8064),
    "Havre, MT": ("HVRthr", 48.5428, -109.7633),
    "Seattle, WA": ("SEAthr", 47.4447, -122.3136),
}

STATUS_COLORS = {
    "BROKEN": "#dc2626",
    "PAST_RECORD_NO_SNOW": "#f97316",
    "PREV_WITHIN_7D": "#7c3aed",
    "ENTERING_7D": "#2563eb",
}

BASE_URL = "https://www.nohrsc.noaa.gov/snowfall_v2/data"
CACHE_DIR = "nohrsc_cache"
os.makedirs(CACHE_DIR, exist_ok=True)


def add_uniform_basemap(
    ax,
    lake_linewidth: float = 0.7,
    is_light_basemap: bool = True,
) -> None:
    """Applies identical land, ocean, lake, state, coastline, and border styling."""
    ax.add_feature(cfeature.LAND, facecolor=BASEMAP_LAND_COLOR, zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor=BASEMAP_WATER_COLOR, zorder=0)
    ax.add_feature(
        cfeature.LAKES,
        facecolor=BASEMAP_WATER_COLOR,
        edgecolor=BASEMAP_LAKE_EDGE_COLOR,
        linewidth=lake_linewidth,
        zorder=2,
    )

    state_color = "#475569" if is_light_basemap else "#1e293b"
    state_lw = 0.85 if is_light_basemap else 0.95
    halo_color = "none" if is_light_basemap else "#ffffff"

    states = ax.add_feature(
        cfeature.STATES,
        edgecolor=state_color,
        linewidth=state_lw,
        facecolor="none",
        zorder=3.2,
    )
    if halo_color != "none":
        states.set_path_effects([
            pe.Stroke(linewidth=1.8, foreground=halo_color, alpha=0.55),
            pe.Normal(),
        ])

    ax.add_feature(cfeature.COASTLINE, edgecolor="#0f172a", linewidth=1.1, zorder=3.3)
    ax.add_feature(cfeature.BORDERS, edgecolor="#0f172a", linewidth=1.2, zorder=3.4)


def add_crisp_borders(ax, is_light_basemap: bool = False) -> None:
    """Draws state, coastline, and border lines with optional halo for dark/saturated fills."""
    state_color = "#475569" if is_light_basemap else "#1e293b"
    state_lw = 0.85 if is_light_basemap else 0.95
    halo_color = "none" if is_light_basemap else "#ffffff"

    states = ax.add_feature(
        cfeature.STATES,
        edgecolor=state_color,
        linewidth=state_lw,
        facecolor="none",
        zorder=3.2,
    )
    if halo_color != "none":
        states.set_path_effects([
            pe.Stroke(linewidth=1.8, foreground=halo_color, alpha=0.55),
            pe.Normal(),
        ])

    ax.add_feature(cfeature.COASTLINE, edgecolor="#0f172a", linewidth=1.1, zorder=3.3)
    ax.add_feature(cfeature.BORDERS, edgecolor="#0f172a", linewidth=1.2, zorder=3.4)


def format_season(start_year: int | None) -> str:
    """Formats a winter season starting in start_year as 'YYYY/YYYY+1'."""
    if start_year is None:
        return "N/A"
    return f"{start_year}/{start_year + 1}"


def calendar_year_for_season_month(season_start_year: int, month: int) -> int:
    """Maps a season month (Sep–Dec or Jan–Jun) to its actual calendar year."""
    return season_start_year if month >= 9 else season_start_year + 1


def clamp_to_season_window(dt: datetime) -> datetime:
    """Clamps a date into the active Sept 30 – June 1 season window."""
    if dt.month >= 9:
        start_dt = datetime(dt.year, 9, 30, tzinfo=timezone.utc)
        end_dt = datetime(dt.year + 1, 6, 1, tzinfo=timezone.utc)
    elif dt.month <= 6:
        start_dt = datetime(dt.year - 1, 9, 30, tzinfo=timezone.utc)
        end_dt = datetime(dt.year, 6, 1, tzinfo=timezone.utc)
    else:
        return datetime(dt.year, 6, 1, tzinfo=timezone.utc)

    if dt < start_dt:
        return start_dt
    if dt > end_dt:
        return end_dt
    return dt


def fetch_season_file(season_start_year: int, month: int, day: int) -> str | None:
    """
    Downloads a NOHRSC season-to-date NetCDF file for season_start_year (Sept 30)
    through (month, day) of the appropriate calendar year.
    """
    if month == 9 and day == 30:
        return None

    end_year = calendar_year_for_season_month(season_start_year, month)
    md_str = f"{month:02d}{day:02d}"
    m_str = f"{month:02d}"
    filename = f"sfav2_CONUS_{season_start_year}093012_to_{end_year}{md_str}12.nc"
    local_path = os.path.join(CACHE_DIR, filename)
    url = f"{BASE_URL}/{end_year}{m_str}/{filename}"

    if not os.path.exists(local_path):
        try:
            print(f"Downloading {filename}...")
            urllib.request.urlretrieve(url, local_path)
        except urllib.error.HTTPError as e:
            print(f"Skipping {format_season(season_start_year)} ({md_str}, HTTP {e.code}): {url}")
            return None
    return local_path


def build_season_md_list(ref_start_year: int = CURRENT_SEASON_START) -> list[tuple[int, int]]:
    """Returns sequential (month, day) pairs from Sept 30 through June 1 of ref_start_year + 1."""
    days: list[tuple[int, int]] = []
    curr = datetime(ref_start_year, SEASON_START_MD[0], SEASON_START_MD[1], tzinfo=timezone.utc)
    end_limit = datetime(ref_start_year + 1, SEASON_END_MD[0], SEASON_END_MD[1], tzinfo=timezone.utc)
    while curr <= end_limit:
        days.append((curr.month, curr.day))
        curr += timedelta(days=1)
    return days


def find_top_record_metros(
    lats: np.ndarray,
    lons: np.ndarray,
    rec_map: np.ndarray,
    metros: list[tuple[str, float, float]],
    record_value: int,
    radius_deg: float = 0.25,
    top_n: int = 5,
) -> list[tuple[str, float, float]]:
    """Returns up to top_n most populated metros matching `record_value` (-1 or 1)."""
    lat_1d = np.asarray(lats).squeeze()
    lon_1d = np.asarray(lons).squeeze()

    if lat_1d.ndim == 1 and lon_1d.ndim == 1:
        lon_grid, lat_grid = np.meshgrid(lon_1d, lat_1d)
    else:
        lat_grid, lon_grid = np.asarray(lats), np.asarray(lons)

    matched: list[tuple[str, float, float]] = []
    for city_name, c_lat, c_lon in metros:
        dist_sq = (lat_grid - c_lat) ** 2 + (lon_grid - c_lon) ** 2
        near_mask = dist_sq <= (radius_deg ** 2)
        is_match = False

        if not np.any(near_mask):
            idx = np.unravel_index(np.argmin(dist_sq), dist_sq.shape)
            val = rec_map[idx]
            if not np.isnan(val) and val == record_value:
                is_match = True
        else:
            near_vals = rec_map[near_mask]
            valid_near = near_vals[~np.isnan(near_vals)]
            if valid_near.size > 0 and np.mean(valid_near == record_value) >= 0.5:
                is_match = True

        if is_match:
            matched.append((city_name, c_lat, c_lon))
            if len(matched) >= top_n:
                break

    return matched


def _plot_transparent_bordered_circles(ax, metro_objs: list[tuple[str, float, float]]) -> None:
    """Plots small unlabeled circles with transparent fill and a white stroke with dark edge."""
    if not metro_objs:
        return
    scatter = ax.scatter(
        [m[2] for m in metro_objs],
        [m[1] for m in metro_objs],
        s=48,
        marker="o",
        facecolor="none",
        edgecolor="white",
        linewidth=1.7,
        transform=ccrs.PlateCarree(),
        zorder=6,
    )
    scatter.set_path_effects([
        pe.Stroke(linewidth=3.4, foreground="#0f172a"),
        pe.Stroke(linewidth=1.9, foreground="white"),
        pe.Normal(),
    ])


def _plot_transparent_bordered_stars(ax, star_objs: list[tuple[str, float, float]]) -> None:
    """Plots unlabeled star markers with transparent fill and a white stroke with dark edge."""
    if not star_objs:
        return
    scatter = ax.scatter(
        [s[2] for s in star_objs],
        [s[1] for s in star_objs],
        s=170,
        marker="*",
        facecolor="none",
        edgecolor="white",
        linewidth=1.7,
        transform=ccrs.PlateCarree(),
        zorder=7,
    )
    scatter.set_path_effects([
        pe.Stroke(linewidth=3.6, foreground="#0f172a"),
        pe.Stroke(linewidth=2.0, foreground="white"),
        pe.Normal(),
    ])


def find_metro_record_departures(
    lats: np.ndarray,
    lons: np.ndarray,
    record_map: np.ndarray,
    signed_departure: np.ndarray,
    metros: list[tuple[str, float, float]],
    record_value: int,
    radius_deg: float = 0.25,
) -> list[tuple[str, float, float, float]]:
    """Returns (city_name, lat, lon, departure_inches) for metros matching `record_value`."""
    lat_1d = np.asarray(lats).squeeze()
    lon_1d = np.asarray(lons).squeeze()

    if lat_1d.ndim == 1 and lon_1d.ndim == 1:
        lon_grid, lat_grid = np.meshgrid(lon_1d, lat_1d)
    else:
        lat_grid, lon_grid = np.asarray(lats), np.asarray(lons)

    matches: list[tuple[str, float, float, float]] = []
    for city_name, c_lat, c_lon in metros:
        dist_sq = (lat_grid - c_lat) ** 2 + (lon_grid - c_lon) ** 2
        near_mask = dist_sq <= (radius_deg ** 2)

        if not np.any(near_mask):
            idx = np.unravel_index(np.argmin(dist_sq), dist_sq.shape)
            val = record_map[idx]
            if not np.isnan(val) and val == record_value and not np.isnan(signed_departure[idx]):
                matches.append((city_name, c_lat, c_lon, float(signed_departure[idx])))
        else:
            near_rec = record_map[near_mask]
            valid_rec = near_rec[~np.isnan(near_rec)]
            if valid_rec.size > 0 and np.mean(valid_rec == record_value) >= 0.5:
                matching_mask = near_mask & (record_map == record_value) & (~np.isnan(signed_departure))
                if np.any(matching_mask):
                    dep_val = float(np.nanmean(signed_departure[matching_mask]))
                    matches.append((city_name, c_lat, c_lon, dep_val))

    return matches


def extract_extreme_neighborhood(
    lons: np.ndarray,
    lats: np.ndarray,
    signed_departure: np.ndarray,
    mode: str,
    radius_deg: float = 0.35,
    search_window_deg: float = 2.0,
    min_neighbors: int = 3,
) -> tuple[float, float, float] | None:
    """
    Computes a small-radius (~24-mi radius) neighborhood-averaged extreme
    departure around the active record region rather than a single grid cell.
    """
    valid = ~np.isnan(signed_departure)
    if not np.any(valid):
        return None

    lon_arr = np.asarray(lons)
    lat_arr = np.asarray(lats)
    if lon_arr.ndim == 1 and lat_arr.ndim == 1:
        lon_grid, lat_grid = np.meshgrid(lon_arr, lat_arr)
    else:
        lon_grid, lat_grid = lon_arr, lat_arr

    raw_flat = int(np.nanargmax(signed_departure) if mode == "max" else np.nanargmin(signed_departure))
    raw_idx = np.unravel_index(raw_flat, signed_departure.shape)
    seed_lat = float(lat_grid[raw_idx])
    seed_lon = float(lon_grid[raw_idx])

    near_seed = valid & ((lat_grid - seed_lat) ** 2 + (lon_grid - seed_lon) ** 2 <= (search_window_deg ** 2))
    cand_indices = np.argwhere(near_seed)

    r_sq = radius_deg ** 2
    best_val = None
    best_lat = None
    best_lon = None

    for r_idx, c_idx in cand_indices:
        c_lat = float(lat_grid[r_idx, c_idx])
        c_lon = float(lon_grid[r_idx, c_idx])
        mask = valid & ((lat_grid - c_lat) ** 2 + (lon_grid - c_lon) ** 2 <= r_sq)
        if np.sum(mask) < min_neighbors:
            continue
        neighborhood_mean = float(np.nanmean(signed_departure[mask]))
        if best_val is None:
            best_val, best_lat, best_lon = neighborhood_mean, c_lat, c_lon
        elif mode == "max" and neighborhood_mean > best_val:
            best_val, best_lat, best_lon = neighborhood_mean, c_lat, c_lon
        elif mode == "min" and neighborhood_mean < best_val:
            best_val, best_lat, best_lon = neighborhood_mean, c_lat, c_lon

    if best_val is not None:
        return best_val, best_lat, best_lon

    return float(signed_departure[raw_idx]), seed_lat, seed_lon


def plot_single_record_departure_map(
    lons: np.ndarray,
    lats: np.ndarray,
    values_in: np.ndarray,
    colors: list[str],
    over_color: str,
    title: str,
    cbar_title: str,
    out_filename: str,
    metro_objs: list[tuple[str, float, float, float]] | None = None,
    star_objs: list[tuple[str, float, float]] | None = None,
    star_label: str = "Extreme (~24-mi radius avg)",
    callout_text: str | None = None,
) -> None:
    proj = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
    fig, ax = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj}, dpi=200)
    ax.set_extent([-125, -63.5, 24, 50], crs=ccrs.PlateCarree())
    add_uniform_basemap(ax, lake_linewidth=0.7, is_light_basemap=True)

    cmap = mcolors.ListedColormap(colors)
    cmap.set_bad(alpha=0.0)
    cmap.set_over(over_color)
    norm = mcolors.BoundaryNorm(DEPARTURE_BOUNDS, ncolors=cmap.N)

    mesh = ax.pcolormesh(
        lons, lats, values_in,
        transform=ccrs.PlateCarree(), cmap=cmap, norm=norm, shading="auto", zorder=1
    )

    if metro_objs:
        _plot_transparent_bordered_circles(ax, [(m[0], m[1], m[2]) for m in metro_objs])
    if star_objs:
        _plot_transparent_bordered_stars(ax, star_objs)

    legend_bg = FancyBboxPatch(
        (0.875, 0.045), 0.095, 0.895,
        boxstyle="round,pad=0.008,rounding_size=0.01",
        transform=ax.transAxes,
        facecolor=(1.0, 1.0, 1.0, 0.55),
        edgecolor=(0.5, 0.5, 0.5, 0.35),
        linewidth=0.6,
        zorder=4,
    )
    ax.add_patch(legend_bg)

    cax = ax.inset_axes([0.905, 0.07, 0.022, 0.79], zorder=5)
    cbar = fig.colorbar(
        mesh, cax=cax, orientation="vertical",
        extend="max", extendfrac=0.045, ticks=DEPARTURE_BOUNDS, spacing="uniform"
    )
    cbar.ax.set_yticklabels([f'{b:g}"' for b in DEPARTURE_BOUNDS], fontsize=7.5)
    cax.set_title(cbar_title, fontsize=8.5, fontweight="bold", pad=10)

    marker_handles = [
        Line2D(
            [0], [0], marker="o", color="none", label="Major Metro (Record)",
            markerfacecolor="none", markeredgecolor="#0f172a", markeredgewidth=1.8, markersize=8,
        ),
        Line2D(
            [0], [0], marker="*", color="none", label=star_label,
            markerfacecolor="none", markeredgecolor="#0f172a", markeredgewidth=1.8, markersize=12,
        ),
    ]
    marker_legend = ax.legend(
        handles=marker_handles,
        loc="lower right",
        bbox_to_anchor=(0.865, 0.03),
        fontsize=8.8,
        frameon=True,
        facecolor="white",
        edgecolor="#334155",
        framealpha=0.94,
    )
    marker_legend.get_frame().set_linewidth(0.9)
    marker_legend.set_zorder(10)

    if callout_text:
        ax.text(
            0.02, 0.03,
            callout_text,
            transform=ax.transAxes,
            fontsize=8.8,
            fontweight="bold",
            color="#0f172a",
            ha="left",
            va="bottom",
            zorder=10,
            bbox=dict(
                boxstyle="round,pad=0.35",
                facecolor="white",
                edgecolor="#334155",
                linewidth=0.9,
                alpha=0.94,
            ),
        )

    plt.title(title, fontsize=13.5, fontweight="bold", pad=12)
    plt.tight_layout()
    plt.savefig(out_filename, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved map: {out_filename}")


# 1. Determine target date (NOHRSC publishes 12Z data ~13-14 UTC; fallback 1 day if delayed)
candidate_dt = now_utc if now_utc.hour >= 14 else now_utc - timedelta(days=1)
target_dt = clamp_to_season_window(candidate_dt)

path_current = fetch_season_file(CURRENT_SEASON_START, target_dt.month, target_dt.day)
if not path_current and not (target_dt.month == 9 and target_dt.day == 30):
    print(f"Data for {target_dt.strftime('%m-%d')} not ready yet; falling back 1 day...")
    target_dt = clamp_to_season_window(target_dt - timedelta(days=1))
    path_current = fetch_season_file(CURRENT_SEASON_START, target_dt.month, target_dt.day)

if path_current:
    ds_current = xr.open_dataset(path_current)
    snow_current = ds_current["Data"].values * M_TO_INCHES
    stop_str = ds_current["Data"].attrs.get("stop_date", "")
    try:
        file_end_dt = datetime.strptime(stop_str, "%Y-%m-%d %H:%M:%S %Z")
    except ValueError:
        file_end_dt = datetime(
            calendar_year_for_season_month(CURRENT_SEASON_START, target_dt.month),
            target_dt.month,
            target_dt.day,
        )
else:
    june1_fallback = fetch_season_file(END_YEAR, 6, 1)
    if not june1_fallback:
        raise RuntimeError("Could not retrieve current season or fallback grid dataset.")
    ds_current = xr.open_dataset(june1_fallback)
    snow_current = np.zeros_like(ds_current["Data"].values, dtype=float)
    file_end_dt = datetime(CURRENT_SEASON_START, 9, 30)

formatted_date = f"{file_end_dt.strftime('%b')} {file_end_dt.day}"
current_season_label = format_season(CURRENT_SEASON_START)
target_md = (file_end_dt.month, file_end_dt.day)


def plot_diff_map(data: np.ndarray, title: str, filename: str, label: str) -> None:
    proj = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
    fig, ax = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj}, dpi=150)
    ax.set_extent([-125, -63.5, 24, 50], crs=ccrs.PlateCarree())
    add_uniform_basemap(ax, lake_linewidth=0.7, is_light_basemap=True)

    cmap_diff = mcolors.ListedColormap(DIFF_COLORS)
    cmap_diff.set_under(DIFF_UNDER_COLOR)
    cmap_diff.set_over(DIFF_OVER_COLOR)
    norm_diff = mcolors.BoundaryNorm(DIFF_BOUNDS, ncolors=cmap_diff.N)

    mesh = ax.pcolormesh(
        ds_current["lon"], ds_current["lat"], data, transform=ccrs.PlateCarree(),
        cmap=cmap_diff, norm=norm_diff, shading="auto", zorder=1
    )

    legend_bg = FancyBboxPatch(
        (0.875, 0.045), 0.095, 0.895,
        boxstyle="round,pad=0.008,rounding_size=0.01",
        transform=ax.transAxes,
        facecolor=(1.0, 1.0, 1.0, 0.50),
        edgecolor=(0.5, 0.5, 0.5, 0.35),
        linewidth=0.6,
        zorder=4,
    )
    ax.add_patch(legend_bg)

    cax = ax.inset_axes([0.905, 0.07, 0.022, 0.79], zorder=5)
    cbar = fig.colorbar(
        mesh, cax=cax, orientation="vertical",
        extend="both", extendfrac=0.035, ticks=DIFF_BOUNDS, spacing="uniform"
    )
    cbar.ax.set_yticklabels([f'{b:g}"' for b in DIFF_BOUNDS], fontsize=6.5)
    cax.set_title(label, fontsize=8.5, fontweight="bold", pad=10)

    plt.title(f"{title}\n(Accumulation: Sept 30 – {formatted_date})", fontsize=14, fontweight="bold", pad=12)
    plt.tight_layout()
    plt.savefig(filename, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved map: {filename}")


# 2. Download historical season-to-date datasets for target_md (Sept 30 -> target month/day)
historical_arrays = []
valid_seasons = []

for yr in range(START_YEAR, END_YEAR + 1):
    season_lbl = format_season(yr)
    if target_md == SEASON_START_MD:
        snow_hist = np.zeros_like(snow_current, dtype=float)
        historical_arrays.append(snow_hist)
        valid_seasons.append(season_lbl)
        continue

    path = fetch_season_file(yr, target_md[0], target_md[1])
    if path:
        with xr.open_dataset(path) as ds:
            snow_hist = ds["Data"].values * M_TO_INCHES
            historical_arrays.append(snow_hist)
            valid_seasons.append(season_lbl)

            snow_diff_individual = snow_current - snow_hist
            snow_diff_individual = np.where((snow_current > 0) | (snow_hist > 0), snow_diff_individual, np.nan)
            plot_diff_map(
                snow_diff_individual,
                f"NOHRSC Season-to-Date Snowfall Difference: {current_season_label} vs. {season_lbl}\n"
                f"[Brown/Orange/Red = Below {season_lbl} | Blue/Purple/Pink = Above {season_lbl}]",
                f"snowfall_diff_{CURRENT_SEASON_START}_vs_{yr}.png",
                "Departure\n(in.)"
            )

if not historical_arrays:
    raise RuntimeError("No historical NOHRSC season-to-date files were available.")

hist_stack = np.stack(historical_arrays, axis=0)
climo_range = f"{valid_seasons[0]}–{valid_seasons[-1]}"

with warnings.catch_warnings():
    warnings.simplefilter("ignore", category=RuntimeWarning)
    climo_mean_values = np.nanmean(hist_stack, axis=0)

# 3A. Snowfall Departure (Inches)
snow_anomaly = snow_current - climo_mean_values
snow_anomaly = np.where((snow_current > 0) | (climo_mean_values > 0), snow_anomaly, np.nan)

plot_diff_map(
    snow_anomaly,
    f"NOHRSC {current_season_label} Season-to-Date Snowfall vs. {climo_range} Mean\n"
    f"[Brown/Orange/Red = Below Average | Blue/Purple/Pink = Above Average]",
    f"snowfall_anomaly_{CURRENT_SEASON_START}_vs_climo.png",
    "Departure\n(in.)"
)

# 3B. Percent of Normal (Season-to-Date)
with warnings.catch_warnings(), np.errstate(divide="ignore", invalid="ignore"):
    warnings.simplefilter("ignore", category=RuntimeWarning)
    pct_of_normal = np.where(
        climo_mean_values >= MIN_CLIMO_INCHES,
        (snow_current / climo_mean_values) * 100.0,
        np.nan,
    )

bounds_pct = [1, 5, 10, 25, 50, 75, 100, 125, 150, 200, 300]
colors_12 = [
    "#99000d", "#f16913", "#543005", "#8c510a", "#bf812d", "#dfc27d",
    "#f6e8c3", "#deebf7", "#6baed6", "#084594", "#6a51a3", "#f768a1",
]
cmap_pct = mcolors.ListedColormap(colors_12[1:-1])
cmap_pct.set_under(colors_12[0])
cmap_pct.set_over(colors_12[-1])
norm_pct = mcolors.BoundaryNorm(bounds_pct, ncolors=cmap_pct.N)

proj = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
fig, ax = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj}, dpi=150)
ax.set_extent([-125, -63.5, 24, 50], crs=ccrs.PlateCarree())
add_uniform_basemap(ax, lake_linewidth=0.7, is_light_basemap=True)

mesh_pct = ax.pcolormesh(
    ds_current["lon"], ds_current["lat"], pct_of_normal,
    transform=ccrs.PlateCarree(), cmap=cmap_pct, norm=norm_pct, shading="auto", zorder=1
)

legend_bg = FancyBboxPatch(
    (0.875, 0.045), 0.095, 0.895,
    boxstyle="round,pad=0.008,rounding_size=0.01",
    transform=ax.transAxes,
    facecolor=(1.0, 1.0, 1.0, 0.50),
    edgecolor=(0.5, 0.5, 0.5, 0.35),
    linewidth=0.6,
    zorder=4,
)
ax.add_patch(legend_bg)

cax = ax.inset_axes([0.905, 0.07, 0.022, 0.79], zorder=5)
cbar_pct = fig.colorbar(
    mesh_pct, cax=cax, orientation="vertical",
    extend="both", extendfrac=0.035, ticks=bounds_pct, spacing="proportional"
)
right_labels = ["" if b == 5 else f"{b}%" for b in bounds_pct]
cbar_pct.ax.set_yticklabels(right_labels, fontsize=8)
for lbl in cbar_pct.ax.get_yticklabels():
    if lbl.get_text() == "1%":
        lbl.set_verticalalignment("top")

sec_ax = cbar_pct.ax.secondary_yaxis("left")
sec_ax.set_yticks([5])
sec_ax.set_yticklabels(["5%"], fontsize=8)
cax.set_title("% of\nNormal", fontsize=8.5, fontweight="bold", pad=10)

plt.title(
    f"NOHRSC {current_season_label} Season-to-Date Snowfall: Percent of Normal ({climo_range} Mean)\n"
    f"(Accumulation: Sept 30 – {formatted_date} | Masked where normal < {MIN_CLIMO_INCHES}\")",
    fontsize=14, fontweight="bold", pad=12
)
plt.tight_layout()
plt.savefig(f"snowfall_pct_of_normal_{CURRENT_SEASON_START}.png", bbox_inches="tight")
plt.close(fig)
print(f"Saved map: snowfall_pct_of_normal_{CURRENT_SEASON_START}.png")

# 3C. Snowfall Percentile (with 25th-75th diagonal hatching)
valid_mask = ~np.isnan(hist_stack) & ~np.isnan(snow_current[None, :, :])
n_valid = np.sum(valid_mask, axis=0)
less_count = np.sum(valid_mask & (hist_stack < snow_current[None, :, :]), axis=0)
equal_count = np.sum(valid_mask & (hist_stack == snow_current[None, :, :]), axis=0)

with warnings.catch_warnings(), np.errstate(divide="ignore", invalid="ignore"):
    warnings.simplefilter("ignore", category=RuntimeWarning)
    pctl_values = np.where(
        n_valid > 0,
        ((less_count + 0.5 * equal_count) / n_valid) * 100.0,
        np.nan,
    )

active_snow_mask = ~np.isnan(snow_current) & ((snow_current >= 0.1) | (climo_mean_values >= MIN_CLIMO_INCHES))
pctl_masked = np.where(active_snow_mask, pctl_values, np.nan)

snow_percentile = xr.DataArray(
    pctl_masked,
    coords={"lat": ds_current["lat"], "lon": ds_current["lon"]},
    dims=["lat", "lon"],
)

bounds_pctl = [0, 1, 10, 25, 75, 90, 99, 100]
stepped_colors = ["#543005", "#a6611a", "#dfc27d", "#ffffff", "#9ecae1", "#2171b5", "#08306b"]
cmap_pctl = mcolors.ListedColormap(stepped_colors)
norm_pctl = mcolors.BoundaryNorm(bounds_pctl, ncolors=cmap_pctl.N, clip=True)

proj = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
fig, ax = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj}, dpi=300)
ax.set_extent([-125, -66.5, 24, 50], crs=ccrs.PlateCarree())
add_uniform_basemap(ax, lake_linewidth=0.7, is_light_basemap=True)

mesh_pctl = ax.pcolormesh(
    ds_current["lon"], ds_current["lat"], snow_percentile,
    transform=ccrs.PlateCarree(), cmap=cmap_pctl, norm=norm_pctl, shading="auto", zorder=1
)

hatch_mask = np.where((snow_percentile >= 25) & (snow_percentile <= 75), 1, 0)
if np.any(hatch_mask):
    with plt.rc_context({"hatch.linewidth": 0.15}):
        ax.contourf(
            ds_current["lon"], ds_current["lat"], hatch_mask,
            levels=[0.5, 1.5], hatches=["///////"], colors="none",
            transform=ccrs.PlateCarree(), zorder=2
        )

cbar_pctl = plt.colorbar(
    mesh_pctl, ax=ax, orientation="horizontal",
    pad=0.04, shrink=0.8, ticks=bounds_pctl, spacing="uniform"
)
cbar_pctl.ax.set_xticklabels(["0", "1st", "10th", "25th", "75th", "90th", "99th", "100th"])

with plt.rc_context({"hatch.linewidth": 0.15}):
    rect = mpatches.Rectangle(
        (3.0 / 7.0, 0.0), 1.0 / 7.0, 1.0,
        facecolor="none", hatch="///////", edgecolor="#555555", linewidth=0.5,
        transform=cbar_pctl.ax.transAxes
    )
    cbar_pctl.ax.add_patch(rect)

plt.title(
    f"NOHRSC {current_season_label} Season-to-Date Snowfall Percentile ({climo_range} Baseline)\n"
    f"(Accumulation: Sept 30 – {formatted_date})",
    fontsize=14, fontweight="bold", pad=12
)
plt.tight_layout()
plt.savefig(f"snowfall_percentile_{CURRENT_SEASON_START}.png", bbox_inches="tight")
plt.close(fig)
print(f"Saved map: snowfall_percentile_{CURRENT_SEASON_START}.png")

# 3D & 3E. Season-to-Date Total Snowfall & Climatological Mean
bounds_acc_in = [
    0.01, 0.1, 1.0, 2.0, 6.0, 12.0, 24.0, 36.0, 48.0,
    72.0, 96.0, 120.0, 180.0, 240.0, 360.0, 480.0, 600.0
]
tick_labels_acc = [
    "trace", "0.1 in.", "1 in.", "2 in.", "6 in.",
    "1 ft.", "2 ft.", "3 ft.", "4 ft.", "6 ft.", "8 ft.",
    "10 ft.", "15 ft.", "20 ft.", "30 ft.", "40 ft.", "50 ft."
]
interior_colors_16 = [
    "#cfe4f7", "#9ecae1", "#6baed6", "#3182bd", "#08519c",
    "#fff176", "#ffb74d", "#f57c00", "#e53935", "#b71c1c", "#7f0000",
    "#e1bee7", "#ba68c8", "#9c27b0", "#6a1b9a", "#38006b",
]
over_teal = "#008080"

cmap_acc = mcolors.ListedColormap(interior_colors_16)
cmap_acc.set_bad(alpha=0.0)
cmap_acc.set_over(over_teal)
norm_acc = mcolors.BoundaryNorm(bounds_acc_in, ncolors=cmap_acc.N)


def plot_accumulation_map(data_inches: np.ndarray, title: str, subtitle: str, out_filename: str) -> None:
    proj_acc = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
    fig_acc, ax_acc = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj_acc}, dpi=150)
    ax_acc.set_extent([-125, -66.5, 24, 50], crs=ccrs.PlateCarree())
    add_uniform_basemap(ax_acc, lake_linewidth=0.7, is_light_basemap=True)

    mesh_acc = ax_acc.pcolormesh(
        ds_current["lon"], ds_current["lat"], data_inches,
        transform=ccrs.PlateCarree(), cmap=cmap_acc, norm=norm_acc, shading="auto", zorder=1
    )

    cbar_acc = plt.colorbar(
        mesh_acc, ax=ax_acc, orientation="horizontal",
        pad=0.025, shrink=0.78, aspect=36,
        extend="max", ticks=bounds_acc_in, spacing="uniform"
    )
    cbar_acc.ax.set_xticklabels(tick_labels_acc, rotation=45, ha="right", fontsize=7.5)
    cbar_acc.set_label("Total Snowfall Accumulation", fontsize=9.5, labelpad=4)

    plt.title(f"{title}\n{subtitle}", fontsize=14, fontweight="bold", pad=12)
    plt.tight_layout()
    plt.savefig(out_filename, bbox_inches="tight")
    plt.close(fig_acc)
    print(f"Saved map: {out_filename}")


plot_accumulation_map(
    data_inches=np.where(snow_current >= TRACE_THRESHOLD_INCHES, snow_current, np.nan),
    title=f"NOHRSC {current_season_label} Season-to-Date Total Snowfall",
    subtitle=f"(Accumulation: Sept 30 – {formatted_date})",
    out_filename=f"snowfall_{CURRENT_SEASON_START}_season_to_date.png",
)

plot_accumulation_map(
    data_inches=np.where(climo_mean_values >= TRACE_THRESHOLD_INCHES, climo_mean_values, np.nan),
    title=f"NOHRSC {climo_range} Climatological Mean Season-to-Date Snowfall",
    subtitle=f"(Accumulation: Sept 30 – {formatted_date})",
    out_filename=f"snowfall_climo_mean_{START_YEAR}_{END_YEAR}.png",
)

# 3F & 3G. Full-Season (Sept 30 – June 1) Climatology & % of Full-Season Normal
full_season_arrays = []
full_season_labels = []
for yr in range(START_YEAR, END_YEAR + 1):
    path_full = fetch_season_file(yr, SEASON_END_MD[0], SEASON_END_MD[1])
    if path_full:
        with xr.open_dataset(path_full) as ds_full:
            full_season_arrays.append(ds_full["Data"].values * M_TO_INCHES)
            full_season_labels.append(format_season(yr))

if full_season_arrays:
    full_climo_range = f"{full_season_labels[0]}–{full_season_labels[-1]}"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        full_climo_mean = np.nanmean(np.stack(full_season_arrays, axis=0), axis=0)

    plot_accumulation_map(
        data_inches=np.where(full_climo_mean >= TRACE_THRESHOLD_INCHES, full_climo_mean, np.nan),
        title=f"NOHRSC {full_climo_range} Climatological Mean Full-Season Snowfall",
        subtitle="(Full Accumulation Period: September 30 – June 1)",
        out_filename="snowfall_climo_mean_full_season.png",
    )

    with warnings.catch_warnings(), np.errstate(divide="ignore", invalid="ignore"):
        warnings.simplefilter("ignore", category=RuntimeWarning)
        pct_of_full_normal = np.where(
            full_climo_mean >= MIN_CLIMO_INCHES,
            (snow_current / full_climo_mean) * 100.0,
            np.nan,
        )

    bounds_pct_full = [1, 5, 10, 20, 30, 40, 50, 60, 80, 100]
    colors_pct_full = [
        "#543005", "#8c510a", "#bf812d", "#dfc27d", "#f6e8c3",
        "#e0f3f8", "#abd9e9", "#74add1", "#4575b4", "#313695", "#673ab7",
    ]
    cmap_pct_full = mcolors.ListedColormap(colors_pct_full[1:-1])
    cmap_pct_full.set_under(colors_pct_full[0])
    cmap_pct_full.set_over(colors_pct_full[-1])
    norm_pct_full = mcolors.BoundaryNorm(bounds_pct_full, ncolors=cmap_pct_full.N)

    proj_fpct = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
    fig_fpct, ax_fpct = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj_fpct}, dpi=150)
    ax_fpct.set_extent([-125, -63.5, 24, 50], crs=ccrs.PlateCarree())
    add_uniform_basemap(ax_fpct, lake_linewidth=0.7, is_light_basemap=True)

    mesh_fpct = ax_fpct.pcolormesh(
        ds_current["lon"], ds_current["lat"], pct_of_full_normal,
        transform=ccrs.PlateCarree(), cmap=cmap_pct_full, norm=norm_pct_full, shading="auto", zorder=1
    )

    legend_bg_fpct = FancyBboxPatch(
        (0.875, 0.045), 0.095, 0.895,
        boxstyle="round,pad=0.008,rounding_size=0.01",
        transform=ax_fpct.transAxes,
        facecolor=(1.0, 1.0, 1.0, 0.50),
        edgecolor=(0.5, 0.5, 0.5, 0.35),
        linewidth=0.6,
        zorder=4,
    )
    ax_fpct.add_patch(legend_bg_fpct)

    cax_fpct = ax_fpct.inset_axes([0.905, 0.07, 0.022, 0.79], zorder=5)
    cbar_fpct = fig_fpct.colorbar(
        mesh_fpct, cax=cax_fpct, orientation="vertical",
        extend="both", extendfrac=0.035, ticks=bounds_pct_full, spacing="proportional"
    )
    right_labels_fpct = ["" if b == 5 else f"{b}%" for b in bounds_pct_full]
    cbar_fpct.ax.set_yticklabels(right_labels_fpct, fontsize=8)
    for lbl in cbar_fpct.ax.get_yticklabels():
        if lbl.get_text() == "1%":
            lbl.set_verticalalignment("top")

    sec_ax_fpct = cbar_fpct.ax.secondary_yaxis("left")
    sec_ax_fpct.set_yticks([5])
    sec_ax_fpct.set_yticklabels(["5%"], fontsize=8)
    cax_fpct.set_title("% of Full\nNormal", fontsize=8.5, fontweight="bold", pad=10)

    plt.title(
        f"NOHRSC {current_season_label} Season-to-Date Snowfall as a % of Full-Season Normal\n"
        f"(Current Accumulation: Sept 30 – {formatted_date} vs. Full-Season Mean {full_climo_range})",
        fontsize=14, fontweight="bold", pad=12
    )
    plt.tight_layout()
    plt.savefig("snowfall_pct_of_full_season_normal.png", bbox_inches="tight")
    plt.close(fig_fpct)
    print("Saved map: snowfall_pct_of_full_season_normal.png")

# 4. Strict Snowfall Records (Highs & Lows compared to 2008/2009–2025/2026 range)
with warnings.catch_warnings():
    warnings.simplefilter("ignore", category=RuntimeWarning)
    hist_max = np.nanmax(hist_stack, axis=0)
    hist_min = np.nanmin(hist_stack, axis=0)

is_record_high = (snow_current > hist_max) & (snow_current > 0)
is_record_low = (snow_current < hist_min) & (hist_max > 0)

record_map = np.zeros_like(snow_current)
has_snow_history = (hist_max > 0) | (snow_current > 0)

record_map = np.where(is_record_high, 1, record_map)
record_map = np.where(is_record_low, -1, record_map)
record_map = np.where(~has_snow_history, np.nan, record_map)

valid_land_mask = ~np.isnan(record_map)
total_land_cells = np.sum(valid_land_mask)

if total_land_cells > 0:
    pct_record_low = (np.sum(record_map == -1) / total_land_cells) * 100.0
    pct_record_high = (np.sum(record_map == 1) / total_land_cells) * 100.0
else:
    pct_record_low = 0.0
    pct_record_high = 0.0

top_5_low_metro_objs = find_top_record_metros(
    ds_current["lat"].values,
    ds_current["lon"].values,
    record_map,
    MAJOR_CONUS_METROS,
    record_value=-1,
    radius_deg=0.25,
    top_n=5,
)
top_5_high_metro_objs = find_top_record_metros(
    ds_current["lat"].values,
    ds_current["lon"].values,
    record_map,
    MAJOR_CONUS_METROS,
    record_value=1,
    radius_deg=0.25,
    top_n=5,
)
top_5_low_metros = [m[0] for m in top_5_low_metro_objs]
top_5_high_metros = [m[0] for m in top_5_high_metro_objs]

formatted_low_pct = f"{pct_record_low:.1f}%"
metro_suffix = (
    f" — Top metro areas in record low: {', '.join(top_5_low_metros)}"
    if top_5_low_metros
    else " — Top metro areas in record low: None"
)

for html_file in ("README.md", "index.html"):
    if os.path.exists(html_file):
        with open(html_file, "r", encoding="utf-8") as f:
            content = f.read()
        updated_content, count = re.subn(
            r'(<span id="record-low-pct">)[^<]*(</span>)(?:[^<]*)',
            rf"\g<1>{formatted_low_pct}\g<2> of CONUS with Record Low Snowfall-to-Date{metro_suffix}",
            content,
        )
        if count > 0 and updated_content != content:
            with open(html_file, "w", encoding="utf-8") as f:
                f.write(updated_content)
            print(f"Updated {html_file} drought banner with {formatted_low_pct} and top metros")

proj = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
fig, ax = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj}, dpi=300)
ax.set_extent([-125, -66.5, 24, 50], crs=ccrs.PlateCarree())
add_uniform_basemap(ax, lake_linewidth=0.7, is_light_basemap=True)

camp_colors = ["#FF0055", "#EAEAEA", "#00FF66"]
record_cmap = mcolors.ListedColormap(camp_colors)
norm_rec = mcolors.BoundaryNorm([-1.5, -0.5, 0.5, 1.5], record_cmap.N)

ax.pcolormesh(
    ds_current["lon"], ds_current["lat"], record_map,
    transform=ccrs.PlateCarree(), cmap=record_cmap, norm=norm_rec, shading="auto", zorder=1
)

low_mask = np.where(record_map == -1, 1, 0)
high_mask = np.where(record_map == 1, 1, 0)
if np.any(low_mask):
    ax.contour(
        ds_current["lon"], ds_current["lat"], low_mask, levels=[0.5],
        colors=["#8B0000"], linewidths=1.2, transform=ccrs.PlateCarree(), zorder=2
    )
if np.any(high_mask):
    ax.contour(
        ds_current["lon"], ds_current["lat"], high_mask, levels=[0.5],
        colors=["#006400"], linewidths=1.2, transform=ccrs.PlateCarree(), zorder=2
    )

_plot_transparent_bordered_circles(ax, top_5_low_metro_objs)
_plot_transparent_bordered_circles(ax, top_5_high_metro_objs)

red_patch = mpatches.Patch(
    facecolor="#FF0055", edgecolor="#8B0000", linewidth=1.5,
    label=f"Record Low ({pct_record_low:.1f}% of CONUS)"
)
green_patch = mpatches.Patch(
    facecolor="#00FF66", edgecolor="#006400", linewidth=1.5,
    label=f"Record High ({pct_record_high:.1f}% of CONUS)"
)
legend_handles = [red_patch, green_patch]

if top_5_low_metros or top_5_high_metros:
    legend_handles.append(
        Line2D([0], [0], color="none", label="Most Populated Metro Areas:")
    )
    if top_5_low_metros:
        legend_handles.append(
            Line2D(
                [0], [0], marker="o", color="w",
                label=f"Low: {', '.join(top_5_low_metros)}",
                markerfacecolor="#FF0055", markeredgecolor="#8B0000", markersize=7,
            )
        )
    if top_5_high_metros:
        legend_handles.append(
            Line2D(
                [0], [0], marker="o", color="w",
                label=f"High: {', '.join(top_5_high_metros)}",
                markerfacecolor="#00FF66", markeredgecolor="#006400", markersize=7,
            )
        )

legend = ax.legend(
    handles=legend_handles,
    loc="lower right",
    fontsize=11 if (top_5_low_metros or top_5_high_metros) else 16,
    handlelength=2.0,
    handleheight=1.5,
    frameon=True,
    facecolor="white",
    edgecolor="#cccccc",
    framealpha=0.95
)
legend.get_frame().set_linewidth(1.2)
legend.set_zorder(10)

plt.title(
    f"NOHRSC {current_season_label} Season-to-Date Snowfall Records vs. {climo_range} Range\n"
    f"(Accumulation: Sept 30 – {formatted_date} | Strict Record Highs/Lows Shown)",
    fontsize=13, fontweight="bold", pad=12
)
plt.tight_layout()
plt.savefig("snowfall_historical_records_conus.png", bbox_inches="tight")
plt.close(fig)
print("Saved map: snowfall_historical_records_conus.png")

# 4B. Active Grid Record Departures (Record High above climo max & Record Low below climo min)
signed_high_dep = np.where(is_record_high, snow_current - hist_max, np.nan)
signed_low_dep = np.where(is_record_low, snow_current - hist_min, np.nan)

high_departure_mag = np.where(is_record_high, signed_high_dep, np.nan)
low_departure_mag = np.where(is_record_low, np.abs(signed_low_dep), np.nan)

high_metros_dep = find_metro_record_departures(
    ds_current["lat"].values, ds_current["lon"].values, record_map, signed_high_dep, MAJOR_CONUS_METROS, record_value=1
)
low_metros_dep = find_metro_record_departures(
    ds_current["lat"].values, ds_current["lon"].values, record_map, signed_low_dep, MAJOR_CONUS_METROS, record_value=-1
)

print("Major metros in RECORD HIGH:")
for city, _, _, dep in high_metros_dep or [("None", 0, 0, 0)]:
    print(f"  - {city}: +{dep:.1f}\"" if city != "None" else "  - None")

print("Major metros in RECORD LOW:")
for city, _, _, dep in low_metros_dep or [("None", 0, 0, 0)]:
    print(f"  - {city}: {dep:.1f}\"" if city != "None" else "  - None")

max_ext = extract_extreme_neighborhood(ds_current["lon"].values, ds_current["lat"].values, signed_high_dep, "max", radius_deg=0.35)
min_ext = extract_extreme_neighborhood(ds_current["lon"].values, ds_current["lat"].values, signed_low_dep, "min", radius_deg=0.35)

max_stars = [("Max", max_ext[1], max_ext[2])] if max_ext else []
min_stars = [("Min", min_ext[1], min_ext[2])] if min_ext else []

if max_ext:
    max_lines = [f"Highest Max Departure (~24-mi radius avg): +{max_ext[0]:.1f}\""]
    if high_metros_dep:
        max_lines.append("Metros: " + ", ".join(f"{c} (+{d:.1f}\")" for c, _, _, d in high_metros_dep))
    max_callout = "\n".join(max_lines)
    print(max_lines[0])
else:
    max_callout = "Highest Max Departure (~24-mi radius avg): None"
    print(max_callout)

if min_ext:
    min_lines = [f"Lowest Min Departure (~24-mi radius avg): {min_ext[0]:.1f}\""]
    if low_metros_dep:
        min_lines.append("Metros: " + ", ".join(f"{c} ({d:.1f}\")" for c, _, _, d in low_metros_dep))
    min_callout = "\n".join(min_lines)
    print(min_lines[0])
else:
    min_callout = "Lowest Min Departure (~24-mi radius avg): None"
    print(min_callout)

high_colors = [
    "#bbf7d0", "#86efac", "#4ade80", "#22c55e",
    "#0284c7", "#1d4ed8", "#6d28d9", "#db2777",
]
low_colors = [
    "#b08968", "#8c510a", "#6f3b08", "#4d2604",
    "#f97316", "#ea580c", "#dc2626", "#b91c1c",
]

plot_single_record_departure_map(
    lons=ds_current["lon"].values,
    lats=ds_current["lat"].values,
    values_in=high_departure_mag,
    colors=high_colors,
    over_color="#831843",
    title=(
        f"NOHRSC {current_season_label} Season-to-Date Snowfall Record-High"
        f" Departure vs. {climo_range}\n(Accumulation: Sept 30 – {formatted_date})"
    ),
    cbar_title="Above\nClimo Max\n(in.)",
    out_filename="snowfall_record_high_departure_conus.png",
    metro_objs=high_metros_dep,
    star_objs=max_stars,
    star_label="Highest Max (~24-mi radius avg)",
    callout_text=max_callout,
)

plot_single_record_departure_map(
    lons=ds_current["lon"].values,
    lats=ds_current["lat"].values,
    values_in=low_departure_mag,
    colors=low_colors,
    over_color="#7f1d1d",
    title=(
        f"NOHRSC {current_season_label} Season-to-Date Snowfall Record-Low"
        f" Departure vs. {climo_range}\n(Accumulation: Sept 30 – {formatted_date})"
    ),
    cbar_title="Below\nClimo Min\n(in.)",
    out_filename="snowfall_record_low_departure_conus.png",
    metro_objs=low_metros_dep,
    star_objs=min_stars,
    star_label="Lowest Min (~24-mi radius avg)",
    callout_text=min_callout,
)

# 5. CONUS Full-Season Cumulative Snowfall Volume Tracker (Sept 30 – June 1)
season_md_list = build_season_md_list(ref_start_year=CURRENT_SEASON_START)
seasons_list = list(range(START_YEAR, END_YEAR + 1)) + [CURRENT_SEASON_START]
vol_matrix = np.zeros((len(seasons_list), len(season_md_list)))
target_idx = season_md_list.index(target_md) if target_md in season_md_list else 0

for y_idx, yr in enumerate(seasons_list):
    print(f"Processing cumulative volume for {format_season(yr)}...")
    for d_idx, (m, d) in enumerate(season_md_list):
        if d_idx == 0:
            vol_matrix[y_idx, d_idx] = 0.0
            continue

        if yr == CURRENT_SEASON_START and d_idx > target_idx:
            vol_matrix[y_idx, d_idx] = np.nan
            continue

        path = fetch_season_file(yr, m, d)
        if path:
            try:
                with xr.open_dataset(path) as ds:
                    vol_matrix[y_idx, d_idx] = np.nansum(ds["Data"].values * M_TO_INCHES)
            except Exception:
                vol_matrix[y_idx, d_idx] = vol_matrix[y_idx, d_idx - 1]
        else:
            vol_matrix[y_idx, d_idx] = vol_matrix[y_idx, d_idx - 1]

hist_volumes = vol_matrix[:-1, :]
current_volumes = vol_matrix[-1, :]

with warnings.catch_warnings():
    warnings.simplefilter("ignore", category=RuntimeWarning)
    climo_min = np.nanmin(hist_volumes, axis=0)
    climo_max = np.nanmax(hist_volumes, axis=0)
    climo_mean = np.nanmean(hist_volumes, axis=0)

plot_dates = [
    datetime(calendar_year_for_season_month(CURRENT_SEASON_START, m), m, d)
    for m, d in season_md_list
]

fig, ax = plt.subplots(figsize=(13, 7), dpi=300)
ax.fill_between(
    plot_dates, climo_min, climo_max,
    color="#e2e8f0", alpha=0.6, label=f"Historical Climatological Range ({climo_range})"
)
ax.plot(
    plot_dates, climo_mean,
    color="#64748b", linestyle="--", linewidth=1.5, label="Climatological Mean"
)

valid_mask = ~np.isnan(current_volumes)
active_dates = np.array(plot_dates)[valid_mask]
active_vals = current_volumes[valid_mask]
active_min = climo_min[valid_mask]
active_max = climo_max[valid_mask]

for i in range(len(active_dates) - 1):
    val = active_vals[i]
    mn = active_min[i]
    mx = active_max[i]

    if val < mn:
        segment_color = "#8b0000"
    elif val > mx:
        segment_color = "#1d4ed8"
    else:
        segment_color = "#0f172a"

    ax.plot(active_dates[i:i+2], active_vals[i:i+2], color=segment_color, linewidth=3.5)

legend_handles = [
    plt.Rectangle((0, 0), 1, 1, color="#e2e8f0", alpha=0.6),
    Line2D([0], [0], color="#64748b", linestyle="--", linewidth=1.5),
    Line2D([0], [0], color="#0f172a", linewidth=3.5),
    Line2D([0], [0], color="#8b0000", linewidth=3.5),
    Line2D([0], [0], color="#1d4ed8", linewidth=3.5),
]
legend_labels = [
    f"Historical Climatological Range ({climo_range})",
    "Climatological Mean",
    f"{current_season_label} Season-to-Date (Normal)",
    "Record Low",
    "Record High",
]

ax.set_title(f"CONUS Full-Season Cumulative Snowfall Volume Tracker ({current_season_label})", fontsize=14, fontweight="bold", pad=12)
ax.set_ylabel("Total Combined Snowfall Accumulation across CONUS (Inches-Grid $\\times 10^7$)", fontsize=11)
ax.set_xlabel("")
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
ax.xaxis.set_major_locator(mdates.MonthLocator())
plt.xticks(rotation=30)
ax.grid(True, linestyle=":", alpha=0.6)
ax.legend(
    legend_handles, legend_labels, loc="upper left",
    fontsize=9.5, frameon=True, facecolor="white", edgecolor="#e2e8f0"
)

plt.tight_layout()
plt.savefig("snowfall_cumulative_tracker_full.png", bbox_inches="tight")
plt.close(fig)
print("Saved cumulative snowfall volume tracker plot to snowfall_cumulative_tracker_full.png")


# 6. ACIS Station First Measurable & 1-Inch Snowfall Record Tracker Maps
def season_day_order_from_date(dt: datetime) -> int:
    season_start_year = dt.year if dt.month >= 7 else dt.year - 1
    season_origin = datetime(season_start_year, 7, 1)
    return (dt - season_origin).days


def season_day_order_from_mmdd(mm_dd: str) -> int:
    month, day = map(int, mm_dd.split("-"))
    ref_year = 2028
    dt = datetime(ref_year, month, day)
    season_start_year = ref_year if month >= 7 else ref_year - 1
    season_origin = datetime(season_start_year, 7, 1)
    return (dt - season_origin).days


def fetch_state_threadex_candidates(state: str, elem: str = "snow", retries: int = 3, timeout: int = 50) -> list[dict]:
    payload = {
        "sids": ["thr"],
        "state": state,
        "elems": [elem],
        "meta": ["name", "state", "sids", "valid_daterange"],
    }
    data_bytes = json.dumps(payload).encode("utf-8")
    last_exc = None
    raw_meta = []

    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                "https://data.rcc-acis.org/StnMeta",
                data=data_bytes,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_meta = json.loads(resp.read().decode("utf-8")).get("meta", [])
            break
        except Exception as exc:
            last_exc = exc
            if isinstance(exc, urllib.error.HTTPError) and 400 <= exc.code < 500:
                raise
            if attempt < retries - 1:
                time.sleep(2 * (2 ** attempt))
            else:
                raise last_exc

    candidates = []
    for entry in raw_meta:
        all_sids = entry.get("sids", [])
        thr_ids = [tok for s in all_sids for tok in [str(s).split()[0]] if tok.endswith("thr")]
        candidates.append({
            "name": entry.get("name", ""),
            "state": entry.get("state", state),
            "thr_ids": thr_ids,
            "all_sids": all_sids,
            "valid_daterange": entry.get("valid_daterange"),
        })
    return candidates


def _normalize_place_tokens(text: str) -> set[str]:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    stopwords = {
        "airport", "intl", "international", "municipal", "field", "metro",
        "area", "city", "central", "park", "st", "saint", "dc", "washington",
    }
    return {w for w in cleaned.split() if len(w) > 1 and w not in stopwords}


def _load_sid_cache() -> dict[str, str]:
    if not os.path.exists(SID_CACHE_PATH):
        return {}
    try:
        with open(SID_CACHE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_sid_cache(cache: dict[str, str]) -> None:
    try:
        with open(SID_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(cache, f, indent=2, sort_keys=True)
    except Exception as exc:
        print(f"Warning: could not write {SID_CACHE_PATH}: {exc}")


def resolve_missing_threadex_sids(stations_dict: dict) -> dict:
    resolved = {}
    sid_cache = _load_sid_cache()
    cache_updated = False
    missing_by_state = defaultdict(list)

    for city_label, (sid, lat, lon) in stations_dict.items():
        if sid is None or (isinstance(sid, str) and sid.startswith("TODO_CONFIRM_THR_SID")):
            cached_sid = sid_cache.get(city_label)
            if cached_sid:
                resolved[city_label] = (cached_sid, lat, lon)
                print(f"Cached {city_label} -> {cached_sid}")
                continue
            resolved[city_label] = (sid, lat, lon)
            state_code = city_label.split(",")[-1].strip() if "," in city_label else ""
            missing_by_state[state_code].append((city_label, lat, lon))
        else:
            resolved[city_label] = (sid, lat, lon)

    for state_code, items in missing_by_state.items():
        if len(state_code) != 2:
            continue
        try:
            candidates = fetch_state_threadex_candidates(state_code, elem="snow")
        except Exception as exc:
            print(f"Warning: StnMeta lookup failed for {state_code}: {exc}")
            continue

        for city_label, lat, lon in items:
            city_part = city_label.split(",")[0]
            target_tokens = _normalize_place_tokens(city_part)
            best_sid = None
            best_name = ""
            best_score = 0

            for cand in candidates:
                if not cand["thr_ids"]:
                    continue
                cand_tokens = _normalize_place_tokens(cand["name"])
                overlap = len(target_tokens & cand_tokens)
                if overlap > best_score:
                    best_score = overlap
                    best_sid = cand["thr_ids"][0]
                    best_name = cand["name"]

            if best_sid and best_score >= 1:
                resolved[city_label] = (best_sid, lat, lon)
                sid_cache[city_label] = best_sid
                cache_updated = True
                print(f"Resolved {city_label} -> {best_sid} ({best_name})")
            else:
                print(f"Unresolved {city_label}: no confident ThreadEx match in {state_code}")

    if cache_updated:
        _save_sid_cache(sid_cache)

    return resolved


def fetch_daily_snow(sid: str, start_date: str = "1850-07-01", end_date: str | None = None):
    if end_date is None:
        end_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    payload = {
        "sid": sid,
        "sdate": start_date,
        "edate": end_date,
        "elems": [{"name": "snow"}],
    }
    req = urllib.request.Request(
        "https://data.rcc-acis.org/StnData",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8")).get("data", [])


def has_excessive_missing_since_2024(
    rows: list,
    cutoff_date: str = MISSING_DATA_CUTOFF_DATE,
    min_missing_days: int = MIN_MISSING_CALENDAR_DAYS_SINCE_2024,
) -> tuple[bool, int]:
    missing_days = 0
    for item in rows:
        if not item or len(item) < 2:
            continue
        date_str, val = item[0], item[1]
        if isinstance(date_str, str) and date_str >= cutoff_date:
            if val in ("M", "S", "A", None, ""):
                missing_days += 1
    return missing_days >= min_missing_days, missing_days


def load_decoupled_rows(
    city_label: str,
    hist_sid: str,
    current_season_year: int = CURRENT_SEASON_YEAR,
) -> tuple[list, list, str]:
    hist_rows = fetch_daily_snow(hist_sid)
    too_missing, missing_cnt = has_excessive_missing_since_2024(hist_rows)

    recent_source_sid = hist_sid
    recent_rows = hist_rows

    if too_missing and hist_sid in RECENT_DATA_FALLBACK_SIDS:
        fallback_sid = RECENT_DATA_FALLBACK_SIDS[hist_sid]
        try:
            fb_rows = fetch_daily_snow(fallback_sid)
            fb_missing, fb_cnt = has_excessive_missing_since_2024(fb_rows)
            if not fb_missing:
                recent_rows = fb_rows
                recent_source_sid = fallback_sid
                print(
                    f"[Decoupled] {city_label}: hist={hist_sid} ({missing_cnt}d missing "
                    f"since {MISSING_DATA_CUTOFF_DATE}) -> recent={fallback_sid} ({fb_cnt}d missing)"
                )
            else:
                print(
                    f"[Decoupled] {city_label}: both {hist_sid} ({missing_cnt}d) and "
                    f"fallback {fallback_sid} ({fb_cnt}d) exceed missing threshold"
                )
        except Exception as exc:
            print(f"[Decoupled] {city_label}: fallback {fallback_sid} fetch failed ({exc})")

    return hist_rows, recent_rows, recent_source_sid


def get_station_benchmark_start_season(
    rows: list, bump_if_mid_season: bool = True
) -> tuple[int | None, str | None, int | None]:
    valid_dates = []
    for item in rows:
        if not item or len(item) < 2:
            continue
        date_str, val = item[0], item[1]
        if val in ("M", "S", "A", None, ""):
            continue
        try:
            valid_dates.append(datetime.strptime(date_str, "%Y-%m-%d"))
        except ValueError:
            continue

    if not valid_dates:
        return None, None, None

    first_dt = min(valid_dates)
    initial_season_start = first_dt.year if first_dt.month >= 7 else first_dt.year - 1

    if bump_if_mid_season and (first_dt.month >= 11 or first_dt.month <= 6):
        bench_start = initial_season_start + 1
    else:
        bench_start = initial_season_start

    return bench_start, first_dt.strftime("%Y-%m-%d"), initial_season_start


def count_missing_in_season_up_to_order(
    rows: list,
    target_season_start: int,
    max_order: int,
) -> int:
    missing_cnt = 0
    for item in rows:
        if not item or len(item) < 2:
            continue
        date_str, val = item[0], item[1]
        if val not in ("M", "S", "A", None, ""):
            continue
        try:
            dt = datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            continue
        s_yr = dt.year if dt.month >= 7 else dt.year - 1
        if s_yr == target_season_start and season_day_order_from_date(dt) <= max_order:
            missing_cnt += 1
    return missing_cnt


def find_first_snow_by_season(
    rows: list,
    threshold_inches: float,
    min_season_start: int | None = None,
    max_season_start: int | None = None,
) -> dict:
    by_season = {}
    for item in rows:
        if not item or len(item) < 2:
            continue
        date_str, val = item[0], item[1]
        if val == "T":
            snow_in = 0.001
        elif val in ("M", "S", "A", None, ""):
            continue
        else:
            try:
                snow_in = float(val)
            except (TypeError, ValueError):
                continue

        if snow_in < threshold_inches:
            continue

        dt = datetime.strptime(date_str, "%Y-%m-%d")
        season_start = dt.year if dt.month >= 7 else dt.year - 1
        if min_season_start is not None and season_start < min_season_start:
            continue
        if max_season_start is not None and season_start > max_season_start:
            continue

        order = season_day_order_from_date(dt)
        if season_start not in by_season or order < by_season[season_start][0]:
            by_season[season_start] = (order, date_str, snow_in)
    return by_season


def classify_station_status_decoupled(
    hist_by_season: dict,
    recent_by_season: dict,
    hist_rows: list,
    hist_sid: str,
    benchmark_start_season: int | None,
    today_order: int,
    por_start_season: int | None = None,
    current_season_year: int = CURRENT_SEASON_YEAR,
    window_days: int = NEAR_RECORD_DAYS,
    max_missing_before_first_snow: int = MAX_MISSING_BEFORE_FIRST_SNOW,
) -> tuple[str, str, dict] | None:
    """
    Returns (status_key, message, record_info) or None.
    `record_info` contains `por_label`, `prev_record_date`, and `new_record_label`.
    """
    if benchmark_start_season is None:
        return None

    effective_por_start = por_start_season if por_start_season is not None else benchmark_start_season
    excluded_set = STATION_EXCLUDED_SEASONS.get(hist_sid, set())
    valid_hist_items = []
    for yr, entry in sorted(hist_by_season.items()):
        if not (benchmark_start_season <= yr < current_season_year):
            continue
        if yr in excluded_set:
            continue
        miss_before = count_missing_in_season_up_to_order(hist_rows, yr, entry[0])
        if miss_before > max_missing_before_first_snow:
            continue
        valid_hist_items.append((yr, entry))

    if not valid_hist_items:
        return None

    _, max_hist_entry = max(valid_hist_items, key=lambda kv: kv[1][0])
    max_hist_order = max_hist_entry[0]
    prev_record_date = max_hist_entry[1]
    por_label = format_season(effective_por_start)

    curr_entry = recent_by_season.get(current_season_year)
    bench_label = f"{benchmark_start_season}/{benchmark_start_season + 1}"

    if curr_entry is not None:
        if curr_entry[0] > max_hist_order:
            record_info = {
                "por_label": por_label,
                "prev_record_date": prev_record_date,
                "new_record_label": f'{curr_entry[1]} ({curr_entry[2]:g}")',
            }
            return (
                "BROKEN",
                f'First snow on {curr_entry[1]} ({curr_entry[2]}") - BROKE RECORD '
                f'(bench {bench_label}, POR {por_label})',
                record_info,
            )
        days_before = max_hist_order - curr_entry[0]
        if 0 <= days_before <= window_days:
            return (
                "PREV_WITHIN_7D",
                f"First snow on {curr_entry[1]} ({days_before}d before {bench_label} record)",
                {},
            )
        return None

    if today_order > max_hist_order:
        record_info = {
            "por_label": por_label,
            "prev_record_date": prev_record_date,
            "new_record_label": "next snow",
        }
        return (
            "PAST_RECORD_NO_SNOW",
            f"Past {bench_label} historical latest (ord {max_hist_order} vs today {today_order}) "
            f"with NO snow yet! (POR {por_label})",
            record_info,
        )

    days_until = max_hist_order - today_order
    if 0 <= days_until <= window_days:
        return (
            "ENTERING_7D",
            f"No snow yet ({days_until}d until {bench_label} historical latest record)",
            {},
        )
    return None


def draw_bottom_right_records_table(ax, points: list):
    """Draws a table in the bottom right for stations in 'BROKEN' or 'PAST_RECORD_NO_SNOW'."""
    records_pts = [
        p for p in points if p.get("status") in ("BROKEN", "PAST_RECORD_NO_SNOW")
    ]
    if not records_pts:
        return

    status_rank = {"BROKEN": 0, "PAST_RECORD_NO_SNOW": 1}
    records_pts.sort(key=lambda p: (status_rank.get(p["status"], 9), p.get("city", "")))

    table_rows = []
    row_statuses = []
    for p in records_pts:
        info = p.get("record_info", {})
        city_short = p["city"].split(",")[0]
        state_part = p["city"].split(",")[1].strip() if "," in p["city"] else ""
        city_display = f"{city_short}, {state_part} ({p['sid']})" if state_part else f"{city_short} ({p['sid']})"
        table_rows.append([
            city_display,
            info.get("por_label", ""),
            info.get("prev_record_date", ""),
            info.get("new_record_label", ""),
        ])
        row_statuses.append(p["status"])

    col_labels = ["City (SID)", "POR", "Prev Record", "New Record"]
    n_rows = len(table_rows)
    row_height = min(0.036, 0.22 / max(n_rows, 1))
    table_height = min(0.25, max(0.06, (n_rows + 1) * row_height))
    y_bottom = 0.065

    tbl = ax.table(
        cellText=table_rows,
        colLabels=col_labels,
        colWidths=[0.17, 0.11, 0.095, 0.115],
        bbox=[0.495, y_bottom, 0.49, table_height],
        cellLoc="left",
        colLoc="left",
        zorder=7,
    )
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(7.5)

    for (r_idx, c_idx), cell in tbl.get_celld().items():
        cell.set_edgecolor("#0f172a")
        cell.set_linewidth(0.6)
        if r_idx == 0:
            cell.set_facecolor("#1e293b")
            cell.get_text().set_color("white")
            cell.get_text().set_weight("bold")
        else:
            st = row_statuses[r_idx - 1]
            bg_color = STATUS_COLORS.get(st, "white")
            cell.set_facecolor(bg_color)
            cell.get_text().set_color("white")
            cell.get_text().set_weight("heavy")
            if c_idx == 3 and table_rows[r_idx - 1][3] == "next snow":
                cell.get_text().set_fontstyle("italic")


def plot_snowfall_records_map(points: list, marker_shape: str, threshold_label: str, out_filename: str):
    proj = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
    fig, ax = plt.subplots(figsize=(15, 9), subplot_kw={"projection": proj}, dpi=200)
    ax.set_extent([-125, -66.5, 24, 50], crs=ccrs.PlateCarree())
    add_uniform_basemap(ax, lake_linewidth=0.5, is_light_basemap=True)

    marker_size = 200 if marker_shape == "*" else 110

    for status_key, color in STATUS_COLORS.items():
        pts = [p for p in points if p["status"] == status_key]
        if not pts:
            continue
        ax.scatter(
            [p["lon"] for p in pts],
            [p["lat"] for p in pts],
            s=marker_size,
            marker=marker_shape,
            facecolor=color,
            edgecolor="#0f172a",
            linewidth=1.0,
            transform=ccrs.PlateCarree(),
            zorder=5,
        )

    for p in points:
        ax.text(
            p["lon"] + 0.35,
            p["lat"] + 0.25,
            p["city"].split(",")[0],
            fontsize=8,
            fontweight="bold",
            color="#0f172a",
            transform=ccrs.PlateCarree(),
            zorder=6,
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="#cbd5e1", alpha=0.85),
        )

    legend_handles = [
        Line2D([0], [0], marker=marker_shape, color="w", label="Record Broken",
               markerfacecolor=STATUS_COLORS["BROKEN"], markeredgecolor="#0f172a",
               markersize=13 if marker_shape == "*" else 10),
        Line2D([0], [0], marker=marker_shape, color="w", label="Past Record Date, No Snow Yet",
               markerfacecolor=STATUS_COLORS["PAST_RECORD_NO_SNOW"], markeredgecolor="#0f172a",
               markersize=13 if marker_shape == "*" else 10),
        Line2D([0], [0], marker=marker_shape, color="w", label="Was within 7 days at date of first snow",
               markerfacecolor=STATUS_COLORS["PREV_WITHIN_7D"], markeredgecolor="#0f172a",
               markersize=13 if marker_shape == "*" else 10),
        Line2D([0], [0], marker=marker_shape, color="w", label="Entering Within 7 Days",
               markerfacecolor=STATUS_COLORS["ENTERING_7D"], markeredgecolor="#0f172a",
               markersize=13 if marker_shape == "*" else 10),
    ]

    legend = ax.legend(
        handles=legend_handles,
        loc="lower left",
        fontsize=9.5,
        frameon=True,
        facecolor="white",
        edgecolor="#cbd5e1",
        framealpha=0.95,
        title=f"Select Stations (ThreadEx) — {threshold_label} First Snow",
        title_fontsize=10,
    )
    legend.set_zorder(10)

    draw_bottom_right_records_table(ax, points)

    ax.text(
        0.985, 0.015,
        "Data Source: RCC ACIS API (ThreadEx) | Decoupled POR & Recent Source",
        transform=ax.transAxes,
        fontsize=8,
        fontstyle="italic",
        color="#475569",
        horizontalalignment="right",
        verticalalignment="bottom",
        bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="#e2e8f0", alpha=0.85, zorder=8),
    )

    plt.title(
        f"Select Stations (ThreadEx) — Latest First {threshold_label} Snowfall Tracker ({format_season(CURRENT_SEASON_YEAR)})\n"
        f"(Decoupled Historical POR & Recent Data | As of {datetime.now(timezone.utc).strftime('%b %d, %Y')})",
        fontsize=12.5,
        fontweight="bold",
        pad=12,
    )

    plt.tight_layout()
    plt.savefig(out_filename, bbox_inches="tight")
    plt.close(fig)
    print(f"Generated map: {out_filename}")


def run_acis_station_trackers(auto_resolve_missing: bool = True, verbose_audit: bool = True):
    active_stations = resolve_missing_threadex_sids(STATIONS) if auto_resolve_missing else STATIONS
    today_mm_dd = datetime.now(timezone.utc).strftime("%m-%d")
    today_order = season_day_order_from_mmdd(today_mm_dd)

    meas_points = []
    one_in_points = []
    audit_counts = defaultdict(int)

    for city_label, (sid, lat, lon) in active_stations.items():
        if not sid or (isinstance(sid, str) and sid.startswith("TODO_CONFIRM_THR_SID")):
            audit_counts["unresolved"] += 1
            if verbose_audit:
                print(f"[Audit: unresolved] {city_label}")
            continue

        try:
            hist_rows, recent_rows, recent_sid = load_decoupled_rows(city_label, sid, CURRENT_SEASON_YEAR)
        except urllib.error.HTTPError as exc:
            audit_counts["fetch_error"] += 1
            print(f"Error fetching {city_label} ({sid}): HTTP {exc.code} {exc.reason}")
            continue
        except Exception as exc:
            audit_counts["fetch_error"] += 1
            print(f"Error fetching {city_label} ({sid}): {exc}")
            continue

        too_missing, missing_cnt = has_excessive_missing_since_2024(recent_rows)
        if too_missing:
            audit_counts["omitted_missing_since_2024"] += 1
            print(
                f"Omitting {city_label} (recent={recent_sid}): {missing_cnt} "
                f"missing calendar days since {MISSING_DATA_CUTOFF_DATE}"
            )
            continue

        benchmark_start, _, initial_season_start = get_station_benchmark_start_season(
            hist_rows, bump_if_mid_season=True
        )
        if sid in STATION_MIN_SEASON_OVERRIDES:
            benchmark_start = STATION_MIN_SEASON_OVERRIDES[sid]
            por_start_season = benchmark_start
        else:
            por_start_season = initial_season_start if initial_season_start is not None else benchmark_start

        if benchmark_start is None:
            audit_counts["no_benchmark"] += 1
            if verbose_audit:
                print(f"[Audit: no_benchmark] {city_label} ({sid})")
            continue

        meas_hist = find_first_snow_by_season(
            hist_rows, MEASURABLE_THRESHOLD,
            min_season_start=benchmark_start, max_season_start=CURRENT_SEASON_YEAR - 1,
        )
        meas_recent = find_first_snow_by_season(
            recent_rows, MEASURABLE_THRESHOLD,
            min_season_start=CURRENT_SEASON_YEAR, max_season_start=CURRENT_SEASON_YEAR,
        )

        one_in_hist = find_first_snow_by_season(
            hist_rows, ONE_INCH_THRESHOLD,
            min_season_start=benchmark_start, max_season_start=CURRENT_SEASON_YEAR - 1,
        )
        one_in_recent = find_first_snow_by_season(
            recent_rows, ONE_INCH_THRESHOLD,
            min_season_start=CURRENT_SEASON_YEAR, max_season_start=CURRENT_SEASON_YEAR,
        )

        meas_status = classify_station_status_decoupled(
            meas_hist, meas_recent, hist_rows, sid, benchmark_start, today_order,
            por_start_season=por_start_season,
        )
        one_in_status = classify_station_status_decoupled(
            one_in_hist, one_in_recent, hist_rows, sid, benchmark_start, today_order,
            por_start_season=por_start_season,
        )

        if meas_status:
            audit_counts["plotted_measurable"] += 1
            print(
                f"[Measurable | POR={format_season(por_start_season)} (Bench {benchmark_start}) | "
                f"Recent={recent_sid}] {city_label}: {meas_status[1]}"
            )
            meas_points.append({
                "city": city_label,
                "sid": sid,
                "lat": lat,
                "lon": lon,
                "status": meas_status[0],
                "record_info": meas_status[2],
            })
        if one_in_status:
            audit_counts["plotted_1inch"] += 1
            print(
                f"[1-Inch | POR={format_season(por_start_season)} (Bench {benchmark_start}) | "
                f"Recent={recent_sid}] {city_label}: {one_in_status[1]}"
            )
            one_in_points.append({
                "city": city_label,
                "sid": sid,
                "lat": lat,
                "lon": lon,
                "status": one_in_status[0],
                "record_info": one_in_status[2],
            })
        if not meas_status and not one_in_status:
            audit_counts["no_status_either_map"] += 1
            if verbose_audit:
                print(f"[Audit: no_status] {city_label} ({sid}, recent={recent_sid})")

    print("\nAudit Summary:", dict(audit_counts))

    plot_snowfall_records_map(
        meas_points, "*", f'Measurable (>={MEASURABLE_THRESHOLD}")', "latest_measurable_snow_tracker.png"
    )
    plot_snowfall_records_map(
        one_in_points, "o", f'1-Inch (>={ONE_INCH_THRESHOLD}")', "latest_1inch_snow_tracker.png"
    )


run_acis_station_trackers()
