<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>CONUS Snowfall Tracker</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            line-height: 1.6;
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
            background-color: #0f172a;
            color: #f1f5f9;
            position: relative;
            overflow-x: hidden;
        }
        .snow-overlay {
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            z-index: -1;
            pointer-events: none;
            overflow: hidden;
        }
        .snowflake {
            position: absolute;
            top: -10px;
            color: #ffffff;
            font-size: 1em;
            user-select: none;
            pointer-events: none;
            opacity: 0.8;
            animation: fall linear infinite;
        }
        @keyframes fall {
            0% {
                transform: translateY(0) rotate(0deg);
                opacity: 0;
            }
            10% {
                opacity: 0.6;
            }
            90% {
                opacity: 0.6;
            }
            100% {
                transform: translateY(105vh) rotate(360deg);
                opacity: 0;
            }
        }
        h1 {
            text-align: center;
            color: #f8fafc;
            margin-top: 20px;
            margin-bottom: 16px;
            font-size: 2.2rem;
            font-weight: 800;
            text-shadow: 1px 1px 3px rgba(0,0,0,0.5);
        }
        .drought-banner {
            background: linear-gradient(90deg, #991b1b 0%, #dc2626 50%, #991b1b 100%);
            color: #ffffff;
            border: 1px solid #fca5a5;
            border-radius: 6px;
            padding: 12px 20px;
            margin: 0 auto 8px auto;
            max-width: 1000px;
            text-align: center;
            font-size: 1.08rem;
            font-weight: 700;
            letter-spacing: 0.2px;
            box-shadow: 0 6px 14px rgba(153, 27, 27, 0.45);
            position: relative;
            z-index: 1;
        }
        .last-updated {
            font-style: italic;
            color: #cbd5e1;
            font-size: 0.9rem;
            text-align: center;
            margin: 0 auto 28px auto;
            position: relative;
            z-index: 1;
        }
        .map-container {
            background-color: #ffffff;
            border-radius: 8px;
            box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.3), 0 4px 6px -2px rgba(0, 0, 0, 0.2);
            margin-bottom: 40px;
            padding: 25px;
            text-align: center;
            color: #1e293b;
            position: relative;
            z-index: 1;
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
            position: relative;
            z-index: 1;
        }
    </style>
</head>
<body>
    <div class="snow-overlay" id="snow-overlay"></div>

    <h1>CONUS Seasonal Snowfall Tracker</h1>

    <div class="drought-banner" id="drought-banner">
        Snowfall Drought Update: <span id="record-low-pct">14.7%</span> of CONUS with Record Low Snowfall-to-Date — Top metro areas in record low: Denver, Milwaukee, Rochester</div>
    <p class="last-updated" id="update-timestamp">Website Last Updated: Loading...</p>

    <!-- SECTION 1: Season-to-Date -->
    <div class="map-container">
        <h2>Season-to-Date</h2>
        <p id="climo-description">This map displays 2026/2027 season-to-date snowfall as a percentage of the 2008/2009–2025/2026 average.</p>

        <div class="selector-box">
            <div>
                <label for="climo-metric-select">Select map: </label>
                <select id="climo-metric-select" onchange="updateClimoMap()">
                    <option value="percent" selected>Percent of Normal</option>
                    <option value="departure">Snowfall Departure</option>
                    <option value="percentile">Snowfall Percentile</option>
                    <option value="season_26_27">2026/2027 snowfall</option>
                    <option value="climo_mean">Climatological Mean</option>
                    <option value="cumulative_volume">Cumulative Snowfall Volume Tracker</option>
                </select>
            </div>

            <div>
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
        </div>

        <div class="map-viewport">
            <img id="anomaly-img" src="snowfall_pct_of_normal_2026.png" alt="2026/2027 Season-to-Date Percent of Normal Snowfall Map">
        </div>
    </div>

    <!-- SECTION 2: SNOWFALL RECORDS & SELECT-STATION FIRST-SNOW TIMING -->
    <div class="map-container">
        <h2>2026/2027 Snowfall Records &amp; Select-Station First-Snow Timing</h2>
        <p id="records-description">Highlights CONUS grid cells tracking at absolute record-high (green) or record-low (red) accumulation levels compared to the 2008/2009–2025/2026 range (note: the station first-snow views only include select stations, not all stations or full CONUS coverage).</p>

        <div class="selector-box">
            <div>
                <label for="records-metric-select">Select map: </label>
                <select id="records-metric-select" onchange="updateRecordsMap()">
                    <option value="conus_grid" selected>CONUS Grid Records</option>
                    <option value="record_high_departure">Record High Departure</option>
                    <option value="record_low_departure">Record Low Departure</option>
                    <option value="station_measurable">Select Stations Only: Latest Measurable Snow</option>
                    <option value="station_1inch">Select Stations Only: Latest 1" Snow</option>
                </select>
            </div>

            <div>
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
        </div>

        <div class="map-viewport">
            <img id="records-img" src="snowfall_historical_records_conus.png" alt="2026/2027 Strict Snowfall Records">
        </div>
    </div>

    <!-- SECTION 3: COMPARE 2026/2027 SEASON TO FULL SEASON AVERAGE -->
    <div class="map-container">
        <h2>Compare 2026/2027 Season to Full Season Average</h2>
        <p id="full-season-description">This map shows current 2026/2027 season-to-date snowfall as a percentage of the full-season (Sept 30 – June 1) 2008/2009–2025/2026 average.</p>

        <div class="selector-box">
            <div>
                <label for="full-season-select">Select map: </label>
                <select id="full-season-select" onchange="updateFullSeasonMap()">
                    <option value="pct_full_normal" selected>% of Full-Season Normal</option>
                    <option value="climo_full_season">Full-Season Climatological Mean</option>
                </select>
            </div>

            <div>
                <label for="zoom-full-season">Regional Zoom: </label>
                <select id="zoom-full-season" onchange="applyZoom('full-season-img', this.value)">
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
            <img id="full-season-img" src="snowfall_pct_of_full_season_normal.png" alt="2026/2027 Season-to-Date Percent of Full-Season Normal Snowfall Map">
        </div>
    </div>

    <!-- SECTION 4: Season-by-Season Comparison -->
    <div class="map-container">
        <h2>Compare 2026/2027 Snowfall to a Specific Season</h2>

        <div class="selector-box">
            <div>
                <label for="year-select">Select season: </label>
                <select id="year-select" onchange="updateComparisonMap()">
                    <option value="2025" selected>2025/2026</option>
                    <option value="2024">2024/2025</option>
                    <option value="2023">2023/2024</option>
                    <option value="2022">2022/2023</option>
                    <option value="2021">2021/2022</option>
                    <option value="2020">2020/2021</option>
                    <option value="2019">2019/2020</option>
                    <option value="2018">2018/2019</option>
                    <option value="2017">2017/2018</option>
                    <option value="2016">2016/2017</option>
                    <option value="2015">2015/2016</option>
                    <option value="2014">2014/2015</option>
                    <option value="2013">2013/2014</option>
                    <option value="2012">2012/2013</option>
                    <option value="2011">2011/2012</option>
                    <option value="2010">2010/2011</option>
                    <option value="2009">2009/2010</option>
                    <option value="2008">2008/2009</option>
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
            <img id="comparison-map-img" src="snowfall_diff_2026_vs_2025.png" alt="Seasonal Snowfall Comparison Map">
        </div>
    </div>

    <div class="footer">
        <p>Maps automatically generated daily around 16Z from NOAA NOHRSC climate grids and select RCC ACIS station records (dynamic Jul 1 POR benchmark).</p>
    </div>

    <script>
        const SEASON_START_YEAR = 2026;
        const CLIMO_START_YEAR = 2008;
        const CLIMO_END_YEAR = 2025;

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

        const seasonLabels = {
            '2025': '2025/2026',
            '2024': '2024/2025',
            '2023': '2023/2024',
            '2022': '2022/2023',
            '2021': '2021/2022',
            '2020': '2020/2021',
            '2019': '2019/2020',
            '2018': '2018/2019',
            '2017': '2017/2018',
            '2016': '2016/2017',
            '2015': '2015/2016',
            '2014': '2014/2015',
            '2013': '2013/2014',
            '2012': '2012/2013',
            '2011': '2011/2012',
            '2010': '2010/2011',
            '2009': '2009/2010',
            '2008': '2008/2009'
        };

        const climoMapConfig = {
            'percent': {
                src: `snowfall_pct_of_normal_${SEASON_START_YEAR}.png`,
                alt: '2026/2027 Season-to-Date Percent of Normal Snowfall Map',
                desc: "This map displays 2026/2027 season-to-date snowfall as a percentage of the 2008/2009–2025/2026 average."
            },
            'departure': {
                src: `snowfall_anomaly_${SEASON_START_YEAR}_vs_climo.png`,
                alt: '2026/2027 vs Climatology Snowfall Departure Map',
                desc: "This map displays the 2026/2027 season's departure (in inches) from the 2008/2009–2025/2026 average."
            },
            'percentile': {
                src: `snowfall_percentile_${SEASON_START_YEAR}.png`,
                alt: '2026/2027 Season-to-Date Snowfall Percentile Map',
                desc: "This map ranks 2026/2027 season-to-date snowfall by historical percentile relative to 2008/2009–2025/2026."
            },
            'season_26_27': {
                src: `snowfall_${SEASON_START_YEAR}_season_to_date.png`,
                alt: '2026/2027 Season-to-Date Total Snowfall Map',
                desc: "This map displays total accumulated snowfall since September 30 for the 2026/2027 season."
            },
            'climo_mean': {
                src: `snowfall_climo_mean_${CLIMO_START_YEAR}_${CLIMO_END_YEAR}.png`,
                alt: '2008/2009–2025/2026 Climatological Mean Season-to-Date Snowfall Map',
                desc: "This map displays average accumulated snowfall since September 30 across the 2008/2009–2025/2026 historical baseline."
            },
            'cumulative_volume': {
                src: 'snowfall_cumulative_tracker_full.png',
                alt: 'CONUS Full-Season Cumulative Snowfall Volume Tracker',
                desc: "This chart tracks combined CONUS snowfall volume across the full September 30 – June 1 season against the 2008/2009–2025/2026 historical range and mean."
            }
        };

        const recordsMapConfig = {
            'conus_grid': {
                src: 'snowfall_historical_records_conus.png',
                alt: '2026/2027 Strict Snowfall Records',
                desc: "Highlights CONUS grid cells tracking at absolute record-high (green) or record-low (red) accumulation levels compared to the 2008/2009–2025/2026 range (note: the station first-snow views only include select stations, not all stations or full CONUS coverage)."
            },
            'record_high_departure': {
                src: 'snowfall_record_high_departure_conus.png',
                alt: '2026/2027 Season-to-Date Snowfall Record-High Departure Map',
                desc: "Displays 2026/2027 season-to-date snowfall departure (in inches) above the 2008/2009–2025/2026 climatological maximum only where record-high grid cells exist."
            },
            'record_low_departure': {
                src: 'snowfall_record_low_departure_conus.png',
                alt: '2026/2027 Season-to-Date Snowfall Record-Low Departure Map',
                desc: "Displays 2026/2027 season-to-date snowfall departure (in inches) below the 2008/2009–2025/2026 climatological minimum only where record-low grid cells exist."
            },
            'station_measurable': {
                src: 'latest_measurable_snow_tracker.png',
                alt: '2026/2027 Select Stations Only: Latest First Measurable Snow Tracker',
                desc: "Select stations only (not all stations): tracks chosen ACIS stations using a dynamic July 1 POR benchmark for latest first measurable snowfall (>= 0.1\") records, past-record no-snow status, and 7-day record windows."
            },
            'station_1inch': {
                src: 'latest_1inch_snow_tracker.png',
                alt: '2026/2027 Select Stations Only: Latest First 1-Inch Snow Tracker',
                desc: "Select stations only (not all stations): tracks chosen ACIS stations using a dynamic July 1 POR benchmark for latest first 1-inch (>= 1.0\") snowfall records, past-record no-snow status, and 7-day record windows."
            }
        };

        const fullSeasonMapConfig = {
            'pct_full_normal': {
                src: 'snowfall_pct_of_full_season_normal.png',
                alt: '2026/2027 Season-to-Date Percent of Full-Season Normal Snowfall Map',
                desc: "This map shows current 2026/2027 season-to-date snowfall as a percentage of the full-season (Sept 30 – June 1) 2008/2009–2025/2026 average."
            },
            'climo_full_season': {
                src: 'snowfall_climo_mean_full_season.png',
                alt: '2008/2009–2025/2026 Full-Season Climatological Mean Snowfall Map',
                desc: "This map displays average full-season snowfall (September 30 – June 1) across the 2008/2009–2025/2026 historical baseline."
            }
        };

        function withCacheBust(url) {
            const sep = url.includes('?') ? '&' : '?';
            return `${url}${sep}v=${Date.now()}`;
        }

        function applyZoom(imgId, regionKey) {
            const img = document.getElementById(imgId);
            if (img && zoomTransforms[regionKey]) {
                img.style.transform = zoomTransforms[regionKey];
            }
        }

        function updateClimoMap() {
            const metric = document.getElementById('climo-metric-select').value;
            const imgEl = document.getElementById('anomaly-img');
            const descEl = document.getElementById('climo-description');
            const config = climoMapConfig[metric];

            if (config) {
                imgEl.src = withCacheBust(config.src);
                imgEl.alt = config.alt;
                descEl.innerText = config.desc;
            }
        }

        function updateRecordsMap() {
            const metric = document.getElementById('records-metric-select').value;
            const imgEl = document.getElementById('records-img');
            const descEl = document.getElementById('records-description');
            const config = recordsMapConfig[metric];

            if (config) {
                imgEl.src = withCacheBust(config.src);
                imgEl.alt = config.alt;
                descEl.innerText = config.desc;
            }
        }

        function updateFullSeasonMap() {
            const view = document.getElementById('full-season-select').value;
            const imgEl = document.getElementById('full-season-img');
            const descEl = document.getElementById('full-season-description');
            const config = fullSeasonMapConfig[view];

            if (config) {
                imgEl.src = withCacheBust(config.src);
                imgEl.alt = config.alt;
                descEl.innerText = config.desc;
            }
        }

        function updateComparisonMap() {
            const selectEl = document.getElementById('year-select');
            const imgEl = document.getElementById('comparison-map-img');
            const selectedYear = selectEl.value;
            const label = seasonLabels[selectedYear] || selectedYear;

            imgEl.src = withCacheBust(`snowfall_diff_${SEASON_START_YEAR}_vs_${selectedYear}.png`);
            imgEl.alt = `2026/2027 vs ${label} Snowfall Comparison Map`;
        }

        function syncInitialAssets() {
            updateClimoMap();
            updateRecordsMap();
            updateFullSeasonMap();
            updateComparisonMap();
        }

        function createSnowflakes() {
            const overlay = document.getElementById('snow-overlay');
            const flakeSymbols = ['❄', '❅', '❆', '•'];
            const numFlakes = 45;

            for (let i = 0; i < numFlakes; i++) {
                const flake = document.createElement('div');
                flake.className = 'snowflake';
                flake.innerText = flakeSymbols[Math.floor(Math.random() * flakeSymbols.length)];

                flake.style.left = `${Math.random() * 100}vw`;
                flake.style.fontSize = `${0.6 + Math.random() * 1.2}em`;
                flake.style.animationDuration = `${5 + Math.random() * 12}s`;
                flake.style.animationDelay = `${Math.random() * -15}s`;

                overlay.appendChild(flake);
            }
        }
        createSnowflakes();

        function setLastUpdated() {
            const timestampEl = document.getElementById('update-timestamp');
            if (document.lastModified) {
                const options = { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short' };
                const lastModifiedDate = new Date(document.lastModified);
                if (!isNaN(lastModifiedDate.getTime())) {
                    timestampEl.innerText = "Website Last Updated: " + lastModifiedDate.toLocaleDateString('en-US', options);
                } else {
                    timestampEl.innerText = "Website Last Updated: " + new Date().toLocaleDateString('en-US', options);
                }
            } else {
                timestampEl.innerText = "Website Last Updated: Just now";
            }
        }
        syncInitialAssets();
        setLastUpdated();
    </script>
</body>
</html>
