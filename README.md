<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Season-to-Date U.S. Snowfall Anomalies and Records Tracker</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            line-height: 1.6;
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
            background-color: #0f172a; /* Sleek Slate Dark Theme */
            color: #f1f5f9;
        }
        h1 {
            text-align: center;
            color: #f8fafc;
            margin-top: 20px;
            margin-bottom: 30px;
            font-size: 2.2rem;
            font-weight: 800;
            text-shadow: 1px 1px 3px rgba(0,0,0,0.5);
        }
        .map-container {
            background-color: #ffffff;
            border-radius: 8px;
            box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.3), 0 4px 6px -2px rgba(0, 0, 0, 0.2);
            margin-bottom: 40px;
            padding: 25px;
            text-align: center;
            color: #1e293b;
        }
        .map-container h2 {
            color: #0f172a;
            margin-top: 0;
        }
        .selector-box {
            margin-bottom: 20px;
            font-size: 1.1rem;
            display: flex;
            justify-content: center;
            gap: 20px;
            flex-wrap: wrap;
            align-items: center;
        }
        select {
            padding: 8px 12px;
            font-size: 1rem;
            border-radius: 4px;
            border: 1px solid #cbd5e1;
            background-color: #fff;
            cursor: pointer;
            font-weight: bold;
            color: #0f172a;
        }
        .map-viewport {
            overflow: hidden;
            position: relative;
            width: 100%;
            max-width: 1000px;
            margin: 15px auto 0 auto;
            border: 1px solid #e2e8f0;
            border-radius: 4px;
            background: #dce9f5;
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
            color: #94a3b8;
        }
    </style>
</head>
<body>
    <!-- Page starts directly with the requested Unified Page Heading -->
    <h1>Season-to-Date U.S. Snowfall Anomalies and Records Tracker</h1>

    <!-- MAP 1: 2026 vs Climatological Mean -->
    <div class="map-container">
        <h2>2026 vs. Climatological Mean (2008–2025)</h2>
        <p>This map displays the current season's departure from the historical 18-year average.</p>

        <div class="selector-box">
            <label for="zoom-anomaly">Regional Zoom: </label>
            <select id="zoom-anomaly" onchange="applyZoom('anomaly-img', this.value)">
                <option value="conus">Continental US (Full)</option>
                <option value="nw">Northwest</option>
                <option value="nc">North Central</option>
                <option value="gl">Great Lakes</option>
                <option value="ne">Northeast</option>
                <option value="ma">Mid-Atlantic</option>
                <option value="se">Southeast</option>
                <option value="sc">South-Central</option>
                <option value="c">Central</option>
                <option value="sw">Southwest</option>
                <option value="wc">West-Central</option>
            </select>
        </div>

        <div class="map-viewport">
            <img id="anomaly-img" src="snowfall_anomaly_2026_vs_climo.png" alt="2026 vs Climatology Snowfall Anomaly Map">
        </div>
    </div>

    <!-- MAP 2: STRICT SNOWFALL RECORDS MAP -->
    <div class="map-container">
        <h2>2026 Season-to-Date Strict Snowfall Records</h2>
        <p>Highlights grid cells tracking at absolute record-high (green) or record-low (red) accumulation levels compared to the 2008–2025 range.</p>

        <div class="selector-box">
            <label for="zoom-records">Regional Zoom: </label>
            <select id="zoom-records" onchange="applyZoom('records-img', this.value)">
                <option value="conus">Continental US (Full)</option>
                <option value="nw">Northwest</option>
                <option value="nc">North Central</option>
                <option value="gl">Great Lakes</option>
                <option value="ne">Northeast</option>
                <option value="ma">Mid-Atlantic</option>
                <option value="se">Southeast</option>
                <option value="sc">South-Central</option>
                <option value="c">Central</option>
                <option value="sw">Southwest</option>
                <option value="wc">West-Central</option>
            </select>
        </div>

        <div class="map-viewport">
            <img id="records-img" src="snowfall_historical_records_conus.png" alt="2026 Strict Snowfall Records">
        </div>
    </div>

    <!-- MAP 3: Year-by-Year Comparison -->
    <div class="map-container">
        <h2>Compare 2026 Snowfall to a Specific Year</h2>
        <p>Compare the current 2026 season directly with any single individual year.</p>

        <div class="selector-box">
            <div>
                <label for="year-select">Select year: </label>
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
                <label for="zoom-comparison">Regional Zoom: </label>
                <select id="zoom-comparison" onchange="applyZoom('comparison-map-img', this.value)">
                    <option value="conus">Continental US (Full)</option>
                    <option value="nw">Northwest</option>
                    <option value="nc">North Central</option>
                    <option value="gl">Great Lakes</option>
                    <option value="ne">Northeast</option>
                    <option value="ma">Mid-Atlantic</option>
                    <option value="se">Southeast</option>
                    <option value="sc">South-Central</option>
                    <option value="c">Central</option>
                    <option value="sw">Southwest</option>
                    <option value="wc">West-Central</option>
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
        const zoomTransforms = { 
            'conus': 'scale(1) translate(0%, 0%)',
            'nw':    'scale(2.2) translate(22%, 18%)',
            'nc':    'scale(2.2) translate(3%, 18%)',
            'gl':    'scale(2.3) translate(-14%, 18%)',
            'ne':    'scale(2.4) translate(-30%, 15%)',
            'ma':    'scale(2.4) translate(-25%, 2%)',
            'se':    'scale(2.2) translate(-16%, -15%)',
            'sc':    'scale(2.2) translate(1%, -13%)',
            'c':     'scale(2.2) translate(-3%, 2%)',
            'sw':    'scale(2.2) translate(22%, -10%)',
            'wc':    'scale(2.2) translate(20%, 5%)'
        };

        function applyZoom(imgId, regionKey) {
            const img = document.getElementById(imgId);
            if (img && zoomTransforms[regionKey]) {
                img.style.transform = zoomTransforms[regionKey];
            }
        }

        function updateComparisonMap() {
            const selectEl = document.getElementById('year-select');
            const imgEl = document.getElementById('comparison-map-img');
            const selectedYear = selectEl.value;

            imgEl.src = `snowfall_diff_2026_vs_${selectedYear}.png`;
            imgEl.alt = `2026 vs ${selectedYear} Snowfall Comparison Map`;
        }
    </script>
</body>
</html>
