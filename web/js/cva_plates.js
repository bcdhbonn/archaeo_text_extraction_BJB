        // =====================================================================
        // INTERACTIVE CVA PLATE VISION VIEWER & BOUNDING-BOX ANNOTATOR
        // =====================================================================

        let activeCvaPlateIdx = 0;
        let activeCvaPlateFilterNr = '';
        let activeCvaPlateLayers = { form: true, figur: true, motiv: true };
        let activeCvaSelectedDetId = null;
        let cvaDrawMode = false;
        let cvaDrawStart = null;
        let cvaDrawTempRect = null;

        function getActiveCvaPlates() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (docData && Array.isArray(docData.cva_plates) && docData.cva_plates.length > 0) {
                return docData.cva_plates;
            }
            for (const d of Object.values(EMBEDDED_DOCS || {})) {
                if (d && Array.isArray(d.cva_plates) && d.cva_plates.length > 0) return d.cva_plates;
            }
            return [];
        }

        function openCvaPlateModal(tafelLabel = '', filterKatalognr = '') {
            const plates = getActiveCvaPlates();
            if (!plates.length) {
                alert('Für dieses Dokument sind noch keine CVA-Tafelbilder eingebettet.');
                return;
            }
            const normTafel = String(tafelLabel || '').trim().toUpperCase();
            let idx = 0;
            if (normTafel) {
                const found = plates.findIndex(p => String(p.tafel || '').toUpperCase() === normTafel);
                if (found !== -1) idx = found;
            }
            activeCvaPlateIdx = idx;
            activeCvaPlateFilterNr = String(filterKatalognr || '').trim();
            activeCvaSelectedDetId = null;
            cvaDrawMode = false;

            const modal = document.getElementById('cvaPlateModal');
            if (!modal) return;
            renderCvaPlateModal();
            modal.classList.add('open');
        }

        function closeCvaPlateModal() {
            const modal = document.getElementById('cvaPlateModal');
            if (modal) modal.classList.remove('open');
            cvaDrawMode = false;
        }

        function switchCvaPlate(idx) {
            activeCvaPlateIdx = Number(idx) || 0;
            activeCvaPlateFilterNr = '';
            activeCvaSelectedDetId = null;
            renderCvaPlateModal();
        }

        function toggleCvaPlateLayer(cat, checked) {
            activeCvaPlateLayers[cat] = Boolean(checked);
            renderCvaPlateModal();
        }

        function setCvaPlateNrFilter(nr) {
            activeCvaPlateFilterNr = String(nr || '').trim();
            renderCvaPlateModal();
        }

        function toggleCvaDrawMode() {
            cvaDrawMode = !cvaDrawMode;
            const btn = document.getElementById('btnCvaDrawBox');
            if (btn) {
                btn.classList.toggle('btn-primary', cvaDrawMode);
                btn.classList.toggle('btn-outline', !cvaDrawMode);
                btn.innerText = cvaDrawMode ? '✅ Zeichenmodus aktiv (Ziehen)' : '✏️ Box zeichnen';
            }
            const svg = document.getElementById('cvaPlateSvgOverlay');
            if (svg) svg.style.cursor = cvaDrawMode ? 'crosshair' : 'default';
        }

        function selectCvaDetection(detId) {
            activeCvaSelectedDetId = detId;
            renderCvaPlateModal();
        }

        function deleteCvaDetection(detId) {
            const plates = getActiveCvaPlates();
            const pl = plates[activeCvaPlateIdx];
            if (!pl) return;
            pl.detections = (pl.detections || []).filter(d => d.id !== detId);
            if (activeCvaSelectedDetId === detId) activeCvaSelectedDetId = null;
            renderCvaPlateModal();
        }

        function renderCvaPlateModal() {
            const plates = getActiveCvaPlates();
            const pl = plates[activeCvaPlateIdx];
            if (!pl) return;

            const titleEl = document.getElementById('cvaPlateTitle');
            const selEl = document.getElementById('cvaPlateSelector');
            const sumEl = document.getElementById('cvaPlateSummary');
            const stageEl = document.getElementById('cvaPlateStage');
            const listEl = document.getElementById('cvaPlateDetList');
            const nrSelEl = document.getElementById('cvaPlateNrFilter');
            const modelBadge = document.getElementById('cvaPlateModelBadge');

            if (titleEl) titleEl.innerText = `🖼️ CVA Tafel-Analyse: ${pl.tafel} (PDF S. ${pl.pdf_page})`;
            if (modelBadge) modelBadge.innerText = pl.model || 'Gemini Vision';
            if (sumEl) sumEl.innerText = pl.plate_summary || 'Keine Tafelbeschreibung vorhanden.';

            if (selEl) {
                selEl.innerHTML = plates.map((p, i) =>
                    `<option value="${i}" ${i === activeCvaPlateIdx ? 'selected' : ''}>${escapeHtml(p.tafel)} (${(p.detections || []).length} Markierungen)</option>`
                ).join('');
            }

            const allDets = pl.detections || [];
            const nrs = Array.from(new Set(allDets.map(d => d.katalognr).filter(Boolean))).sort((a, b) => parseInt(a, 10) - parseInt(b, 10));
            if (nrSelEl) {
                nrSelEl.innerHTML = `<option value="">Alle Nr. (${allDets.length})</option>`
                    + nrs.map(n => `<option value="${escapeHtml(n)}" ${n === activeCvaPlateFilterNr ? 'selected' : ''}>Nr. ${escapeHtml(n)}</option>`).join('');
            }

            const visibleDets = allDets.filter(d => {
                if (!activeCvaPlateLayers[d.category]) return false;
                if (activeCvaPlateFilterNr && String(d.katalognr || '') !== activeCvaPlateFilterNr) return false;
                return true;
            });

            const colors = {
                form:  { stroke: '#0f766e', fill: 'rgba(15, 118, 110, 0.14)', tagBg: '#0f766e', icon: '🏺' },
                figur: { stroke: '#be123c', fill: 'rgba(190, 18, 60, 0.18)',  tagBg: '#be123c', icon: '🦅' },
                motiv: { stroke: '#d97706', fill: 'rgba(217, 119, 6, 0.16)',  tagBg: '#d97706', icon: '🌀' }
            };

            if (stageEl) {
                const boxesSvg = visibleDets.map(d => {
                    const [y0, x0, y1, x1] = d.box_2d || [0, 0, 0, 0];
                    const w = Math.max(4, x1 - x0);
                    const h = Math.max(4, y1 - y0);
                    const c = colors[d.category] || colors.motiv;
                    const isSel = d.id === activeCvaSelectedDetId;
                    const lbl = (d.katalognr ? `Nr.${d.katalognr} ` : '') + d.label;
                    const shortLbl = lbl.length > 26 ? lbl.slice(0, 25) + '…' : lbl;
                    return `
                    <g class="cva-box-group ${isSel ? 'is-selected' : ''}" onclick="event.stopPropagation(); selectCvaDetection('${d.id}')" style="cursor:pointer;">
                        <rect x="${x0}" y="${y0}" width="${w}" height="${h}"
                              fill="${isSel ? c.fill.replace('0.14', '0.32').replace('0.16', '0.32').replace('0.18', '0.35') : c.fill}"
                              stroke="${c.stroke}" stroke-width="${isSel ? 5 : 2.5}"
                              stroke-dasharray="${d.category === 'motiv' ? '7,4' : ''}" rx="4" />
                        <rect x="${x0}" y="${Math.max(0, y0 - 22)}" width="${Math.min(1000 - x0, Math.max(70, shortLbl.length * 7.2 + 12))}" height="21"
                              fill="${c.tagBg}" rx="3" opacity="0.93" />
                        <text x="${x0 + 5}" y="${Math.max(15, y0 - 7)}" fill="#ffffff" font-size="13" font-weight="700" font-family="Inter, sans-serif">${escapeHtml(shortLbl)}</text>
                    </g>`;
                }).join('');

                stageEl.innerHTML = `
                <div class="cva-plate-canvas-wrap" style="position:relative; display:inline-block; width:100%; line-height:0;">
                    <img src="${pl.image_data_uri}" alt="${escapeHtml(pl.tafel)}" style="width:100%; height:auto; display:block; border-radius:6px; user-select:none;" draggable="false" />
                    <svg id="cvaPlateSvgOverlay" viewBox="0 0 1000 1000" preserveAspectRatio="none"
                         style="position:absolute; inset:0; width:100%; height:100%; cursor:${cvaDrawMode ? 'crosshair' : 'default'};"
                         onmousedown="cvaPlateMouseDown(event)" onmousemove="cvaPlateMouseMove(event)" onmouseup="cvaPlateMouseUp(event)">
                        ${boxesSvg}
                    </svg>
                </div>`;
            }

            if (listEl) {
                if (!visibleDets.length) {
                    listEl.innerHTML = `<div style="color:var(--text-muted); font-size:12px; padding:12px 4px;">Keine Markierungen für die aktuelle Filterung.</div>`;
                } else {
                    listEl.innerHTML = visibleDets.map(d => {
                        const c = colors[d.category] || colors.motiv;
                        const isSel = d.id === activeCvaSelectedDetId;
                        return `
                        <div class="cva-det-item ${isSel ? 'is-selected' : ''}" onclick="selectCvaDetection('${d.id}')" style="border-left:3px solid ${c.stroke};">
                            <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
                                <span style="font-weight:700; font-size:12px;">${c.icon} ${escapeHtml(d.label)}</span>
                                <div style="display:flex; align-items:center; gap:4px;">
                                    ${d.katalognr ? `<span class="site-card-id" style="font-size:10px;">Nr. ${escapeHtml(d.katalognr)}</span>` : ''}
                                    <button type="button" class="btn-icon" style="font-size:11px; padding:1px 4px;" title="Markierung entfernen" onclick="event.stopPropagation(); deleteCvaDetection('${d.id}')">✕</button>
                                </div>
                            </div>
                            <div style="font-size:10.5px; color:var(--text-muted); margin-top:2px;">
                                ${escapeHtml(d.category.toUpperCase())}${d.zone ? ' · ' + escapeHtml(d.zone) : ''} · Box [${(d.box_2d || []).join(', ')}]
                            </div>
                        </div>`;
                    }).join('');
                }
            }
        }

        function _svgPoint1000(evt, svg) {
            const rect = svg.getBoundingClientRect();
            const x = Math.max(0, Math.min(1000, Math.round(((evt.clientX - rect.left) / Math.max(rect.width, 1)) * 1000)));
            const y = Math.max(0, Math.min(1000, Math.round(((evt.clientY - rect.top) / Math.max(rect.height, 1)) * 1000)));
            return { x, y };
        }

        function cvaPlateMouseDown(evt) {
            if (!cvaDrawMode) return;
            const svg = document.getElementById('cvaPlateSvgOverlay');
            if (!svg) return;
            evt.preventDefault();
            cvaDrawStart = _svgPoint1000(evt, svg);
            const r = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
            r.setAttribute('x', cvaDrawStart.x);
            r.setAttribute('y', cvaDrawStart.y);
            r.setAttribute('width', '1');
            r.setAttribute('height', '1');
            r.setAttribute('fill', 'rgba(37, 99, 235, 0.2)');
            r.setAttribute('stroke', '#2563eb');
            r.setAttribute('stroke-width', '3');
            svg.appendChild(r);
            cvaDrawTempRect = r;
        }

        function cvaPlateMouseMove(evt) {
            if (!cvaDrawMode || !cvaDrawStart || !cvaDrawTempRect) return;
            const svg = document.getElementById('cvaPlateSvgOverlay');
            if (!svg) return;
            const p = _svgPoint1000(evt, svg);
            cvaDrawTempRect.setAttribute('x', Math.min(cvaDrawStart.x, p.x));
            cvaDrawTempRect.setAttribute('y', Math.min(cvaDrawStart.y, p.y));
            cvaDrawTempRect.setAttribute('width', Math.abs(p.x - cvaDrawStart.x));
            cvaDrawTempRect.setAttribute('height', Math.abs(p.y - cvaDrawStart.y));
        }

        function cvaPlateMouseUp(evt) {
            if (!cvaDrawMode || !cvaDrawStart) return;
            const svg = document.getElementById('cvaPlateSvgOverlay');
            const end = svg ? _svgPoint1000(evt, svg) : cvaDrawStart;
            if (cvaDrawTempRect && cvaDrawTempRect.parentNode) cvaDrawTempRect.parentNode.removeChild(cvaDrawTempRect);
            cvaDrawTempRect = null;

            const x0 = Math.min(cvaDrawStart.x, end.x);
            const y0 = Math.min(cvaDrawStart.y, end.y);
            const x1 = Math.max(cvaDrawStart.x, end.x);
            const y1 = Math.max(cvaDrawStart.y, end.y);
            cvaDrawStart = null;

            if (x1 - x0 < 12 || y1 - y0 < 12) return;
            const cat = (prompt('Kategorie eingeben (form / figur / motiv):', 'motiv') || '').trim().toLowerCase();
            if (!['form', 'figur', 'motiv'].includes(cat)) return;
            const label = (prompt('Bezeichnung (z. B. Mäander, Wasservogel, Skyphos):', '') || '').trim();
            if (!label) return;
            const nr = (prompt('Katalog-Nr. auf dieser Tafel (optional, z. B. 3):', activeCvaPlateFilterNr || '') || '').trim();

            const plates = getActiveCvaPlates();
            const pl = plates[activeCvaPlateIdx];
            if (!pl) return;
            const newId = `manual_${Date.now()}`;
            pl.detections = pl.detections || [];
            pl.detections.push({
                id: newId,
                category: cat,
                label: label,
                katalognr: nr,
                zone: 'Manuell',
                confidence: 'high',
                box_2d: [y0, x0, y1, x1]
            });
            activeCvaSelectedDetId = newId;
            renderCvaPlateModal();
        }

        function exportActiveCvaPlateJson() {
            const plates = getActiveCvaPlates();
            const pl = plates[activeCvaPlateIdx];
            if (!pl) return;
            const payload = {
                tafel: pl.tafel,
                pdf_page: pl.pdf_page,
                width: pl.width,
                height: pl.height,
                plate_summary: pl.plate_summary,
                detections: pl.detections || []
            };
            const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
            const a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = `${pl.tafel.toLowerCase().replace(/\s+/g, '_')}_annotations.json`;
            a.click();
        }
