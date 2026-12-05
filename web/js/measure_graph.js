        // =====================================================================
        // INTERACTIVE ARCHAEOLOGICAL MEASURE KNOWLEDGE GRAPH (SVG + GEMINI 3.5)
        // =====================================================================

        let activeGraphRowId = null;
        let activeGraphComplexId = '';

        function buildOfflineMeasureGraph(row, subcomplexId = '') {
            const ort = (row.ort || 'Unbekannt').trim();
            const mid = (row.massnahme || '-').trim();
            const cxs = Array.isArray(row.subcomplexes) ? row.subcomplexes : [];

            // Hierarchical 3-level mode for multi-complex sites (cemeteries, settlements)
            if (cxs.length > 0) {
                const mLabel = mid !== '-' ? `${ort} (${mid})` : ort;
                const nodes = [
                    { id: 'm1', label: mLabel, type: 'massnahme', note: row.massnahme_art || '' }
                ];
                const edges = [];

                if (subcomplexId) {
                    const cx = cxs.find(c => c.id === subcomplexId) || cxs[0];
                    const cxMeta = [cx.stelle_nr, cx.fund_nr].filter(Boolean).join(' · ');
                    nodes.push({ id: cx.id, label: cx.label + (cx.uncertain ? ' (?)' : ''), type: 'befund', note: cxMeta });
                    edges.push({ source: cx.id, target: 'm1', relation: 'TEIL_VON', note: cx.complex_type || '' });

                    (cx.items || []).forEach((it, idx) => {
                        const isAnthro = it.role === 'Leichenbrand';
                        const nid = `it_${idx}`;
                        const lbl = isAnthro
                            ? `Leichenbrand (${(cx.anthropology && cx.anthropology.summary) || 'unbest.'})`
                            : `${it.label}${it.typ ? ' ' + it.typ : ''}${it.uncertain ? ' (?)' : ''}`;
                        const relMap = {
                            'Urne': 'URNE_IN',
                            'Primärbeigabe': 'PRIMÄRBEIGABE',
                            'Sekundärbeigabe': 'SEKUNDÄRBEIGABE',
                            'Leichenbrand': 'BESTATTET_IN'
                        };
                        const detailParts = [it.ware, it.burned, it.details].filter(Boolean);
                        nodes.push({
                            id: nid,
                            label: lbl,
                            type: isAnthro ? 'anthropologie' : 'fund',
                            material: it.ware || '',
                            role: it.role || '',
                            note: detailParts.join(' · ')
                        });
                        edges.push({ source: nid, target: cx.id, relation: relMap[it.role] || 'GEFUNDEN_IN', note: it.burned || '' });
                    });

                    if (cx.dating_norm) {
                        nodes.push({ id: 'd_cx', label: cx.dating_norm, type: 'datierung' });
                        edges.push({ source: cx.id, target: 'd_cx', relation: 'DATIERT_DURCH', note: '' });
                    }
                    const anthTxt = (cx.anthropology && cx.anthropology.summary) ? ` · Anthropologie: ${cx.anthropology.summary}` : '';
                    const summary = `${cx.label} (${cxMeta || cx.complex_type}) in ${ort}: ${(cx.items || []).length} Fundstücke${anthTxt}${cx.dating_norm ? ' · Datierung: ' + cx.dating_norm : ''}.`;
                    return { summary, nodes, edges, source: `3-Ebenen-Graph · ${cx.label}` };
                }

                // Cemetery / multi-complex overview: Maßnahme -> Complexes -> Dating Phases
                const phaseNodeIds = {};
                cxs.slice(0, 14).forEach((cx) => {
                    const anthShort = (cx.anthropology && cx.anthropology.sex_symbol) ? ` ${cx.anthropology.sex_symbol}` : '';
                    nodes.push({
                        id: cx.id,
                        label: `${cx.label}${cx.uncertain ? ' (?)' : ''}${anthShort}`,
                        type: 'befund',
                        note: `${[cx.stelle_nr, cx.fund_nr].filter(Boolean).join(' · ')} · ${(cx.items || []).length} Funde`
                    });
                    edges.push({ source: cx.id, target: 'm1', relation: 'TEIL_VON', note: cx.complex_type || '' });

                    // Representative key find per complex (Urne or typological marker)
                    const keyItem = (cx.items || []).find(it => it.typ) || (cx.items || []).find(it => it.role === 'Urne') || (cx.items || [])[0];
                    if (keyItem) {
                        const fid = `f_${cx.id}`;
                        nodes.push({
                            id: fid,
                            label: `${keyItem.label}${keyItem.typ ? ' ' + keyItem.typ : ''}`,
                            type: 'fund',
                            material: keyItem.ware || '',
                            role: keyItem.role || ''
                        });
                        edges.push({ source: fid, target: cx.id, relation: keyItem.role === 'Urne' ? 'URNE_IN' : 'LEITFUND', note: '' });
                    }

                    if (cx.dating_norm) {
                        if (!phaseNodeIds[cx.dating_norm]) {
                            const did = `d_${Object.keys(phaseNodeIds).length}`;
                            phaseNodeIds[cx.dating_norm] = did;
                            nodes.push({ id: did, label: cx.dating_norm, type: 'datierung' });
                        }
                        edges.push({ source: cx.id, target: phaseNodeIds[cx.dating_norm], relation: 'DATIERT_IN', note: '' });
                    }
                });

                const phasesTxt = (row.phase_summary || []).map(p => `${p.phase} (${p.count}×)`).join(', ');
                const summary = `${ort} (${mid}): ${cxs.length} Teilkomplexe (${row.total_graves || 0} Gräber, ${row.total_uncertain_complexes || 0} unsichere Komplexe, ${row.total_items || 0} Fundstücke). Laufzeit: ${row.datierung || '-'}${phasesTxt ? ' · Phasen: ' + phasesTxt : ''}. Wähle oben einen Teilkomplex für die Detailansicht.`;
                return { summary, nodes, edges, source: '3-Ebenen-Übersicht (Offline)' };
            }

            const asArr = (v) => (Array.isArray(v) ? v : String(v || '').split(/[,;]/))
                .map(x => String(x).replace(/\s*\(skos\)/gi, '').trim())
                .filter(x => x && x !== '-');

            const befunde = asArr(row.befunde);
            const funde = asArr(row.funde);
            const datierungen = asArr(row.datierung);

            const nodes = [
                { id: 'o1', label: ort, type: 'ort' },
                { id: 'm1', label: mid !== '-' ? `${ort} (${mid})` : ort, type: 'massnahme' }
            ];
            const edges = [
                { source: 'm1', target: 'o1', relation: 'LIEGT_IN', note: '' }
            ];

            befunde.slice(0, 7).forEach((b, i) => {
                nodes.push({ id: `b${i}`, label: b, type: 'befund' });
                edges.push({ source: `b${i}`, target: 'm1', relation: 'TEIL_VON', note: '' });
            });

            const anchor = befunde.length > 0 ? 'b0' : 'm1';
            funde.slice(0, 9).forEach((f, i) => {
                nodes.push({ id: `f${i}`, label: f, type: 'fund' });
                edges.push({ source: `f${i}`, target: anchor, relation: 'GEFUNDEN_IN', note: '' });
            });

            datierungen.slice(0, 5).forEach((d, i) => {
                nodes.push({ id: `d${i}`, label: d, type: 'datierung' });
                edges.push({ source: anchor, target: `d${i}`, relation: 'DATIERT_DURCH', note: '' });
            });

            const summary = `Maßnahme ${mid} in ${ort}: `
                + (befunde.length ? `Befunde (${befunde.slice(0, 3).join(', ')})` : 'keine kartierten Befunde')
                + (funde.length ? `, Funde (${funde.slice(0, 4).join(', ')})` : '')
                + (datierungen.length ? `, Datierung: ${datierungen.slice(0, 2).join(', ')}.` : '.');

            return { summary, nodes, edges, source: 'Basis-Graph (Offline)' };
        }

        function getMeasureReportSnippet(row) {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData || !docData.raw_text) return '';
            const raw = docData.raw_text;
            const needles = [row.massnahme, row.ort].filter(x => x && x !== '-' && x.length >= 2);
            let idx = -1;
            for (const n of needles) {
                idx = raw.toLowerCase().indexOf(n.toLowerCase());
                if (idx !== -1) break;
            }
            if (idx === -1) return raw.slice(0, 3000);
            const start = Math.max(0, idx - 250);
            return raw.slice(start, start + 3500);
        }

        function openMeasureGraphModal(rowId, subcomplexId = '') {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData.table_rows || []);
            const row = rows.find(r => r.id === rowId);
            if (!row) return;

            activeGraphRowId = rowId;
            activeGraphComplexId = subcomplexId || '';
            const modal = document.getElementById('measureGraphModal');
            if (!modal) return;

            const titleEl = document.getElementById('mgModalTitle');
            if (titleEl) titleEl.innerText = `🕸️ Kontext-Graph: ${row.ort || '-'} ${row.massnahme && row.massnahme !== '-' ? '(' + row.massnahme + ')' : ''}`;

            // Populate subcomplex selector if measure has subcomplexes
            const filterSel = document.getElementById('mgComplexFilter');
            if (filterSel) {
                const cxs = Array.isArray(row.subcomplexes) ? row.subcomplexes : [];
                if (cxs.length > 0) {
                    filterSel.style.display = 'inline-block';
                    filterSel.innerHTML = `<option value="">Alle Teilkomplexe (${cxs.length})</option>`
                        + cxs.map(c => `<option value="${escapeHtml(c.id)}" ${c.id === activeGraphComplexId ? 'selected' : ''}>${escapeHtml(c.label)}${c.uncertain ? ' (?)' : ''}${c.dating_norm ? ' · ' + escapeHtml(c.dating_norm) : ''}</option>`).join('');
                } else {
                    filterSel.style.display = 'none';
                    filterSel.innerHTML = '';
                }
            }

            const graph = (!activeGraphComplexId && row.semantic_graph)
                ? row.semantic_graph
                : buildOfflineMeasureGraph(row, activeGraphComplexId);
            renderMeasureGraphContent(graph);
            modal.classList.add('open');
        }

        function onMeasureGraphComplexFilterChange(subcomplexId) {
            if (!activeGraphRowId) return;
            openMeasureGraphModal(activeGraphRowId, subcomplexId);
        }

        function closeMeasureGraphModal() {
            const modal = document.getElementById('measureGraphModal');
            if (modal) modal.classList.remove('open');
        }

        function renderMeasureGraphContent(graph) {
            const sumEl = document.getElementById('mgSummaryText');
            const srcBadge = document.getElementById('mgSourceBadge');
            const svgWrap = document.getElementById('mgSvgContainer');
            const relListEl = document.getElementById('mgRelationsList');
            const detailEl = document.getElementById('mgNodeDetailBar');

            if (sumEl) sumEl.innerText = graph.summary || 'Keine Zusammenfassung vorhanden.';
            if (srcBadge) srcBadge.innerText = graph.source || 'Basis-Graph';
            if (detailEl) detailEl.innerHTML = `<span style="color:var(--text-muted);">Klicke auf einen Knoten im Graphen, um Material, Menge, Rolle &amp; Datierung zu sehen.</span>`;

            const nodes = graph.nodes || [];
            const edges = graph.edges || [];

            // Swimlane columns: 0=ort/massnahme, 1=befund, 2=fund/anthropologie, 3=datierung
            const colOf = (t) => {
                if (t === 'ort' || t === 'massnahme') return 0;
                if (t === 'befund') return 1;
                if (t === 'fund' || t === 'anthropologie') return 2;
                return 3;
            };

            const palette = {
                ort:           { bg: '#f1f5f9', border: '#475569', text: '#0f172a', icon: '📍' },
                massnahme:     { bg: '#eff6ff', border: '#2563eb', text: '#1e3a8a', icon: '🏛️' },
                befund:        { bg: '#fff1f2', border: '#be123c', text: '#881337', icon: '🟥' },
                fund:          { bg: '#f0fdfa', border: '#0f766e', text: '#134e4a', icon: '🟩' },
                anthropologie: { bg: '#f5f3ff', border: '#7c3aed', text: '#4c1d95', icon: '🦴' },
                datierung:     { bg: '#fffbeb', border: '#d97706', text: '#78350f', icon: '⏳' }
            };

            const cols = [[], [], [], []];
            nodes.forEach(n => cols[colOf(n.type)].push(n));

            const colX = [24, 248, 488, 728];
            const nodeW = 186;
            const nodeH = 44;
            const gapY = 18;
            const maxRows = Math.max(1, ...cols.map(c => c.length));
            const svgW = 940;
            const svgH = Math.max(260, 56 + maxRows * (nodeH + gapY) + 24);

            const pos = {};
            cols.forEach((colNodes, ci) => {
                const totalH = colNodes.length * nodeH + Math.max(0, colNodes.length - 1) * gapY;
                const startY = Math.max(44, (svgH - totalH) / 2);
                colNodes.forEach((n, ri) => {
                    pos[n.id] = { x: colX[ci], y: startY + ri * (nodeH + gapY), cx: colX[ci] + nodeW / 2, cy: startY + ri * (nodeH + gapY) + nodeH / 2 };
                });
            });

            const colTitles = ['ORT / MASSNAHME', 'BEFUNDE (IMMOBIL)', 'FUNDE & ANTHROPOLOGIE', 'DATIERUNG'];
            let svg = `<svg viewBox="0 0 ${svgW} ${svgH}" width="100%" style="min-height:${Math.min(440, svgH)}px; display:block; font-family:'Inter',sans-serif;">
                <defs>
                    <marker id="mgArrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                        <path d="M 0 1 L 10 5 L 0 9 z" fill="#94a3b8"></path>
                    </marker>
                </defs>`;

            // Column headers
            colTitles.forEach((title, ci) => {
                svg += `<text x="${colX[ci] + nodeW / 2}" y="22" text-anchor="middle" font-size="10" font-weight="700" fill="#94a3b8" letter-spacing="0.06em">${title}</text>`;
            });

            // Edges (smooth cubic curves + relation label pills)
            edges.forEach((e) => {
                const s = pos[e.source], t = pos[e.target];
                if (!s || !t) return;
                let x1, y1, x2, y2;
                if (s.x < t.x) { x1 = s.x + nodeW; y1 = s.cy; x2 = t.x; y2 = t.cy; }
                else if (s.x > t.x) { x1 = s.x; y1 = s.cy; x2 = t.x + nodeW; y2 = t.cy; }
                else { x1 = s.cx; y1 = s.y + nodeH; x2 = t.cx; y2 = t.y; }
                const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
                const dPath = (s.x === t.x)
                    ? `M ${x1} ${y1} C ${x1 + 36} ${my}, ${x2 + 36} ${my}, ${x2} ${y2}`
                    : `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;

                svg += `<path d="${dPath}" fill="none" stroke="#94a3b8" stroke-width="1.6" stroke-opacity="0.72" marker-end="url(#mgArrow)"></path>`;
                const lbl = String(e.relation || '').replace(/_/g, ' ');
                const pillW = Math.max(54, lbl.length * 5.6 + 10);
                svg += `<rect x="${mx - pillW / 2}" y="${my - 8}" width="${pillW}" height="15" rx="7" fill="#ffffff" stroke="#cbd5e1" stroke-width="0.9"></rect>`;
                svg += `<text x="${mx}" y="${my + 2.5}" text-anchor="middle" font-size="8.5" font-weight="700" fill="#475569">${escapeHtml(lbl)}</text>`;
            });

            // Nodes
            window._activeGraphNodesMap = {};
            nodes.forEach((n) => {
                window._activeGraphNodesMap[n.id] = n;
                const p = pos[n.id];
                const pal = palette[n.type] || palette.fund;
                const shortLbl = n.label.length > 22 ? n.label.slice(0, 21) + '…' : n.label;
                const sub = [n.role, n.quantity, n.material].filter(Boolean).join(' · ');
                const shortSub = sub.length > 26 ? sub.slice(0, 25) + '…' : sub;

                svg += `<g style="cursor:pointer;" onclick="showMeasureGraphNodeDetail('${escapeHtml(n.id)}')">
                    <rect x="${p.x}" y="${p.y}" width="${nodeW}" height="${nodeH}" rx="9" fill="${pal.bg}" stroke="${pal.border}" stroke-width="1.6"></rect>
                    <text x="${p.x + 10}" y="${p.y + (shortSub ? 18 : 26)}" font-size="11.5" font-weight="700" fill="${pal.text}">${pal.icon} ${escapeHtml(shortLbl)}</text>
                    ${shortSub ? `<text x="${p.x + 10}" y="${p.y + 34}" font-size="9.5" fill="#475569">${escapeHtml(shortSub)}</text>` : ''}
                </g>`;
            });

            svg += `</svg>`;
            if (svgWrap) svgWrap.innerHTML = svg;

            // Structured relations list
            if (relListEl) {
                const byId = Object.fromEntries(nodes.map(n => [n.id, n]));
                relListEl.innerHTML = edges.map(e => {
                    const s = byId[e.source], t = byId[e.target];
                    if (!s || !t) return '';
                    return `<div class="mg-rel-row">
                        <strong>${escapeHtml(s.label)}</strong>
                        <span class="mg-rel-pill">${escapeHtml(e.relation)}</span>
                        <strong>${escapeHtml(t.label)}</strong>
                        ${e.note ? `<span style="color:var(--text-muted); font-size:11px;">— ${escapeHtml(e.note)}</span>` : ''}
                    </div>`;
                }).join('') || '<div style="color:var(--text-muted); font-size:12px;">Keine Relationen verzeichnet.</div>';
            }
        }

        function showMeasureGraphNodeDetail(nodeId) {
            const n = (window._activeGraphNodesMap || {})[nodeId];
            const el = document.getElementById('mgNodeDetailBar');
            if (!n || !el) return;
            const meta = [
                n.type ? `Typ: <strong>${escapeHtml(n.type)}</strong>` : '',
                n.role ? `Rolle: <strong>${escapeHtml(n.role)}</strong>` : '',
                n.quantity ? `Menge: <strong>${escapeHtml(n.quantity)}</strong>` : '',
                n.material ? `Material: <strong>${escapeHtml(n.material)}</strong>` : '',
                n.condition ? `Zustand: <strong>${escapeHtml(n.condition)}</strong>` : '',
                n.dating ? `Datierung: <strong>${escapeHtml(n.dating)}</strong>` : ''
            ].filter(Boolean).join(' · ');
            el.innerHTML = `<strong>${escapeHtml(n.label)}</strong> ${meta ? ' — ' + meta : ''}`;
        }

        async function enrichActiveMeasureGraphWithGemini() {
            if (!geminiApiKey) {
                showToast('⚠️ Bitte zuerst einen Gemini API-Key in den KI-Einstellungen hinterlegen.', 'error');
                if (typeof openLlmSettingsModal === 'function') openLlmSettingsModal();
                return;
            }
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData || !activeGraphRowId) return;
            const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData.table_rows || []);
            const row = rows.find(r => r.id === activeGraphRowId);
            if (!row) return;

            const btn = document.getElementById('btnEnrichGraphAi');
            const orig = btn ? btn.innerText : '';
            if (btn) { btn.disabled = true; btn.innerText = '⏳ Analysiere Zusammenhänge...'; }

            const snippet = getMeasureReportSnippet(row);
            const prompt = `Du bist ein erfahrener Archäologe. Rekonstruiere aus diesem Fundbericht exakt, WAS gefunden wurde und WIE Befunde, Funde, Rollen (Primär-/Sekundärbeigabe), Mengen, Material und Datierungen zusammenhängen.
KONTEXT: Ort="${row.ort || ''}", Maßnahme="${row.massnahme || ''}".
Antworte NUR als JSON:
{"summary":"1-2 Sätze Synthese","nodes":[{"id":"m1","label":"...","type":"ort|massnahme|befund|fund|datierung|anthropologie","material":"","quantity":"","role":"","condition":"","dating":""}],"edges":[{"source":"f1","target":"b1","relation":"GEFUNDEN_IN|DATIERT_DURCH|TEIL_VON|SCHNEIDET|ÜBERLAGERT|BEGLEITET|LIEGT_IN","note":""}]}
Maximal 16 wichtigste Knoten. Keine modernen Baugruben/Acker als Befunde!

TEXT:
${snippet}`;

            try {
                const model = currentGeminiModel || 'gemini-3.5-flash';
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
                const graph = JSON.parse(rawJson.replace(/```json|```/gi, '').trim());
                graph.source = `KI-Graph (${model})`;
                row.semantic_graph = graph;
                saveManualState();
                renderMeasureGraphContent(graph);
                showToast(`🧠 Semantischer Kontext-Graph (${(graph.nodes || []).length} Knoten, ${(graph.edges || []).length} Relationen) erstellt!`, 'success');
            } catch (err) {
                showToast(`❌ KI-Graph fehlgeschlagen: ${err.message}`, 'error');
            } finally {
                if (btn) { btn.disabled = false; btn.innerText = orig; }
            }
        }

        function exportActiveMeasureGraphJson() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData || !activeGraphRowId) return;
            const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData.table_rows || []);
            const row = rows.find(r => r.id === activeGraphRowId);
            if (!row) return;
            const graph = row.semantic_graph || buildOfflineMeasureGraph(row);
            const blob = new Blob([JSON.stringify(graph, null, 2)], { type: 'application/json;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `graph_${(row.ort || 'massnahme').replace(/[^a-zA-Z0-9_-]/g, '_')}_${row.id}.json`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            showToast('📥 Maßnahme-Graph als JSON exportiert!', 'success');
        }
