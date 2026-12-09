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

# Configure Target Date (Defaults to UTC today, with fallback to yesterday if data is missing)
target_date = datetime.now(timezone.utc)
end_month_day = target_date.strftime("%m%d")
end_month = target_date.strftime("%m")

START_YEAR = 2008
END_YEAR = 2025
CURRENT_YEAR = 2026
M_TO_INCHES = 39.3701
MIN_CLIMO_INCHES = 0.5         # Mask out trace-snow regions on % and percentile maps
TRACE_THRESHOLD_INCHES = 0.01  # Below this is unshaded (NaN) on total accumulation maps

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
        # Preserve input list order (population order)
        dist_sq = (lat_grid - c_lat) ** 2 + (lon_grid - c_lon) ** 2
        near_mask = dist_sq <= (radius_deg ** 2)
        if not np.any(near_mask):
            # Fallback to nearest single grid cell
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

# --- Climatology Comparisons (Departure, Percent of Normal, Percentile, and Totals) ---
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

    # Map 2B: Percent of Normal (to-date)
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

    # Map 2C: Snowfall Percentile (with 25th-75th diagonal hatching)
    s26 = snow_2026
    valid_mask = ~np.isnan(hist_stack) & ~np.isnan(s26[None, :, :])
    n_valid = np.sum(valid_mask, axis=0)
    less_count = np.sum(valid_mask & (hist_stack < s26[None, :, :]), axis=0)
    equal_count = np.sum(valid_mask & (hist_stack == s26[None, :, :]), axis=0)

    with warnings.catch_warnings(), np.errstate(divide="ignore", invalid="ignore"):
        warnings.simplefilter("ignore", category=RuntimeWarning)
        pctl_values = np.where(
            n_valid > 0,
            ((less_count + 0.5 * equal_count) / n_valid) * 100.0,
            np.nan,
        )

    active_snow_mask = ~np.isnan(s26) & ((s26 >= 0.1) | (climo_mean_values >= MIN_CLIMO_INCHES))
    pctl_masked = np.where(active_snow_mask, pctl_values, np.nan)

    snow_percentile = xr.DataArray(
        pctl_masked,
        coords={"lat": ds_2026["lat"], "lon": ds_2026["lon"]},
        dims=["lat", "lon"],
    )

    bounds_pctl = [0, 1, 10, 25, 75, 90, 99, 100]
    stepped_colors = [
        "#543005",  # 0-1st (Deepest dark brown)
        "#a6611a",  # 1st-10th
        "#dfc27d",  # 10th-25th
        "#ffffff",  # 25th-75th
        "#9ecae1",  # 75th-90th
        "#2171b5",  # 90th-99th
        "#08306b",  # 99th-100th
    ]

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
        ds_2026["lon"],
        ds_2026["lat"],
        snow_percentile,
        transform=ccrs.PlateCarree(),
        cmap=cmap_pctl,
        norm=norm_pctl,
        shading="auto",
        zorder=1,
    )

    hatch_mask = np.where((snow_percentile >= 25) & (snow_percentile <= 75), 1, 0)
    if np.any(hatch_mask):
        with plt.rc_context({"hatch.linewidth": 0.15}):
            ax.contourf(
                ds_2026["lon"],
                ds_2026["lat"],
                hatch_mask,
                levels=[0.5, 1.5],
                hatches=["///////"],
                colors="none",
                transform=ccrs.PlateCarree(),
                zorder=2,
            )

    cbar_pctl = plt.colorbar(
        mesh_pctl,
        ax=ax,
        orientation="horizontal",
        pad=0.04,
        shrink=0.8,
        ticks=bounds_pctl,
        spacing="uniform",
    )
    cbar_pctl.ax.set_xticklabels(["0", "1st", "10th", "25th", "75th", "90th", "99th", "100th"])

    with plt.rc_context({"hatch.linewidth": 0.15}):
        rect = mpatches.Rectangle(
            (3.0 / 7.0, 0.0),
            1.0 / 7.0,
            1.0,
            facecolor="none",
            hatch="///////",
            edgecolor="#555555",
            linewidth=0.5,
            transform=cbar_pctl.ax.transAxes,
        )
        cbar_pctl.ax.add_patch(rect)

    plt.title(
        f"NOHRSC 2026 Season-to-Date Snowfall Percentile ({climo_range} Baseline)\n"
        f"(Accumulation: Sept 30 – {formatted_date})",
        fontsize=14,
        fontweight="bold",
        pad=12,
    )
    plt.tight_layout()
    plt.savefig("snowfall_percentile_2026.png", bbox_inches="tight")
    plt.close(fig)
    print("Saved map: snowfall_percentile_2026.png")

    # Map 2D & Map 2E: Season-to-Date Total Snowfall (2026) and Climatological Mean (2008–2025)
    bounds_acc_in = [
        0.01,    # trace
        0.1,     # 0.1 in.
        1.0,     # 1 in.
        2.0,     # 2 in.
        6.0,     # 6 in.
        12.0,    # 1 ft.
        24.0,    # 2 ft.
        36.0,    # 3 ft.
        48.0,    # 4 ft.
        72.0,    # 6 ft.
        96.0,    # 8 ft.
        120.0,   # 10 ft.
        180.0,   # 15 ft.
        240.0,   # 20 ft.
        360.0,   # 30 ft.
        480.0,   # 40 ft.
        600.0,   # 50 ft.
    ]

    tick_labels_acc = [
        "trace", "0.1 in.", "1 in.", "2 in.", "6 in.",
        "1 ft.", "2 ft.", "3 ft.", "4 ft.", "6 ft.", "8 ft.",
        "10 ft.", "15 ft.", "20 ft.", "30 ft.", "40 ft.", "50 ft."
    ]

    interior_colors_16 = [
        "#cfe4f7",  # trace..0.1 in. (blue)
        "#9ecae1",  # 0.1..1 in. (blue)
        "#6baed6",  # 1..2 in. (blue)
        "#3182bd",  # 2..6 in. (blue)
        "#08519c",  # 6 in...1 ft. (blue)
        "#fff176",  # 1–2 ft. (yellow at 1 ft.)
        "#ffb74d",  # 2–3 ft. (orange)
        "#f57c00",  # 3–4 ft. (deep orange)
        "#e53935",  # 4–6 ft. (red by 4 ft.)
        "#b71c1c",  # 6–8 ft. (dark red)
        "#7f0000",  # 8–10 ft. (deep red)
        "#e1bee7",  # 10–15 ft. (Purple 1 - lightest, starts at 10 ft.)
        "#ba68c8",  # 15–20 ft. (Purple 2)
        "#9c27b0",  # 20–30 ft. (Purple 3)
        "#6a1b9a",  # 30–40 ft. (Purple 4)
        "#38006b",  # 40–50 ft. (Purple 5)
    ]
    over_teal = "#008080"  # > 50 ft. (> 600 in.) — teal

    cmap_acc = mcolors.ListedColormap(interior_colors_16)
    cmap_acc.set_bad(alpha=0.0)
    cmap_acc.set_over(over_teal)
    norm_acc = mcolors.BoundaryNorm(bounds_acc_in, ncolors=cmap_acc.N)

    def plot_accumulation_map(data_inches: np.ndarray, title: str, out_filename: str) -> None:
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
            ds_2026["lon"], ds_2026["lat"], data_inches,
            transform=ccrs.PlateCarree(), cmap=cmap_acc, norm=norm_acc, shading="auto", zorder=1
        )

        cbar_acc = plt.colorbar(
            mesh_acc, ax=ax_acc, orientation="horizontal",
            pad=0.025, shrink=0.78, aspect=36,
            extend="max", ticks=bounds_acc_in, spacing="uniform"
        )
        cbar_acc.ax.set_xticklabels(tick_labels_acc, rotation=45, ha="right", fontsize=7.5)
        cbar_acc.set_label("Total Snowfall Accumulation", fontsize=9.5, labelpad=4)

        plt.title(f"{title}\n(Accumulation: Sept 30 – {formatted_date})", fontsize=14, fontweight="bold", pad=12)
        plt.tight_layout()
        plt.savefig(out_filename, bbox_inches="tight")
        plt.close(fig_acc)
        print(f"Saved map: {out_filename}")

    snow_2026_masked = np.where(snow_2026 >= TRACE_THRESHOLD_INCHES, snow_2026, np.nan)
    climo_mean_masked = np.where(climo_mean_values >= TRACE_THRESHOLD_INCHES, climo_mean_values, np.nan)

    plot_accumulation_map(
        data_inches=snow_2026_masked,
        title="NOHRSC 2026 Season-to-Date Total Snowfall",
        out_filename="snowfall_2026_season_to_date.png",
    )

    plot_accumulation_map(
        data_inches=climo_mean_masked,
        title=f"NOHRSC {climo_range} Climatological Mean Season-to-Date Snowfall",
        out_filename="snowfall_climo_mean_2008_2025.png",
    )

    # --- Map 2F & Map 2G: Full-Season (Sept 30 – June 1) Climatology & % of Full-Season Normal ---
    full_season_arrays = []
    full_season_years = []
    for yr in range(START_YEAR, END_YEAR + 1):
        end_yr_str = f"{yr + 1}0601"
        filename_full = f"sfav2_CONUS_{yr}093012_to_{end_yr_str}12.nc"
        local_path_full = os.path.join(cache_dir, filename_full)
        url_full = f"{base_url}/{yr + 1}06/{filename_full}"

        if not os.path.exists(local_path_full):
            try:
                print(f"Downloading {filename_full}...")
                urllib.request.urlretrieve(url_full, local_path_full)
            except urllib.error.HTTPError as e:
                print(f"Skipping full season {yr} (HTTP {e.code}): {url_full}")
                continue

        with xr.open_dataset(local_path_full) as ds_full:
            full_season_arrays.append(ds_full["Data"].values * M_TO_INCHES)
            full_season_years.append(yr)

    if full_season_arrays:
        full_climo_range = f"{min(full_season_years)}–{max(full_season_years)}"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            full_climo_mean = np.nanmean(np.stack(full_season_arrays, axis=0), axis=0)

        full_climo_masked = np.where(full_climo_mean >= TRACE_THRESHOLD_INCHES, full_climo_mean, np.nan)
        proj_full = ccrs.LambertConformal(central_longitude=-96.0, central_latitude=39.0)
        fig_full, ax_full = plt.subplots(figsize=(14, 8), subplot_kw={"projection": proj_full}, dpi=150)
        ax_full.set_extent([-125, -66.5, 24, 50], crs=ccrs.PlateCarree())

        ax_full.add_feature(cfeature.LAND, facecolor="#f4f4f4", zorder=0)
        ax_full.add_feature(cfeature.OCEAN, facecolor="#dce9f5", zorder=0)
        ax_full.add_feature(cfeature.LAKES, facecolor="#dce9f5", edgecolor="#888888", linewidth=0.5, zorder=2)
        ax_full.add_feature(cfeature.STATES, edgecolor="#555555", linewidth=0.6, zorder=3)
        ax_full.add_feature(cfeature.COASTLINE, edgecolor="#333333", linewidth=0.8, zorder=3)
        ax_full.add_feature(cfeature.BORDERS, edgecolor="#333333", linewidth=0.8, zorder=3)

        mesh_full = ax_full.pcolormesh(
            ds_2026["lon"], ds_2026["lat"], full_climo_masked,
            transform=ccrs.PlateCarree(), cmap=cmap_acc, norm=norm_acc, shading="auto", zorder=1
        )

        cbar_full = plt.colorbar(
            mesh_full, ax=ax_full, orientation="horizontal",
            pad=0.025, shrink=0.78, aspect=36,
            extend="max", ticks=bounds_acc_in, spacing="uniform"
        )
        cbar_full.ax.set_xticklabels(tick_labels_acc, rotation=45, ha="right", fontsize=7.5)
        cbar_full.set_label("Total Snowfall Accumulation", fontsize=9.5, labelpad=4)

        plt.title(
            f"NOHRSC {full_climo_range} Climatological Mean Full-Season Snowfall\n"
            f"(Full Accumulation Period: September 30 – June 1)",
            fontsize=14, fontweight="bold", pad=12
        )
        plt.tight_layout()
        plt.savefig("snowfall_climo_mean_full_season.png", bbox_inches="tight")
        plt.close(fig_full)
        print("Saved map: snowfall_climo_mean_full_season.png")

        with warnings.catch_warnings(), np.errstate(divide="ignore", invalid="ignore"):
            warnings.simplefilter("ignore", category=RuntimeWarning)
            pct_of_full_normal = np.where(
                full_climo_mean >= MIN_CLIMO_INCHES,
                (snow_2026 / full_climo_mean) * 100.0,
                np.nan,
            )

        bounds_pct_full = [1, 5, 10, 20, 30, 40, 50, 60, 80, 100]
        colors_pct_full = [
            "#543005",  # < 1%      (Dark brown)
            "#8c510a",  # 1-5%      (Medium-dark brown)
            "#bf812d",  # 5-10%     (Medium brown)
            "#dfc27d",  # 10-20%    (Tan)
            "#f6e8c3",  # 20-30%    (Pale tan)
            "#e0f3f8",  # 30-40%    (Pale blue)
            "#abd9e9",  # 40-50%    (Light ice blue)
            "#74add1",  # 50-60%    (Ice blue)
            "#4575b4",  # 60-80%    (Medium blue)
            "#313695",  # 80-100%   (Navy Blue)
            "#673ab7",  # > 100%    (Purple)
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
            ds_2026["lon"], ds_2026["lat"], pct_of_full_normal,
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
            f"NOHRSC 2026 Season-to-Date Snowfall as a % of Full-Season Normal\n"
            f"(Current Accumulation: Sept 30 – {formatted_date} vs. Full Annual Mean {full_climo_range})",
            fontsize=14, fontweight="bold", pad=12
        )
        plt.tight_layout()
        plt.savefig("snowfall_pct_of_full_season_normal.png", bbox_inches="tight")
        plt.close(fig_fpct)
        print("Saved map: snowfall_pct_of_full_season_normal.png")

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

    # --- Areal Footprint & Major Metro Calculations ---
    valid_land_mask = ~np.isnan(record_map)
    total_land_cells = np.sum(valid_land_mask)

    if total_land_cells > 0:
        record_low_count = np.sum(record_map == -1)
        record_high_count = np.sum(record_map == 1)

        pct_record_low = (record_low_count / total_land_cells) * 100.0
        pct_record_high = (record_high_count / total_land_cells) * 100.0
    else:
        pct_record_low = 0.0
        pct_record_high = 0.0

    top_5_low_metros = find_record_low_metros(
        ds_2026["lat"].values,
        ds_2026["lon"].values,
        record_map,
        MAJOR_CONUS_METROS,
        radius_deg=0.25,
        top_n=5,
    )

    print("Areal Footprint Results:")
    print(f"  Record Low: {pct_record_low:.2f}% of CONUS")
    print(f"  Record High: {pct_record_high:.2f}% of CONUS")
    print(f"  Top 5 Populated Metros in Record Low: {top_5_low_metros}")

    formatted_low_pct = f"{pct_record_low:.1f}%"
    metro_suffix = (
        f" — Top metro areas in record low: {', '.join(top_5_low_metros)}"
        if top_5_low_metros
        else " — No major metro areas currently in record low"
    )

    for html_file in ("README.md", "index.html"):
        if os.path.exists(html_file):
            with open(html_file, "r", encoding="utf-8") as f:
                content = f.read()
            updated_content, count = re.subn(
                r'(<span id="record-low-pct">)[^<]*(</span>)(?:[^<]*)',
                rf'\g<1>{formatted_low_pct}\g<2> of CONUS with Record Low Snowfall-to-Date{metro_suffix}',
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
        f"NOHRSC 2026 Season-to-Date Snowfall Records vs. 2008–2025 Range\n"
        f"(Accumulation: Sept 30 – {formatted_date} | Strict Record Highs/Lows Shown)",
        fontsize=13, fontweight="bold", pad=12
    )

    plt.tight_layout()
    plt.savefig("snowfall_historical_records_conus.png", bbox_inches="tight")
    plt.close(fig)
    print("Saved map: snowfall_historical_records_conus.png")

# --- Chart 4: CONUS Full-Season Cumulative Snowfall Volume Tracker ---
start_month, start_day = 9, 30
end_month, end_day = 6, 1
active_target_dt = datetime(
    file_end_dt.year, file_end_dt.month, file_end_dt.day, tzinfo=timezone.utc
)

season_days = []
curr = datetime(2026, start_month, start_day, tzinfo=timezone.utc)
end_limit = datetime(2027, end_month, end_day, tzinfo=timezone.utc)
while curr <= end_limit:
    season_days.append((curr.month, curr.day))
    curr += timedelta(days=1)

years_range = list(range(START_YEAR, END_YEAR + 1)) + [CURRENT_YEAR]
vol_matrix = np.zeros((len(years_range), len(season_days)))


def fetch_cumulative_day_file(season_start_year: int, month: int, day: int) -> str | None:
    """Downloads season-to-date cumulative files, handling the year transition after Dec 31."""
    if month == 9 and day == 30:
        return None

    file_year = season_start_year if month >= 9 else season_start_year + 1
    month_day_str = f"{month:02d}{day:02d}"
    month_str = f"{month:02d}"
    filename = f"sfav2_CONUS_{season_start_year}093012_to_{file_year}{month_day_str}12.nc"
    local_path = os.path.join(cache_dir, filename)
    url = f"{base_url}/{file_year}{month_str}/{filename}"

    if not os.path.exists(local_path):
        try:
            print(f"Downloading {filename}...")
            urllib.request.urlretrieve(url, local_path)
        except urllib.error.HTTPError:
            return None
    return local_path


for y_idx, yr in enumerate(years_range):
    print(f"Processing cumulative volume for season starting in {yr}...")
    for d_idx, (m, d) in enumerate(season_days):
        if d_idx == 0:
            vol_matrix[y_idx, d_idx] = 0.0
            continue

        current_date_here = datetime(
            CURRENT_YEAR if m >= 9 else CURRENT_YEAR + 1, m, d, tzinfo=timezone.utc
        )
        if yr == CURRENT_YEAR and current_date_here > active_target_dt:
            vol_matrix[y_idx, d_idx] = np.nan
            continue

        path = fetch_cumulative_day_file(yr, m, d)
        if path:
            try:
                with xr.open_dataset(path) as ds:
                    grid_sum = np.nansum(ds["Data"].values * M_TO_INCHES)
                    vol_matrix[y_idx, d_idx] = grid_sum
            except Exception:
                vol_matrix[y_idx, d_idx] = vol_matrix[y_idx, d_idx - 1]
        else:
            vol_matrix[y_idx, d_idx] = vol_matrix[y_idx, d_idx - 1]

hist_volumes = vol_matrix[:-1, :]
snow_2026_volumes = vol_matrix[-1, :]

with warnings.catch_warnings():
    warnings.simplefilter("ignore", category=RuntimeWarning)
    climo_min = np.nanmin(hist_volumes, axis=0)
    climo_max = np.nanmax(hist_volumes, axis=0)
    climo_mean = np.nanmean(hist_volumes, axis=0)

plot_dates = [datetime(2026 if m >= 9 else 2027, m, d) for m, d in season_days]

fig, ax = plt.subplots(figsize=(13, 7), dpi=300)

ax.fill_between(
    plot_dates, climo_min, climo_max,
    color="#e2e8f0", alpha=0.6, label="Historical Climatological Range (2008–2025)"
)

ax.plot(
    plot_dates, climo_mean,
    color="#64748b", linestyle="--", linewidth=1.5, label="Climatological Mean"
)

valid_mask = ~np.isnan(snow_2026_volumes)
active_dates = np.array(plot_dates)[valid_mask]
active_vals = snow_2026_volumes[valid_mask]
active_min = climo_min[valid_mask]
active_max = climo_max[valid_mask]

for i in range(len(active_dates) - 1):
    val = active_vals[i]
    mn = active_min[i]
    mx = active_max[i]

    if val < mn:
        segment_color = "#8b0000"  # Dark Red (Below Record Min)
    elif val > mx:
        segment_color = "#1d4ed8"  # Blue (Above Record Max)
    else:
        segment_color = "#0f172a"  # Black (Normal)

    ax.plot(active_dates[i:i+2], active_vals[i:i+2], color=segment_color, linewidth=3.5)

legend_handles = [
    plt.Rectangle((0, 0), 1, 1, color="#e2e8f0", alpha=0.6),
    Line2D([0], [0], color="#64748b", linestyle="--", linewidth=1.5),
    Line2D([0], [0], color="#0f172a", linewidth=3.5),
    Line2D([0], [0], color="#8b0000", linewidth=3.5),
    Line2D([0], [0], color="#1d4ed8", linewidth=3.5),
]
legend_labels = [
    "Historical Climatological Range (2008–2025)",
    "Climatological Mean",
    "2026–2027 Season-to-Date (Normal)",
    "Record Low",
    "Record High",
]

ax.set_title("CONUS Full-Season Cumulative Snowfall Volume Tracker", fontsize=14, fontweight="bold", pad=12)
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
