import os
import re
import warnings
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
import numpy as np
import xarray as xr
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch
import matplotlib.dates as mdates
import cartopy.crs as ccrs
import cartopy.feature as cfeature

START_YEAR = 2008
END_YEAR = 2025
CURRENT_SEASON_START = 2026
M_TO_INCHES = 39.3701
MIN_CLIMO_INCHES = 0.5         # Mask out trace-snow regions on % and percentile maps
TRACE_THRESHOLD_INCHES = 0.01  # Below this is unshaded (NaN) on total accumulation maps

SEASON_START_MD = (9, 30)
SEASON_END_MD = (6, 1)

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

BASE_URL = "https://www.nohrsc.noaa.gov/snowfall_v2/data"
CACHE_DIR = "nohrsc_cache"
os.makedirs(CACHE_DIR, exist_ok=True)


def format_season(start_year: int) -> str:
    """Formats a winter season starting in start_year as 'YYYY/YYYY+1'."""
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
        # July/August: prior completed season ended June 1 of current calendar year
        return datetime(dt.year, 6, 1, tzinfo=timezone.utc)

    if dt < start_dt:
        return start_dt
    if dt > end_dt:
        return end_dt
    return dt


def fetch_season_file(season_start_year: int, month: int, day: int) -> str | None:
    """
    Downloads a NOHRSC season-to-date NetCDF file for season_start_year (Sept 30)
    through (month, day) of the appropriate calendar year (same year for Sep–Dec,
    season_start_year + 1 for Jan–Jun).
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


def build_season_md_list(ref_start_year: int = 2026) -> list[tuple[int, int]]:
    """Returns sequential (month, day) pairs from Sept 30 through June 1 of ref_start_year + 1."""
    days: list[tuple[int, int]] = []
    curr = datetime(ref_start_year, SEASON_START_MD[0], SEASON_START_MD[1], tzinfo=timezone.utc)
    end_limit = datetime(ref_start_year + 1, SEASON_END_MD[0], SEASON_END_MD[1], tzinfo=timezone.utc)
    while curr <= end_limit:
        days.append((curr.month, curr.day))
        curr += timedelta(days=1)
    return days


def find_record_low_metros(
    lats: np.ndarray,
    lons: np.ndarray,
    rec_map: np.ndarray,
    metros: list[tuple[str, float, float]],
    radius_deg: float = 0.25,
    top_n: int = 5,
) -> list[str]:
    """Returns top N most populated metros whose nearby grid cells are in record low (-1)."""
    lat_1d = np.asarray(lats).squeeze()
    lon_1d = np.asarray(lons).squeeze()

    if lat_1d.ndim == 1 and lon_1d.ndim == 1:
        lon_grid, lat_grid = np.meshgrid(lon_1d, lat_1d)
    else:
        lat_grid, lon_grid = np.asarray(lats), np.asarray(lons)

    matched_metros: list[str] = []
    for city_name, c_lat, c_lon in metros:
        dist_sq = (lat_grid - c_lat) ** 2 + (lon_grid - c_lon) ** 2
        near_mask = dist_sq <= (radius_deg ** 2)
        if not np.any(near_mask):
            idx = np.unravel_index(np.argmin(dist_sq), dist_sq.shape)
            val = rec_map[idx]
            if not np.isnan(val) and val == -1:
                matched_metros.append(city_name)
        else:
            near_vals = rec_map[near_mask]
            valid_near = near_vals[~np.isnan(near_vals)]
            if valid_near.size > 0 and np.mean(valid_near == -1) >= 0.5:
                matched_metros.append(city_name)

        if len(matched_metros) >= top_n:
            break

    return matched_metros


# 1. Determine target date (NOHRSC publishes 12Z data ~13-14 UTC; fallback 1 day if delayed)
now_utc = datetime.now(timezone.utc)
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
    # Season opener (Sept 30) baseline grid if no post-Sept-30 file exists yet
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

    ax.add_feature(cfeature.LAND, facecolor="#f4f4f4", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#dce9f5", zorder=0)
    ax.add_feature(cfeature.LAKES, facecolor="#dce9f5", edgecolor="#888888", linewidth=0.5, zorder=2)
    ax.add_feature(cfeature.STATES, edgecolor="#555555", linewidth=0.6, zorder=3)
    ax.add_feature(cfeature.COASTLINE, edgecolor="#333333", linewidth=0.8, zorder=3)
    ax.add_feature(cfeature.BORDERS, edgecolor="#333333", linewidth=0.8, zorder=3)

    brown_to_blue = mcolors.LinearSegmentedColormap.from_list(
        "BrownBlue", ["#543005", "#8c510a", "#dfc27d", "#ffffff", "#9ecae1", "#2171b5", "#08306b"]
    )

    vmax = 24
    norm = mcolors.TwoSlopeNorm(vmin=-vmax, vcenter=0, vmax=vmax)
    mesh = ax.pcolormesh(
        ds_current["lon"], ds_current["lat"], data, transform=ccrs.PlateCarree(),
        cmap=brown_to_blue, norm=norm, shading="auto", zorder=1
    )

    ticks = [-24, -18, -12, -6, 0, 6, 12, 18, 24]
    cbar = plt.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.04, shrink=0.75, extend="both", ticks=ticks)
    cbar.set_label(label, fontsize=11)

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
                f"NOHRSC Season-to-Date Snowfall Difference: {current_season_label} vs. {season_lbl}",
                f"snowfall_diff_2026_vs_{yr}.png",
                f"Snowfall Difference (Inches)  [Brown = Below {season_lbl} | Blue = Above {season_lbl}]"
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
    f"NOHRSC {current_season_label} Season-to-Date Snowfall vs. {climo_range} Mean",
    "snowfall_anomaly_2026_vs_climo.png",
    f"Snowfall Departure from {climo_range} Mean (Inches)  [Brown = Below Average | Blue = Above Average]"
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
ax.add_feature(cfeature.LAND, facecolor="#f4f4f4", zorder=0)
ax.add_feature(cfeature.OCEAN, facecolor="#dce9f5", zorder=0)
ax.add_feature(cfeature.LAKES, facecolor="#dce9f5", edgecolor="#888888", linewidth=0.5, zorder=2)
ax.add_feature(cfeature.STATES, edgecolor="#555555", linewidth=0.6, zorder=3)
ax.add_feature(cfeature.COASTLINE, edgecolor="#333333", linewidth=0.8, zorder=3)
ax.add_feature(cfeature.BORDERS, edgecolor="#333333", linewidth=0.8, zorder=3)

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
plt.savefig("snowfall_pct_of_normal_2026.png", bbox_inches="tight")
plt.close(fig)
print("Saved map: snowfall_pct_of_normal_2026.png")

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
ax.add_feature(cfeature.LAND, facecolor="#f4f4f4", zorder=0)
ax.add_feature(cfeature.OCEAN, facecolor="#dce9f5", zorder=0)
ax.add_feature(cfeature.LAKES, facecolor="#dce9f5", edgecolor="#888888", linewidth=0.5, zorder=2)
ax.add_feature(cfeature.STATES, edgecolor="#555555", linewidth=0.6, zorder=3)
ax.add_feature(cfeature.COASTLINE, edgecolor="#333333", linewidth=0.8, zorder=3)
ax.add_feature(cfeature.BORDERS, edgecolor="#333333", linewidth=0.8, zorder=3)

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
plt.savefig("snowfall_percentile_2026.png", bbox_inches="tight")
plt.close(fig)
print("Saved map: snowfall_percentile_2026.png")

# 3D & 3E. Season-to-Date Total Snowfall (2026/2027) & Climatological Mean (2008/2009–2025/2026)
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
    ax_acc.add_feature(cfeature.LAND, facecolor="#f4f4f4", zorder=0)
    ax_acc.add_feature(cfeature.OCEAN, facecolor="#dce9f5", zorder=0)
    ax_acc.add_feature(cfeature.LAKES, facecolor="#dce9f5", edgecolor="#888888", linewidth=0.5, zorder=2)
    ax_acc.add_feature(cfeature.STATES, edgecolor="#555555", linewidth=0.6, zorder=3)
    ax_acc.add_feature(cfeature.COASTLINE, edgecolor="#333333", linewidth=0.8, zorder=3)
    ax_acc.add_feature(cfeature.BORDERS, edgecolor="#333333", linewidth=0.8, zorder=3)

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
    out_filename="snowfall_2026_season_to_date.png",
)

plot_accumulation_map(
    data_inches=np.where(climo_mean_values >= TRACE_THRESHOLD_INCHES, climo_mean_values, np.nan),
    title=f"NOHRSC {climo_range} Climatological Mean Season-to-Date Snowfall",
    subtitle=f"(Accumulation: Sept 30 – {formatted_date})",
    out_filename="snowfall_climo_mean_2008_2025.png",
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
    ax_fpct.add_feature(cfeature.LAND, facecolor="#f4f4f4", zorder=0)
    ax_fpct.add_feature(cfeature.OCEAN, facecolor="#dce9f5", zorder=0)
    ax_fpct.add_feature(cfeature.LAKES, facecolor="#dce9f5", edgecolor="#888888", linewidth=0.5, zorder=2)
    ax_fpct.add_feature(cfeature.STATES, edgecolor="#555555", linewidth=0.6, zorder=3)
    ax_fpct.add_feature(cfeature.COASTLINE, edgecolor="#333333", linewidth=0.8, zorder=3)
    ax_fpct.add_feature(cfeature.BORDERS, edgecolor="#333333", linewidth=0.8, zorder=3)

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

record_map = np.zeros_like(snow_current)
has_snow_history = (hist_max > 0) | (snow_current > 0)

record_map = np.where((snow_current > hist_max) & (snow_current > 0), 1, record_map)
record_map = np.where((snow_current < hist_min) & (hist_max > 0), -1, record_map)
record_map = np.where(~has_snow_history, np.nan, record_map)

valid_land_mask = ~np.isnan(record_map)
total_land_cells = np.sum(valid_land_mask)

if total_land_cells > 0:
    pct_record_low = (np.sum(record_map == -1) / total_land_cells) * 100.0
    pct_record_high = (np.sum(record_map == 1) / total_land_cells) * 100.0
else:
    pct_record_low = 0.0
    pct_record_high = 0.0

top_5_low_metros = find_record_low_metros(
    ds_current["lat"].values,
    ds_current["lon"].values,
    record_map,
    MAJOR_CONUS_METROS,
    radius_deg=0.25,
    top_n=5,
)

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
ax.add_feature(cfeature.LAND, facecolor="#f5f5f5", zorder=0)
ax.add_feature(cfeature.OCEAN, facecolor="#dce9f5", zorder=0)
ax.add_feature(cfeature.LAKES, facecolor="#dce9f5", edgecolor="#888888", linewidth=0.5, zorder=2)
ax.add_feature(cfeature.STATES, edgecolor="#777777", linewidth=0.6, zorder=3)
ax.add_feature(cfeature.COASTLINE, edgecolor="#333333", linewidth=0.8, zorder=3)
ax.add_feature(cfeature.BORDERS, edgecolor="#333333", linewidth=0.8, zorder=3)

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

red_patch = mpatches.Patch(
    facecolor="#FF0055", edgecolor="#8B0000", linewidth=1.5,
    label=f"Record Low ({pct_record_low:.1f}% of CONUS)"
)
green_patch = mpatches.Patch(
    facecolor="#00FF66", edgecolor="#006400", linewidth=1.5,
    label=f"Record High ({pct_record_high:.1f}% of CONUS)"
)

legend = ax.legend(
    handles=[red_patch, green_patch],
    loc="lower right",
    fontsize=16,
    handlelength=2.0,
    handleheight=1.5,
    frameon=True,
    facecolor="white",
    edgecolor="#cccccc",
    framealpha=0.95
)
legend.get_frame().set_linewidth(1.2)
legend.set_zorder(4)

plt.title(
    f"NOHRSC {current_season_label} Season-to-Date Snowfall Records vs. {climo_range} Range\n"
    f"(Accumulation: Sept 30 – {formatted_date} | Strict Record Highs/Lows Shown)",
    fontsize=13, fontweight="bold", pad=12
)
plt.tight_layout()
plt.savefig("snowfall_historical_records_conus.png", bbox_inches="tight")
plt.close(fig)
print("Saved map: snowfall_historical_records_conus.png")

# 5. CONUS Full-Season Cumulative Snowfall Volume Tracker (Sept 30 – June 1)
season_md_list = build_season_md_list(ref_start_year=2026)
seasons_list = list(range(START_YEAR, END_YEAR + 1)) + [CURRENT_SEASON_START]
vol_matrix = np.zeros((len(seasons_list), len(season_md_list)))

# Index of target_md within the Sept 30 – June 1 season list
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
    datetime(calendar_year_for_season_month(2026, m), m, d)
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
