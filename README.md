html_content = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Daily US Snowfall Anomalies & Comparisons</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            line-height: 1.6;
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f8f9fa;
            color: #333;
        }
        h1 {
            text-align: center;
            color: #0b2240;
            margin-bottom: 30px;
        }
        .map-container {
            background-color: white;
            border-radius: 8px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
            margin-bottom: 40px;
            padding: 25px;
            text-align: center;
        }
        .selector-box {
            margin-bottom: 20px;
            font-size: 1.1rem;
            display: flex;
            justify-content: center;
            gap: 20px;
            flex-wrap: wrap;
        }
        select {
            padding: 8px 12px;
            font-size: 1rem;
            border-radius: 4px;
            border: 1px solid #ccc;
            background-color: #fff;
            cursor: pointer;
            font-weight: bold;
            color: #0b2240;
        }
        /* CSS Zoom & Pan Container */
        .map-viewport {
            overflow: hidden;
            position: relative;
            width: 100%;
            max-width: 1000px;
            margin: 15px auto 0 auto;
            border: 1px solid #ddd;
            border-radius: 4px;
            background: #dce9f5; /* matches ocean background */
        }
        .map-viewport img {
            width: 100%;
            height: auto;
            display: block;
            transition: transform 0.4s ease-in-out;
            transform-origin: center center;
        }
        .footer {
            text-align: center;
            margin-top: 50px;
            font-size: 0.9em;
            color: #666;
        }
    </style>
</head>
<body>
    <h1>Daily Season-to-Date US Snowfall Maps</h1>

    <!-- Primary Feature: Climatological Mean Comparison -->
    <div class="map-container">
        <h2>2026 vs. Climatological Mean (2008–2025)</h2>
        <p>This map displays the current season's departure from the historical 18-year average.</p>
        
        <div class="selector-box">
            <div>
                <label for="climo-zoom">Regional Zoom: </label>
                <select id="climo-zoom" onchange="applyZoom('climo')">
                    <option value="conus" selected>Continental US (Full)</option>
                    <option value="northwest">Northwest</option>
                    <option value="northcentral">North Central</option>
                    <option value="greatlakes">Great Lakes</option>
                    <option value="northeast">Northeast</option>
                    <option value="midatlantic">Mid-Atlantic</option>
                    <option value="southeast">Southeast</option>
                    <option value="southcentral">South Central</option>
                    <option value="central">Central</option>
                    <option value="southwest">Southwest</option>
                    <option value="westcentral">West Central</option>
                </select>
            </div>
        </div>

        <div class="map-viewport">
            <img id="climo-img" src="snowfall_anomaly_2026_vs_climo.png" alt="2026 vs Climatology Snowfall Anomaly Map">
        </div>
    </div>

    <!-- Secondary Feature: Year-by-Year Comparison -->
    <div class="map-container">
        <h2>Compare 2026 Snowfall to a Specific Year</h2>
        
        <div class="selector-box">
            <div>
                <label for="year-select">Select a comparison year: </label>
                <select id="year-select" onchange="updateComparisonMap()">
                    <option value="2025" selected>2025</option>
                    <option value="2024">2024</option>
                    <option value="2023">2023</option>
                    <option value="2022">2022</option>
                    <option value="2021">2021</option>
                    <option value="2020">2020</option>
                    <option value="2019">2019</option>
                    <option value="2018">2018</option>
                    <option value="2017">2017</option>
                    <option value="2016">2016</option>
                    <option value="2015">2015</option>
                    <option value="2014">2014</option>
                    <option value="2013">2013</option>
                    <option value="2012">2012</option>
                    <option value="2011">2011</option>
                    <option value="2010">2010</option>
                    <option value="2009">2009</option>
                    <option value="2008">2008</option>
                </select>
            </div>
            <div>
                <label for="comp-zoom">Regional Zoom: </label>
                <select id="comp-zoom" onchange="applyZoom('comp')">
                    <option value="conus" selected>Continental US (Full)</option>
                    <option value="northwest">Northwest</option>
                    <option value="northcentral">North Central</option>
                    <option value="greatlakes">Great Lakes</option>
                    <option value="northeast">Northeast</option>
                    <option value="midatlantic">Mid-Atlantic</option>
                    <option value="southeast">Southeast</option>
                    <option value="southcentral">South Central</option>
                    <option value="central">Central</option>
                    <option value="southwest">Southwest</option>
                    <option value="westcentral">West Central</option>
                </select>
            </div>
        </div>

        <div class="map-viewport">
            <img id="comparison-map-img" src="snowfall_diff_2026_vs_2025.png" alt="Yearly Snowfall Comparison Map">
        </div>
    </div>

    <div class="footer">
        <p>Maps automatically generated daily from NOAA NOHRSC climate grids.</p>
    </div>

    <script>
        // Define scale and centers for each regional zoom
        const regionalZooms = {
            conus: "scale(1) translate(0%, 0%)",
            northwest: "scale(2.2) translate(28%, 20%)",
            northcentral: "scale(2.2) translate(5%, 15%)",
            greatlakes: "scale(2.2) translate(-15%, 12%)",
            northeast: "scale(2.5) translate(-32%, 18%)",
            midatlantic: "scale(2.5) translate(-28%, 1%)",
            southeast: "scale(2.2) translate(-20%, -18%)",
            southcentral: "scale(2.2) translate(2%, -18%)",
            central: "scale(2.2) translate(-2%, 0%)",
            southwest: "scale(2.2) translate(25%, -10%)",
            westcentral: "scale(2.2) translate(18%, 8%)"
        };

        function applyZoom(section) {
            if (section === 'climo') {
                const zoomValue = document.getElementById('climo-zoom').value;
                const img = document.getElementById('climo-img');
                img.style.transform = regionalZooms[zoomValue] || "scale(1)";
            } else if (section === 'comp') {
                const zoomValue = document.getElementById('comp-zoom').value;
                const img = document.getElementById('comparison-map-img');
                img.style.transform = regionalZooms[zoomValue] || "scale(1)";
            }
        }

        function updateComparisonMap() {
            const selectEl = document.getElementById('year-select');
            const imgEl = document.getElementById('comparison-map-img');
            const selectedYear = selectEl.value;

            imgEl.src = `snowfall_diff_2026_vs_${selectedYear}.png`;
            imgEl.alt = `2026 vs ${selectedYear} Snowfall Comparison Map`;
            
            // Keep current zoom setting when changing the year image file
            applyZoom('comp');
        }
    </script>
</body>
</html>
"""

with open("index.html", "w") as f:
    f.write(html_content)

print("Interactive dashboard with CSS Regional Zoom selectors successfully updated!")

readme_content = """# Daily US Season-to-Date Snowfall Tracker & Climatology

An automated, interactive dashboard tracking continental US (CONUS) season-to-date snowfall accumulation compared to the historical climatological average (2008–2025) and individual past winter seasons.

## 🚀 Live Dashboard Features
The public site features an interactive interface powered by vanilla JavaScript and CSS-based dynamic viewport scaling:
- **Climatological Anomaly Map:** Compare the current 2026 season against the 18-year historical mean (2008-2025).
- **Yearly Selector Map:** Compare 2026 snowfall against any specific individual year from 2008 through 2025 using a dropdown selector.
- **Interactive Regional Zoom:** Both maps support dynamic zoom-panning for specific regions using dropdown controls. Visitors can instantly crop and magnify the maps to focus on any of the following regions:
  * **Northwest**
  * **North Central**
  * **Great Lakes**
  * **Northeast**
  * **Mid-Atlantic**
  * **Southeast**
  * **South-Central**
  * **Central**
  * **Southwest**
  * **West-Central**
  * **Continental US (Full)**

## 🛠️ Automated Pipeline
1. **GitHub Action Scheduled Trigger:** The pipeline runs automatically every day at 15:00 UTC (or manually via `workflow_dispatch`).
2. **Resilient Data Retrieval:** Python downloads the latest season-to-date NetCDF data from the NOAA NOHRSC server, with an automated 1-day fallback mechanism if NOAA's current daily dataset is not yet posted.
3. **Map Rendering:** The script computes snowfall anomalies in inches and utilizes Cartopy to generate high-resolution geospatial visualizations.
4. **Automated Commit & Push:** Updated map assets are committed directly back to the repository and instantly published to GitHub Pages.
"""

with open("README.md", "w") as f:
    f.write(readme_content)

print("README.md file successfully updated with regional zoom documentation!")
