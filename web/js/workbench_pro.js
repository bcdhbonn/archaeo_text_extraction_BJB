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

        // --- 7. 1-CLICK TERM/PLACE COLLECTOR -> W3C SKOS TURTLE (.ttl) EXPORT ---
        function addTermToSkosExportList(term, category = 'ort', note = '') {
            const clean = String(term || '').trim();
            if (!clean || clean.length < 2) return;
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            if (!docData.non_skos_candidates) docData.non_skos_candidates = [];

            const exists = docData.non_skos_candidates.some(
                c => (c.term || '').toLowerCase() === clean.toLowerCase() && (c.category || '').toLowerCase() === category.toLowerCase()
            );
            if (exists) {
                showToast(`🏷️ «${clean}» ist bereits in der SKOS-Export-Liste.`, 'info');
                return;
            }

            docData.non_skos_candidates.push({
                id: `cand_${Date.now()}_${Math.floor(Math.random() * 1000)}`,
                term: clean,
                category: category,
                page: '-',
                ort: activeDocKey || '-',
                note: note || `Aus Text angeklickt (${category})`,
                createdAt: new Date().toISOString()
            });
            if (typeof renderCandidatesTable === 'function') renderCandidatesTable();
            if (typeof saveManualState === 'function') saveManualState();
            if (typeof syncSkosExportMarksInText === 'function') syncSkosExportMarksInText();
            const badge = document.getElementById('candidateCountDisplay');
            if (badge) {
                badge.classList.remove('pop');
                void badge.offsetWidth;
                badge.classList.add('pop');
                setTimeout(() => badge.classList.remove('pop'), 260);
            }
            showToast(`🏷️ «${clean}» (${category}) in SKOS-Export-Liste aufgenommen!`, 'success');
        }

        function syncSkosExportMarksInText() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            const terms = new Set((docData?.non_skos_candidates || []).map(c => (c.term || '').toLowerCase().trim()));
            document.querySelectorAll('#textBody mark').forEach(m => {
                const t = (m.innerText || '').replace(/[📍🔵🟢🟡🟠🟣✓]/g, '').trim().toLowerCase();
                m.classList.toggle('in-skos-export', terms.has(t));
            });
        }

        function handleMarkSkosExportClick(mark) {
            if (!mark) return;
            const term = (mark.innerText || '').replace(/[📍🔵🟢🟡🟠🟣✓]/g, '').trim();
            let cat = 'fund';
            if (mark.classList.contains('ort')) cat = 'ort';
            else if (mark.classList.contains('datierung')) cat = 'datierung';
            else if (mark.classList.contains('befund')) cat = 'befund';
            else if (mark.classList.contains('aktivitaet')) return;
            addTermToSkosExportList(term, cat, `Angeklickt im Text (${cat})`);
        }

        function exportCandidatesAsSkosTTL() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            const list = docData?.non_skos_candidates || [];
            if (list.length === 0) {
                showToast('Die SKOS-Export-Liste ist leer. Klicke einfach einen Ort oder Begriff im Text an!', 'error');
                return;
            }

            const broaderByCat = {
                datierung: 'lvr:concept_4de8f3b0',
                befund: 'lvr:concept_4c5049c7',
                fund: 'lvr:concept_e9dddde8',
                ort: 'lvr:concept_orte'
            };

            const lines = [
                '@prefix skos: <http://www.w3.org/2004/02/skos/core#> .',
                '@prefix dct:  <http://purl.org/dc/terms/> .',
                '@prefix hector: <http://vocabs.bcdh.uni-bonn.de/hector/> .',
                '@prefix lvr:    <http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/> .',
                '',
                `# Exportiert aus ArchaeoExtract (${activeDocKey}) am ${new Date().toISOString()}`,
                ''
            ];

            list.forEach((c, idx) => {
                const slug = (c.term || `term_${idx}`)
                    .toLowerCase()
                    .replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
                    .replace(/[^a-z0-9]+/g, '_')
                    .replace(/^_|_$/g, '') || `concept_${idx + 1}`;
                const cat = (c.category || 'fund').toLowerCase();
                const broader = broaderByCat[cat] || 'lvr:concept_e9dddde8';
                const escLabel = String(c.term || '').replace(/\\/g, '\\\\').replace(/"/g, '\\"');
                const escNote = String(c.note || '').replace(/\\/g, '\\\\').replace(/"/g, '\\"');

                lines.push(`lvr:proposal_${slug}_${idx + 1} a skos:Concept ;`);
                lines.push(`    skos:inScheme lvr: ;`);
                lines.push(`    skos:prefLabel "${escLabel}"@de ;`);
                lines.push(`    skos:broader ${broader} ;`);
                if (escNote) {
                    lines.push(`    skos:scopeNote "${escNote}"@de ;`);
                }
                lines.push(`    dct:source "${String(activeDocKey || 'ArchaeoExtract').replace(/"/g, '\\"')}" .`);
                lines.push('');
            });

            const ttlStr = lines.join('\n');
            const blob = new Blob([ttlStr], { type: 'text/turtle;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `${(activeDocKey || 'skos_export').replace(/[^a-zA-Z0-9_-]/g, '_')}_skos_import.ttl`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            showToast(`📥 ${list.length} Begriffe als SKOS Turtle (.ttl) für den HECTOR SKOS Editor exportiert!`, 'success');
        }

        // Delegate 1-click on any highlighted place/entity mark in textBody (fallback for marks without inline onclick)
        document.addEventListener('DOMContentLoaded', () => {
            const tb = document.getElementById('textBody');
            if (!tb) return;
            tb.addEventListener('click', (e) => {
                const mark = e.target.closest('mark');
                if (!mark || mark.hasAttribute('onclick')) return;
                const sel = window.getSelection();
                if (sel && sel.toString().trim().length > 0) return; // Don't hijack drag selection
                handleMarkSkosExportClick(mark);
            });
        });


        // =====================================================================
        // RADICAL UX: Aa Popover, Modern Site Cards, Ctrl+K Palette, Map Auto-FlyTo
        // =====================================================================

        // --- A. Aa Typography Popover ---
        function toggleTypoPopover(evt) {
            if (evt) evt.stopPropagation();
            const pop = document.getElementById('typoPopover');
            if (pop) pop.classList.toggle('open');
        }
        document.addEventListener('click', () => {
            const pop = document.getElementById('typoPopover');
            if (pop) pop.classList.remove('open');
        });

        // --- B. Modern Archaeological Site Cards View (with Table Toggle) ---
        let currentTableDisplayMode = localStorage.getItem('archaeo_table_view') || 'cards';

        function setTableDisplayMode(mode) {
            currentTableDisplayMode = (mode === 'table') ? 'table' : 'cards';
            localStorage.setItem('archaeo_table_view', currentTableDisplayMode);
            const cardsEl = document.getElementById('siteCardsContainer');
            const tableEl = document.getElementById('classicTableWrapper');
            const btnC = document.getElementById('btnViewCards');
            const btnT = document.getElementById('btnViewTable');
            if (cardsEl) cardsEl.style.display = (currentTableDisplayMode === 'cards') ? 'flex' : 'none';
            if (tableEl) tableEl.style.display = (currentTableDisplayMode === 'table') ? 'block' : 'none';
            if (btnC) btnC.classList.toggle('active', currentTableDisplayMode === 'cards');
            if (btnT) btnT.classList.toggle('active', currentTableDisplayMode === 'table');
        }

        var currentCurationFilter = 'all';
        var hideLiteratureRefs = false;

        function setCurationFilter(mode) {
            currentCurationFilter = mode || 'all';
            document.querySelectorAll('#curationFilterPills .curation-pill').forEach(btn => {
                btn.classList.toggle('active', btn.getAttribute('data-cfilter') === currentCurationFilter);
            });
            if (typeof renderPipelineTable === 'function') renderPipelineTable();
        }

        function toggleHideLitRefs(checked) {
            hideLiteratureRefs = Boolean(checked);
            if (typeof renderPipelineTable === 'function') renderPipelineTable();
        }

        function splitChipsSafe(arr) {
            if (Array.isArray(arr)) return arr.map(x => String(x || '').trim()).filter(Boolean);
            // Strip "(Syn: ...)" and split on commas/semicolons outside parentheses
            const cleaned = String(arr || '').replace(/\s*\(Syn:[^)]*\)/gi, '');
            return cleaned.split(/[,;](?![^(]*\))/).map(x => x.trim()).filter(Boolean);
        }

        function isNumericDatingLabel(cleanLbl) {
            return /\d+\.\s*(?:[-–]|bis|und|u\.)|\b(?:jahrhundert|jh\.|hälfte|viertel|drittel|flavisch|augusteisch|trajanisch|hadrianisch|antoninisch|severisch|niederbieberhorizont)\b|\d{2,4}\s*[-–]\s*\d{2,4}/i.test(cleanLbl || '');
        }

        function rowHasGenuineNewSkos(r) {
            const genericBad = new Set(['-', 'none', 'nan', 'fund', 'befund', 'datierung']);
            for (const field of ['befunde', 'funde']) {
                for (const raw of splitChipsSafe(r[field])) {
                    if (/\(skos\)/i.test(raw)) continue;
                    const cl = raw.trim().toLowerCase();
                    if (cl && !genericBad.has(cl)) return true;
                }
            }
            return false;
        }

        function updateCurationCockpit(rows) {
            const all = rows || [];
            const verifiedCnt = all.filter(r => r.verified).length;
            const unverifiedCnt = all.length - verifiedCnt;
            const noGeoCnt = all.filter(r => !(r.lat && r.lon && !isNaN(parseFloat(r.lat)) && !isNaN(parseFloat(r.lon)))).length;
            const newSkosCnt = all.filter(r => rowHasGenuineNewSkos(r)).length;
            const uncCnt = all.filter(r => r.has_uncertainty).length;

            const txtEl = document.getElementById('curationProgressText');
            const fillEl = document.getElementById('curationProgressFill');
            if (txtEl) txtEl.innerText = `✓ ${verifiedCnt} / ${all.length} geprüft`;
            if (fillEl) fillEl.style.width = `${all.length ? Math.round((verifiedCnt / all.length) * 100) : 0}%`;

            const counts = { all: all.length, unverified: unverifiedCnt, nogeo: noGeoCnt, newskos: newSkosCnt, uncertain: uncCnt };
            const labels = { all: 'Alle', unverified: 'Ungeprüft', nogeo: '⚠️ Ohne Karte', newskos: '🏷️ Neu f. SKOS', uncertain: '❓ Unsicher' };
            document.querySelectorAll('#curationFilterPills .curation-pill').forEach(btn => {
                const k = btn.getAttribute('data-cfilter');
                if (k && labels[k]) btn.innerText = `${labels[k]} (${counts[k] || 0})`;
            });
        }

        function renderSiteCardsView(rows, filterQuery = '') {
            const container = document.getElementById('siteCardsContainer');
            if (!container) return;
            container.innerHTML = '';

            const isCva = (typeof currentExtractionProfile !== 'undefined' && currentExtractionProfile === 'cva');
            const q = (filterQuery || '').toLowerCase().trim();
            updateCurationCockpit(rows);

            const filtered = (rows || []).filter(r => {
                if (hideLiteratureRefs && r.is_literature_reference) return false;
                const hasGeo = Boolean(r.lat && r.lon && !isNaN(parseFloat(r.lat)) && !isNaN(parseFloat(r.lon)));
                if (currentCurationFilter === 'unverified' && r.verified) return false;
                if (currentCurationFilter === 'nogeo' && hasGeo) return false;
                if (currentCurationFilter === 'newskos' && !rowHasGenuineNewSkos(r)) return false;
                if (currentCurationFilter === 'uncertain' && !r.has_uncertainty) return false;
                if (!q) return true;
                const s = `${r.page} ${r.ort} ${r.kreis} ${r.massnahme} ${r.massnahme_art || ''} ${splitChipsSafe(r.datierung).join(' ')} ${splitChipsSafe(r.befunde).join(' ')} ${splitChipsSafe(r.funde).join(' ')}`.toLowerCase();
                return s.includes(q);
            });

            if (filtered.length === 0) {
                container.innerHTML = `<div style="text-align:center; padding:36px 16px; color:var(--text-muted); font-size:13px;">Keine Einträge für diesen Filter.</div>`;
                return;
            }

            filtered.forEach(r => {
                const hasGeo = Boolean(r.lat && r.lon && !isNaN(parseFloat(r.lat)) && !isNaN(parseFloat(r.lon)));
                const card = document.createElement('div');
                card.className = `site-card ${r.id === currentActiveRowId ? 'active-card' : ''} ${r.verified ? 'verified-card' : ''}`;
                card.id = `card_${r.id}`;
                card.onclick = () => {
                    setActiveMeasure(r.id);
                    scrollToMeasureInText(r.id);
                    document.querySelectorAll('.site-card.active-card').forEach(el => el.classList.remove('active-card'));
                    card.classList.add('active-card');
                };

                const renderGroup = (label, arr, cat, emptyText = '') => {
                    const genericBad = new Set(['-', 'none', 'nan', 'fund', 'fund (skos)', 'fund (objekt)', 'fund (objekt) (skos)', 'befund', 'befund (skos)', 'datierung', 'datierung (skos)']);
                    const rawList = splitChipsSafe(arr).filter(x => x && !genericBad.has(x.toLowerCase()));
                    // Deduplicate by normalized base term, preferring the (SKOS) version
                    const dedupMap = new Map();
                    rawList.forEach(x => {
                        const ck = x.replace(/\s*\(skos\)/gi, '').trim().toLowerCase();
                        if (!ck) return;
                        if (!dedupMap.has(ck) || (/\(skos\)/i.test(x) && !/\(skos\)/i.test(dedupMap.get(ck)))) {
                            dedupMap.set(ck, x);
                        }
                    });
                    const items = Array.from(dedupMap.values());
                    if (!items.length) {
                        return emptyText
                            ? `<div class="site-card-chip-group"><span class="site-card-group-label">${label}</span><span style="color:var(--text-subtle); font-style:italic; font-size:11px;">${emptyText}</span></div>`
                            : '';
                    }
                    const CHIP_CAP = 8;
                    const renderOneChip = (it, extraCls = '') => {
                        const isEmb = /\(emb\)/i.test(it);
                        const isSkos = /\(skos\)/i.test(it) || isEmb;
                        const cleanLbl = it.replace(/\s*\((?:skos|emb)\)/gi, '').trim();
                        const delBtn = `<span class="chip-del-x" onclick="event.stopPropagation(); removeTermByLabel('${r.id}', '${cat}', '${escapeHtml(cleanLbl)}')" title="Begriff aus Maßnahme entfernen & im Text demarkieren">×</span>`;
                        if (isEmb) {
                            const embBadge = `<span class="chip-emb-badge" title="Über Embedding-Ähnlichkeit auf HECTOR gemappt — bitte prüfen">≈ Emb</span>`;
                            return `<span class="badge-tag ${cat} ${extraCls}" style="border-style:dotted; border-color:#a78bfa;" title="≈ Embedding-Vorschlag (${cleanLbl}) · Klick zeigt im Text" onclick="event.stopPropagation(); focusTermInText('${r.id}', '${escapeHtml(cleanLbl)}')">${escapeHtml(cleanLbl)}${embBadge}${delBtn}</span>`;
                        }
                        // Exception-First: SKOS & numeric datings are calm defaults; ONLY genuine missing SKOS terms get dashed border + 1-click "+ SKOS"
                        const isGenuineMissing = !isCva && !isSkos && (cat === 'befund' || cat === 'fund') && !isNumericDatingLabel(cleanLbl);
                        if (isGenuineMissing) {
                            const addBtn = `<span class="skos-micro-new" title="Direkt in SKOS-Export-Liste (.ttl) aufnehmen" onclick="event.stopPropagation(); if(typeof addTermToSkosExportList==='function') addTermToSkosExportList('${escapeHtml(cleanLbl)}', '${cat}', 'Direkt von Site Card hinzugefügt');">+ SKOS</span>`;
                            return `<span class="badge-tag ${cat} badge-missing-skos ${extraCls}" title="Noch nicht im HECTOR SKOS · Klick zeigt im Text · '+ SKOS' für Export" onclick="event.stopPropagation(); focusTermInText('${r.id}', '${escapeHtml(cleanLbl)}')">${escapeHtml(cleanLbl)}${addBtn}${delBtn}</span>`;
                        }
                        const tip = isSkos ? `✓ Im HECTOR SKOS: ${cleanLbl}` : cleanLbl;
                        return `<span class="badge-tag ${cat} ${extraCls}" title="${escapeHtml(tip)}" onclick="event.stopPropagation(); focusTermInText('${r.id}', '${escapeHtml(cleanLbl)}')">${escapeHtml(cleanLbl)}${delBtn}</span>`;
                    };

                    const visibleHtml = items.slice(0, CHIP_CAP).map(it => renderOneChip(it)).join('');
                    const hiddenCount = items.length - CHIP_CAP;
                    const overflowHtml = hiddenCount > 0
                        ? `<span class="chip-overflow-wrap" style="display:none;">${items.slice(CHIP_CAP).map(it => renderOneChip(it)).join('')}</span>`
                          + `<button type="button" class="chip-more-btn" onclick="event.stopPropagation(); toggleChipOverflow(this, ${hiddenCount})">+${hiddenCount} weitere</button>`
                        : '';
                    return `<div class="site-card-chip-group"><span class="site-card-group-label">${label}</span>${visibleHtml}${overflowHtml}</div>`;
                };

                const geoBtn = hasGeo
                    ? `<button type="button" class="geo-badge-on" onclick="event.stopPropagation(); jumpToRowOnMap('${r.id}')" title="Auf Karte zeigen (${r.lat}, ${r.lon})">📍 Karte</button>`
                    : `<button type="button" class="geo-badge-off" onclick="event.stopPropagation(); jumpToRowOnMap('${r.id}')" title="Noch nicht verortet">⚠️ Ort?</button>`;

                const martIcons = {
                    'Prospektion': '📡', 'Baubeobachtung': '🏗️', 'Begehung': '🔎',
                    'Ausgrabung': '⛏️', 'Zufallsfund': '🎲', 'Literaturverweis': '📚', 'Unklar': '❔'
                };
                const martLabel = r.massnahme_art && r.massnahme_art !== '-' ? r.massnahme_art : '';
                const martBadge = martLabel
                    ? `<span class="site-card-id" style="background:${martLabel === 'Literaturverweis' ? '#f1f5f9' : 'var(--primary-light)'}; color:${martLabel === 'Literaturverweis' ? '#475569' : 'var(--primary)'}; border-color:transparent; font-family:inherit; font-weight:600;">${martIcons[martLabel] || '📌'} ${escapeHtml(martLabel)}</span>`
                    : '';
                const uncBadge = r.has_uncertainty
                    ? `<span class="site-card-id" style="background:#fffbeb; color:#b45309; border-color:#fcd34d;" title="Bericht enthält archäologische Unsicherheiten (wohl / vermutl. / evtl. / ?)">❓</span>`
                    : '';

                const buildItemTooltip = (it) => {
                    const lines = [`${it.nr}) ${it.label}${it.uncertain ? ' (unsicher)' : ''}`];
                    if (it.skos) lines.push(`SKOS: ${it.skos}`);
                    if (it.typ) lines.push(`Typ: ${it.typ}`);
                    if (it.role) lines.push(`Funktion: ${it.role}`);
                    if (it.burned) lines.push(`Brandzustand: ${it.burned}`);
                    if (it.ware) lines.push(`Ware/Material: ${it.ware}`);
                    if (it.details) lines.push(`Merkmale: ${it.details}`);
                    const sh = it.shards || {};
                    const shParts = Object.entries(sh).map(([k, v]) => `${v} ${k.toUpperCase()}`);
                    if (shParts.length) lines.push(`Scherben: ${shParts.join(', ')}`);
                    const ms = it.measurements || {};
                    const msParts = [];
                    if (ms.rdm_cm) msParts.push(`Rdm. ${ms.rdm_cm} cm`);
                    if (ms.bdm_cm) msParts.push(`Bdm. ${ms.bdm_cm} cm`);
                    if (ms.h_cm) msParts.push(`H. ${ms.h_cm} cm`);
                    if (msParts.length) lines.push(`Maße: ${msParts.join(' · ')}`);
                    if (it.anthropology && it.anthropology.summary) {
                        lines.push(`Anthropologie: ${it.anthropology.summary}${it.anthropology.note ? ' (' + it.anthropology.note + ')' : ''}`);
                    }
                    return lines.join('\n');
                };

                const renderSubcomplexAccordion = (rowObj) => {
                    const cxs = rowObj.subcomplexes;
                    if (!Array.isArray(cxs) || cxs.length === 0) return '';
                    const gravesCnt = rowObj.total_graves || 0;
                    const uncCnt = rowObj.total_uncertain_complexes || 0;
                    const otherCnt = cxs.length - gravesCnt - uncCnt;
                    const summaryParts = [];
                    if (gravesCnt > 0) summaryParts.push(`${gravesCnt} ${gravesCnt === 1 ? 'Grab' : 'Gräber'}`);
                    if (uncCnt > 0) summaryParts.push(`${uncCnt} unsichere Komplexe`);
                    if (otherCnt > 0) summaryParts.push(`${otherCnt} Befunde`);
                    const totalItems = rowObj.total_items || cxs.reduce((acc, c) => acc + (c.items || []).length, 0);

                    const rowsHtml = cxs.map(cx => {
                        const meta = [cx.stelle_nr, cx.fund_nr].filter(Boolean).join(' · ');
                        const anthSummary = cx.anthropology && cx.anthropology.summary ? cx.anthropology.summary : '';
                        const roleBadgeMap = {
                            'Urne': 'cx-role-urne',
                            'Primärbeigabe': 'cx-role-prim',
                            'Sekundärbeigabe': 'cx-role-sek',
                            'Leichenbrand': 'cx-role-anthro'
                        };
                        const itemsHtml = (cx.items || []).filter(it => it.role !== 'Leichenbrand').map(it => {
                            const roleShort = it.role === 'Primärbeigabe' ? 'Primär' : (it.role === 'Sekundärbeigabe' ? 'Sekundär' : (it.role || ''));
                            const roleCls = roleBadgeMap[it.role] || '';
                            const roleSpan = roleShort ? `<span class="cx-role-tag ${roleCls}">${escapeHtml(roleShort)}</span>` : '';
                            const typSpan = it.typ ? `<span class="cx-typ-tag">${escapeHtml(it.typ)}</span>` : '';
                            const qMark = it.uncertain ? '<span class="cx-qmark" title="Unsichere Ansprache">?</span>' : '';
                            return `<span class="cx-item-pill ${it.uncertain ? 'is-uncertain' : ''}" title="${escapeHtml(buildItemTooltip(it))}">${escapeHtml(it.label)}${qMark}${typSpan}${roleSpan}</span>`;
                        }).join('');

                        return `
                        <div class="cx-row ${cx.uncertain ? 'cx-uncertain' : ''}" data-uncertain="${cx.uncertain ? '1' : '0'}" onclick="event.stopPropagation(); focusTermInText('${rowObj.id}', '${escapeHtml(cx.anchor_text || cx.label)}')">
                            <div class="cx-row-head">
                                <div class="cx-row-title">
                                    <span class="cx-label">${escapeHtml(cx.label)}${cx.uncertain ? ' <span class="cx-qmark" title="Befund unsicher">?</span>' : ''}</span>
                                    ${meta ? `<span class="cx-meta">${escapeHtml(meta)}</span>` : ''}
                                    ${cx.dating_norm ? `<span class="badge-tag datierung" style="font-size:10px; padding:1px 6px;">${escapeHtml(cx.dating_norm)}</span>` : ''}
                                    ${anthSummary ? `<span class="cx-anthro-badge" title="${escapeHtml((cx.anthropology && cx.anthropology.note) || 'Anthropologische Bestimmung')}">🦴 ${escapeHtml(anthSummary)}</span>` : ''}
                                </div>
                                <button type="button" class="btn-outline" style="font-size:10px; padding:1px 6px;" title="Kontext-Graph für ${escapeHtml(cx.label)} öffnen" onclick="event.stopPropagation(); openMeasureGraphModal('${rowObj.id}', '${escapeHtml(cx.id)}')">🕸️</button>
                            </div>
                            ${itemsHtml ? `<div class="cx-items-wrap">${itemsHtml}</div>` : ''}
                        </div>`;
                    }).join('');

                    return `
                    <div class="cx-accordion" onclick="event.stopPropagation()">
                        <div class="cx-accordion-head" onclick="toggleSubcomplexAccordion(this)">
                            <span class="cx-accordion-title">▸ <strong>${escapeHtml(summaryParts.join(' · '))}</strong> <span style="color:var(--text-muted); font-weight:400;">(${totalItems} Fundstücke)</span></span>
                            ${uncCnt > 0 ? `<label class="cx-safe-filter" onclick="event.stopPropagation()"><input type="checkbox" onchange="filterSubcomplexUncertain(this)"> Nur sichere</label>` : ''}
                        </div>
                        <div class="cx-accordion-body" style="display:none;">
                            ${rowsHtml}
                        </div>
                    </div>`;
                };

                card.innerHTML = `
                    <div class="site-card-header">
                        <div class="site-card-title-group">
                            <div class="site-card-ort">
                                <span>${escapeHtml(r.ort || 'Unbekannt')}</span>
                                ${r.massnahme && r.massnahme !== '-' ? `<span class="site-card-id">${escapeHtml(r.massnahme)}</span>` : ''}
                                ${martBadge}
                                ${uncBadge}
                            </div>
                            <div class="site-card-meta">
                                ${r.kreis && r.kreis !== '-' ? `<span>${escapeHtml(r.kreis)}</span><span>·</span>` : ''}
                                <span>S. ${escapeHtml(r.page || '-')}</span>
                                ${r.verified ? `<span style="color:var(--success); font-weight:700;">· ✓ Geprüft</span>` : ''}
                            </div>
                        </div>
                        <div class="site-card-actions">
                            ${isCva ? `<button type="button" class="btn-outline card-secondary-action" onclick="event.stopPropagation(); openCvaPlateModal('${escapeHtml(r.tafel || '')}', '${escapeHtml(r.katalognr || '')}')" style="font-size:10.5px; padding:2px 7px;" title="CVA-Tafelbild mit erkannten Formen, Figuren & Motiven öffnen">🖼️ Tafel</button>` : ''}
                            <button type="button" class="btn-outline card-secondary-action" onclick="event.stopPropagation(); openQuickEditRowModal('${r.id}')" style="font-size:10.5px; padding:2px 6px;" title="Eintrag für Goldstandard korrigieren">✏️</button>
                            <button type="button" class="btn-outline card-secondary-action" onclick="event.stopPropagation(); openMeasureGraphModal('${r.id}')" style="font-size:10.5px; padding:2px 7px;" title="Semantischen Zusammenhangs-Graphen öffnen">🕸️ Graph</button>
                            <button type="button" class="${r.verified ? 'geo-badge-on' : 'btn-outline'}" onclick="event.stopPropagation(); toggleRowVerified('${r.id}')" style="font-size:10.5px; padding:2px 7px;" title="Als geprüft für Goldstandard markieren (Taste V im Review-Modus)">${r.verified ? '✓ Geprüft' : '✓'}</button>
                            ${geoBtn}
                            <button type="button" class="btn-icon card-secondary-action" onclick="event.stopPropagation(); scrollToMeasureInText('${r.id}')" title="Im Text zeigen">🔍</button>
                        </div>
                    </div>
                    <div class="site-card-chips">
                        ${renderGroup(isCva ? 'Stil' : 'Zeit', r.datierung, 'datierung')}
                        ${(!isCva && r.start_year != null && r.end_year != null) ? `<div style="font-size:10.5px; color:var(--text-muted); margin:-2px 0 2px 54px;">⏳ ${r.start_year < 0 ? Math.abs(r.start_year) + ' v. Chr.' : r.start_year} – ${r.end_year < 0 ? Math.abs(r.end_year) + ' v. Chr.' : r.end_year + ' n. Chr.'}</div>` : ''}
                        ${renderGroup(isCva ? 'Maße' : 'Befund', r.befunde, 'befund', isCva ? '' : 'keine Befunde')}
                        ${renderGroup(isCva ? 'Form' : 'Fund', r.funde, 'fund', isCva ? '' : 'keine Funde')}
                        ${isCva && Array.isArray(r.figuren) && r.figuren.length ? renderGroup('Figuren', r.figuren, 'befund') : ''}
                        ${isCva && Array.isArray(r.motive) && r.motive.length ? renderGroup('Motive', r.motive, 'datierung') : ''}
                    </div>
                    ${renderSubcomplexAccordion(r)}
                `;
                container.appendChild(card);
            });
        }

        function toggleChipOverflow(btnEl, hiddenCount) {
            const wrap = btnEl.previousElementSibling;
            if (!wrap) return;
            const isHidden = wrap.style.display === 'none';
            wrap.style.display = isHidden ? 'contents' : 'none';
            btnEl.innerText = isHidden ? 'weniger' : `+${hiddenCount} weitere`;
        }

        function toggleSubcomplexAccordion(headEl) {
            const body = headEl.nextElementSibling;
            if (!body) return;
            const isOpen = body.style.display !== 'none';
            body.style.display = isOpen ? 'none' : 'flex';
            const titleEl = headEl.querySelector('.cx-accordion-title');
            if (titleEl) {
                titleEl.innerHTML = titleEl.innerHTML.replace(isOpen ? '▾' : '▸', isOpen ? '▸' : '▾');
            }
        }

        function filterSubcomplexUncertain(checkboxEl) {
            const acc = checkboxEl.closest('.cx-accordion');
            if (!acc) return;
            const onlySafe = checkboxEl.checked;
            acc.querySelectorAll('.cx-row[data-uncertain="1"]').forEach(el => {
                el.style.display = onlySafe ? 'none' : '';
            });
        }

        function toggleRowVerified(rowId) {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData.table_rows || []);
            const r = rows.find(x => x.id === rowId);
            if (!r) return;
            r.verified = !r.verified;
            if (typeof renderPipelineTable === 'function') renderPipelineTable();
        }

        let quickEditRowId = null;

        function openQuickEditRowModal(rowId) {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData.table_rows || []);
            const r = rows.find(x => x.id === rowId);
            if (!r) return;
            quickEditRowId = rowId;

            const toStr = (v) => Array.isArray(v) ? v.join(', ') : String(v || '');
            document.getElementById('qeOrt').value = r.ort || '';
            document.getElementById('qeKreis').value = r.kreis || '';
            document.getElementById('qeMassnahme').value = r.massnahme || '';
            document.getElementById('qeMassnahmeArt').value = r.massnahme_art || '';
            document.getElementById('qeDatierung').value = toStr(r.datierung);
            document.getElementById('qeBefunde').value = toStr(r.befunde);
            document.getElementById('qeFunde').value = toStr(r.funde);
            const modal = document.getElementById('quickEditRowModal');
            if (modal) modal.classList.add('open');
        }

        function closeQuickEditRowModal() {
            const modal = document.getElementById('quickEditRowModal');
            if (modal) modal.classList.remove('open');
            quickEditRowId = null;
        }

        // Recompute row.start_year & row.end_year live in the browser whenever datierung is edited
        function recomputeRowChronology(row) {
            if (!row) return;
            const raw = Array.isArray(row.datierung) ? row.datierung.join(', ') : String(row.datierung || '');
            const low = raw.toLowerCase();
            const isBc = /v\.\s*chr/.test(low);
            let st = null, en = null;

            const mYr = low.match(/(\d{2,4})\s*[–\-/]\s*(\d{2,4})\s*(v\.\s*chr\.?|n\.\s*chr\.?)?/);
            const mCR = low.match(/(\d{1,2})\.\s*(?:und|u\.|bis|[–\-/])\s*(?:(?:anfang|mitte|ende)\s+(?:des\s+)?)?(\d{1,2})\.\s*(?:jhs?\.?|jahrh)/);
            const mHalf = low.match(/(1\.|erste[ns]?|2\.|zweite[ns]?)\s*hälfte\s*(?:des\s+)?(\d{1,2})\.\s*(?:jhs?\.?|jahrh)/);
            const mCent = low.match(/(\d{1,2})\.\s*(?:jhs?\.?|jahrh)/);

            if (mYr) {
                const y1 = parseInt(mYr[1], 10), y2 = parseInt(mYr[2], 10);
                const bc = (mYr[3] && mYr[3].includes('v.')) || (!mYr[3] && y1 > y2);
                st = bc ? -Math.max(y1, y2) : Math.min(y1, y2);
                en = bc ? -Math.min(y1, y2) : Math.max(y1, y2);
            } else if (mCR) {
                const c1 = parseInt(mCR[1], 10), c2 = parseInt(mCR[2], 10);
                st = isBc ? -Math.max(c1, c2) * 100 : (Math.min(c1, c2) - 1) * 100;
                en = isBc ? -(Math.min(c1, c2) - 1) * 100 : Math.max(c1, c2) * 100;
            } else if (mHalf) {
                const c = parseInt(mHalf[2], 10);
                const first = mHalf[1].includes('1') || mHalf[1].includes('erste');
                const base = isBc ? -c * 100 : (c - 1) * 100;
                st = first ? base : base + 50;
                en = first ? base + 50 : base + 100;
            } else if (mCent) {
                const c = parseInt(mCent[1], 10);
                st = isBc ? -c * 100 : (c - 1) * 100;
                en = isBc ? -(c - 1) * 100 : c * 100;
            } else if (low.includes('frühflavisch')) { st = 69; en = 85; }
            else if (low.includes('flavisch')) { st = 69; en = 96; }
            else if (low.includes('niederbieberhorizont')) { st = 190; en = 260; }
            else if (low.includes('augusteisch-tiberisch')) { st = -27; en = 37; }
            else if (low.includes('frührömisch')) { st = -30; en = 70; }
            else if (low.includes('spätrömisch')) { st = 284; en = 450; }
            else if (low.includes('römisch') || low.includes('kaiserzeit')) { st = -50; en = 450; }

            row.start_year = st;
            row.end_year = en;
        }

        function saveQuickEditRow(markVerified = true) {
            if (!quickEditRowId) return;
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData.table_rows || []);
            const r = rows.find(x => x.id === quickEditRowId);
            if (!r) return;

            const toArrOrStr = (val, orig) => {
                const parts = String(val || '').split(/[,;]/).map(s => s.trim()).filter(Boolean);
                return Array.isArray(orig) ? (parts.length ? parts : ['-']) : (parts.join(', ') || '-');
            };
            r.ort = document.getElementById('qeOrt').value.trim() || '-';
            r.kreis = document.getElementById('qeKreis').value.trim() || '-';
            r.massnahme = document.getElementById('qeMassnahme').value.trim() || '-';
            r.massnahme_art = document.getElementById('qeMassnahmeArt').value.trim() || '-';
            r.datierung = toArrOrStr(document.getElementById('qeDatierung').value, r.datierung);
            r.befunde = toArrOrStr(document.getElementById('qeBefunde').value, r.befunde);
            r.funde = toArrOrStr(document.getElementById('qeFunde').value, r.funde);
            recomputeRowChronology(r);
            if (markVerified) r.verified = true;

            closeQuickEditRowModal();
            if (typeof renderPipelineTable === 'function') renderPipelineTable();
            if (typeof showToast === 'function') showToast(`✓ ${r.ort} gespeichert${markVerified ? ' & geprüft' : ''}`, 'success');
        }

        // --- C. Command Palette (Ctrl+K / Cmd+K) ---
        let cmdPaletteItems = [];
        let cmdPaletteIdx = 0;

        function buildCommandPaletteCatalog() {
            const items = [
                { icon: '🗺️', label: 'GIS-Karte öffnen', cat: 'Ansicht', run: () => switchSidebarTab('map') },
                { icon: '📊', label: 'Fundstellen-Ansicht öffnen', cat: 'Ansicht', run: () => switchSidebarTab('table') },
                { icon: '🏷️', label: 'SKOS-Export-Liste öffnen', cat: 'Ansicht', run: () => switchSidebarTab('candidates') },
                { icon: '🃏', label: 'Ansicht: Moderne Fundstellen-Karten', cat: 'Layout', run: () => { switchSidebarTab('table'); setTableDisplayMode('cards'); } },
                { icon: '📋', label: 'Ansicht: Klassische 7-Spalten-Tabelle', cat: 'Layout', run: () => { switchSidebarTab('table'); setTableDisplayMode('table'); } },
                { icon: '🌓', label: 'Dark / Light Mode umschalten', cat: 'Design', run: () => toggleTheme() },
                { icon: '🤖', label: 'Modus: Pipeline-Vorschau', cat: 'Modus', run: () => setAnnotationMode('pipeline') },
                { icon: '✍️', label: 'Modus: Hand-Annotation', cat: 'Modus', run: () => setAnnotationMode('manual') },
                { icon: '🔍', label: 'Tastatur-Review-Modus (J/K/V) umschalten', cat: 'Workflow', run: () => toggleReviewMode() },
                { icon: '⚡', label: 'Alle Orte automatisch georeferenzieren', cat: 'GIS', run: () => { switchSidebarTab('map'); runBatchGeoreferencing(); } },
                { icon: '📥', label: 'SKOS-Liste als Turtle (.ttl) exportieren', cat: 'Export', run: () => exportCandidatesAsSkosTTL() },
                { icon: '🗺️', label: 'QGIS GeoJSON exportieren', cat: 'Export', run: () => exportQgisGeoJSON() },
                { icon: '🏆', label: 'Goldstandard JSON (nur ✓ Geprüft) exportieren', cat: 'Export', run: () => exportGoldStandardJSON() },
                { icon: '📊', label: 'CSV (Teilkomplexe / Gräber, normalisiert) exportieren', cat: 'Export', run: () => exportSubcomplexesCSV() },
                { icon: '🔗', label: 'CIDOC-CRM JSON-LD exportieren', cat: 'Export', run: () => exportCidocCrmJsonLd() },
                { icon: '🌐', label: 'NFDI4Objects Knowledge Graph (.ttl) exportieren', cat: 'Export', run: () => exportN4oTurtle() },
                { icon: '💾', label: 'Projekt speichern (.archaeo.json)', cat: 'Projekt', run: () => saveArchaeoProjectFile() },
                { icon: '🧩', label: 'Profile verwalten / JSON importieren', cat: 'Profil', run: () => openProfileManagerModal() },
                { icon: '🖼️', label: 'CVA Tafel-Viewer (Formen, Figuren & Motive auf Bildern)', cat: 'CVA', run: () => openCvaPlateModal() },
                { icon: '📄', label: 'Original-PDF-Scan ein-/ausblenden', cat: 'PDF', run: () => togglePdfSidePreview() }
            ];

            Object.entries(EMBEDDED_DOCS || {}).forEach(([k, d]) => {
                items.push({
                    icon: d.profile === 'cva' ? '🏺' : '📖',
                    label: `Dokument öffnen: ${d.title || k}`,
                    cat: 'Dokument',
                    run: () => { const sel = document.getElementById('docSelect'); if (sel) sel.value = k; loadSelectedDocument(k); }
                });
            });

            const docData = EMBEDDED_DOCS[activeDocKey];
            const rows = (docData?.table_rows || []).slice(0, 40);
            rows.forEach(r => {
                if (r.ort && r.ort !== '-') {
                    items.push({
                        icon: '📍',
                        label: `${r.ort} ${r.massnahme && r.massnahme !== '-' ? '(' + r.massnahme + ')' : ''}`,
                        cat: 'Fundstelle',
                        run: () => { setActiveMeasure(r.id); scrollToMeasureInText(r.id); }
                    });
                }
            });
            return items;
        }

        function openCommandPalette() {
            const modal = document.getElementById('commandPaletteModal');
            const input = document.getElementById('cmdPaletteInput');
            if (!modal || !input) return;
            modal.classList.add('open');
            input.value = '';
            cmdPaletteIdx = 0;
            renderCommandPaletteList('');
            setTimeout(() => input.focus(), 30);
        }

        function closeCommandPalette() {
            const modal = document.getElementById('commandPaletteModal');
            if (modal) modal.classList.remove('open');
        }

        function renderCommandPaletteList(query) {
            const listEl = document.getElementById('cmdPaletteList');
            if (!listEl) return;
            const q = (query || '').toLowerCase().trim();
            const all = buildCommandPaletteCatalog();
            cmdPaletteItems = q ? all.filter(it => `${it.label} ${it.cat}`.toLowerCase().includes(q)).slice(0, 14) : all.slice(0, 12);
            cmdPaletteIdx = 0;
            listEl.innerHTML = cmdPaletteItems.map((it, idx) => `
                <div class="cmd-palette-item ${idx === 0 ? 'active' : ''}" onclick="executeCommandPaletteItem(${idx})">
                    <span>${it.icon} ${escapeHtml(it.label)}</span>
                    <span class="cmd-palette-cat">${escapeHtml(it.cat)}</span>
                </div>
            `).join('') || `<div style="padding:18px; text-align:center; color:var(--text-muted); font-size:12.5px;">Kein passender Befehl.</div>`;
        }

        function executeCommandPaletteItem(idx) {
            const item = cmdPaletteItems[idx];
            closeCommandPalette();
            if (item && typeof item.run === 'function') item.run();
        }

        function handleCommandPaletteKey(e) {
            if (e.key === 'Escape') { closeCommandPalette(); return; }
            if (e.key === 'ArrowDown') {
                e.preventDefault();
                cmdPaletteIdx = Math.min(cmdPaletteItems.length - 1, cmdPaletteIdx + 1);
                document.querySelectorAll('.cmd-palette-item').forEach((el, i) => el.classList.toggle('active', i === cmdPaletteIdx));
            } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                cmdPaletteIdx = Math.max(0, cmdPaletteIdx - 1);
                document.querySelectorAll('.cmd-palette-item').forEach((el, i) => el.classList.toggle('active', i === cmdPaletteIdx));
            } else if (e.key === 'Enter') {
                e.preventDefault();
                executeCommandPaletteItem(cmdPaletteIdx);
            }
        }

        window.addEventListener('keydown', (e) => {
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
                e.preventDefault();
                const modal = document.getElementById('commandPaletteModal');
                if (modal && modal.classList.contains('open')) closeCommandPalette();
                else openCommandPalette();
            }
        });

        // --- D. Live Text-Scroll -> Table/Cards & GIS Map Auto-FlyTo Sync ---
        let _scrollFlyTimer = null;
        let _scrollTableTimer = null;
        let _lastFlownKey = '';
        let _lastSyncedRowId = '';
        window._suppressScrollSyncUntil = 0;

        document.addEventListener('DOMContentLoaded', () => {
            setTableDisplayMode(currentTableDisplayMode);
            document.body.classList.toggle('mode-pipeline', currentAnnotationMode === 'pipeline');

            const wrapper = document.getElementById('textBodyWrapper');
            if (!wrapper) return;
            wrapper.addEventListener('scroll', () => {
                // 1. Live Text-Scroll -> Site Cards / Table Sync
                if (Date.now() > (window._suppressScrollSyncUntil || 0)) {
                    clearTimeout(_scrollTableTimer);
                    _scrollTableTimer = setTimeout(() => {
                        const wrapRect = wrapper.getBoundingClientRect();
                        const banners = wrapper.querySelectorAll('.measure-banner');
                        let topRowId = null;
                        for (const b of banners) {
                            const r = b.getBoundingClientRect();
                            if (r.top <= wrapRect.top + 140) {
                                topRowId = b.getAttribute('data-row');
                            } else {
                                break;
                            }
                        }
                        if (topRowId && topRowId !== _lastSyncedRowId) {
                            _lastSyncedRowId = topRowId;
                            setActiveMeasure(topRowId);
                            const cardEl = document.getElementById(`card_${topRowId}`);
                            const tblEl = document.getElementById(`tbl_${topRowId}`);
                            document.querySelectorAll('.site-card.active-card').forEach(el => el.classList.remove('active-card'));
                            if (cardEl && cardEl.offsetParent !== null) {
                                cardEl.classList.add('active-card');
                                cardEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                            } else if (tblEl && tblEl.offsetParent !== null) {
                                tblEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                            }
                        }
                    }, 120);
                }

                // 2. Live Text-Scroll -> GIS Map Auto-FlyTo Sync
                const mapTab = document.getElementById('tabContentMap');
                const chkFly = document.getElementById('chkMapAutoFly');
                if (!mapTab || !mapTab.classList.contains('active') || !chkFly || !chkFly.checked || !leafletMapInstance) return;

                clearTimeout(_scrollFlyTimer);
                _scrollFlyTimer = setTimeout(() => {
                    const wrapRect = wrapper.getBoundingClientRect();
                    const marks = wrapper.querySelectorAll('mark.ort, .measure-banner');
                    for (const el of marks) {
                        const r = el.getBoundingClientRect();
                        if (r.top >= wrapRect.top - 10 && r.top <= wrapRect.top + 240) {
                            const txt = (el.innerText || '').replace(/[📍✓]/g, '').trim();
                            if (!txt || txt === _lastFlownKey) return;
                            const resolved = resolveRowCoordinatesOffline({ ort: txt, massnahme: txt });
                            if (resolved && resolved.lat && resolved.lon) {
                                _lastFlownKey = txt;
                                leafletMapInstance.flyTo([resolved.lat, resolved.lon], 13, { duration: 0.75 });
                                const coordDisplay = document.getElementById('mapSelectedCoordsDisplay');
                                if (coordDisplay) coordDisplay.innerText = `🧭 Auto-Fly: ${txt}`;
                            }
                            return;
                        }
                    }
                }, 260);
            });
        });
