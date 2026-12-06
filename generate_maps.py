import os
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
import numpy as np
import xarray as xr
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import cartopy.crs as ccrs
import cartopy.feature as cfeature

# Configure Target Date (Defaults to UTC today, but with fallback to yesterday if data is missing)
target_date = datetime.now(timezone.utc)
end_month_day = target_date.strftime("%m%d")
end_month = target_date.strftime("%m")

START_YEAR = 2008
END_YEAR = 2025
CURRENT_YEAR = 2026
M_TO_INCHES = 39.3701

base_url = "https://www.nohrsc.noaa.gov/snowfall_v2/data"
cache_dir = "nohrsc_cache"
os.makedirs(cache_dir, exist_ok=True)

def fetch_nohrsc_season(year: int, month_day_str: str, month_str: str) -> str | None:
    filename = f"sfav2_CONUS_{year}093012_to_{year}{month_day_str}12.nc"
    local_path = os.path.join(cache_dir, filename)
    url = f"{base_url}/{year}{month_str}/{filename}"

    if not os.path.exists(local_path):
        try:
            print(f"Downloading {filename}...")
            urllib.request.urlretrieve(url, local_path)
        except urllib.error.HTTPError as e:
            print(f"Skipping {year} or data not ready (HTTP {e.code}): {url}")
            return None
    return local_path

# 1. Download Current Year Data (with fallback to yesterday if today's dataset isn't posted yet)
path_2026 = fetch_nohrsc_season(CURRENT_YEAR, end_month_day, end_month)
if not path_2026:
    print(f"Today's data ({end_month_day}) is not available yet. Falling back to yesterday's date...")
    target_date = target_date - timedelta(days=1)
    end_month_day = target_date.strftime("%m%d")
    end_month = target_date.strftime("%m")
    path_2026 = fetch_nohrsc_season(CURRENT_YEAR, end_month_day, end_month)

if not path_2026:
    raise RuntimeError(f"Could not find 2026 data for today ({datetime.now(timezone.utc).strftime('%m%d')}) or yesterday ({end_month_day}).")

ds_2026 = xr.open_dataset(path_2026)
snow_2026 = ds_2026["Data"] * M_TO_INCHES

# Helper function to plot maps consistently
def generate_map(data, title, filename, label):
    proj = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
    fig, ax = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj}, dpi=150)
    ax.set_extent([-125, -66.5, 24, 50], crs=ccrs.PlateCarree())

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
        ds_2026["lon"], ds_2026["lat"], data, transform=ccrs.PlateCarree(),
        cmap=brown_to_blue, norm=norm, shading="auto", zorder=1
    )

    ticks = [-24, -18, -12, -6, 0, 6, 12, 18, 24]
    cbar = plt.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.04, shrink=0.75, extend="both", ticks=ticks)
    cbar.set_label(label, fontsize=11)

    stop_str = ds_2026["Data"].attrs["stop_date"]
    file_end_dt = datetime.strptime(stop_str, "%Y-%m-%d %H:%M:%S %Z")
    formatted_date = f"{file_end_dt.strftime('%b')} {file_end_dt.day}"

    plt.title(f"{title}\n(Accumulation: Sept 30 – {formatted_date})", fontsize=14, fontweight="bold", pad=12)
    plt.tight_layout()
    plt.savefig(filename, bbox_inches="tight")
    plt.close()
    print(f"Saved map: {filename}")

# --- MAP 1: 2026 vs 2025 ---
path_2025 = fetch_nohrsc_season(2025, end_month_day, end_month)
if path_2025:
    with xr.open_dataset(path_2025) as ds:
        snow_2025 = ds["Data"] * M_TO_INCHES
    snow_diff_2025 = snow_2026 - snow_2025
    snow_diff_2025 = snow_diff_2025.where((snow_2026 > 0) | (snow_2025 > 0))
    generate_map(
        snow_diff_2025,
        "NOHRSC Season-to-Date Snowfall Difference: 2026 vs. 2025",
        "snowfall_diff_2026_vs_2025.png",
        "Snowfall Difference (Inches)  [Brown = Below 2025 | Blue = Above 2025]"
    )

# --- MAP 2: 2026 vs Climatology (2008-2025) ---
historical_arrays = []
valid_years = []
for yr in range(START_YEAR, END_YEAR + 1):
    path = fetch_nohrsc_season(yr, end_month_day, end_month)
    if path:
        with xr.open_dataset(path) as ds:
            historical_arrays.append(ds["Data"].values * M_TO_INCHES)
            valid_years.append(yr)

if historical_arrays:
    climo_mean_values = np.nanmean(np.stack(historical_arrays, axis=0), axis=0)
    climo_mean = xr.DataArray(climo_mean_values, coords={"lat": ds_2026["lat"], "lon": ds_2026["lon"]}, dims=["lat", "lon"])
    snow_anomaly = snow_2026 - climo_mean
    snow_anomaly = snow_anomaly.where((snow_2026 > 0) | (climo_mean > 0))

    generate_map(
        snow_anomaly,
        f"NOHRSC 2026 Season-to-Date Snowfall vs. {min(valid_years)}–{max(valid_years)} Mean",
        "snowfall_anomaly_2026_vs_climo.png",
        f"Snowfall Departure from {min(valid_years)}–{max(valid_years)} Mean (Inches)  [Brown = Below Average | Blue = Above Average]"
    )
