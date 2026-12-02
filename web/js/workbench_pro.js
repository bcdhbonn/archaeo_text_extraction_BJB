        // =====================================================================
        // WORKBENCH PRO: Timeline Slider, Custom GIS Overlays, PDF Vision/Preview,
        // .archaeo.json Project Save/Load, CIDOC-CRM JSON-LD & Review Mode
        // =====================================================================

        // --- 1. CHRONOLOGY PARSER & TIMELINE SLIDER ---
        const EPOCH_RANGES_JS = {
            'paläolith': [-300000, -9600], 'mesolith': [-9600, -5500], 'neolith': [-5500, -2200],
            'bandkeram': [-5500, -4900], 'bronzezeit': [-2200, -800], 'urnenfelder': [-1300, -800],
            'eisenzeit': [-800, -50], 'hallstatt': [-800, -450], 'latène': [-450, -50],
            'frühröm': [-50, 70], 'kaiserzeit': [1, 375], 'römisch': [-50, 450], 'spätröm': [284, 476],
            'völkerwander': [375, 568], 'merowinger': [481, 751], 'karolinger': [751, 911],
            'frühmittelalter': [500, 1050], 'hochmittelalter': [1050, 1250], 'spätmittelalter': [1250, 1500],
            'mittelalter': [500, 1500], 'neuzeit': [1500, 1950],
            'augustus': [-27, 14], 'tiberius': [14, 37], 'claudius': [41, 54], 'vespasian': [69, 79],
            'trajan': [98, 117], 'hadrian': [117, 138], 'mark aurel': [161, 180], 'marc aurel': [161, 180],
            'konstantin': [306, 337], 'constantin': [306, 337],
            'pg': [-1050, -900], 'fg': [-900, -850], 'mg': [-850, -760], 'sg': [-760, -700], 'subg': [-700, -650]
        };

        function parseChronologySpanJS(text) {
            if (!text) return [null, null];
            const low = String(text).toLowerCase();
            const mYr = low.match(/(\d{2,4})\s*[–\-/]\s*(\d{2,4})\s*(v\.\s*chr\.?|n\.\s*chr\.?)?/);
            if (mYr) {
                const y1 = parseInt(mYr[1], 10), y2 = parseInt(mYr[2], 10);
                const era = mYr[3] || '';
                const isBc = era.includes('v.') || (!era && y1 > y2);
                return isBc ? [-Math.max(y1, y2), -Math.min(y1, y2)] : [Math.min(y1, y2), Math.max(y1, y2)];
            }
            const isBc = /v\.\s*chr/i.test(low);
            const mCent = low.match(/(\d{1,2})\.\s*(?:jh\.|jahrh)/);
            if (mCent) {
                const c = parseInt(mCent[1], 10);
                return isBc ? [-c * 100, -(c - 1) * 100] : [(c - 1) * 100, c * 100];
            }
            let minS = null, maxE = null;
            Object.entries(EPOCH_RANGES_JS).forEach(([k, [s, e]]) => {
                if (low.includes(k)) {
                    minS = (minS === null) ? s : Math.min(minS, s);
                    maxE = (maxE === null) ? e : Math.max(maxE, e);
                }
            });
            return [minS, maxE];
        }

        function formatYearLabel(y) {
            if (y < 0) return `${Math.abs(y)} v. Chr.`;
            if (y === 0) return '0';
            return `${y} n. Chr.`;
        }

        function onTimelineSliderChange() {
            const minEl = document.getElementById('timelineMinYear');
            const maxEl = document.getElementById('timelineMaxYear');
            const lbl = document.getElementById('timelineRangeLabel');
            if (!minEl || !maxEl) return;
            let v1 = parseInt(minEl.value, 10);
            let v2 = parseInt(maxEl.value, 10);
            if (v1 > v2) { const tmp = v1; v1 = v2; v2 = tmp; }
            if (lbl) lbl.innerText = `${formatYearLabel(v1)} – ${formatYearLabel(v2)}`;
            if (typeof renderGisMarkers === 'function') renderGisMarkers();
        }

        function rowMatchesTimelineFilter(row) {
            const chk = document.getElementById('chkTimelineActive');
            if (!chk || !chk.checked) return true;
            const minEl = document.getElementById('timelineMinYear');
            const maxEl = document.getElementById('timelineMaxYear');
            if (!minEl || !maxEl) return true;
            const winMin = Math.min(parseInt(minEl.value, 10), parseInt(maxEl.value, 10));
            const winMax = Math.max(parseInt(minEl.value, 10), parseInt(maxEl.value, 10));

            let s = row.start_year, e = row.end_year;
            if (s === undefined || s === null) {
                const datStr = Array.isArray(row.datierung) ? row.datierung.join(' ') : String(row.datierung || '');
                [s, e] = parseChronologySpanJS(datStr);
                row.start_year = s;
                row.end_year = e;
            }
            if (s === null || e === null) return false;
            return s <= winMax && e >= winMin;
        }

        // --- 2. CUSTOM GEOJSON / KML OVERLAYS ON MAP ---
        let customOverlayLayers = [];

        function parseSimpleKmlToGeoJson(kmlText) {
            const parser = new DOMParser();
            const xml = parser.parseFromString(kmlText, 'text/xml');
            const features = [];
            xml.querySelectorAll('Placemark').forEach(pm => {
                const name = pm.querySelector('name')?.textContent?.trim() || 'KML Objekt';
                const coordEl = pm.querySelector('coordinates');
                if (!coordEl) return;
                const pairs = coordEl.textContent.trim().split(/\s+/).map(s => {
                    const p = s.split(',').map(Number);
                    return [p[0], p[1]];
                }).filter(p => !isNaN(p[0]) && !isNaN(p[1]));
                if (pairs.length === 1) {
                    features.push({ type: 'Feature', properties: { name }, geometry: { type: 'Point', coordinates: pairs[0] } });
                } else if (pairs.length > 1) {
                    const isPoly = Boolean(pm.querySelector('Polygon'));
                    features.push({
                        type: 'Feature',
                        properties: { name },
                        geometry: isPoly ? { type: 'Polygon', coordinates: [pairs] } : { type: 'LineString', coordinates: pairs }
                    });
                }
            });
            return { type: 'FeatureCollection', features };
        }

        function addCustomGeoOverlay(geojson, layerName) {
            initLeafletMap();
            if (!leafletMapInstance) return;
            const layer = L.geoJSON(geojson, {
                style: { color: '#db2777', weight: 2.5, fillColor: '#f472b6', fillOpacity: 0.15 },
                pointToLayer: (feat, latlng) => L.circleMarker(latlng, { radius: 6, color: '#be185d', fillColor: '#ec4899', fillOpacity: 0.75 }),
                onEachFeature: (feat, lyr) => {
                    const props = feat.properties || {};
                    const title = props.name || props.Name || props.ort || layerName;
                    lyr.bindPopup(`<strong>📌 ${escapeHtml(title)}</strong><br><small>${escapeHtml(layerName)}</small>`);
                }
            }).addTo(leafletMapInstance);
            customOverlayLayers.push({ name: layerName, layer });
            if (layer.getBounds && layer.getBounds().isValid()) {
                leafletMapInstance.fitBounds(layer.getBounds().pad(0.1));
            }
            showToast(`🗺️ Overlay «${layerName}» zur Karte hinzugefügt!`, 'success');
        }

        function handleCustomOverlayUpload(evt) {
            const file = evt.target.files?.[0];
            if (!file) return;
            const reader = new FileReader();
            reader.onload = (e) => {
                try {
                    const content = e.target.result;
                    const geojson = file.name.toLowerCase().endsWith('.kml')
                        ? parseSimpleKmlToGeoJson(content)
                        : JSON.parse(content);
                    addCustomGeoOverlay(geojson, file.name);
                } catch (err) {
                    showToast(`❌ Fehler beim Laden von ${file.name}: ${err.message}`, 'error');
                }
            };
            reader.readAsText(file);
            evt.target.value = '';
        }

        // Enable Drag & Drop of GeoJSON/KML directly onto Leaflet map
        document.addEventListener('DOMContentLoaded', () => {
            const mapEl = document.getElementById('leafletMapContainer');
            if (!mapEl) return;
            mapEl.addEventListener('dragover', (e) => { e.preventDefault(); mapEl.style.outline = '2px dashed #db2777'; });
            mapEl.addEventListener('dragleave', () => { mapEl.style.outline = ''; });
            mapEl.addEventListener('drop', (e) => {
                e.preventDefault();
                mapEl.style.outline = '';
                const file = e.dataTransfer?.files?.[0];
                if (!file) return;
                if (/\.(geojson|json|kml)$/i.test(file.name)) {
                    handleCustomOverlayUpload({ target: { files: [file], value: '' } });
                }
            });
        });

        // --- 3. SIDE-BY-SIDE ORIGINAL PDF PAGE PREVIEW & MULTIMODAL VISION ---
        let pdfSidePreviewPage = 1;

        function togglePdfSidePreview() {
            const panel = document.getElementById('pdfSidePreviewPanel');
            if (!panel) return;
            if (typeof currentPdfDoc === 'undefined' || !currentPdfDoc) {
                showToast('📄 Bitte zuerst eine PDF-Datei über «📂 Dokument → PDF im Browser» laden.', 'info');
                return;
            }
            const isVisible = panel.style.display !== 'none';
            panel.style.display = isVisible ? 'none' : 'flex';
            if (!isVisible) renderPdfSidePreviewPage(pdfSidePreviewPage);
        }

        async function renderPdfSidePreviewPage(pageNum) {
            if (typeof currentPdfDoc === 'undefined' || !currentPdfDoc) return;
            pdfSidePreviewPage = Math.max(1, Math.min(currentPdfDoc.numPages, pageNum));
            const canvas = document.getElementById('pdfSidePreviewCanvas');
            const label = document.getElementById('pdfSidePreviewLabel');
            if (!canvas) return;
            const page = await currentPdfDoc.getPage(pdfSidePreviewPage);
            const viewport = page.getViewport({ scale: 1.35 });
            canvas.width = viewport.width;
            canvas.height = viewport.height;
            await page.render({ canvasContext: canvas.getContext('2d'), viewport }).promise;
            if (label) label.innerText = `PDF-Seite ${pdfSidePreviewPage} / ${currentPdfDoc.numPages}`;
        }

        async function renderPdfPageToJpegBase64(pdfDoc, pageNum, scale = 1.6) {
            const page = await pdfDoc.getPage(pageNum);
            const viewport = page.getViewport({ scale });
            const canvas = document.createElement('canvas');
            canvas.width = viewport.width;
            canvas.height = viewport.height;
            await page.render({ canvasContext: canvas.getContext('2d'), viewport }).promise;
            return canvas.toDataURL('image/jpeg', 0.85).split(',')[1];
        }

        async function callGeminiVisionExtraction(pdfDoc, pdfPageNum, pageLabel) {
            const model = currentGeminiModel || 'gemini-2.5-flash';
            const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${geminiApiKey}`;
            const sysPrompt = buildArchaeologySystemPrompt();
            const base64Jpeg = await renderPdfPageToJpegBase64(pdfDoc, pdfPageNum);

            const resp = await fetch(url, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    contents: [{
                        role: 'user',
                        parts: [
                            { text: `Analysiere dieses Scan-Bild von Seite ${pageLabel} und extrahiere alle archäologischen Einträge exakt als JSON:` },
                            { inline_data: { mime_type: 'image/jpeg', data: base64Jpeg } }
                        ]
                    }],
                    system_instruction: { parts: [{ text: sysPrompt }] },
                    generationConfig: { temperature: 0.0, response_mime_type: 'application/json' }
                })
            });
            if (!resp.ok) {
                const errData = await resp.json().catch(() => ({}));
                throw new Error(errData.error?.message || `HTTP ${resp.status}`);
            }
            const jsonResp = await resp.json();
            const textContent = jsonResp.candidates?.[0]?.content?.parts?.[0]?.text || '{}';
            return JSON.parse(textContent.replace(/```json\s*/gi, '').replace(/```\s*$/gi, '').trim());
        }

        // --- 4. .ARCHAEO.JSON PROJECT SAVE / LOAD ---
        function saveArchaeoProjectFile() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) {
                showToast('Kein aktives Dokument zum Speichern.', 'error');
                return;
            }
            const payload = {
                format: 'archaeo-extract-project',
                version: '1.0',
                saved_at: new Date().toISOString(),
                profile: currentExtractionProfile,
                docKey: activeDocKey,
                document: docData,
                nonSkosCandidates: (typeof nonSkosCandidates !== 'undefined') ? nonSkosCandidates : [],
                customProfiles: loadCustomProfiles()
            };
            const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `${activeDocKey.replace(/[^a-zA-Z0-9_-]/g, '_')}.archaeo.json`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            showToast('💾 Projektdatei (.archaeo.json) gespeichert!', 'success');
        }

        function handleArchaeoProjectLoad(evt) {
            const file = evt.target.files?.[0];
            if (!file) return;
            const reader = new FileReader();
            reader.onload = (e) => {
                try {
                    const project = JSON.parse(e.target.result);
                    if (project.format !== 'archaeo-extract-project' || !project.document) {
                        throw new Error('Keine gültige .archaeo.json Projektdatei.');
                    }
                    if (project.customProfiles) {
                        const merged = { ...loadCustomProfiles(), ...project.customProfiles };
                        localStorage.setItem('archaeo_custom_profiles', JSON.stringify(merged));
                        refreshProfileDropdown();
                    }
                    const key = project.docKey || file.name;
                    EMBEDDED_DOCS[key] = project.document;
                    if (Array.isArray(project.nonSkosCandidates) && typeof nonSkosCandidates !== 'undefined') {
                        nonSkosCandidates = project.nonSkosCandidates;
                    }
                    if (typeof initDocumentsDropdown === 'function') initDocumentsDropdown();
                    const docSel = document.getElementById('docSelect');
                    if (docSel) docSel.value = key;
                    if (project.profile) setExtractionProfile(project.profile, true);
                    loadSelectedDocument(key);
                    showToast(`📂 Projekt «${project.document.title || key}» geladen!`, 'success');
                } catch (err) {
                    alert(`Projekt konnte nicht geladen werden: ${err.message}`);
                }
            };
            reader.readAsText(file);
            evt.target.value = '';
        }

        // --- 5. CIDOC-CRM / JSON-LD LINKED OPEN DATA EXPORT ---
        function exportCidocCrmJsonLd() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const activeRows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows
                : (docData.table_rows || []);
            const isCva = (currentExtractionProfile === 'cva') || docData.profile === 'cva';

            const graph = activeRows.map((r, idx) => {
                const datStr = Array.isArray(r.datierung) ? r.datierung.join(', ') : (r.datierung || '-');
                const [stYr, enYr] = (r.start_year !== undefined) ? [r.start_year, r.end_year] : parseChronologySpanJS(datStr);
                const node = {
                    '@id': `urn:archaeo-extract:${isCva ? 'cva' : 'bjb'}:${idx + 1}`,
                    '@type': isCva ? 'crm:E22_Human-Made_Object' : 'crm:E27_Site',
                    'rdfs:label': isCva ? (Array.isArray(r.funde) ? r.funde.join(', ') : r.funde) : `${r.ort || '-'} (${r.massnahme || '-'})`,
                    'crm:P4_has_time-span': {
                        '@type': 'crm:E52_Time-Span',
                        'rdfs:label': datStr,
                        'crm:P82a_begin_of_the_begin': stYr,
                        'crm:P82b_end_of_the_end': enYr
                    }
                };
                if (r.lat && r.lon) {
                    node['crm:P53_has_former_or_current_location'] = {
                        '@type': 'crm:E53_Place',
                        'rdfs:label': r.ort || '-',
                        'geo:asWKT': `POINT(${r.lon} ${r.lat})`,
                        'archaeo:uncertainty_m': r.uncertainty_m || 1500,
                        ...(r.pleiades_uri ? { 'owl:sameAs': r.pleiades_uri } : {})
                    };
                }
                return node;
            });

            const jsonld = {
                '@context': {
                    crm: 'http://www.cidoc-crm.org/cidoc-crm/',
                    rdfs: 'http://www.w3.org/2000/01/rdf-schema#',
                    geo: 'http://www.opengis.net/ont/geosparql#',
                    owl: 'http://www.w3.org/2002/07/owl#',
                    archaeo: 'http://vocabs.bcdh.uni-bonn.de/archaeo/'
                },
                '@graph': graph
            };

            const blob = new Blob([JSON.stringify(jsonld, null, 2)], { type: 'application/ld+json;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `${activeDocKey.replace(/[^a-zA-Z0-9_-]/g, '_')}_cidoc_crm.jsonld`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            showToast(`🔗 CIDOC-CRM JSON-LD (${graph.length} Entitäten) exportiert!`, 'success');
        }

        // --- 6. KEYBOARD REVIEW MODE (J/K navigate, V verify) ---
        let isReviewModeActive = false;

        function toggleReviewMode() {
            isReviewModeActive = !isReviewModeActive;
            const btn = document.getElementById('btnReviewMode');
            if (btn) {
                btn.style.background = isReviewModeActive ? '#059669' : '';
                btn.style.color = isReviewModeActive ? '#ffffff' : '';
                btn.innerText = isReviewModeActive ? '✅ Review aktiv (J/K/V)' : '🔍 Review-Modus';
            }
            showToast(isReviewModeActive
                ? '🔍 Review-Modus aktiv: Taste J (weiter), K (zurück), V (verifizieren).'
                : 'Review-Modus beendet.', 'info');
        }

        function stepReviewRow(delta) {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData.table_rows || []);
            if (!rows.length) return;
            const idx = rows.findIndex(r => r.id === currentActiveRowId);
            const nextIdx = (idx === -1) ? 0 : Math.max(0, Math.min(rows.length - 1, idx + delta));
            const target = rows[nextIdx];
            if (target) {
                selectActiveRow(target.id);
                const tr = document.getElementById(target.id);
                if (tr) tr.scrollIntoView({ behavior: 'smooth', block: 'center' });
            }
        }

        function toggleVerifyActiveRow() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData.table_rows || []);
            const row = rows.find(r => r.id === currentActiveRowId);
            if (!row) return;
            row.verified = !row.verified;
            const tr = document.getElementById(row.id);
            if (tr) tr.style.borderLeft = row.verified ? '4px solid #10b981' : '';
            saveManualState();
            showToast(row.verified ? `✅ «${row.ort}» als fachlich geprüft markiert!` : `Markierung für «${row.ort}» entfernt.`, 'success');
        }

        window.addEventListener('keydown', (e) => {
            if (!isReviewModeActive) return;
            if (['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
            if (e.key === 'j' || e.key === 'J') { e.preventDefault(); stepReviewRow(1); }
            else if (e.key === 'k' || e.key === 'K') { e.preventDefault(); stepReviewRow(-1); }
            else if (e.key === 'v' || e.key === 'V') { e.preventDefault(); toggleVerifyActiveRow(); }
        });
