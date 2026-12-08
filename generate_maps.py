import os
import warnings
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
import numpy as np
import xarray as xr
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch
import cartopy.crs as ccrs
import cartopy.feature as cfeature

# Configure Target Date (Defaults to UTC today, with fallback to yesterday if data is missing)
target_date = datetime.now(timezone.utc)
end_month_day = target_date.strftime("%m%d")
end_month = target_date.strftime("%m")

START_YEAR = 2008
END_YEAR = 2025
CURRENT_YEAR = 2026
M_TO_INCHES = 39.3701
MIN_CLIMO_INCHES = 0.5  # Mask out trace-snow regions on % and percentile maps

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


# 1. Download Current Year Data (with fallback)
path_2026 = fetch_nohrsc_season(CURRENT_YEAR, end_month_day, end_month)
if not path_2026:
    print(f"Today's data ({end_month_day}) is not available yet. Falling back to yesterday's date...")
    target_date = target_date - timedelta(days=1)
    end_month_day = target_date.strftime("%m%d")
    end_month = target_date.strftime("%m")
    path_2026 = fetch_nohrsc_season(CURRENT_YEAR, end_month_day, end_month)

if not path_2026:
    raise RuntimeError("Could not find 2026 data for today or yesterday.")

ds_2026 = xr.open_dataset(path_2026)
snow_2026 = ds_2026["Data"].values * M_TO_INCHES

stop_str = ds_2026["Data"].attrs["stop_date"]
file_end_dt = datetime.strptime(stop_str, "%Y-%m-%d %H:%M:%S %Z")
formatted_date = f"{file_end_dt.strftime('%b')} {file_end_dt.day}"


# Consistent map plotting helper for individual comparisons and inch anomalies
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

    plt.title(f"{title}\n(Accumulation: Sept 30 – {formatted_date})", fontsize=14, fontweight="bold", pad=12)
    plt.tight_layout()
    plt.savefig(filename, bbox_inches="tight")
    plt.close()
    print(f"Saved map: {filename}")


# --- Download historical datasets ---
historical_arrays = []
valid_years = []

for yr in range(START_YEAR, END_YEAR + 1):
    path = fetch_nohrsc_season(yr, end_month_day, end_month)
    if path:
        with xr.open_dataset(path) as ds:
            snow_hist = ds["Data"].values * M_TO_INCHES
            historical_arrays.append(snow_hist)
            valid_years.append(yr)

            # Map 1 Series: Generate 2026 vs This Individual Historical Year Map
            snow_diff_individual = snow_2026 - snow_hist
            snow_diff_individual = np.where((snow_2026 > 0) | (snow_hist > 0), snow_diff_individual, np.nan)
            generate_map(
                snow_diff_individual,
                f"NOHRSC Season-to-Date Snowfall Difference: 2026 vs. {yr}",
                f"snowfall_diff_2026_vs_{yr}.png",
                f"Snowfall Difference (Inches)  [Brown = Below {yr} | Blue = Above {yr}]"
            )

# --- Climatology Comparisons (Departure, Percent of Normal, and Percentile) ---
if historical_arrays:
    hist_stack = np.stack(historical_arrays, axis=0)
    climo_range = f"{min(valid_years)}–{max(valid_years)}"

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        climo_mean_values = np.nanmean(hist_stack, axis=0)

    # Map 2A: Snowfall Departure (Inches)
    snow_anomaly = snow_2026 - climo_mean_values
    snow_anomaly = np.where((snow_2026 > 0) | (climo_mean_values > 0), snow_anomaly, np.nan)

    generate_map(
        snow_anomaly,
        f"NOHRSC 2026 Season-to-Date Snowfall vs. {climo_range} Mean",
        "snowfall_anomaly_2026_vs_climo.png",
        f"Snowfall Departure from {climo_range} Mean (Inches)  [Brown = Below Average | Blue = Above Average]"
    )

    # Map 2B: Percent of Normal
    with warnings.catch_warnings(), np.errstate(divide="ignore", invalid="ignore"):
        warnings.simplefilter("ignore", category=RuntimeWarning)
        pct_of_normal = np.where(
            climo_mean_values >= MIN_CLIMO_INCHES,
            (snow_2026 / climo_mean_values) * 100.0,
            np.nan,
        )

    bounds_pct = [1, 5, 10, 25, 50, 75, 100, 125, 150, 200, 300]
    colors_12 = [
        "#99000d",  # < 1%       (Deep red - snowless / trace)
        "#f16913",  # 1-5%       (Orange)
        "#543005",  # 5-10%      (Dark brown)
        "#8c510a",  # 10-25%     (Medium-dark brown)
        "#bf812d",  # 25-50%     (Medium brown)
        "#dfc27d",  # 50-75%     (Tan)
        "#f6e8c3",  # 75-100%    (Pale tan)
        "#deebf7",  # 100-125%   (Pale ice blue)
        "#6baed6",  # 125-150%   (Medium blue)
        "#084594",  # 150-200%   (Darker blue)
        "#6a51a3",  # 200-300%   (Purple)
        "#f768a1",  # > 300%     (Pink)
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
        ds_2026["lon"], ds_2026["lat"], pct_of_normal,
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
        f"NOHRSC 2026 Season-to-Date Snowfall: Percent of Normal ({climo_range} Mean)\n"
        f"(Accumulation: Sept 30 – {formatted_date} | Masked where normal < {MIN_CLIMO_INCHES}\")",
        fontsize=14, fontweight="bold", pad=12
    )
    plt.tight_layout()
    plt.savefig("snowfall_pct_of_normal_2026.png", bbox_inches="tight")
    plt.close()
    print("Saved map: snowfall_pct_of_normal_2026.png")

    # Map 2C: Snowfall Percentile
    valid_mask = ~np.isnan(hist_stack) & ~np.isnan(snow_2026[None, :, :])
    n_valid = np.sum(valid_mask, axis=0)
    less_count = np.sum(valid_mask & (hist_stack < snow_2026[None, :, :]), axis=0)
    equal_count = np.sum(valid_mask & (hist_stack == snow_2026[None, :, :]), axis=0)

    with warnings.catch_warnings(), np.errstate(divide="ignore", invalid="ignore"):
        warnings.simplefilter("ignore", category=RuntimeWarning)
        pctl_values = np.where(
            n_valid > 0,
            ((less_count + 0.5 * equal_count) / n_valid) * 100.0,
            np.nan,
        )

    active_snow_mask = ~np.isnan(snow_2026) & ((snow_2026 >= 0.1) | (climo_mean_values >= MIN_CLIMO_INCHES))
    snow_percentile = np.where(active_snow_mask, pctl_values, np.nan)

    bounds_pctl = [0, 1, 10, 25, 75, 90, 99, 100]
    stepped_pctl_colors = [
        "#543005",  # 0-1st      (Record Low)
        "#a6611a",  # 1st-10th   (Near-Record Low)
        "#dfc27d",  # 10th-25th  (Below Normal)
        "#ffffff",  # 25th-75th  (Near Normal)
        "#9ecae1",  # 75th-90th  (Above Normal)
        "#2171b5",  # 90th-99th  (Near-Record High)
        "#08306b",  # 99th-100th (Record High)
    ]

    cmap_pctl = mcolors.ListedColormap(stepped_pctl_colors)
    norm_pctl = mcolors.BoundaryNorm(bounds_pctl, ncolors=cmap_pctl.N, clip=True)

    proj = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
    fig, ax = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj}, dpi=150)
    ax.set_extent([-125, -66.5, 24, 50], crs=ccrs.PlateCarree())

    ax.add_feature(cfeature.LAND, facecolor="#f4f4f4", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#dce9f5", zorder=0)
    ax.add_feature(cfeature.LAKES, facecolor="#dce9f5", edgecolor="#888888", linewidth=0.5, zorder=2)
    ax.add_feature(cfeature.STATES, edgecolor="#555555", linewidth=0.6, zorder=3)
    ax.add_feature(cfeature.COASTLINE, edgecolor="#333333", linewidth=0.8, zorder=3)
    ax.add_feature(cfeature.BORDERS, edgecolor="#333333", linewidth=0.8, zorder=3)

    mesh_pctl = ax.pcolormesh(
        ds_2026["lon"], ds_2026["lat"], snow_percentile,
        transform=ccrs.PlateCarree(), cmap=cmap_pctl, norm=norm_pctl, shading="auto", zorder=1
    )

    cbar_pctl = plt.colorbar(
        mesh_pctl, ax=ax, orientation="horizontal",
        pad=0.04, shrink=0.8, ticks=bounds_pctl, spacing="uniform"
    )
    cbar_pctl.ax.set_xticklabels(["0", "1st", "10th", "25th", "75th", "90th", "99th", "100th"])

    plt.title(
        f"NOHRSC 2026 Season-to-Date Snowfall Percentile ({climo_range} Baseline)\n"
        f"(Accumulation: Sept 30 – {formatted_date})",
        fontsize=14, fontweight="bold", pad=12
    )
    plt.tight_layout()
    plt.savefig("snowfall_percentile_2026.png", bbox_inches="tight")
    plt.close()
    print("Saved map: snowfall_percentile_2026.png")

    # --- Map 3: Strict Snowfall Records (Highs & Lows compared to 2008–2025) ---
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        hist_max = np.nanmax(hist_stack, axis=0)
        hist_min = np.nanmin(hist_stack, axis=0)

    record_map = np.zeros_like(snow_2026)
    has_snow_history = (hist_max > 0) | (snow_2026 > 0)

    record_map = np.where((snow_2026 > hist_max) & (snow_2026 > 0), 1, record_map)
    record_map = np.where((snow_2026 < hist_min) & (hist_max > 0), -1, record_map)
    record_map = np.where(~has_snow_history, np.nan, record_map)

    proj = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
    fig, ax = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj}, dpi=150)
    ax.set_extent([-125, -66.5, 24, 50], crs=ccrs.PlateCarree())

    ax.add_feature(cfeature.LAND, facecolor="#f5f5f5", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#dce9f5", zorder=0)
    ax.add_feature(cfeature.LAKES, facecolor="#dce9f5", edgecolor="#888888", linewidth=0.5, zorder=2)
    ax.add_feature(cfeature.STATES, edgecolor="#777777", linewidth=0.6, zorder=3)
    ax.add_feature(cfeature.COASTLINE, edgecolor="#333333", linewidth=0.8, zorder=3)
    ax.add_feature(cfeature.BORDERS, edgecolor="#333333", linewidth=0.8, zorder=3)

    camp_colors = ["#FF0055", "#EAEAEA", "#00FF66"]
    record_cmap = mcolors.ListedColormap(camp_colors)
    bounds = [-1.5, -0.5, 0.5, 1.5]
    norm = mcolors.BoundaryNorm(bounds, record_cmap.N)

    ax.pcolormesh(
        ds_2026["lon"], ds_2026["lat"], record_map,
        transform=ccrs.PlateCarree(), cmap=record_cmap, norm=norm, shading="auto", zorder=1
    )

    low_mask = np.where(record_map == -1, 1, 0)
    high_mask = np.where(record_map == 1, 1, 0)

    if np.any(low_mask):
        ax.contour(
            ds_2026["lon"], ds_2026["lat"], low_mask, levels=[0.5],
            colors=["#8B0000"], linewidths=1.2, transform=ccrs.PlateCarree(), zorder=2
        )
    if np.any(high_mask):
        ax.contour(
            ds_2026["lon"], ds_2026["lat"], high_mask, levels=[0.5],
            colors=["#006400"], linewidths=1.2, transform=ccrs.PlateCarree(), zorder=2
        )

    red_patch = mpatches.Patch(facecolor="#FF0055", edgecolor="#8B0000", linewidth=1.5, label="Record Low")
    green_patch = mpatches.Patch(facecolor="#00FF66", edgecolor="#006400", linewidth=1.5, label="Record High")

    legend = ax.legend(
        handles=[red_patch, green_patch],
        loc="lower right",
        fontsize=20,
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
        f"NOHRSC 2026 Season-to-Date Snowfall Records vs. 2008–2025 Range\n"
        f"(Accumulation: Sept 30 – {formatted_date} | Strict Record Highs/Lows Shown)",
        fontsize=13, fontweight="bold", pad=12
    )

    plt.tight_layout()
    plt.savefig("snowfall_historical_records_conus.png", bbox_inches="tight")
    plt.close()
    print("Saved map: snowfall_historical_records_conus.png")
