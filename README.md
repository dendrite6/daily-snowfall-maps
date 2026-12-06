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
        img {
            max-width: 100%;
            height: auto;
            border-radius: 4px;
            margin-top: 15px;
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
    
    <!-- Primany Feature: Climatological Mean Comparison (Static) -->
    <div class="map-container">
        <h2>2026 vs. Climatological Mean (2008–2025)</h2>
        <p>This map displays the current season's departure from the historical 18-year average.</p>
        <img src="snowfall_anomaly_2026_vs_climo.png" alt="2026 vs Climatology Snowfall Anomaly Map">
    </div>

    <!-- Secondary Feature: Year-by-Year Comparison (Dynamic Dropdown Selector) -->
    <div class="map-container">
        <h2>Compare 2026 Snowfall to a Specific Year</h2>
        <div class="selector-box">
            <label for="year-select">Select a comparison year: </label>
            <select id="year-select" onchange="updateComparisonMap()">
                <!-- Defaulting to 2025 -->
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
        <img id="comparison-map-img" src="snowfall_diff_2026_vs_2025.png" alt="Yearly Snowfall Comparison Map">
    </div>

    <div class="footer">
        <p>Maps automatically generated daily from NOAA NOHRSC climate grids.</p>
    </div>

    <script>
        function updateComparisonMap() {
            const selectEl = document.getElementById('year-select');
            const imgEl = document.getElementById('comparison-map-img');
            const selectedYear = selectEl.value;
            
            // Updates the image path on select change
            imgEl.src = `snowfall_diff_2026_vs_${selectedYear}.png`;
            imgEl.alt = `2026 vs ${selectedYear} Snowfall Comparison Map`;
        }
    </script>
</body>
</html>
"""

with open("index.html", "w") as f:
    f.write(html_content)

print("Interactive dashboard webpage generated!")
