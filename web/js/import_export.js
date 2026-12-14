        // ==========================================
        // EXPORT FUNCTIONS (PIPELINE CSV MATCHING)
        // ==========================================

        // Export Verified Rows across all loaded documents as Gold Standard JSON (compatible with eval_harness.py)
        function exportGoldStandardJSON() {
            const goldRecords = [];
            const joinNorm = (v) => {
                if (Array.isArray(v)) {
                    const clean = v.map(x => String(x || '').trim()).filter(x => x && x !== '-');
                    return clean.length ? clean.join(', ') : '-';
                }
                const s = String(v || '').trim();
                return s || '-';
            };

            Object.entries(EMBEDDED_DOCS || {}).forEach(([docKey, docData]) => {
                if (!docData) return;
                const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                    ? docData.manual_table_rows
                    : (docData.table_rows || []);
                rows.forEach(r => {
                    if (!r.verified) return;
                    goldRecords.push({
                        source_doc: docKey,
                        profile: docData.profile || 'bjb',
                        id: r.id,
                        page: r.page || '-',
                        ort: r.ort || '-',
                        kreis: r.kreis || '-',
                        massnahme_id: r.massnahme || '-',
                        massnahme_art: r.massnahme_art || '-',
                        datierung_norm: joinNorm(r.datierung),
                        start_year: r.start_year != null ? Number(r.start_year) : null,
                        end_year: r.end_year != null ? Number(r.end_year) : null,
                        befunde_norm: joinNorm(r.befunde),
                        funde_norm: joinNorm(r.funde),
                        is_literature_reference: Boolean(r.is_literature_reference),
                        has_uncertainty: Boolean(r.has_uncertainty),
                        lat: r.lat != null && r.lat !== '' ? Number(r.lat) : null,
                        lon: r.lon != null && r.lon !== '' ? Number(r.lon) : null,
                        verified: true
                    });
                });
            });

            if (goldRecords.length === 0) {
                alert('Noch keine Maßnahmen als "✓ Geprüft" markiert!\n\nKlicke auf einer Fundstellen-Karte auf "✓" (oder drücke im Review-Modus die Taste V), um geprüfte Einträge in den Goldstandard aufzunehmen.');
                return;
            }

            const blob = new Blob([JSON.stringify(goldRecords, null, 2)], { type: 'application/json;charset=utf-8;' });
            const a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = `gold_bjb_v1_${goldRecords.length}rows.json`;
            a.click();
        }

        // Export active document as NFDI4Objects (N4O) RDF/Turtle (CIDOC-CRM + CRMarchaeo + GeoSPARQL + PROV-O + HECTOR URIs)
        function exportN4oTurtle() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows
                : (docData.table_rows || []);
            const escLit = (s) => String(s || '').replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\r?\n/g, ' ');
            const slug = (s) => String(s || 'item').replace(/[^a-zA-Z0-9_-]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 56) || 'item';
            const lookupHectorUri = (term) => {
                const key = String(term || '').replace(/\s*\(skos\)\s*$/i, '').trim().toLowerCase();
                if (!key || typeof activeLocalVocab === 'undefined') return '';
                for (const cat of Object.keys(activeLocalVocab || {})) {
                    for (const it of (activeLocalVocab[cat] || [])) {
                        if (String(it.term || '').toLowerCase() === key && it.uri) return it.uri;
                        if (Array.isArray(it.alt) && it.alt.some(a => String(a || '').toLowerCase() === key) && it.uri) return it.uri;
                    }
                }
                return '';
            };
            const splitTerms = (val) => {
                const raw = Array.isArray(val) ? val.join(', ') : String(val || '');
                return raw.split(/[,;|]+/).map(t => t.replace(/\s*\(skos\)\s*$/i, '').trim()).filter(t => t && t !== '-');
            };

            const docSlug = slug(activeDocKey);
            const lines = [
                '@prefix crm: <http://www.cidoc-crm.org/cidoc-crm/> .',
                '@prefix crmarchaeo: <http://www.cidoc-crm.org/extensions/crmarchaeo/> .',
                '@prefix crmsci: <http://www.cidoc-crm.org/extensions/crmsci/> .',
                '@prefix geo: <http://www.opengis.net/ont/geosparql#> .',
                '@prefix prov: <http://www.w3.org/ns/prov#> .',
                '@prefix dct: <http://purl.org/dc/terms/> .',
                '@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .',
                '@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .',
                '@prefix bjb: <https://data.bcdh.uni-bonn.de/archaeoextract/bjb/> .',
                '',
                'bjb:agent_ArchaeoExtract a prov:SoftwareAgent ; rdfs:label "ArchaeoExtract Hybrid SKOS+Embedding Pipeline"@en .',
                `bjb:source_${docSlug} a prov:Entity ; dct:title "${escLit(activeDocKey)}" .`,
                ''
            ];

            rows.forEach((r, idx) => {
                const i = idx + 1;
                const ev = `bjb:event_${docSlug}_${i}`;
                const pl = `bjb:place_${docSlug}_${i}`;
                const ort = r.ort || '-';
                const mid = r.massnahme || '-';
                const mart = r.massnahme_art || 'Untersuchung';
                const extraType = mart.toLowerCase() === 'ausgrabung' ? ', crmarchaeo:A1_Excavation_Process_Unit' : '';
                lines.push(`${ev} a crmsci:S19_Encounter_Event${extraType} ;`);
                lines.push(`    rdfs:label "${escLit(mid !== '-' ? `${ort} (${mid})` : ort)}"@de ;`);
                lines.push(`    crm:P2_has_type "${escLit(mart)}"@de ;`);
                lines.push(`    crm:P7_took_place_at ${pl} ;`);
                lines.push(`    prov:wasDerivedFrom bjb:source_${docSlug} ;`);
                lines.push(`    prov:wasAttributedTo bjb:agent_ArchaeoExtract ;`);
                if (r.page && r.page !== '-') lines.push(`    dct:bibliographicCitation "${escLit(activeDocKey + ', S. ' + r.page)}" ;`);
                if (r.verified) lines.push(`    bjb:verified true ;`);
                if (r.has_uncertainty) lines.push(`    bjb:hasUncertainty true ;`);

                const dats = splitTerms(r.datierung);
                if (dats.length || r.start_year != null || r.end_year != null) {
                    lines.push(`    crm:P4_has_time-span bjb:timespan_${docSlug}_${i} ;`);
                }
                const befs = splitTerms(r.befunde);
                befs.forEach((b, bi) => lines.push(`    crmarchaeo:AP15_is_or_contains_remains_of bjb:feature_${docSlug}_${i}_${bi + 1} ;`));
                const fnds = splitTerms(r.funde);
                fnds.forEach((f, fi) => lines.push(`    crmsci:O19_has_found_object bjb:object_${docSlug}_${i}_${fi + 1} ;`));
                lines[lines.length - 1] = lines[lines.length - 1].replace(/ ;$/, ' .');

                lines.push(`${pl} a crm:E53_Place ; rdfs:label "${escLit(r.kreis && r.kreis !== '-' ? `${ort}, ${r.kreis}` : ort)}"@de` +
                    (r.lat != null && r.lon != null && r.lat !== '' && r.lon !== ''
                        ? ` ; geo:hasGeometry [ a geo:Geometry ; geo:asWKT "POINT(${Number(r.lon).toFixed(6)} ${Number(r.lat).toFixed(6)})"^^geo:wktLiteral ] .`
                        : ' .'));

                if (dats.length || r.start_year != null || r.end_year != null) {
                    const tsParts = [`bjb:timespan_${docSlug}_${i} a crm:E52_Time-Span`];
                    if (dats.length) tsParts.push(`rdfs:label "${escLit(dats.join(', '))}"@de`);
                    if (r.start_year != null) tsParts.push(`crm:P82a_begin_of_the_begin ${parseInt(r.start_year, 10)}`);
                    if (r.end_year != null) tsParts.push(`crm:P82b_end_of_the_end ${parseInt(r.end_year, 10)}`);
                    dats.forEach(dt => { const u = lookupHectorUri(dt); if (u) tsParts.push(`crm:P2_has_type <${u}>`); });
                    lines.push(tsParts.join(' ; ') + ' .');
                }
                befs.forEach((b, bi) => {
                    const u = lookupHectorUri(b);
                    lines.push(`bjb:feature_${docSlug}_${i}_${bi + 1} a crmarchaeo:A8_Stratigraphic_Unit ; rdfs:label "${escLit(b)}"@de` + (u ? ` ; crm:P2_has_type <${u}> .` : ' .'));
                });
                fnds.forEach((f, fi) => {
                    const u = lookupHectorUri(f);
                    lines.push(`bjb:object_${docSlug}_${i}_${fi + 1} a crm:E22_Human-Made_Object ; rdfs:label "${escLit(f)}"@de` + (u ? ` ; crm:P2_has_type <${u}> .` : ' .'));
                });
                lines.push('');
            });

            const blob = new Blob([lines.join('\n')], { type: 'text/turtle;charset=utf-8;' });
            const a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = `${docSlug}_n4o_kg.ttl`;
            a.click();
        }

        // Export Normalized Subcomplexes / Graves CSV (1 row per grave/complex with parent_massnahme_id)
        function exportSubcomplexesCSV() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const rows = (currentAnnotationMode === 'manual') ? (docData.manual_table_rows || []) : (docData.table_rows || []);
            const esc = (v) => `"${String(v == null ? '' : v).replace(/"/g, '""')}"`;
            const header = [
                'parent_massnahme_id', 'ort', 'kreis', 'massnahme_art', 'lat', 'lon',
                'komplex_id', 'komplex_name', 'komplex_typ', 'stelle_nr', 'fund_nr', 'unsicher',
                'datierung', 'start_year', 'end_year',
                'anthro_gewicht_g', 'anthro_alter', 'anthro_geschlecht', 'anthro_notiz',
                'anzahl_funde', 'funde_detail'
            ].join(';');
            const lines = [header];
            let cxCount = 0;

            rows.forEach(r => {
                const cxs = Array.isArray(r.subcomplexes) ? r.subcomplexes : [];
                cxs.forEach(cx => {
                    cxCount++;
                    const anth = cx.anthropology || {};
                    const fundeDetail = (cx.items || []).map(it => {
                        const parts = [it.label];
                        if (it.typ) parts.push(`(${it.typ})`);
                        if (it.role) parts.push(`[${it.role}]`);
                        if (it.burned) parts.push(it.burned);
                        if (it.uncertain) parts.push('?');
                        return parts.join(' ');
                    }).join(' | ');
                    lines.push([
                        esc(r.massnahme || r.id), esc(r.ort), esc(r.kreis), esc(r.massnahme_art || ''),
                        esc(r.lat || ''), esc(r.lon || ''),
                        esc(cx.id), esc(cx.label), esc(cx.complex_type), esc(cx.stelle_nr), esc(cx.fund_nr),
                        esc(cx.uncertain ? 'ja' : 'nein'),
                        esc(cx.dating_norm || ''), esc(cx.start_year != null ? cx.start_year : ''), esc(cx.end_year != null ? cx.end_year : ''),
                        esc(anth.weight_g != null ? anth.weight_g : ''), esc(anth.age || ''), esc(anth.sex || ''), esc(anth.note || ''),
                        esc((cx.items || []).length), esc(fundeDetail)
                    ].join(';'));
                });
            });

            if (cxCount === 0) {
                alert('In diesem Dokument wurden keine untergliederten Teilkomplexe/Gräber gefunden. Nutze stattdessen den normalen CSV-Export.');
                return;
            }
            const blob = new Blob(['\uFEFF' + lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
            const a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = `${(activeDocKey || 'archaeo').replace(/\.[^.]+$/, '')}_teilkomplexe.csv`;
            a.click();
        }

        function exportPipelineTableCSV() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            if (!docData.manual_table_rows) initManualTableRows(docData);

            // Commit ALL pending annotations before export!
            if (currentAnnotationMode === 'manual') {
                commitAllPendingAnnotations();
            }

            const rowsToExport = (currentAnnotationMode === 'manual') 
                ? docData.manual_table_rows 
                : (docData.table_rows || []);

            if (!rowsToExport || rowsToExport.length === 0) {
                showToast("Keine Daten zum Exportieren vorhanden.", "error");
                return;
            }

            // UTF-8 BOM for German Excel
            let csv = "\uFEFFSeitenzahl;ort;kreis;massnahme_id;datierung_norm;befunde_norm;funde_norm;autor\n";

            for (let r of rowsToExport) {
                const dStr = (r.datierung && r.datierung.length > 0) ? r.datierung.join(', ').replace(/"/g, '""') : '-';
                const bStr = (r.befunde && r.befunde.length > 0) ? r.befunde.join(', ').replace(/"/g, '""') : '-';
                const fStr = (r.funde && r.funde.length > 0) ? r.funde.join(', ').replace(/"/g, '""') : '-';
                const page = String(r.page || '-').replace(/"/g, '""');
                const ort = String(r.ort || '-').replace(/"/g, '""');
                const kreis = String(r.kreis || '-').replace(/"/g, '""');
                const mid = String(r.massnahme || '').replace(/"/g, '""');
                const autor = String(r.autor || '-').replace(/"/g, '""');

                csv += `"${page}";"${ort}";"${kreis}";"${mid}";"${dStr}";"${bStr}";"${fStr}";"${autor}"\n`;
            }

            const docTag = (activeDocKey || 'Extraktion').replace(/[^a-zA-Z0-9_-]/g, '_');
            const suffix = currentAnnotationMode === 'manual' ? 'GroundTruth' : 'Pipeline';
            downloadFileBlob(csv, `${docTag}_${suffix}_Split_Fixed.csv`, 'text/csv;charset=utf-8;');
            showToast(`📥 Tabelle erfolgreich als CSV exportiert (${rowsToExport.length} Maßnahmen)!`, "success");
        }

        function exportPipelineTableJSON() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            if (!docData.manual_table_rows) initManualTableRows(docData);

            const rowsToExport = (currentAnnotationMode === 'manual') 
                ? docData.manual_table_rows 
                : (docData.table_rows || []);

            const jsonStr = JSON.stringify(rowsToExport, null, 2);
            const docTag = (activeDocKey || 'Extraktion').replace(/[^a-zA-Z0-9_-]/g, '_');
            downloadFileBlob(jsonStr, `${docTag}_Pipeline_Table.json`, 'application/json');
            showToast("📄 JSON-Export erfolgreich!", "success");
        }

        function copyPipelineTableTSV() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            if (!docData.manual_table_rows) initManualTableRows(docData);

            const rowsToExport = (currentAnnotationMode === 'manual') 
                ? docData.manual_table_rows 
                : (docData.table_rows || []);

            let tsv = "Seite\tOrt\tKreis\tMaßnahme\tDatierung\tBefund\tFund\n";
            rowsToExport.forEach(r => {
                tsv += `${r.page}\t${r.ort}\t${r.kreis}\t${r.massnahme}\t${r.datierung.join(', ')}\t${r.befunde.join(', ')}\t${r.funde.join(', ')}\n`;
            });

            navigator.clipboard.writeText(tsv).then(() => {
                showToast("📋 Tabelle in Zwischenablage kopiert! Mit Strg+V direkt in Excel einfügen.", "success");
            });
        }

        function downloadFileBlob(content, filename, mimeType) {
            const blob = new Blob([content], { type: mimeType });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            URL.revokeObjectURL(url);
        }

        // ==========================================
        // TEXT IMPORT & AUTO-SEGMENTATION ENGINE
        // ==========================================

        function openPasteTextModal() {
            document.getElementById('pasteDocTitle').value = `Import ${new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}`;
            document.getElementById('pasteDocContent').value = '';
            document.getElementById('pasteTextModal').style.display = 'flex';
            document.getElementById('pasteDocContent').focus();
        }

        function closePasteTextModal() {
            document.getElementById('pasteTextModal').style.display = 'none';
        }

        function confirmPasteText() {
            const rawText = document.getElementById('pasteDocContent').value.trim();
            if (!rawText) {
                alert("Bitte fügen Sie Text in das Feld ein!");
                return;
            }
            const title = document.getElementById('pasteDocTitle').value.trim() || 'Eingefügter Bericht';
            closePasteTextModal();
            loadParsedTextIntoEditor(title, rawText);
        }

        // Automatic segmenter for any text file or pasted text
        function autoSegmentTextIntoMeasures(rawText, docTitle) {
            const gazPlaces = new Set();
            for (let p in GAZETTEER_DATA) {
                gazPlaces.add(p.toLowerCase());
            }

            const lines = rawText.split('\n');
            let currPage = '1';
            let currOrt = '';
            let currKreis = '';
            const tableRows = [];
            const spans = [];
            let charCursor = 0;
            let sectionCount = 0;

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i];
                const lineTrim = line.trim();
                const lineStartOffset = charCursor;
                charCursor += line.length + 1; // + 1 for \n

                if (!lineTrim) continue;

                // Check for page markers e.g. "--- SEITE 300 ---" or "300 Ausgrabungen"
                const mPage = lineTrim.match(/--- SEITE\s+(\d+)\s*---/i) || lineTrim.match(/\b(3\d{2}|4\d{2}|5\d{2}|6\d{2})\s+Ausgrabungen/i);
                if (mPage) {
                    currPage = mPage[1];
                    continue;
                }

                // Check for sub-measures like "1. (1394/014)..." or "2. (NW 2008/1088)..."
                const mSub = lineTrim.match(/^([0-9]+)\.\s*(?:\(([^)]+)\))?(?:\(([^)]+)\))?/);
                if (mSub && currOrt) {
                    sectionCount++;
                    const rowId = `row_${sectionCount}`;
                    let mid = mSub[1];
                    if (mSub[2]) mid += ` (${mSub[2]})`;
                    if (mSub[3]) mid += ` (${mSub[3]})`;

                    tableRows.push({
                        id: rowId,
                        page: currPage,
                        ort: currOrt,
                        kreis: currKreis || '-',
                        massnahme: mid,
                        datierung: [],
                        befunde: [],
                        funde: [],
                        autor: '-'
                    });

                    spans.push({
                        start: lineStartOffset,
                        end: lineStartOffset + Math.min(lineTrim.length, 45),
                        category: 'aktivitaet',
                        text: lineTrim.substring(0, 45),
                        row_id: rowId,
                        skos: `📍 Maßnahme: ${currOrt} (${mid})`
                    });
                    continue;
                }

                // Check for main place line: e.g. "Aachen, Städteregion Aachen (0767/016)(NW 2010/1015)..." or "Bergheim,Rhein-Erft-Kr."
                const mMain = lineTrim.match(/^([A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)*)(?:,\s*([^(\n]+))?(?:\s*\(([^)\n]+)\))?(?:\s*\(([^)\n]+)\))?/);
                if (mMain) {
                    const candOrt = mMain[1];
                    if (gazPlaces.has(candOrt.toLowerCase()) || (candOrt.length >= 4 && (lineTrim.includes('Kr.') || lineTrim.includes('Kreis') || lineTrim.includes('Städteregion')))) {
                        currOrt = candOrt;
                        currKreis = (mMain[2] || '').trim();
                        let mid = '';
                        if (mMain[3]) mid += mMain[3];
                        if (mMain[4]) mid += ` (${mMain[4]})`;

                        sectionCount++;
                        const rowId = `row_${sectionCount}`;

                        tableRows.push({
                            id: rowId,
                            page: currPage,
                            ort: currOrt,
                            kreis: currKreis || '-',
                            massnahme: mid || '-',
                            datierung: [],
                            befunde: [],
                            funde: [],
                            autor: '-'
                        });

                        spans.push({
                            start: lineStartOffset,
                            end: lineStartOffset + Math.min(lineTrim.length, 45),
                            category: 'aktivitaet',
                            text: lineTrim.substring(0, 45),
                            row_id: rowId,
                            skos: `📍 Maßnahme: ${currOrt}${mid ? ' (' + mid + ')' : ''}`
                        });
                    }
                }
            }

            if (tableRows.length === 0) {
                tableRows.push({
                    id: 'row_1',
                    page: '1',
                    ort: docTitle || 'Fundstelle 1',
                    kreis: '-',
                    massnahme: '1',
                    datierung: [],
                    befunde: [],
                    funde: [],
                    autor: '-'
                });
            }

            return { table_rows: tableRows, spans: spans };
        }

        // Ingest parsed text into application
        function loadParsedTextIntoEditor(docKey, rawText) {
            const cleanedText = cleanAndReflowText(rawText);
            const parsed = autoSegmentTextIntoMeasures(cleanedText, docKey);

            EMBEDDED_DOCS[docKey] = {
                title: docKey,
                raw_text: cleanedText,
                spans: parsed.spans,
                table_rows: parsed.table_rows
            };

            const select = document.getElementById('docSelect');
            let opt = Array.from(select.options).find(o => o.value === docKey);
            if (!opt) {
                opt = document.createElement('option');
                opt.value = docKey;
                opt.innerText = docKey;
                select.appendChild(opt);
            }
            select.value = docKey;
            loadSelectedDocument(docKey);

            showToast(`✓ «${docKey}» mit ${parsed.table_rows.length} erkannten Maßnahmen geladen!`, 'success');
        }

        // Local file loader (Supports .txt and .pdf in browser!)
        function handleLocalFileOpen(evt) {
            const file = evt.target.files[0];
            if (!file) return;

            const fname = file.name;

            // PDF in-browser loading via PDF.js modal
            if (fname.toLowerCase().endsWith('.pdf')) {
                openPdfProcessingModal();
                handlePdfSelectedForModal({ target: { files: [file] } });
                evt.target.value = '';
                return;
            }

            // Standard TXT File Loader
            const reader = new FileReader();
            reader.onload = (e) => {
                const text = e.target.result;
                loadParsedTextIntoEditor(fname.replace('.txt', ''), text);
            };
            reader.readAsText(file, "utf-8");
            evt.target.value = '';
        }

        // Tab switcher
        function switchSidebarTab(tabKey) {
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));

            if (tabKey === 'table') {
                document.getElementById('tabBtnTable').classList.add('active');
                document.getElementById('tabContentTable').classList.add('active');
            } else if (tabKey === 'map') {
                document.getElementById('tabBtnMap').classList.add('active');
                document.getElementById('tabContentMap').classList.add('active');
                initLeafletMap();
                renderGisMarkers();
                if (leafletMapInstance) leafletMapInstance.invalidateSize();
                setTimeout(() => {
                    initLeafletMap();
                    renderGisMarkers();
                    if (leafletMapInstance) leafletMapInstance.invalidateSize();
                }, 120);
            } else if (tabKey === 'candidates') {
                document.getElementById('tabBtnCandidates').classList.add('active');
                document.getElementById('tabContentCandidates').classList.add('active');
                renderCandidatesTable();
            } else {
                document.getElementById('tabBtnVocab').classList.add('active');
                document.getElementById('tabContentVocab').classList.add('active');
                renderVocabExplorer('');
            }
        }

