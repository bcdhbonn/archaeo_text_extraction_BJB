        // =====================================================================
        // 4-TIER PRECISION-AWARE ARCHAEOLOGICAL GIS ENGINE (BJB & CVA)
        // =====================================================================

        let leafletMapInstance = null;
        let leafletMarkersLayer = null;
        let leafletUncertaintyLayer = null;
        let candidateNominatimMarker = null;
        let isBatchGeorefRunning = false;

        // Curated CVA Ancient Mediterranean Gazetteer with Pleiades URIs
        const CVA_GAZETTEER_DATA = {
            'argos, heraion': { place: 'Argos, Heraion', lat: 37.6914, lon: 22.7753, uncertainty_m: 400, pleiades: 'https://pleiades.stoa.org/places/570107' },
            'heraion': { place: 'Argos, Heraion', lat: 37.6914, lon: 22.7753, uncertainty_m: 400, pleiades: 'https://pleiades.stoa.org/places/570107' },
            'argos': { place: 'Argos', lat: 37.6333, lon: 22.7333, uncertainty_m: 1500, pleiades: 'https://pleiades.stoa.org/places/570106' },
            'tiryns': { place: 'Tiryns', lat: 37.5994, lon: 22.7997, uncertainty_m: 500, pleiades: 'https://pleiades.stoa.org/places/570745' },
            'mykene': { place: 'Mykene', lat: 37.7308, lon: 22.7561, uncertainty_m: 600, pleiades: 'https://pleiades.stoa.org/places/570491' },
            'athen, dipylon': { place: 'Athen, Dipylon / Kerameikos', lat: 37.9784, lon: 23.7185, uncertainty_m: 350, pleiades: 'https://pleiades.stoa.org/places/579885' },
            'dipylon': { place: 'Athen, Dipylon / Kerameikos', lat: 37.9784, lon: 23.7185, uncertainty_m: 350, pleiades: 'https://pleiades.stoa.org/places/579885' },
            'kerameikos': { place: 'Athen, Kerameikos', lat: 37.9784, lon: 23.7185, uncertainty_m: 350, pleiades: 'https://pleiades.stoa.org/places/579885' },
            'athen': { place: 'Athen', lat: 37.9755, lon: 23.7275, uncertainty_m: 2500, pleiades: 'https://pleiades.stoa.org/places/579885' },
            'attika': { place: 'Attika (Region)', lat: 38.0167, lon: 23.8167, uncertainty_m: 18000, pleiades: 'https://pleiades.stoa.org/places/579888' },
            'eleusis': { place: 'Eleusis', lat: 38.0411, lon: 23.5375, uncertainty_m: 800, pleiades: 'https://pleiades.stoa.org/places/579920' },
            'korinth': { place: 'Korinth', lat: 37.9061, lon: 22.8803, uncertainty_m: 1500, pleiades: 'https://pleiades.stoa.org/places/570182' },
            'böotien': { place: 'Böotien (Region)', lat: 38.3667, lon: 23.1000, uncertainty_m: 20000, pleiades: 'https://pleiades.stoa.org/places/540688' },
            'theben': { place: 'Theben', lat: 38.3208, lon: 23.3189, uncertainty_m: 1500, pleiades: 'https://pleiades.stoa.org/places/541138' },
            'tanagra': { place: 'Tanagra', lat: 38.3089, lon: 23.5358, uncertainty_m: 1200, pleiades: 'https://pleiades.stoa.org/places/541131' },
            'eretria': { place: 'Eretria', lat: 38.3931, lon: 23.7942, uncertainty_m: 1000, pleiades: 'https://pleiades.stoa.org/places/540775' },
            'olympia': { place: 'Olympia', lat: 37.6386, lon: 21.6300, uncertainty_m: 500, pleiades: 'https://pleiades.stoa.org/places/570531' },
            'delphi': { place: 'Delphi', lat: 38.4824, lon: 22.5010, uncertainty_m: 500, pleiades: 'https://pleiades.stoa.org/places/540726' },
            'sparta': { place: 'Sparta', lat: 37.0745, lon: 22.4303, uncertainty_m: 1500, pleiades: 'https://pleiades.stoa.org/places/570685' },
            'ägina': { place: 'Ägina', lat: 37.7467, lon: 23.4275, uncertainty_m: 3500, pleiades: 'https://pleiades.stoa.org/places/579844' },
            'samos': { place: 'Samos', lat: 37.6900, lon: 26.9422, uncertainty_m: 5000, pleiades: 'https://pleiades.stoa.org/places/599925' },
            'rhodos': { place: 'Rhodos', lat: 36.4341, lon: 28.2176, uncertainty_m: 10000, pleiades: 'https://pleiades.stoa.org/places/589993' },
            'kreta': { place: 'Kreta', lat: 35.2401, lon: 24.8093, uncertainty_m: 30000, pleiades: 'https://pleiades.stoa.org/places/589748' },
            'knossos': { place: 'Knossos', lat: 35.2979, lon: 25.1632, uncertainty_m: 600, pleiades: 'https://pleiades.stoa.org/places/589872' },
            'delos': { place: 'Delos', lat: 37.3964, lon: 25.2683, uncertainty_m: 800, pleiades: 'https://pleiades.stoa.org/places/599588' },
            'melos': { place: 'Melos', lat: 36.7375, lon: 24.4222, uncertainty_m: 4000, pleiades: 'https://pleiades.stoa.org/places/570472' },
            'thera': { place: 'Thera', lat: 36.3636, lon: 25.4783, uncertainty_m: 2000, pleiades: 'https://pleiades.stoa.org/places/599974' },
            'milet': { place: 'Milet', lat: 37.5308, lon: 27.2783, uncertainty_m: 1000, pleiades: 'https://pleiades.stoa.org/places/599799' },
            'vulci': { place: 'Vulci', lat: 42.4186, lon: 11.6317, uncertainty_m: 1200, pleiades: 'https://pleiades.stoa.org/places/413393' },
            'cerveteri': { place: 'Cerveteri (Caere)', lat: 42.0003, lon: 12.0994, uncertainty_m: 1200, pleiades: 'https://pleiades.stoa.org/places/422859' },
            'tarquinia': { place: 'Tarquinia', lat: 42.2533, lon: 11.7586, uncertainty_m: 1200, pleiades: 'https://pleiades.stoa.org/places/413332' },
            'tarent': { place: 'Tarent (Taras)', lat: 40.4762, lon: 17.2298, uncertainty_m: 2000, pleiades: 'https://pleiades.stoa.org/places/442810' }
        };

        // --- TIER 0 MATH: Gauß-Krüger (DHDN Zone 2/3) -> WGS84 ---
        function gaussKruegerToWgs84(rechts, hoch) {
            const zone = Math.floor(rechts / 1000000);
            if (zone < 2 || zone > 5) return null;
            const lon0 = zone * 3.0;
            const y = rechts - zone * 1000000 - 500000;
            const x = hoch;

            // Bessel 1841 ellipsoid
            const a = 6377397.155;
            const f = 1 / 299.1528128;
            const b = a * (1 - f);
            const e2 = (a * a - b * b) / (a * a);
            const ep2 = (a * a - b * b) / (b * b);

            const n = (a - b) / (a + b);
            const alpha = ((a + b) / 2) * (1 + (n * n) / 4 + Math.pow(n, 4) / 64);
            const beta = (-3 * n) / 2 + (9 * Math.pow(n, 3)) / 16;
            const gamma = (15 * n * n) / 16 - (15 * Math.pow(n, 4)) / 32;
            const delta = (-35 * Math.pow(n, 3)) / 48;

            const sigma = x / alpha;
            const phiF = sigma - beta * Math.sin(2 * sigma) - gamma * Math.sin(4 * sigma) - delta * Math.sin(6 * sigma);

            const cosP = Math.cos(phiF);
            const tanP = Math.tan(phiF);
            const t2 = tanP * tanP;
            const eta2 = ep2 * cosP * cosP;
            const N = a / Math.sqrt(1 - e2 * Math.sin(phiF) * Math.sin(phiF));

            const phiB = phiF
                - (tanP * (1 + eta2) / (2 * N * N)) * y * y
                + (tanP * (5 + 3 * t2 + 6 * eta2 - 6 * t2 * eta2) / (24 * Math.pow(N, 4))) * Math.pow(y, 4);
            const lamB = (lon0 * Math.PI) / 180
                + y / (N * cosP)
                - ((1 + 2 * t2 + eta2) / (6 * Math.pow(N, 3) * cosP)) * Math.pow(y, 3);

            // Bessel -> Cartesian -> 7-param Helmert (DHDN -> WGS84) -> WGS84 geodetic
            const sinPhi = Math.sin(phiB), cosPhi = Math.cos(phiB);
            const sinLam = Math.sin(lamB), cosLam = Math.cos(lamB);
            const v = a / Math.sqrt(1 - e2 * sinPhi * sinPhi);
            const Xb = v * cosPhi * cosLam;
            const Yb = v * cosPhi * sinLam;
            const Zb = v * (1 - e2) * sinPhi;

            const dx = 598.1, dy = 73.7, dz = 418.2;
            const rx = (0.202 / 3600) * Math.PI / 180;
            const ry = (0.045 / 3600) * Math.PI / 180;
            const rz = (-2.455 / 3600) * Math.PI / 180;
            const s = 1 + 6.7e-6;

            const Xw = dx + s * (Xb + rz * Yb - ry * Zb);
            const Yw = dy + s * (-rz * Xb + Yb + rx * Zb);
            const Zw = dz + s * (ry * Xb - rx * Yb + Zb);

            const aw = 6378137.0, fw = 1 / 298.257223563;
            const e2w = 2 * fw - fw * fw;
            const p = Math.sqrt(Xw * Xw + Yw * Yw);
            let lat = Math.atan2(Zw, p * (1 - e2w));
            for (let i = 0; i < 5; i++) {
                const nw = aw / Math.sqrt(1 - e2w * Math.sin(lat) * Math.sin(lat));
                lat = Math.atan2(Zw + e2w * nw * Math.sin(lat), p);
            }
            const lon = Math.atan2(Yw, Xw);
            return {
                lat: Number((lat * 180 / Math.PI).toFixed(6)),
                lon: Number((lon * 180 / Math.PI).toFixed(6))
            };
        }

        // --- TIER 0 MATH: German TK25 Sheet Number (e.g. TK 5106) -> Center + Bounds ---
        function tk25ToWgs84(tkCode) {
            const num = parseInt(String(tkCode).replace(/\D/g, ''), 10);
            if (isNaN(num) || num < 1001 || num > 8657) return null;
            const row = Math.floor(num / 100);
            const col = num % 100;
            if (row < 10 || row > 86 || col < 1 || col > 57) return null;
            const north = 56.0 - row * 0.1;
            const south = north - 0.1;
            const west = 5.8333333333 + (col - 1) / 6.0;
            const east = west + 1.0 / 6.0;
            return {
                lat: Number(((north + south) / 2).toFixed(6)),
                lon: Number(((west + east) / 2).toFixed(6)),
                bounds: [[south, west], [north, east]],
                uncertainty_m: 5500,
                tk: String(num)
            };
        }

        // --- WGS84 -> ETRS89 / UTM Zone 32N (for QGIS Rhineland export attributes) ---
        function wgs84ToUtm32(lat, lon) {
            const a = 6378137.0, f = 1 / 298.257223563;
            const k0 = 0.9996;
            const e2 = 2 * f - f * f;
            const ep2 = e2 / (1 - e2);
            const phi = lat * Math.PI / 180;
            const lam = lon * Math.PI / 180;
            const lam0 = 9.0 * Math.PI / 180;
            const N = a / Math.sqrt(1 - e2 * Math.sin(phi) * Math.sin(phi));
            const T = Math.tan(phi) * Math.tan(phi);
            const C = ep2 * Math.cos(phi) * Math.cos(phi);
            const A = Math.cos(phi) * (lam - lam0);
            const M = a * (
                (1 - e2 / 4 - 3 * e2 * e2 / 64 - 5 * Math.pow(e2, 3) / 256) * phi
                - (3 * e2 / 8 + 3 * e2 * e2 / 32 + 45 * Math.pow(e2, 3) / 1024) * Math.sin(2 * phi)
                + (15 * e2 * e2 / 256 + 45 * Math.pow(e2, 3) / 1024) * Math.sin(4 * phi)
                - (35 * Math.pow(e2, 3) / 3072) * Math.sin(6 * phi)
            );
            const easting = k0 * N * (A + (1 - T + C) * Math.pow(A, 3) / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * Math.pow(A, 5) / 120) + 500000;
            const northing = k0 * (M + N * Math.tan(phi) * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * Math.pow(A, 4) / 24 + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * Math.pow(A, 6) / 720));
            return { e: Math.round(easting), n: Math.round(northing) };
        }

        // --- Parse direct GK / TK25 coordinates from row text ---
        function extractDirectCoordsFromText(text) {
            if (!text) return null;
            // 1. Gauß-Krüger: e.g. "r 25 43 120, h 56 32 450" or "R 254312, H 563245"
            const gkRe = /\b[rR]\.?\s*(\d{2})\s*(\d{2})\s*(\d{2,3})\s*[,;/\s]+\s*[hH]\.?\s*(\d{2})\s*(\d{2})\s*(\d{2,3})\b/;
            const mGk = text.match(gkRe);
            if (mGk) {
                let rStr = mGk[1] + mGk[2] + mGk[3];
                let hStr = mGk[4] + mGk[5] + mGk[6];
                if (rStr.length === 6) rStr += '0';
                if (hStr.length === 6) hStr += '0';
                const conv = gaussKruegerToWgs84(parseInt(rStr, 10), parseInt(hStr, 10));
                if (conv && conv.lat >= 47 && conv.lat <= 55.5 && conv.lon >= 5.5 && conv.lon <= 15.5) {
                    return {
                        lat: conv.lat,
                        lon: conv.lon,
                        tier: 0,
                        uncertainty_m: 50,
                        coord_source: `Gauß-Krüger (R ${rStr}, H ${hStr})`,
                        tierDesc: `Tier 0 (GK R ${rStr} / H ${hStr})`
                    };
                }
            }
            // 2. TK25 sheet number: e.g. "TK 5106", "TK25 5208", or "Mtbl. 4605"
            const tkRe = /\b(?:TK(?:\s*25)?|Mtbl\.?|Messtischblatt)\s*(\d{4})\b/i;
            const mTk = text.match(tkRe);
            if (mTk) {
                const tk = tk25ToWgs84(mTk[1]);
                if (tk) {
                    return {
                        lat: tk.lat,
                        lon: tk.lon,
                        bounds: tk.bounds,
                        tier: 0,
                        uncertainty_m: tk.uncertainty_m,
                        coord_source: `TK25 Blatt ${tk.tk}`,
                        tierDesc: `Tier 0 (TK25 ${tk.tk}, ±5,5 km)`
                    };
                }
            }
            return null;
        }

        // --- Profile-aware Tier 0 & Tier 1 Resolution ---
        function resolveRowCoordinatesOffline(row) {
            const isCva = (typeof currentExtractionProfile !== 'undefined' && currentExtractionProfile === 'cva') || Boolean(row.cva);
            const combined = `${row.massnahme || ''} ${row.ort || ''} ${row.kreis || ''}`;

            // Tier 0: Direct GK / TK25 coordinates in BJB text
            if (!isCva) {
                const direct = extractDirectCoordsFromText(combined);
                if (direct) return direct;
            }

            // Tier 1 (CVA): Ancient Mediterranean Gazetteer + Art Market Provenance check
            if (isCva) {
                const rawOrt = (row.ort || '').toLowerCase();
                const isArtMarket = /kunsthandel|erworben|sammlung|auktion/i.test(rawOrt);
                // Longest key match first so "argos, heraion" beats "argos"
                const keys = Object.keys(CVA_GAZETTEER_DATA).sort((a, b) => b.length - a.length);
                for (const k of keys) {
                    if (rawOrt.includes(k)) {
                        const hit = CVA_GAZETTEER_DATA[k];
                        return {
                            lat: hit.lat,
                            lon: hit.lon,
                            tier: 1,
                            uncertainty_m: isArtMarket ? Math.max(hit.uncertainty_m, 5000) : hit.uncertainty_m,
                            pleiades_uri: hit.pleiades,
                            provenance_type: isArtMarket ? 'art_market' : 'findspot',
                            coord_source: `CVA/Pleiades: ${hit.place}`,
                            tierDesc: isArtMarket
                                ? `Tier 1 (Kunsthandel: ${hit.place})`
                                : `Tier 1 (Pleiades: ${hit.place})`
                        };
                    }
                }
                return null;
            }

            // Tier 1 (BJB): Rheinland Gazetteer with Ortsteil splitting (e.g. "Erftstadt-Friesheim")
            if (row.ort && typeof GAZETTEER_DATA !== 'undefined') {
                const raw = row.ort.toLowerCase().trim();
                const normOrt = raw.replace(/^(bad|sankt|st\.)\s+/i, '');
                const parts = raw.split(/[\-–,\/]+/).map(s => s.trim()).filter(s => s.length >= 3);
                const candidates = [raw, normOrt, ...parts.slice().reverse()];
                for (const cand of candidates) {
                    const entry = GAZETTEER_DATA[cand];
                    if (entry && entry.lat && entry.lon) {
                        return {
                            lat: parseFloat(entry.lat),
                            lon: parseFloat(entry.lon),
                            tier: 1,
                            uncertainty_m: 1500,
                            provenance_type: 'findspot',
                            coord_source: `Gazetteer: ${entry.place}`,
                            tierDesc: `Tier 1 (Gazetteer: ${entry.place})`
                        };
                    }
                }
            }
            return null;
        }

        function initLeafletMap() {
            if (typeof L === 'undefined') {
                console.warn("Leaflet.js is not loaded.");
                return;
            }
            const mapContainer = document.getElementById('leafletMapContainer');
            if (!mapContainer) return;

            if (!leafletMapInstance) {
                leafletMapInstance = L.map('leafletMapContainer', {
                    center: [50.9375, 6.9603],
                    zoom: 9,
                    zoomControl: true
                });

                const baseTopo = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}', {
                    maxZoom: 19,
                    attribution: '© Esri, HERE, Garmin, USGS, NGA'
                });

                const baseOsmDe = L.tileLayer('https://tile.openstreetmap.de/{z}/{x}/{y}.png', {
                    maxZoom: 19,
                    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> Deutschland'
                });

                const baseSatellite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
                    maxZoom: 19,
                    attribution: '© Esri, Maxar, Earthstar Geographics'
                });

                // Official Geobasis NRW LiDAR WMS Layer (free, no key)
                const baseNrwLidar = L.tileLayer.wms('https://www.wms.nrw.de/geobasis/wms_nw_dgm-schummerung', {
                    layers: 'nw_dgm-schummerung_pan',
                    format: 'image/png',
                    transparent: false,
                    maxZoom: 19,
                    attribution: '© Geobasis NRW (DGM1 Schummerung / LiDAR)'
                });

                baseTopo.addTo(leafletMapInstance);

                const baseMaps = {
                    "🗺️ Topo-Karte (Relief)": baseTopo,
                    "⛰️ NRW LiDAR (DGM Schummerung)": baseNrwLidar,
                    "🇩🇪 OSM Deutschland": baseOsmDe,
                    "🛰️ Satellit (Luftbild)": baseSatellite
                };

                leafletUncertaintyLayer = L.layerGroup().addTo(leafletMapInstance);
                leafletMarkersLayer = (typeof L.markerClusterGroup === 'function')
                    ? L.markerClusterGroup({ maxClusterRadius: 35, spiderfyOnMaxZoom: true, showCoverageOnHover: false }).addTo(leafletMapInstance)
                    : L.layerGroup().addTo(leafletMapInstance);

                const overlayMaps = {
                    "📍 Fundstellen": leafletMarkersLayer,
                    "⭕ Unsicherheitsradien": leafletUncertaintyLayer
                };

                L.control.layers(baseMaps, overlayMaps, { position: 'topright' }).addTo(leafletMapInstance);
            }
        }

        function centerMapOnRhineland() {
            if (!leafletMapInstance) return;
            if (leafletMarkersLayer && leafletMarkersLayer.getLayers().length > 0) {
                const group = L.featureGroup(leafletMarkersLayer.getLayers());
                leafletMapInstance.fitBounds(group.getBounds().pad(0.15), { maxZoom: 13 });
            } else if (typeof currentExtractionProfile !== 'undefined' && currentExtractionProfile === 'cva') {
                leafletMapInstance.setView([38.0, 23.2], 7);
            } else {
                leafletMapInstance.setView([50.9375, 6.9603], 9);
            }
        }

        function createPinIcon(tier, labelText, provenanceType) {
            let bg = '#10b981';
            let symbol = '🟢';
            if (tier === 0) { bg = '#2563eb'; symbol = '🔵'; }
            else if (tier === 2) { bg = '#f59e0b'; symbol = '🟡'; }
            else if (tier === 3) { bg = '#ea580c'; symbol = '🟠'; }
            if (provenanceType === 'art_market') { bg = '#7c3aed'; symbol = '🏺'; }

            return L.divIcon({
                className: 'custom-gis-pin',
                html: `<div style="background:${bg}; width:24px; height:24px; border-radius:50%; border:2px solid #ffffff; box-shadow:0 2px 6px rgba(0,0,0,0.35); display:flex; align-items:center; justify-content:center; font-size:11px; cursor:pointer;" title="${escapeHtml(labelText)}">${symbol}</div>`,
                iconSize: [24, 24],
                iconAnchor: [12, 12],
                popupAnchor: [0, -14]
            });
        }

        function createPipelineRefIcon(labelText) {
            return L.divIcon({
                className: 'custom-gis-pin custom-gis-pin-ref',
                html: `<div style="background:#0284c7; width:22px; height:22px; border-radius:50%; border:2px solid #ffffff; box-shadow:0 2px 6px rgba(0,0,0,0.35); display:flex; align-items:center; justify-content:center; font-size:10px; cursor:pointer;" title="${escapeHtml(labelText)}">🏛️</div>`,
                iconSize: [22, 22],
                iconAnchor: [11, 11],
                popupAnchor: [0, -12]
            });
        }

        function adoptPipelineRefAsMeasure(ort, kreis, massnahme, page, lat, lon) {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            if (!docData.manual_table_rows) initManualTableRows(docData);
            const newRowId = `row_${Date.now()}`;
            const newRow = {
                id: newRowId,
                page: page || '-',
                ort: ort || 'Unbekannt',
                kreis: kreis || '-',
                massnahme: massnahme || '',
                datierung: [],
                befunde: [],
                funde: [],
                autor: "-",
                lat: lat,
                lon: lon,
                uncertainty_m: 1000,
                coord_tier: 'Tier 1 (Aus Pipeline-Referenz übernommen)',
                coord_tier_num: 1
            };
            docData.manual_table_rows.push(newRow);
            renderPipelineTable();
            renderCandidatesTable();
            renderGisMarkers();
            setActiveMeasure(newRowId);
            saveManualState();
            showToast(`📍 «${ort}» als Maßnahme in Hand-Annotation übernommen!`, 'success');
        }

        function populateMapEpochFilter(rows) {
            const sel = document.getElementById('mapEpochFilter');
            if (!sel) return;
            const prevVal = sel.value || 'all';
            const isCva = (typeof currentExtractionProfile !== 'undefined' && currentExtractionProfile === 'cva');
            const values = new Set();

            rows.forEach(r => {
                if (isCva) {
                    if (r.kreis && r.kreis !== '-') values.add(r.kreis.trim());
                } else {
                    const dArr = Array.isArray(r.datierung) ? r.datierung : String(r.datierung || '').split(/[,;]/);
                    dArr.forEach(d => {
                        const clean = String(d).replace(/\s*\(skos\)/gi, '').trim();
                        if (clean && clean !== '-') values.add(clean);
                    });
                }
            });

            const sorted = Array.from(values).sort();
            sel.innerHTML = `<option value="all">${isCva ? 'Alle Gattungen' : 'Alle Epochen'} (${rows.length})</option>`
                + sorted.map(v => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join('');
            if (sorted.includes(prevVal)) sel.value = prevVal;
        }

        function rowMatchesMapFilter(row, filterVal) {
            if (!filterVal || filterVal === 'all') return true;
            const isCva = (typeof currentExtractionProfile !== 'undefined' && currentExtractionProfile === 'cva');
            if (isCva) {
                return (row.kreis || '').trim().toLowerCase() === filterVal.toLowerCase();
            }
            const dStr = Array.isArray(row.datierung) ? row.datierung.join(' ') : String(row.datierung || '');
            return dStr.toLowerCase().includes(filterVal.toLowerCase());
        }

        function renderGisMarkers() {
            initLeafletMap();
            if (!leafletMarkersLayer) return;
            leafletMarkersLayer.clearLayers();
            if (leafletUncertaintyLayer) leafletUncertaintyLayer.clearLayers();

            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;

            const isManual = (currentAnnotationMode === 'manual');
            const manualRows = docData.manual_table_rows || [];
            const pipeRows = docData.table_rows || [];

            const chkRef = document.getElementById('chkShowPipelineRef');
            const showPipelineRef = chkRef ? chkRef.checked : true;
            const chkUnc = document.getElementById('chkShowUncertainty');
            const showUncertainty = chkUnc ? chkUnc.checked : true;

            const emptyNotice = document.getElementById('mapManualEmptyNotice');
            if (emptyNotice) {
                if (isManual && manualRows.length === 0) {
                    emptyNotice.style.display = 'flex';
                    const noticeText = document.getElementById('mapManualEmptyNoticeText');
                    if (noticeText) {
                        noticeText.innerHTML = `✍️ <strong>Hand-Annotation aktiv:</strong> Noch keine manuellen Maßnahmen angelegt. Zeige ${pipeRows.length} Pipeline-Fundstellen als Referenz.`;
                    }
                } else {
                    emptyNotice.style.display = 'none';
                }
            }

            let activeRows = [];
            if (isManual) {
                if (manualRows.length > 0) {
                    activeRows = [...manualRows];
                    if (showPipelineRef && pipeRows.length > 0) {
                        pipeRows.forEach(pr => {
                            const prOrtNorm = (pr.ort || '').toLowerCase().trim();
                            if (!activeRows.some(mr => (mr.ort || '').toLowerCase().trim() === prOrtNorm)) {
                                activeRows.push({ ...pr, isPipelineRef: true });
                            }
                        });
                    }
                } else if (showPipelineRef) {
                    activeRows = pipeRows.map(pr => ({ ...pr, isPipelineRef: true }));
                }
            } else {
                activeRows = pipeRows;
            }

            populateMapEpochFilter(activeRows);
            const filterSel = document.getElementById('mapEpochFilter');
            const activeFilter = filterSel ? filterSel.value : 'all';

            let t0Count = 0, t1Count = 0, t2Count = 0, t3Count = 0;
            const validMarkerBounds = [];
            const isCvaDoc = (typeof currentExtractionProfile !== 'undefined' && currentExtractionProfile === 'cva') || docData.profile === 'cva';

            activeRows.forEach(row => {
                if (!rowMatchesMapFilter(row, activeFilter)) return;
                if (typeof rowMatchesTimelineFilter === 'function' && !rowMatchesTimelineFilter(row)) return;

                let lat = null, lon = null, tier = 1, tierDesc = 'Tier 1 (Gazetteer)', uncertaintyM = 1500;
                let tkBounds = row.tk_bounds || null;

                if (row.lat && row.lon) {
                    lat = parseFloat(row.lat);
                    lon = parseFloat(row.lon);
                    tier = (row.coord_tier_num !== undefined) ? row.coord_tier_num : (row.coord_tier?.includes('0') ? 0 : row.coord_tier?.includes('2') ? 2 : row.coord_tier?.includes('3') ? 3 : 1);
                    tierDesc = row.coord_tier || `Tier ${tier}`;
                    uncertaintyM = row.uncertainty_m || (tier === 0 ? 50 : tier === 1 ? 1500 : tier === 2 ? 1000 : 2500);
                } else {
                    const resolved = resolveRowCoordinatesOffline(row);
                    if (resolved) {
                        lat = resolved.lat;
                        lon = resolved.lon;
                        tier = resolved.tier;
                        tierDesc = resolved.tierDesc;
                        uncertaintyM = resolved.uncertainty_m || 1500;
                        tkBounds = resolved.bounds || null;
                        row.lat = lat;
                        row.lon = lon;
                        row.coord_tier = tierDesc;
                        row.coord_tier_num = tier;
                        row.uncertainty_m = uncertaintyM;
                        row.coord_source = resolved.coord_source || tierDesc;
                        if (resolved.pleiades_uri) row.pleiades_uri = resolved.pleiades_uri;
                        if (resolved.provenance_type) row.provenance_type = resolved.provenance_type;
                        if (tkBounds) row.tk_bounds = tkBounds;
                    }
                }

                if (lat !== null && lon !== null && !isNaN(lat) && !isNaN(lon)) {
                    if (tier === 0) t0Count++;
                    else if (tier === 1) t1Count++;
                    else if (tier === 2) t2Count++;
                    else t3Count++;

                    const isRef = Boolean(row.isPipelineRef);
                    const tierColor = tier === 0 ? '#2563eb' : tier === 1 ? '#10b981' : tier === 2 ? '#f59e0b' : '#ea580c';

                    // Draw uncertainty circle / TK25 bounding box
                    if (showUncertainty && leafletUncertaintyLayer) {
                        if (tkBounds) {
                            L.rectangle(tkBounds, {
                                color: '#2563eb', weight: 1.5, dashArray: '5, 5', fillColor: '#3b82f6', fillOpacity: 0.08
                            }).addTo(leafletUncertaintyLayer);
                        } else if (uncertaintyM && uncertaintyM >= 50) {
                            L.circle([lat, lon], {
                                radius: uncertaintyM,
                                color: row.provenance_type === 'art_market' ? '#7c3aed' : tierColor,
                                weight: 1.2,
                                dashArray: tier >= 2 ? '4, 4' : null,
                                fillColor: row.provenance_type === 'art_market' ? '#8b5cf6' : tierColor,
                                fillOpacity: 0.10
                            }).addTo(leafletUncertaintyLayer);
                        }
                    }

                    const marker = L.marker([lat, lon], {
                        icon: isRef ? createPipelineRefIcon(`${row.ort} (Pipeline-Referenz)`) : createPinIcon(tier, `${row.ort} (${row.massnahme || ''})`, row.provenance_type),
                        draggable: !isRef
                    });
                    marker.rowRef = row;

                    if (!isRef) {
                        marker.on('dragend', function(e) {
                            const newPos = e.target.getLatLng();
                            row.lat = Number(newPos.lat.toFixed(6));
                            row.lon = Number(newPos.lng.toFixed(6));
                            row.coord_tier = 'Tier 0 (Manuell per Drag&Drop verifiziert)';
                            row.coord_tier_num = 0;
                            row.uncertainty_m = 25;
                            row.coord_source = 'Manuelles Pinpointing';
                            saveManualState();
                            renderGisMarkers();
                            showToast(`📍 Grabungsstelle für «${row.ort}» präzisiert (±25 m): ${row.lat}, ${row.lon}`, 'success');
                            const coordDisplay = document.getElementById('mapSelectedCoordsDisplay');
                            if (coordDisplay) coordDisplay.innerText = `${row.lat}, ${row.lon} (±25 m)`;
                        });
                    }

                    const tierBadge = isRef
                        ? `<span style="font-size:10px; padding:1px 6px; border-radius:10px; background:#dbeafe; color:#1e40af; font-weight:700;">🤖 Pipeline</span>`
                        : `<span style="font-size:10px; padding:1px 6px; border-radius:10px; background:${tier===0?'#dbeafe':tier===1?'#dcfce7':tier===2?'#fef9c3':'#ffedd5'}; color:${tier===0?'#1e40af':tier===1?'#166534':tier===2?'#854d0e':'#c2410c'}; font-weight:700;">${tier===0?'🔵 Tier 0':tier===1?'🟢 Tier 1':tier===2?'🟡 Tier 2':'🟠 Tier 3'}</span>`;

                    const provenanceNote = row.provenance_type === 'art_market'
                        ? `<div style="font-size:10.5px; color:#6d28d9; background:#f3e8ff; padding:2px 6px; border-radius:4px; margin:4px 0;">⚠️ <strong>Kunsthandel / Erwerbungsort</strong> (kein gesicherter Fundort)</div>`
                        : '';
                    const pleiadesLink = row.pleiades_uri
                        ? `<div style="font-size:10.5px; margin-top:3px;"><a href="${escapeHtml(row.pleiades_uri)}" target="_blank" style="color:#0284c7; text-decoration:none;">🌐 Pleiades Gazetteer ↗</a></div>`
                        : '';
                    const aiReasonHtml = row.ai_geo_reason
                        ? `<div style="font-size:10.5px; color:#9a3412; background:#fff7ed; padding:3px 6px; border-radius:4px; margin-top:4px;">🤖 ${escapeHtml(row.ai_geo_reason)}</div>`
                        : '';

                    const popupHtml = `
                        <div class="gis-popup-content" style="min-width: 225px; font-family:'Inter',sans-serif;">
                            <div class="gis-popup-header" style="font-weight:700; font-size:13.5px; color:#0369a1; display:flex; justify-content:space-between; align-items:center; gap:6px;">
                                <span>📍 ${escapeHtml(row.ort || '-')}</span>
                                ${tierBadge}
                            </div>
                            <div style="font-size:11px; color:#64748b; margin-bottom:4px;">
                                ${isCvaDoc ? 'Katalog' : 'Maßnahme'}: <strong>${escapeHtml(row.massnahme || '-')}</strong> ${row.kreis && row.kreis !== '-' ? `• ${escapeHtml(row.kreis)}` : ''} • S. ${escapeHtml(row.page || '-')}
                            </div>
                            <div style="font-size:10.5px; color:#475569; margin-bottom:4px;">
                                🎯 Präzision: <strong>± ${uncertaintyM >= 1000 ? (uncertaintyM / 1000).toFixed(1) + ' km' : uncertaintyM + ' m'}</strong> (${escapeHtml(row.coord_source || tierDesc)})
                            </div>
                            ${provenanceNote}
                            ${aiReasonHtml}
                            ${pleiadesLink}
                            <div style="font-size:11.5px; margin-top:4px;">
                                ${row.datierung && (Array.isArray(row.datierung) ? row.datierung.length : row.datierung !== '-') ? `<div><strong>${isCvaDoc ? 'Stilstufe' : 'Datierung'}:</strong> ${Array.isArray(row.datierung) ? row.datierung.map(d=>`<span style="background:#fef9c3; color:#854d0e; padding:0 4px; border-radius:3px;">${escapeHtml(d)}</span>`).join(' ') : escapeHtml(row.datierung)}</div>` : ''}
                                ${row.befunde && (Array.isArray(row.befunde) ? row.befunde.length : row.befunde !== '-') ? `<div style="margin-top:2px;"><strong>${isCvaDoc ? 'Maße' : 'Befund'}:</strong> ${Array.isArray(row.befunde) ? row.befunde.map(b=>`<span style="background:#fee2e2; color:#991b1b; padding:0 4px; border-radius:3px;">${escapeHtml(b)}</span>`).join(' ') : escapeHtml(row.befunde)}</div>` : ''}
                                ${row.funde && (Array.isArray(row.funde) ? row.funde.length : row.funde !== '-') ? `<div style="margin-top:2px;"><strong>${isCvaDoc ? 'Gefäßform' : 'Fund'}:</strong> ${Array.isArray(row.funde) ? row.funde.map(f=>`<span style="background:#dcfce7; color:#166534; padding:0 4px; border-radius:3px;">${escapeHtml(f)}</span>`).join(' ') : escapeHtml(row.funde)}</div>` : ''}
                                ${Array.isArray(row.phase_summary) && row.phase_summary.length ? `<div style="margin-top:4px; padding-top:4px; border-top:1px dashed #e2e8f0; font-size:10.5px;"><strong>Belegungsphasen (${row.subcomplexes ? row.subcomplexes.length : ''} Komplexe):</strong><br>${row.phase_summary.map(p => `${escapeHtml(p.phase)}: <strong>${p.count}×</strong>`).join(' · ')}</div>` : ''}
                            </div>
                            <div style="margin-top:8px; display:flex; gap:6px; border-top:1px solid #e2e8f0; padding-top:6px;">
                                ${isRef && isManual ? `
                                    <button onclick="adoptPipelineRefAsMeasure('${escapeHtml(row.ort || '')}', '${escapeHtml(row.kreis || '')}', '${escapeHtml(row.massnahme || '')}', '${escapeHtml(row.page || '')}', ${lat}, ${lon})" style="font-size:10.5px; padding:3px 6px; background:#059669; color:white; border:none; border-radius:4px; cursor:pointer; font-weight:600;">➕ In Hand-Annotation</button>
                                ` : `
                                    <button onclick="focusRowFromMap('${row.id}')" style="font-size:10.5px; padding:3px 6px; background:#0284c7; color:white; border:none; border-radius:4px; cursor:pointer;">📊 In Tabelle</button>
                                    <button onclick="focusTextFromMap('${row.id}')" style="font-size:10.5px; padding:3px 6px; background:#f1f5f9; border:1px solid #cbd5e1; border-radius:4px; cursor:pointer;">📄 Zum Text</button>
                                `}
                            </div>
                        </div>
                    `;
                    marker.bindPopup(popupHtml);
                    leafletMarkersLayer.addLayer(marker);
                    validMarkerBounds.push([lat, lon]);
                }
            });

            const t0Badge = document.getElementById('tier0BadgeCount');
            if (t0Badge) t0Badge.innerText = `🔵 ${t0Count} GK/TK`;
            const t1Badge = document.getElementById('tier1BadgeCount');
            if (t1Badge) t1Badge.innerText = `🟢 ${t1Count} Gazetteer`;
            const t2Badge = document.getElementById('tier2BadgeCount');
            if (t2Badge) t2Badge.innerText = `🟡 ${t2Count} Online`;
            const t3Badge = document.getElementById('tier3BadgeCount');
            if (t3Badge) t3Badge.innerText = `🟠 ${t3Count} KI/Flur`;
            const mapCount = document.getElementById('mapPointCountDisplay');
            if (mapCount) mapCount.innerText = `${t0Count + t1Count + t2Count + t3Count}`;

            if (validMarkerBounds.length > 0 && leafletMapInstance) {
                leafletMapInstance.fitBounds(validMarkerBounds, { padding: [30, 30], maxZoom: 12 });
            } else if (isCvaDoc && leafletMapInstance) {
                leafletMapInstance.setView([38.0, 23.2], 7);
            }
        }

        function focusRowFromMap(rowId) {
            switchSidebarTab('table');
            setTimeout(() => {
                selectActiveRow(rowId);
                const el = document.getElementById(rowId);
                if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
            }, 100);
        }

        function jumpToRowOnMap(rowId) {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const activeRows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData.table_rows || []);
            const row = activeRows.find(r => r.id === rowId);
            if (!row) return;
            currentActiveRowId = rowId;
            switchSidebarTab('map');
            setTimeout(() => {
                renderGisMarkers();
                if (row.lat && row.lon && leafletMapInstance) {
                    leafletMapInstance.setView([parseFloat(row.lat), parseFloat(row.lon)], 14);
                    if (leafletMarkersLayer && typeof leafletMarkersLayer.eachLayer === 'function') {
                        leafletMarkersLayer.eachLayer(layer => {
                            if (layer.rowRef && layer.rowRef.id === rowId && typeof layer.openPopup === 'function') {
                                layer.openPopup();
                            }
                        });
                    }
                } else {
                    const searchInput = document.getElementById('mapSearchInput');
                    if (searchInput && row.ort && row.ort !== '-') {
                        searchInput.value = row.ort;
                        searchInput.focus();
                    }
                    showToast(`🔍 «${row.ort || 'Ort'}» noch nicht verortet – klicke «Suchen» oder «🤖 KI-Flur».`, 'info');
                }
            }, 150);
        }

        function focusTextFromMap(rowId) {
            const banner = document.querySelector(`.measure-banner[data-row-id="${rowId}"]`);
            if (banner) {
                banner.scrollIntoView({ behavior: 'smooth', block: 'center' });
                banner.classList.add('flash-glow');
                setTimeout(() => banner.classList.remove('flash-glow'), 1500);
            }
        }

        // --- Profile-aware Scoped Nominatim (Tier 2) + Direct TK25/GK Search ---
        async function fetchScopedNominatim(query, isCva = false) {
            const q = query.trim();
            if (!q) return null;
            const url = isCva
                ? `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(q)}&countrycodes=gr,it,tr,cy&limit=1`
                : `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(q)}&countrycodes=de&viewbox=5.8,52.1,8.2,50.0&bounded=1&limit=1`;
            const res = await fetch(url, { headers: { 'Accept': 'application/json' } });
            const data = await res.json();
            return (data && data.length > 0) ? data[0] : null;
        }

        async function searchLocationNominatim(query) {
            if (!query || !query.trim()) return;
            const q = query.trim();
            const coordDisplay = document.getElementById('mapSelectedCoordsDisplay');

            // Check if user typed a TK25 or Gauß-Krüger coordinate directly!
            const direct = extractDirectCoordsFromText(q);
            if (direct) {
                handleNominatimResult({ lat: direct.lat, lon: direct.lon, display_name: direct.tierDesc }, q, 0, direct.uncertainty_m);
                return;
            }

            if (coordDisplay) coordDisplay.innerText = `Suche «${q}» (regional begrenzt)...`;
            const isCva = (typeof currentExtractionProfile !== 'undefined' && currentExtractionProfile === 'cva');

            try {
                const hit = await fetchScopedNominatim(q, isCva);
                if (!hit) {
                    showToast(`Kein regionaler Treffer für «${q}». Tipp: «🤖 KI-Flur» für Flurnamen nutzen.`, 'error');
                    if (coordDisplay) coordDisplay.innerText = '';
                    return;
                }
                handleNominatimResult(hit, q, 2, 1000);
            } catch (err) {
                alert(`Fehler bei der Geokodierung: ${err.message}`);
                if (coordDisplay) coordDisplay.innerText = '';
            }
        }

        function handleNominatimResult(result, query, tier = 2, uncertaintyM = 1000) {
            const lat = parseFloat(result.lat);
            const lon = parseFloat(result.lon);

            if (leafletMapInstance) {
                leafletMapInstance.setView([lat, lon], 13);
                if (candidateNominatimMarker) leafletMapInstance.removeLayer(candidateNominatimMarker);

                candidateNominatimMarker = L.marker([lat, lon], {
                    icon: createPinIcon(tier, query),
                    draggable: true
                }).addTo(leafletMapInstance);

                const docData = EMBEDDED_DOCS[activeDocKey];
                const activeRows = (currentAnnotationMode === 'manual') ? (docData?.manual_table_rows || []) : (docData?.table_rows || []);
                const curRow = activeRows.find(r => r.id === currentActiveRowId) || activeRows[0];

                const popupHtml = `
                    <div style="font-size:12px; font-family:'Inter',sans-serif;">
                        <strong style="color:${tier===0?'#1e40af':'#d97706'};">${tier===0?'🔵 Tier 0':'🟡 Tier 2'} Treffer: ${escapeHtml(String(result.display_name || query).split(',')[0])}</strong>
                        <div style="font-size:11px; color:#64748b; margin-top:2px;">${lat.toFixed(5)}, ${lon.toFixed(5)} (±${uncertaintyM} m)</div>
                        <div style="margin-top:8px;">
                            <button onclick="applyCandidateCoordsToMeasure(${lat}, ${lon}, '${curRow ? curRow.id : ''}', ${tier}, ${uncertaintyM})" style="background:#10b981; color:white; border:none; padding:4px 8px; border-radius:4px; font-weight:700; cursor:pointer; font-size:11px;">
                                ✅ Zu aktiver Zeile zuordnen
                            </button>
                        </div>
                    </div>
                `;
                candidateNominatimMarker.bindPopup(popupHtml).openPopup();
                const coordDisplay = document.getElementById('mapSelectedCoordsDisplay');
                if (coordDisplay) coordDisplay.innerText = `Treffer: ${lat.toFixed(6)}, ${lon.toFixed(6)}`;
            }
        }

        function applyCandidateCoordsToMeasure(lat, lon, rowId, tier = 2, uncertaintyM = 1000) {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const activeRows = (currentAnnotationMode === 'manual') ? (docData.manual_table_rows || []) : (docData.table_rows || []);
            const row = activeRows.find(r => r.id === (rowId || currentActiveRowId)) || activeRows[0];
            if (row) {
                row.lat = Number(lat.toFixed(6));
                row.lon = Number(lon.toFixed(6));
                row.coord_tier = tier === 0 ? 'Tier 0 (GK/TK25 verifiziert)' : 'Tier 2 (Nominatim NRW/Mittelmeer verifiziert)';
                row.coord_tier_num = tier;
                row.uncertainty_m = uncertaintyM;
                row.coord_source = tier === 0 ? 'Direkte Koordinate' : 'Nominatim (regional)';
                saveManualState();
                renderGisMarkers();
                showToast(`✅ Koordinaten für «${row.ort}» übernommen!`, 'success');
            }
        }

        // --- 1-Click Batch Georeferencing (Tier 0 -> Tier 1 -> Scoped Tier 2) ---
        async function runBatchGeoreferencing() {
            if (isBatchGeorefRunning) return;
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const activeRows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows
                : (docData.table_rows || []);

            const isCva = (typeof currentExtractionProfile !== 'undefined' && currentExtractionProfile === 'cva') || docData.profile === 'cva';
            const unlocated = activeRows.filter(r => (!r.lat || !r.lon) && r.ort && r.ort !== '-');

            if (unlocated.length === 0) {
                showToast('✅ Alle Zeilen mit Ortsangabe sind bereits georeferenziert!', 'success');
                return;
            }

            isBatchGeorefRunning = true;
            const btn = document.getElementById('btnBatchGeoref');
            const origText = btn ? btn.innerText : '⚡ Auto-Georef';
            const coordDisplay = document.getElementById('mapSelectedCoordsDisplay');
            let resolvedCount = 0;

            try {
                for (let i = 0; i < unlocated.length; i++) {
                    const row = unlocated[i];
                    if (btn) btn.innerText = `⏳ ${i + 1}/${unlocated.length}`;
                    if (coordDisplay) coordDisplay.innerText = `Georeferenziere «${row.ort}» (${i + 1}/${unlocated.length})...`;

                    const offline = resolveRowCoordinatesOffline(row);
                    if (offline) {
                        Object.assign(row, {
                            lat: offline.lat, lon: offline.lon,
                            coord_tier: offline.tierDesc, coord_tier_num: offline.tier,
                            uncertainty_m: offline.uncertainty_m, coord_source: offline.coord_source,
                            pleiades_uri: offline.pleiades_uri, provenance_type: offline.provenance_type
                        });
                        resolvedCount++;
                        continue;
                    }

                    // Tier 2: Scoped Nominatim (respect 1.1s rate limit)
                    const cleanQuery = row.ort.replace(/^Aus\s+(?:dem\s+)?/i, '').replace(/\(.*?\)/g, '').trim();
                    if (cleanQuery.length >= 3) {
                        const hit = await fetchScopedNominatim(cleanQuery, isCva);
                        if (hit) {
                            row.lat = Number(parseFloat(hit.lat).toFixed(6));
                            row.lon = Number(parseFloat(hit.lon).toFixed(6));
                            row.coord_tier = 'Tier 2 (Nominatim Auto-Batch)';
                            row.coord_tier_num = 2;
                            row.uncertainty_m = 1200;
                            row.coord_source = `Nominatim: ${hit.display_name.split(',')[0]}`;
                            resolvedCount++;
                        }
                        if (i + 1 < unlocated.length) {
                            await new Promise(res => setTimeout(res, 1100));
                        }
                    }
                }
                saveManualState();
                renderGisMarkers();
                showToast(`⚡ Batch-Georef abgeschlossen: ${resolvedCount} von ${unlocated.length} Orten verortet!`, 'success');
            } catch (err) {
                showToast(`⚠️ Batch-Georef Fehler: ${err.message}`, 'error');
            } finally {
                isBatchGeorefRunning = false;
                if (btn) btn.innerText = origText;
                if (coordDisplay) coordDisplay.innerText = '';
            }
        }

        // --- TIER 3: Real Gemini AI Flurnamen & Context Georeferencing ---
        async function georeferenceActiveWithGemini() {
            if (!geminiApiKey) {
                showToast('⚠️ Bitte zuerst einen Gemini API-Key in den KI-Einstellungen hinterlegen.', 'error');
                if (typeof openLlmSettingsModal === 'function') openLlmSettingsModal();
                return;
            }
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const activeRows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows
                : (docData.table_rows || []);

            const row = activeRows.find(r => r.id === currentActiveRowId)
                || activeRows.find(r => !r.lat || !r.lon)
                || activeRows[0];
            if (!row) {
                showToast('Keine Zeile zum Georeferenzieren vorhanden.', 'error');
                return;
            }

            const isCva = (typeof currentExtractionProfile !== 'undefined' && currentExtractionProfile === 'cva') || docData.profile === 'cva';
            const coordDisplay = document.getElementById('mapSelectedCoordsDisplay');
            if (coordDisplay) coordDisplay.innerText = `🤖 Gemini schätzt Lage für «${row.ort}»...`;

            const prompt = isCva
                ? `Du bist ein klassisch-archäologischer GIS-Experte. Schätze die geografischen Koordinaten (WGS84) für den antiken CVA-Fundort:
Ort/Herkunft: "${row.ort || ''}", Gattung: "${row.kreis || ''}", Katalog: "${row.massnahme || ''}".
Antworte NUR als JSON: {"lat": 37.69, "lon": 22.77, "uncertainty_m": 1500, "reasoning": "Kurze Begründung auf Deutsch"}`
                : `Du bist ein archäologischer GIS-Experte für das Rheinland (NRW, Bounding-Box 50.0–52.1° N, 5.8–8.2° E).
Schätze die präzise WGS84-Koordinate für diese Fundstelle / diesen Flurnamen:
Ort: "${row.ort || ''}", Kreis: "${row.kreis || ''}", Maßnahme/Flur: "${row.massnahme || ''}".
Antworte NUR als JSON: {"lat": 50.90, "lon": 6.45, "uncertainty_m": 1200, "reasoning": "Kurze Begründung auf Deutsch"}`;

            try {
                const model = currentGeminiModel || 'gemini-2.5-flash';
                const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${geminiApiKey}`;
                const resp = await fetch(url, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        contents: [{ role: 'user', parts: [{ text: prompt }] }],
                        generationConfig: { temperature: 0.0, response_mime_type: 'application/json' }
                    })
                });
                if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
                const data = await resp.json();
                const rawJson = data.candidates?.[0]?.content?.parts?.[0]?.text || '{}';
                const parsed = JSON.parse(rawJson.replace(/```json|```/gi, '').trim());

                const lat = parseFloat(parsed.lat);
                const lon = parseFloat(parsed.lon);
                if (isNaN(lat) || isNaN(lon)) throw new Error('Ungültige KI-Koordinaten');
                if (!isCva && !(lat >= 50.0 && lat <= 52.1 && lon >= 5.8 && lon <= 8.2)) {
                    throw new Error(`Koordinate (${lat}, ${lon}) liegt außerhalb des Rheinlands`);
                }

                row.lat = Number(lat.toFixed(6));
                row.lon = Number(lon.toFixed(6));
                row.coord_tier = 'Tier 3 (Gemini KI / Flurname – bitte per Drag&Drop prüfen)';
                row.coord_tier_num = 3;
                row.uncertainty_m = Math.max(100, parseInt(parsed.uncertainty_m || 1500, 10));
                row.coord_source = `Gemini (${model})`;
                row.ai_geo_reason = parsed.reasoning || '';

                saveManualState();
                renderGisMarkers();
                if (leafletMapInstance) leafletMapInstance.setView([row.lat, row.lon], 13);
                showToast(`🟠 KI-Pin für «${row.ort}» gesetzt (±${row.uncertainty_m} m). Zum Verifizieren einfach ziehen!`, 'success');
                if (coordDisplay) coordDisplay.innerText = `KI: ${row.lat}, ${row.lon} (±${row.uncertainty_m} m)`;
            } catch (err) {
                showToast(`❌ KI-Georef fehlgeschlagen: ${err.message}`, 'error');
                if (coordDisplay) coordDisplay.innerText = '';
            }
        }

        // =====================================================================
        // QGIS GEOJSON EXPORT (WITH PRECISION, ETRS89 & PLEIADES METADATA)
        // =====================================================================

        function exportQgisGeoJSON() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) {
                alert("Kein Dokument geöffnet!");
                return;
            }
            const isManual = (currentAnnotationMode === 'manual');
            const manualRows = docData.manual_table_rows || [];
            const activeRows = isManual
                ? (manualRows.length > 0 ? manualRows : (docData.table_rows || []))
                : (docData.table_rows || []);
            const isCvaDoc = (typeof currentExtractionProfile !== 'undefined' && currentExtractionProfile === 'cva') || docData.profile === 'cva';

            const features = [];

            activeRows.forEach(row => {
                let lat = row.lat, lon = row.lon;
                let tierNum = (row.coord_tier_num !== undefined) ? row.coord_tier_num : 1;
                let tierDesc = row.coord_tier || 'Tier 1 (Gazetteer)';
                let uncertaintyM = row.uncertainty_m || 1500;
                let coordSource = row.coord_source || tierDesc;

                if (!lat || !lon) {
                    const resolved = resolveRowCoordinatesOffline(row);
                    if (resolved) {
                        lat = resolved.lat; lon = resolved.lon;
                        tierNum = resolved.tier; tierDesc = resolved.tierDesc;
                        uncertaintyM = resolved.uncertainty_m || 1500;
                        coordSource = resolved.coord_source || tierDesc;
                        if (resolved.pleiades_uri) row.pleiades_uri = resolved.pleiades_uri;
                        if (resolved.provenance_type) row.provenance_type = resolved.provenance_type;
                    }
                }

                if (lat && lon && !isNaN(lat) && !isNaN(lon)) {
                    const utm = !isCvaDoc ? wgs84ToUtm32(parseFloat(lat), parseFloat(lon)) : null;
                    features.push({
                        type: "Feature",
                        geometry: {
                            type: "Point",
                            coordinates: [parseFloat(lon), parseFloat(lat)]
                        },
                        properties: {
                            id: row.id,
                            profile: isCvaDoc ? "cva" : "bjb",
                            ort: row.ort || "",
                            kreis: row.kreis || "",
                            massnahme: row.massnahme || "",
                            massnahme_art: row.massnahme_art || "",
                            page: row.page || "",
                            tier: tierDesc,
                            tier_num: tierNum,
                            uncertainty_m: uncertaintyM,
                            coord_source: coordSource,
                            provenance_type: row.provenance_type || "findspot",
                            pleiades_uri: row.pleiades_uri || "",
                            etrs89_e: utm ? utm.e : null,
                            etrs89_n: utm ? utm.n : null,
                            datierung: Array.isArray(row.datierung) ? row.datierung.join("; ") : (row.datierung || ""),
                            befunde: Array.isArray(row.befunde) ? row.befunde.join("; ") : (row.befunde || ""),
                            funde: Array.isArray(row.funde) ? row.funde.join("; ") : (row.funde || ""),
                            autor: row.autor || "",
                            dokument: activeDocKey
                        }
                    });
                }
            });

            if (features.length === 0) {
                alert("Keine Fundstellen mit verifizierten Koordinaten vorhanden.\nNutzen Sie «⚡ Auto-Georef» oder «🤖 KI-Flur» auf der GIS-Karte.");
                return;
            }

            const geojson = {
                type: "FeatureCollection",
                name: `${isCvaDoc ? 'CVA' : 'LVR_BJB'}_${activeDocKey.replace(/[^a-zA-Z0-9_]/g, '_')}`,
                crs: {
                    type: "name",
                    properties: { name: "urn:ogc:def:crs:OGC:1.3:CRS84" }
                },
                features: features
            };

            const jsonStr = JSON.stringify(geojson, null, 2);
            const blob = new Blob([jsonStr], { type: "application/geo+json;charset=utf-8" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `${isCvaDoc ? 'CVA' : 'LVR'}_${activeDocKey.replace(/[^a-zA-Z0-9_]/g, '_')}_QGIS.geojson`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);

            showToast(`🗺️ QGIS Layer (${features.length} Punkte inkl. Präzision & ${isCvaDoc ? 'Pleiades' : 'ETRS89'}) exportiert!`, 'success');
        }

        // Vocab filter
        let activeVocabCat = 'all';
        function setVocabFilter(cat, el) {
            activeVocabCat = cat;
            document.querySelectorAll('#tabContentVocab .cat-pill').forEach(p => p.classList.remove('active'));
            if (el) el.classList.add('active');
            renderVocabExplorer(document.getElementById('vocabSearchInput').value);
        }

        function renderVocabExplorer(query) {
            const listEl = document.getElementById('vocabCardList');
            listEl.innerHTML = '';
            const q = query.toLowerCase().trim();

            if (skosSourceMode === 'server' && q) {
                // Show loading indicator
                listEl.innerHTML = `
                    <div style="padding: 16px; text-align: center; color: var(--text-muted); font-size: 12.5px;">
                        🌐 Frage SKOSMOS Server für «${escapeHtml(q)}» ab...
                    </div>
                `;

                querySkosmosServer(q, 50).then(results => {
                    listEl.innerHTML = '';
                    if (results.length === 0) {
                        listEl.innerHTML = `
                            <div style="padding: 16px; text-align: center; color: var(--text-muted); font-size: 12.5px;">
                                Kein passender Begriff auf dem SKOSMOS Server gefunden.<br>
                                <button onclick="switchSkosSource('local')" style="margin-top:8px; font-size:11.5px; padding:4px 10px; background:#10b981; color:#fff; border:none; border-radius:6px; cursor:pointer;">📁 In lokaler Datei suchen</button>
                            </div>
                        `;
                        return;
                    }

                    results.forEach(item => {
                        const card = document.createElement('div');
                        card.className = 'vocab-card';
                        const catClass = item.category.toLowerCase();

                        card.innerHTML = `
                            <div style="overflow:hidden;">
                                <strong style="font-size:13px;">${escapeHtml(item.term)}</strong>
                                ${item.uri ? `<div style="font-size:10.5px; color:var(--text-muted); margin-top:2px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;"><a href="${escapeHtml(item.uri)}" target="_blank" style="color:var(--primary); text-decoration:none;">🔗 ${escapeHtml(item.uri.split('/').slice(-1)[0])}</a></div>` : ''}
                            </div>
                            <div style="display:flex; align-items:center; gap:6px; flex-shrink:0;">
                                <span class="badge-tag" style="background:#e0f2fe; color:#0369a1; font-size:10px;">🌐 Server</span>
                                <span class="badge-tag ${catClass}">${escapeHtml(item.category)}</span>
                                <button class="btn-primary" style="font-size:11px; padding:3px 8px;" onclick="assignVocabDirect('${escapeHtml(item.term)}', '${item.category}')">Zuweisen</button>
                            </div>
                        `;
                        listEl.appendChild(card);
                    });
                }).catch(err => {
                    listEl.innerHTML = `
                        <div style="padding: 16px; text-align: center; color: #991b1b; background: #fee2e2; border-radius: 6px; font-size: 12px; margin: 8px 0;">
                            ⚠️ <strong>SKOSMOS Server nicht erreichbar oder veraltet:</strong> ${escapeHtml(err.message)}<br>
                            <button onclick="switchSkosSource('local')" style="margin-top:8px; font-size:11.5px; padding:4px 10px; background:#10b981; color:#fff; border:none; border-radius:6px; font-weight:700; cursor:pointer;">📁 Zu lokaler Datei wechseln</button>
                        </div>
                    `;
                });
                return;
            }

            // Local file search (or server mode with empty query)
            const qWords = q.split(/[\s,.;:/\-–]+/).filter(w => w.length > 1);
            const filtered = ALL_VOCAB_ITEMS.filter(item => {
                if (activeVocabCat !== 'all' && item.category !== activeVocabCat) return false;
                if (!q) return true;
                const matchTerm = item.termLower.includes(q);
                const matchAlt = item.altLowers.some(a => a.includes(q));
                const matchWords = (qWords.length > 1) && qWords.every(w => item.termLower.includes(w) || item.altLowers.some(a => a.includes(w)));
                return matchTerm || matchAlt || matchWords;
            }).slice(0, 100);

            if (filtered.length === 0) {
                listEl.innerHTML = `
                    <div style="padding: 16px; text-align: center; color: var(--text-muted); font-size: 12.5px;">
                        Kein passender Begriff in lokaler Datei gefunden (weder im Vorzugs- noch im Alternativbegriff/Synonym).
                    </div>
                `;
                return;
            }

            filtered.forEach(item => {
                const card = document.createElement('div');
                card.className = 'vocab-card';
                const catClass = item.category.toLowerCase();

                // Check which alt matched the query
                let matchedAltText = '';
                if (q) {
                    const matchedAlts = item.alt.filter(a => a.toLowerCase().includes(q));
                    if (matchedAlts.length > 0) {
                        matchedAltText = `<div style="font-size:11px; color:var(--primary); font-weight:600; margin-top:2px;">🔍 Treffer in Synonym: ${escapeHtml(matchedAlts.join(', '))}</div>`;
                    }
                }

                card.innerHTML = `
                    <div style="overflow:hidden; max-width:65%;">
                        <strong style="font-size:13px;">${escapeHtml(item.term)}</strong>
                        ${matchedAltText}
                        ${item.alt.length > 0 && !matchedAltText ? `<div style="font-size:11px; color:var(--text-muted); margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;" title="${escapeHtml(item.alt.join(', '))}">Alt / Synonyme: ${escapeHtml(item.alt.join(', '))}</div>` : ''}
                    </div>
                    <div style="display:flex; align-items:center; gap:6px; flex-shrink:0;">
                        <span class="badge-tag ${catClass}">${escapeHtml(item.category)}</span>
                        <button class="btn-primary" style="font-size:11px; padding:3px 8px;" onclick="assignVocabDirect('${escapeHtml(item.term)}', '${item.category}')">Zuweisen</button>
                    </div>
                `;
                listEl.appendChild(card);
            });
        }

        function assignVocabDirect(term, category) {
            applyAnnotationToMeasure(category.toLowerCase(), `${term} (SKOS)`);
            switchSidebarTab('table');
        }

        function setWorkingCategory(cat) {
            currentCategory = cat;
            document.querySelectorAll('.category-legend .cat-pill').forEach(p => p.classList.remove('active'));
            const p = document.querySelector(`.category-legend .cat-${cat}`);
            if (p) p.classList.add('active');
            showToast(`Kategorie: ${cat.toUpperCase()}`);
        }

        function adjustFontSize(delta) {
            currentFontSize = Math.min(24, Math.max(13, currentFontSize + delta));
            document.getElementById('textBody').style.fontSize = `${currentFontSize}px`;
        }

        function toggleTheme() {
            document.body.classList.toggle('dark-theme');
            localStorage.setItem('editor_theme', document.body.classList.contains('dark-theme') ? 'dark' : 'light');
        }

        function showToast(msg, type = 'info') {
            const t = document.getElementById('appToast');
            t.className = `toast ${type === 'success' ? 'toast-success' : (type === 'error' ? 'toast-error' : '')}`;
            t.innerText = msg;
            t.style.display = 'flex';
            setTimeout(() => { t.style.display = 'none'; }, 3200);
        }

        function escapeHtml(str) {
            return String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
        }

        // Keyboard shortcuts
        window.addEventListener('keydown', (e) => {
            const popover = document.getElementById('suggestionPopover');
            const isPopoverOpen = popover.style.display === 'flex';

            if (isPopoverOpen) {
                if (['1','2','3','4','5','6'].includes(e.key) && e.target.tagName !== 'INPUT') {
                    const idx = parseInt(e.key, 10) - 1;
                    if (idx < currentSuggestions.length) {
                        e.preventDefault();
                        confirmSuggestionAt(idx);
                        return;
                    }
                }
                if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    activeSuggestionIndex = Math.min(currentSuggestions.length - 1, activeSuggestionIndex + 1);
                    updateActiveSuggestionHighlight();
                    return;
                }
                if (e.key === 'ArrowUp') {
                    e.preventDefault();
                    activeSuggestionIndex = Math.max(0, activeSuggestionIndex - 1);
                    updateActiveSuggestionHighlight();
                    return;
                }
                if (e.key === 'Enter') {
                    e.preventDefault();
                    if (currentSuggestions.length > 0) confirmSuggestionAt(activeSuggestionIndex);
                    return;
                }
                if (e.key === 'Escape') {
                    closeSuggestionPopover();
                    return;
                }
                if (e.target.tagName !== 'INPUT') {
                    if (e.key === 'm' || e.key === 'M') { markAsNewMeasureFromSelection(); return; }
                    if (e.key === 'o' || e.key === 'O') { confirmCustomType('ort'); return; }
                    if (e.key === 'f' || e.key === 'F') { confirmCustomType('freitext'); return; }
                }
            }
        });

        // Close Popover on click outside
        document.addEventListener('mousedown', (e) => {
            const popover = document.getElementById('suggestionPopover');
            if (popover && popover.style.display === 'flex') {
                if (!popover.contains(e.target) && !e.target.closest('#textBody')) {
                    closeSuggestionPopover();
                }
            }
        });

        // Resizer
        const resizer = document.getElementById('paneResizer');
        const leftPane = document.getElementById('paneText');
        const rightPane = document.getElementById('paneSidebar');
        let isDragging = false;

        resizer.addEventListener('mousedown', (e) => {
            isDragging = true;
            resizer.classList.add('dragging');
            document.body.style.cursor = 'col-resize';
            document.body.style.userSelect = 'none';
        });
        document.addEventListener('mousemove', (e) => {
            if (!isDragging) return;
            const containerWidth = document.querySelector('.workspace').clientWidth;
            const leftWidth = (e.clientX / containerWidth) * 100;
            if (leftWidth > 20 && leftWidth < 80) {
                leftPane.style.flex = `0 0 ${leftWidth}%`;
                rightPane.style.flex = `0 0 ${100 - leftWidth}%`;
            }
        });
        document.addEventListener('mouseup', () => {
            if (isDragging) {
                isDragging = false;
                resizer.classList.remove('dragging');
                document.body.style.cursor = '';
                document.body.style.userSelect = '';
                if (leafletMapInstance) leafletMapInstance.invalidateSize();
            }
        });

        if (localStorage.getItem('editor_theme') === 'dark') {
            document.body.classList.add('dark-theme');
        }

        const chkAutoDirectEl = document.getElementById('chkAutoDirect');
        if (chkAutoDirectEl) {
            chkAutoDirectEl.checked = autoDirectMatchEnabled;
        }

        // Boot
        initVocabIndex();
        initSkosSource();
        initLlmSettings();
        initDocumentsDropdown();
