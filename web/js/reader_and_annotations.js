        // ==========================================
        // LOCALSTORAGE PERSISTENCE (survives reload!)
        // ==========================================

        // Save current manual annotation state for the active document
        function saveManualState() {
            if (currentAnnotationMode !== 'manual') return;
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData || !activeDocKey) return;
            try {
                const payload = JSON.stringify({
                    manual_table_rows: docData.manual_table_rows || [],
                    pendingAnnotations: pendingAnnotations,
                    non_skos_candidates: docData.non_skos_candidates || [],
                    textBodyHTML: document.getElementById('textBody').innerHTML
                });
                localStorage.setItem(`annot_manual_${activeDocKey}`, payload);
            } catch(e) {
                console.warn('localStorage save failed:', e);
            }
        }

        // Restore manual annotation state for a given docKey (called after loadSelectedDocument)
        function restoreManualState(docKey) {
            const saved = localStorage.getItem(`annot_manual_${docKey}`);
            if (!saved) return false;
            try {
                const data = JSON.parse(saved);
                const docData = EMBEDDED_DOCS[docKey];
                if (!docData) return false;

                // Restore table rows, pending and non-skos candidates
                docData.manual_table_rows = data.manual_table_rows || [];
                pendingAnnotations = data.pendingAnnotations || {};
                docData.non_skos_candidates = data.non_skos_candidates || [];

                // Restore text body (marks + banners are saved as innerHTML)
                if (data.textBodyHTML && !data.textBodyHTML.includes('--- LEFT COLUMN ---') && !data.textBodyHTML.includes('Sachverhaltsermittlungbei')) {
                    document.getElementById('textBody').innerHTML = data.textBodyHTML;
                } else {
                    renderDocumentContent(docData);
                }
                renderCandidatesTable();
                return true;
            } catch(e) {
                console.warn('localStorage restore failed:', e);
                return false;
            }
        }

        // Load a Document
        function loadSelectedDocument(docKey) {
            activeDocKey = docKey;
            const docData = EMBEDDED_DOCS[docKey];
            if (!docData) return;

            if (typeof setExtractionProfile === 'function') {
                const docProfile = docData.profile || (docKey.toLowerCase().startsWith('cva') ? 'cva' : 'bjb');
                setExtractionProfile(docProfile, true);
            }

            document.getElementById('docTitleDisplay').innerText = docData.title || docKey;
            const wordCount = (docData.raw_text.match(/\S+/g) || []).length;
            document.getElementById('docStatsDisplay').innerText = `(${wordCount.toLocaleString()} Wörter)`;

            // Normalize table rows
            if (docData.table_rows) {
                docData.table_rows.forEach(r => {
                    r.datierung = normalizeRowTerms(r.datierung);
                    r.befunde = normalizeRowTerms(r.befunde);
                    r.funde = normalizeRowTerms(r.funde);
                });
            }

            // Ensure clean manual table rows for ground truth
            if (!docData.manual_table_rows) {
                initManualTableRows(docData);
            }

            // Default to pipeline mode when document has extracted rows (unless user explicitly chose manual)
            if (typeof userManuallyChoseMode === 'undefined' || !userManuallyChoseMode) {
                const hasPipelineRows = Array.isArray(docData.table_rows) && docData.table_rows.length > 0;
                currentAnnotationMode = hasPipelineRows ? 'pipeline' : 'manual';
                const btnMan = document.getElementById('btnModeManual');
                const btnPipe = document.getElementById('btnModePipeline');
                if (btnMan) btnMan.classList.toggle('active', currentAnnotationMode === 'manual');
                if (btnPipe) btnPipe.classList.toggle('active', currentAnnotationMode === 'pipeline');
            }

            // Try to restore previously saved manual annotations first!
            const restored = (currentAnnotationMode === 'manual') ? restoreManualState(docKey) : false;

            if (!restored) {
                // Fresh render of text (clean in manual mode, annotated in pipeline mode)
                renderDocumentContent(docData);
            }

            // Render Pipeline Table
            renderPipelineTable();

            // Update GIS map markers and counters
            renderGisMarkers();

            // Set first measure active
            const activeRows = (currentAnnotationMode === 'manual') ? docData.manual_table_rows : docData.table_rows;
            if (activeRows && activeRows.length > 0) {
                setActiveMeasure(activeRows[0].id);
            }

            closeSuggestionPopover();
        }

        let currentAnnotationMode = 'pipeline'; // Default: Pipeline-Vorschau (auto-switches if doc has rows)
        let userManuallyChoseMode = false;

        function setAnnotationMode(mode) {
            userManuallyChoseMode = true;
            currentAnnotationMode = mode;
            document.body.classList.toggle('mode-pipeline', mode === 'pipeline');
            const btnMan = document.getElementById('btnModeManual');
            const btnPipe = document.getElementById('btnModePipeline');
            if (btnMan) btnMan.classList.toggle('active', mode === 'manual');
            if (btnPipe) btnPipe.classList.toggle('active', mode === 'pipeline');

            const docData = EMBEDDED_DOCS[activeDocKey];
            if (docData) {
                renderDocumentContent(docData);
                renderPipelineTable();
                renderGisMarkers();
            }

            if (mode === 'manual') {
                showToast("✍️ Hand-Annotation aktiv: Text & Tabelle sind sauber ohne Voranzeige.", "info");
            } else {
                showToast("🤖 Pipeline-Vorschau aktiv: Automatisch erkannte Begriffe eingeblendet.", "info");
            }
        }

        let pendingAnnotations = {}; // rowId → [{category, conceptLabel}]  terms highlighted in text but not yet in table

        function initManualTableRows(docData) {
            if (!docData) return;
            // In manual mode: NO preselection! Measures must be identified and defined by the user by hand!
            docData.manual_table_rows = [];
        }

        function resetManualAnnotations() {
            if (confirm("Möchten Sie alle eigenen Maßnahmen, Markierungen und Tabelleneinträge für dieses Dokument zurücksetzen?")) {
                const docData = EMBEDDED_DOCS[activeDocKey];
                if (docData) {
                    initManualTableRows(docData);
                    docData.non_skos_candidates = [];
                    renderDocumentContent(docData);
                    renderPipelineTable();
                    renderCandidatesTable();
                    setActiveMeasure(null);
                    pendingAnnotations = {};
                    // Also clear saved state from localStorage!
                    try { localStorage.removeItem(`annot_manual_${activeDocKey}`); } catch(e) {}
                    showToast("✨ Alle manuellen Maßnahmen & Annotationen zurückgesetzt.", "info");
                }
            }
        }

        // ==========================================
        // READING VIEW CONTROLS & PARAGRAPH FORMATTING
        // ==========================================

        function setReadingFont(font) {
            const tb = document.getElementById('textBody');
            const btnSerif = document.getElementById('btnFontSerif');
            const btnSans = document.getElementById('btnFontSans');
            if (!tb) return;
            if (font === 'sans') {
                tb.classList.add('font-sans');
                tb.classList.remove('font-serif');
                if (btnSans) btnSans.classList.add('active');
                if (btnSerif) btnSerif.classList.remove('active');
                try { localStorage.setItem('editor_reading_font', 'sans'); } catch(e) {}
            } else {
                tb.classList.remove('font-sans');
                tb.classList.add('font-serif');
                if (btnSerif) btnSerif.classList.add('active');
                if (btnSans) btnSans.classList.remove('active');
                try { localStorage.setItem('editor_reading_font', 'serif'); } catch(e) {}
            }
        }

        function toggleLineSpacing() {
            const tb = document.getElementById('textBody');
            if (!tb) return;
            tb.classList.toggle('spacing-compact');
            const isCompact = tb.classList.contains('spacing-compact');
            showToast(`Zeilenabstand: ${isCompact ? 'Kompakt (1.6)' : 'Komfortabel (1.84)'}`);
        }

        function toggleReadingWidth() {
            const tb = document.getElementById('textBody');
            if (!tb) return;
            tb.classList.toggle('width-full');
            const isFull = tb.classList.contains('width-full');
            showToast(`Lesebreite: ${isFull ? '100% Vollbreite' : 'Fokus (820px)'}`);
        }

        function reflowCurrentDocumentText() {
            if (!activeDocKey || !EMBEDDED_DOCS[activeDocKey]) return;
            const docData = EMBEDDED_DOCS[activeDocKey];
            docData.raw_text = cleanAndReflowText(docData.raw_text);
            try { localStorage.removeItem(`annot_manual_${activeDocKey}`); } catch(e) {}
            renderDocumentContent(docData);
            showToast("✨ Text geglättet, Absätze formatiert & Wörter getrennt!", "success");
        }

        function toggleDropdown(id) {
            const el = document.getElementById(id);
            if (!el) return;
            const wasOpen = el.classList.contains('open');
            closeAllDropdowns();
            if (!wasOpen) {
                el.classList.add('open');
            }
        }

        function closeAllDropdowns() {
            document.querySelectorAll('.dropdown.open').forEach(d => d.classList.remove('open'));
        }

        // Close dropdowns on outside click
        document.addEventListener('click', (e) => {
            if (!e.target.closest('.dropdown')) {
                closeAllDropdowns();
            }
        });

        // Keyboard shortcuts for categories: 1, 2, 3, 4, 5
        document.addEventListener('keydown', (e) => {
            if (['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
            if (e.ctrlKey || e.metaKey || e.altKey) return;

            if (e.key === '1') { setWorkingCategory('datierung'); showToast("Kategorie: 🟨 Datierung"); }
            else if (e.key === '2') { setWorkingCategory('befund'); showToast("Kategorie: 🟥 Befund"); }
            else if (e.key === '3') { setWorkingCategory('fund'); showToast("Kategorie: 🟩 Fund"); }
            else if (e.key === '4') { setWorkingCategory('ort'); showToast("Kategorie: 🪨 Ort / Kreis"); }
            else if (e.key === '5') { setWorkingCategory('aktivitaet'); showToast("Kategorie: 🟦 Maßnahme"); }
        });

        function updateDocumentStats(text) {
            if (!text) return;
            const words = text.match(/\S+/g) || [];
            const paras = text.split(/\n\s*\n/).filter(p => p.trim() && !p.trim().startsWith('---'));
            const statsEl = document.getElementById('docStatsDisplay');
            if (statsEl) {
                statsEl.innerText = `(${words.length} Wörter, ${paras.length} Absätze)`;
            }
            const titleEl = document.getElementById('docTitleDisplay');
            if (titleEl && activeDocKey) {
                titleEl.innerText = activeDocKey;
            }
        }

        function formatDocumentDividersHtml(html) {
            if (!html) return '';
            return html.replace(/---\s*SEITE\s*(\d+)\s*---/gi, '<div class="page-divider" data-page="$1"><span class="page-divider-pill">📄 Seite $1</span></div>');
        }

        function formatDocumentTextHtml(rawText) {
            if (!rawText) return '';
            const paras = rawText.split(/\n\s*\n/);
            let html = "";
            for (let p of paras) {
                p = p.trim();
                if (!p) continue;
                const pageMatch = p.match(/^---\s*SEITE\s*(\d+)\s*---$/i);
                if (pageMatch) {
                    html += `<div class="page-divider" data-page="${pageMatch[1]}"><span class="page-divider-pill">📄 Seite ${pageMatch[1]}</span></div>`;
                } else {
                    html += `<p class="reading-para">${escapeHtml(p)}</p>`;
                }
            }
            return html;
        }

        // Render Document Text with In-Place Measure Banners
        function renderDocumentContent(docData) {
            const textBody = document.getElementById('textBody');
            const rawText = docData.raw_text;

            // In manual mode: Show clean text formatted into paragraphs with page dividers!
            if (currentAnnotationMode === 'manual') {
                textBody.innerHTML = formatDocumentTextHtml(rawText);
                updateDocumentStats(rawText);
                if (isAutoDirectMatchEnabled()) {
                    markAllDirectThesaurusMatchesProvisionally();
                }
                return;
            }

            // In pipeline mode: Render pipeline pre-annotations and pre-detected banners
            const spans = [...(docData.spans || [])];
            spans.sort((a, b) => b.start - a.start);

            let parts = [];
            let currPos = rawText.length;

            for (let i = 0; i < spans.length; i++) {
                const s = spans[i];
                if (s._removed) continue;
                if (s.start >= currPos || s.end > currPos) continue;

                const after = escapeHtml(rawText.substring(s.end, currPos));
                const spanText = escapeHtml(rawText.substring(s.start, s.end));

                let tag = '';
                if (s.category === 'aktivitaet' && s.skos && s.skos.includes('📍')) {
                    const rowId = s.row_id || `row_${i}`;
                    tag = `
                    <div class="measure-banner" id="banner_${rowId}" data-row="${rowId}" onclick="setActiveMeasure('${rowId}')">
                        <span style="display:flex; align-items:center; gap:6px;">
                            <span>📍</span>
                            <span>${escapeHtml(s.skos.replace('📍', '').trim())}</span>
                        </span>
                        <span class="m-badge">Maßnahme</span>
                    </div><span class="measure-title-text" data-row="${rowId}">${spanText}</span>`;
                } else {
                    const isEmbedding = (s.skos_type === 'embedding');
                    const hasSkos = Boolean(s.skos && s.skos !== '-' && s.skos !== 'None' && s.skos_type !== 'missing' && s.skos_type !== 'none');
                    const cat = (s.category || 'fund').toLowerCase();
                    const catLabelMap = { datierung: 'Datierung', befund: 'Befund', fund: 'Fund', ort: 'Ort', aktivitaet: 'Maßnahme' };
                    const catLabel = catLabelMap[cat] || cat;
                    const simPct = (typeof s.skos_sim === 'number') ? ` (${Math.round(s.skos_sim * 100)}%)` : '';
                    const skosStatus = cat === 'aktivitaet'
                        ? `✓ ${s.skos || 'Aktivitätsnummer'}`
                        : (isEmbedding
                            ? `≈ Embedding-Vorschlag${simPct}: ${s.skos}`
                            : (hasSkos ? `✓ Im HECTOR SKOS: ${s.skos}` : `⚠️ Noch nicht im HECTOR SKOS`));
                    const tooltipText = cat === 'aktivitaet'
                        ? `${catLabel} · ${skosStatus} · Klick: Maßnahme aktivieren`
                        : `${catLabel} · ${skosStatus} · Klick: + SKOS-Export · Rechtsklick: Demarkieren`;
                    const matchCls = isEmbedding ? 'embedding-skos' : (hasSkos ? 'has-skos-direct' : 'missing-skos');
                    tag = `<mark class="${cat} ${matchCls}" data-row="${s.row_id || ''}" data-span-start="${s.start}" data-span-end="${s.end}" id="mark_${i}" data-skos="${escapeHtml(s.skos || '')}" data-match-type="${escapeHtml(s.skos_type || '')}" title="${escapeHtml(tooltipText)}" onclick="handleMarkClick(event, 'mark_${i}')" oncontextmenu="handleMarkUnmark(event, 'mark_${i}')">${spanText}</mark>`;
                }

                parts.push(after);
                parts.push(tag);
                currPos = s.start;
            }
            parts.push(escapeHtml(rawText.substring(0, currPos)));
            const renderedPipelineHtml = parts.reverse().join('');
            textBody.innerHTML = formatDocumentDividersHtml(renderedPipelineHtml);
            updateDocumentStats(rawText);
        }

        // Set Active Measure (Both in text and table)
        function setActiveMeasure(rowId) {
            currentActiveRowId = rowId;
            const docData = EMBEDDED_DOCS[activeDocKey];
            const labelEl = document.getElementById('activeMeasureLabel');
            if (!docData) {
                if (labelEl) labelEl.innerText = "Keine Maßnahme aktiv";
                return;
            }

            const activeRows = (currentAnnotationMode === 'manual') 
                ? docData.manual_table_rows 
                : (docData.table_rows || []);

            if (!rowId || !activeRows || activeRows.length === 0) {
                if (labelEl) labelEl.innerText = "Keine Maßnahme aktiv";
                document.querySelectorAll('.measure-banner').forEach(b => b.classList.remove('active-measure'));
                document.querySelectorAll('#tableBody tr').forEach(tr => tr.classList.remove('active-row'));
                return;
            }

            const row = activeRows.find(r => r.id === rowId);
            if (row) {
                const midStr = row.massnahme && row.massnahme !== '-' ? ` (${row.massnahme})` : '';
                labelEl.innerText = `${row.ort}${midStr} [S. ${row.page}]`;
            } else {
                labelEl.innerText = rowId;
            }

            // Highlight in text banners
            document.querySelectorAll('.measure-banner').forEach(b => {
                b.classList.toggle('active-measure', b.getAttribute('data-row') === rowId);
            });

            // Highlight in table
            document.querySelectorAll('#tableBody tr').forEach(tr => {
                tr.classList.toggle('active-row', tr.id === `tbl_${rowId}`);
            });
        }

        // Find which measure section a range is in via DOM position comparison (100% reliable!)
        function findEnclosingMeasureRowId(range) {
            if (!range) return null;

            const targetNode = range.startContainer;
            const banners = Array.from(document.querySelectorAll('#textBody .measure-banner'));
            if (banners.length === 0) return null;

            let enclosingRowId = null;
            for (let b of banners) {
                // If targetNode comes AFTER banner in document order:
                const pos = b.compareDocumentPosition(targetNode);
                if (pos & Node.DOCUMENT_POSITION_FOLLOWING) {
                    enclosingRowId = b.getAttribute('data-row');
                } else {
                    // We hit a banner that comes after the selection
                    break;
                }
            }

            return enclosingRowId;
        }

        // Text Selection Handler
        function handleDocumentTextSelection(evt) {
            const sel = window.getSelection();
            if (!sel || sel.isCollapsed) return;

            const text = sel.toString().trim();
            if (!text || text.length < 2) {
                closeSuggestionPopover();
                return;
            }
            // Ignore tiny accidental micro-drags (< 3 chars) inside a <mark> so clicking a <mark> always fires reliably!
            const ancEl = sel.anchorNode && (sel.anchorNode.nodeType === 3 ? sel.anchorNode.parentElement : sel.anchorNode);
            if (ancEl && ancEl.closest && ancEl.closest('mark') && text.length < 3) {
                return;
            }

            currentSelectedText = text;
            currentSelectionRange = sel.getRangeAt(0).cloneRange();

            // Detect which measure this selection belongs to from DOM order!
            const targetRowId = findEnclosingMeasureRowId(currentSelectionRange);
            if (targetRowId) {
                setActiveMeasure(targetRowId);
            }

            // Open Popover precisely at selection
            openSuggestionPopoverForSelection(sel, targetRowId);
        }

        // Open Popover
        function openSuggestionPopoverForSelection(sel, targetRowId) {
            const range = sel.getRangeAt(0);
            const rect = range.getBoundingClientRect();
            const popover = document.getElementById('suggestionPopover');

            const popoverWidth = 410;
            const popoverHeight = 310;
            let left = rect.left + window.scrollX;
            let top = rect.bottom + window.scrollY + 8;

            if (left + popoverWidth > window.innerWidth - 16) {
                left = window.innerWidth - popoverWidth - 16;
            }
            if (left < 16) left = 16;

            if (top + popoverHeight > window.innerHeight + window.scrollY - 16) {
                top = rect.top + window.scrollY - popoverHeight - 8;
            }

            popover.style.left = `${Math.max(10, left)}px`;
            popover.style.top = `${Math.max(10, top)}px`;
            popover.style.display = 'flex';

            document.getElementById('popoverTextBadge').innerText = `«${currentSelectedText}»`;
            const docData = EMBEDDED_DOCS[activeDocKey];
            const activeRows = (currentAnnotationMode === 'manual') 
                ? docData?.manual_table_rows 
                : (docData?.table_rows || []);

            const activeRow = activeRows ? activeRows.find(r => r.id === targetRowId) : null;
            const targetInfoEl = document.getElementById('popoverMeasureTarget');
            if (activeRow) {
                const midStr = activeRow.massnahme && activeRow.massnahme !== '-' ? ` (${activeRow.massnahme})` : '';
                targetInfoEl.innerHTML = `<span style="color:#047857; font-weight:700;">🎯 ${escapeHtml(activeRow.ort)}${midStr}</span>`;
            } else {
                targetInfoEl.innerHTML = `<span style="color:#b91c1c; font-weight:700;">⚠️ Keine Maßnahme vor dieser Stelle!</span>`;
            }

            const searchInput = document.getElementById('popoverSearchInput');
            searchInput.value = currentSelectedText;

            currentSuggestions = findSimilarSkosConcepts(currentSelectedText, 6);
            renderPopoverSuggestions(currentSuggestions);

            activeSuggestionIndex = 0;
            updateActiveSuggestionHighlight();
        }

        function closeSuggestionPopover() {
            document.getElementById('suggestionPopover').style.display = 'none';
        }

        function quickCreateNewTermFromSelection(cat, openExportTab = false) {
            const term = (currentSelectedText || '').trim();
            if (!term) return;
            const catLow = String(cat || 'fund').toLowerCase();

            // 1. Write directly into the 🏷️ SKOS-Export list (docData.non_skos_candidates -> .ttl export)
            if (typeof addTermToSkosExportList === 'function') {
                addTermToSkosExportList(term, catLow, `Aus Text markiert (${catLow})`);
            }

            // 2. Also add to active measure row so it appears immediately on the card
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (docData && currentActiveRowId) {
                const rows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                    ? docData.manual_table_rows : (docData.table_rows || []);
                const row = rows.find(r => r.id === currentActiveRowId);
                if (row) {
                    const fieldMap = { befund: 'befunde', fund: 'funde', datierung: 'datierung', ort: 'ort' };
                    const field = fieldMap[catLow];
                    if (field === 'ort') {
                        row.ort = term;
                    } else if (field) {
                        const arr = Array.isArray(row[field])
                            ? row[field].filter(x => x && x !== '-')
                            : String(row[field] || '').split(/[,;]/).map(s => s.trim()).filter(x => x && x !== '-');
                        if (!arr.some(x => x.replace(/\s*\(skos\)/gi, '').trim().toLowerCase() === term.toLowerCase())) {
                            arr.push(term);
                        }
                        row[field] = Array.isArray(row[field]) ? arr : arr.join(', ');
                        if (field === 'datierung' && typeof recomputeRowChronology === 'function') recomputeRowChronology(row);
                    }
                    if (typeof renderPipelineTable === 'function') renderPipelineTable();
                }
            }

            closeSuggestionPopover();
            if (window.getSelection) { try { window.getSelection().removeAllRanges(); } catch (e) {} }
            if (openExportTab && typeof switchSidebarTab === 'function') {
                switchSidebarTab('candidates');
            }
        }

        function handlePopoverSearchInput(val) {
            const query = val.trim();
            const qTerm = query || currentSelectedText;

            if (skosSourceMode === 'server') {
                // Show instant local suggestions right away so there is zero UI delay
                currentSuggestions = findSimilarSkosConcepts(qTerm, 6);
                renderPopoverSuggestions(currentSuggestions, true, false);

                clearTimeout(popoverServerDebounceTimer);
                popoverServerDebounceTimer = setTimeout(async () => {
                    try {
                        const serverHits = await querySkosmosServer(qTerm, 8);
                        if (serverHits && serverHits.length > 0) {
                            const seenTerms = new Set(serverHits.map(s => s.term.toLowerCase()));
                            const combined = [...serverHits];
                            for (let loc of findSimilarSkosConcepts(qTerm, 6)) {
                                if (!seenTerms.has(loc.term.toLowerCase()) && combined.length < 9) {
                                    combined.push(loc);
                                    seenTerms.add(loc.term.toLowerCase());
                                }
                            }
                            currentSuggestions = combined;
                            renderPopoverSuggestions(currentSuggestions, false, false);
                        } else {
                            renderPopoverSuggestions(currentSuggestions, false, false);
                        }
                    } catch (err) {
                        // Server failed or unreachable: show local fallback with switch button
                        renderPopoverSuggestions(currentSuggestions, false, true);
                    }
                    activeSuggestionIndex = 0;
                    updateActiveSuggestionHighlight();
                }, 220);
            } else {
                currentSuggestions = findSimilarSkosConcepts(qTerm, 6);
                renderPopoverSuggestions(currentSuggestions, false, false);
            }

            activeSuggestionIndex = 0;
            updateActiveSuggestionHighlight();
        }

        function renderPopoverSuggestions(sugs, isSearchingServer = false, serverError = false) {
            const listEl = document.getElementById('popoverSuggestionsList');
            listEl.innerHTML = '';

            // Server status banner in popover
            if (isSearchingServer) {
                const searchBanner = document.createElement('div');
                searchBanner.style.cssText = 'padding: 4px 8px; font-size: 11px; background: #e0f2fe; color: #0369a1; border-radius: 4px; margin-bottom: 6px; display: flex; align-items: center; gap: 5px;';
                searchBanner.innerHTML = '<span>🌐 Frage SKOSMOS Server ab...</span>';
                listEl.appendChild(searchBanner);
            } else if (serverError) {
                const errBanner = document.createElement('div');
                errBanner.style.cssText = 'padding: 5px 8px; font-size: 11px; background: #fee2e2; color: #991b1b; border-radius: 4px; margin-bottom: 6px; display: flex; align-items: center; justify-content: space-between; gap: 4px;';
                errBanner.innerHTML = `
                    <span>⚠️ SKOSMOS Server nicht erreichbar</span>
                    <button onclick="switchSkosSource('local'); handlePopoverSearchInput('');" style="font-size:10px; padding:2px 7px; background:#10b981; color:#fff; border:none; border-radius:4px; font-weight:700; cursor:pointer;">📁 Zu lokaler Datei</button>
                `;
                listEl.appendChild(errBanner);
            }

            if (sugs.length === 0 && !isSearchingServer) {
                listEl.innerHTML += `
                    <div style="padding: 14px; text-align: center; color: var(--text-muted); font-size: 12.5px;">
                        Kein passender SKOS-Begriff gefunden.<br>
                        <button onclick="openNonSkosModalForSelection()" style="margin-top:8px; background:#7e22ce; color:#fff; border:none; padding:5px 12px; border-radius:6px; font-weight:700; cursor:pointer;">🟣 Als neuen Begriff (ohne SKOS) erfassen</button>
                    </div>
                `;
                return;
            }

            sugs.forEach((s, idx) => {
                const item = document.createElement('div');
                item.className = `sug-item ${idx === 0 ? 'selected' : ''}`;
                item.id = `sug_${idx}`;
                item.onclick = () => confirmSuggestionAt(idx);

                const catClass = s.category.toLowerCase();
                const isDirectMatch = s.score >= 95;
                const isServerTag = s.isServer;

                item.innerHTML = `
                    <div class="sug-info">
                        <div class="sug-title">
                            ${escapeHtml(s.displayLabel)}
                            ${isServerTag ? '<span style="display:inline-block; font-size:9.5px; padding:1px 5px; border-radius:8px; background:#0284c7; color:#fff; font-weight:700; margin-left:5px;">🌐 SKOSMOS</span>' : ''}
                            ${isDirectMatch && !isServerTag ? '<span style="display:inline-block; font-size:9.5px; padding:1px 5px; border-radius:8px; background:#10b981; color:#fff; font-weight:700; margin-left:5px;">⚡ Direkttreffer</span>' : ''}
                        </div>
                        <div class="sug-sub">${escapeHtml(s.reason)} • Relevanz: ${s.score}%</div>
                    </div>
                    <div class="sug-meta">
                        <span class="sug-pill ${catClass}">${escapeHtml(s.category)}</span>
                        <span class="sug-key">${idx + 1}</span>
                    </div>
                `;
                listEl.appendChild(item);
            });

            // Source Switch Link at bottom
            const bottomBar = document.createElement('div');
            bottomBar.style.cssText = 'padding: 5px 8px; margin-top: 4px; border-top: 1px solid var(--border-color); font-size: 10.5px; color: var(--text-muted); display: flex; align-items: center; justify-content: space-between;';
            if (skosSourceMode === 'server') {
                bottomBar.innerHTML = `<span>Quelle: <strong>SKOSMOS Server</strong></span><a href="javascript:void(0)" onclick="switchSkosSource('local'); handlePopoverSearchInput('');" style="color:var(--primary); text-decoration:underline; font-weight:600;">📁 Zu lokaler Datei wechseln</a>`;
            } else {
                bottomBar.innerHTML = `<span>Quelle: <strong>Lokale Datei</strong> (${ALL_VOCAB_ITEMS.length})</span><a href="javascript:void(0)" onclick="switchSkosSource('server'); handlePopoverSearchInput('');" style="color:var(--primary); text-decoration:underline; font-weight:600;">🌐 Zu SKOSMOS Server wechseln</a>`;
            }
            listEl.appendChild(bottomBar);
        }

        function updateActiveSuggestionHighlight() {
            document.querySelectorAll('.sug-item').forEach((el, i) => {
                el.classList.toggle('selected', i === activeSuggestionIndex);
            });
        }

        // =====================================================================
        // MORPHOLOGICAL TERM MATCHING + AUTO-HIGHLIGHT ALL OCCURRENCES IN TEXT
        // =====================================================================

        // Confirm Suggestion: hand off to applyAnnotationToMeasure
        function confirmSuggestionAt(idx) {
            if (!currentSuggestions || idx >= currentSuggestions.length) return;
            const sug = currentSuggestions[idx];
            applyAnnotationToMeasure(sug.category.toLowerCase(), `${sug.term} (SKOS)`);
        }

        // Build a regex that matches a term plus its German inflected forms,
        // but NOT compound nouns (e.g. "Grubenhaus" from "Grube").
        function buildTermRegex(term) {
            // Strip SKOS suffix
            const baseTerm = term.replace(/\s*\(SKOS\)\s*$/i, '').trim();

            // Special case: "Weg" must NEVER match the preposition "wegen"!
            if (baseTerm.toLowerCase() === 'weg') {
                return /(?<![a-zA-ZäöüÄÖÜß])(?!wegen\b)(?:Weg|Wege|Weges|Wegs)(?![a-zäöüß])/gi;
            }

            const words = baseTerm.split(/\s+/);
            const inflectSuffixes = ['ungen','ung','erns','ern','eres','erem','erer','eren','ens','en','em','es','e','n','s'];

            const parts = words.map(w => {
                const escW = w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
                let stem = w;
                for (const suf of inflectSuffixes) {
                    if (stem.toLowerCase().endsWith(suf) && stem.length - suf.length >= 3) {
                        stem = stem.slice(0, stem.length - suf.length);
                        break;
                    }
                }
                const escStem = stem.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
                const flexStem = escStem
                    .replace(/a/g, '[aä]').replace(/A/g, '[AÄ]')
                    .replace(/o/g, '[oö]').replace(/O/g, '[OÖ]')
                    .replace(/u/g, '[uü]').replace(/U/g, '[UÜ]');
                const endings = '(?:ungen|ung|erns|ern|eres|erem|erer|eren|ens|en|em|es|er|e|n|s)?';
                return `(?:${escW}(?:s|n|en|es)?|${flexStem}${endings})`;
            });

            return new RegExp(
                '(?<![a-zA-ZäöüÄÖÜß])' +
                parts.join('\\s+') +
                '(?![a-zäöüß])',
                'gi'
            );
        }

        // Walk all text nodes in #textBody ONLY within the section of rowId
        // (between its own banner and the next measure banner).
        // Returns number of additional occurrences highlighted.
        function highlightTermInTextBody(baseTerm, category, conceptLabel, rowId) {
            const textBody = document.getElementById('textBody');
            const regex = buildTermRegex(baseTerm);

            // Find the banner for THIS measure and the NEXT banner
            const myBanner = document.getElementById(`banner_${rowId}`);
            const allBanners = Array.from(textBody.querySelectorAll('.measure-banner'));
            let nextBanner = null;
            if (myBanner) {
                const myIdx = allBanners.indexOf(myBanner);
                if (myIdx >= 0 && myIdx + 1 < allBanners.length) {
                    nextBanner = allBanners[myIdx + 1];
                }
            }

            // Walk only text nodes that fall within [myBanner, nextBanner) in DOM order
            const walker = document.createTreeWalker(textBody, NodeFilter.SHOW_TEXT, {
                acceptNode(node) {
                    // Skip nodes already inside a <mark>
                    let p = node.parentNode;
                    while (p && p !== textBody) {
                        if (p.tagName === 'MARK') return NodeFilter.FILTER_REJECT;
                        p = p.parentNode;
                    }
                    // Must come AFTER myBanner
                    if (myBanner) {
                        if (!(myBanner.compareDocumentPosition(node) & Node.DOCUMENT_POSITION_FOLLOWING)) {
                            return NodeFilter.FILTER_REJECT;
                        }
                    }
                    // Must come BEFORE nextBanner
                    if (nextBanner) {
                        // node is before nextBanner if nextBanner is FOLLOWING node
                        if (!(node.compareDocumentPosition(nextBanner) & Node.DOCUMENT_POSITION_FOLLOWING)) {
                            return NodeFilter.FILTER_REJECT;
                        }
                    }
                    return NodeFilter.FILTER_ACCEPT;
                }
            });

            const textNodes = [];
            let n;
            while ((n = walker.nextNode())) textNodes.push(n);

            let count = 0;
            for (const textNode of textNodes) {
                const text = textNode.nodeValue;
                regex.lastIndex = 0;
                const matches = [...text.matchAll(regex)];
                if (matches.length === 0) continue;

                const frag = document.createDocumentFragment();
                let last = 0;

                for (const match of matches) {
                    if (match.index > last) {
                        frag.appendChild(document.createTextNode(text.slice(last, match.index)));
                    }
                    const m = document.createElement('mark');
                    m.className = `${category} pending-annotation`;
                    m.setAttribute('data-row', rowId || '');
                    m.setAttribute('data-skos', conceptLabel);
                    m.setAttribute('data-pending', 'true');
                    m.title = `${conceptLabel} [ausstehend]`;
                    m.textContent = match[0];
                    frag.appendChild(m);
                    count++;
                    last = match.index + match[0].length;
                }
                if (last < text.length) {
                    frag.appendChild(document.createTextNode(text.slice(last)));
                }
                textNode.parentNode.replaceChild(frag, textNode);
            }
            return count;
        }

        // Commit all pending annotations for a rowId into the table row
        function commitPendingAnnotations(rowId) {
            const pending = pendingAnnotations[rowId];
            if (!pending || pending.length === 0) return;

            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const activeRows = (currentAnnotationMode === 'manual')
                ? (docData.manual_table_rows || [])
                : (docData.table_rows || []);

            const row = activeRows.find(r => r.id === rowId);
            if (!row) return;

            for (const ann of pending) {
                if (ann.category === 'datierung') {
                    if (!row.datierung.includes(ann.conceptLabel)) row.datierung.push(ann.conceptLabel);
                } else if (ann.category === 'befund') {
                    if (!row.befunde.includes(ann.conceptLabel)) row.befunde.push(ann.conceptLabel);
                } else if (ann.category === 'fund') {
                    if (!row.funde.includes(ann.conceptLabel)) row.funde.push(ann.conceptLabel);
                }
            }

            // Upgrade all pending marks for this row to committed
            document.querySelectorAll(`#textBody mark[data-row="${rowId}"][data-pending="true"]`).forEach(m => {
                m.classList.add('has-skos-direct');
                m.classList.remove('pending-annotation');
                m.removeAttribute('data-pending');
                m.title = m.getAttribute('data-skos') || m.title.replace(' [ausstehend]', '');
            });

            delete pendingAnnotations[rowId];
            renderPipelineTable();
        }

        // Commit ALL pending annotations (e.g., before export or document switch)
        function commitAllPendingAnnotations() {
            const ids = Object.keys(pendingAnnotations);
            for (const rowId of ids) {
                commitPendingAnnotations(rowId);
            }
        }

        // Explicitly close the LAST (most recent) measure and commit its pending annotations
        function closeLastMeasure() {
            const banners = Array.from(document.querySelectorAll('#textBody .measure-banner'));
            if (banners.length > 0) {
                const lastBanner = banners[banners.length - 1];
                const lastBannerId = lastBanner.getAttribute('data-row');
                if (lastBannerId) {
                    commitMeasureSection(lastBannerId, null);
                    const docData = EMBEDDED_DOCS[activeDocKey];
                    const activeRows = (currentAnnotationMode === 'manual') ? docData?.manual_table_rows : docData?.table_rows;
                    const row = activeRows ? activeRows.find(r => r.id === lastBannerId) : null;
                    showToast(`✅ Letzte Maßnahme [${row ? row.ort : lastBannerId}] abgeschlossen – alle Begriffe in Tabelle übernommen.`, 'success');
                    return;
                }
            }
            commitAllPendingAnnotations();
            renderPipelineTable();
            saveManualState();
            showToast('✅ Alle ausstehenden Maßnahmen abgeschlossen.', 'success');
        }

        // =====================================================================
        // AUTOMATIC RECOGNITION OF DIRECT THESAURUS MATCHES (1:1 CORRESPONDENCE)
        // =====================================================================

        let autoDirectMatchEnabled = localStorage.getItem('auto_direct_match') !== 'false';

        function isAutoDirectMatchEnabled() {
            return autoDirectMatchEnabled;
        }

        function toggleAutoDirectMatch(val) {
            autoDirectMatchEnabled = val;
            localStorage.setItem('auto_direct_match', val ? 'true' : 'false');
            showToast(val ? "⚡ Auto-Direkttreffer aktiviert: Neue Maßnahmen erkennen direkte Begriffe automatisch." : "Auto-Direkttreffer deaktiviert.", "info");
        }

        function handleDirectMatchButtonClick() {
            if (currentActiveRowId && document.getElementById(`banner_${currentActiveRowId}`)) {
                const count = markAllDirectThesaurusMatchesProvisionally();
                showToast(`⚡ Direkte Thesaurus-Treffer im Text vorläufig markiert (${count} Stellen). Werden bei Maßnahme-Abschluss übernommen.`, "info");
            } else {
                const count = markAllDirectThesaurusMatchesProvisionally();
                showToast(`⚡ Direkte Thesaurus-Treffer im Text vorläufig markiert (${count} Stellen).`, "info");
            }
        }

        // Mark all 1:1 direct thesaurus concepts in textBody transparently and provisionally right away
        function markAllDirectThesaurusMatchesProvisionally() {
            const textBody = document.getElementById('textBody');
            if (!textBody) return 0;

            if (DIRECT_THESAURUS_CONCEPTS.length === 0) {
                initDirectThesaurusConcepts();
            }

            const rawTextLower = textBody.innerText.toLowerCase();
            let totalCount = 0;

            for (const item of DIRECT_THESAURUS_CONCEPTS) {
                if (!rawTextLower.includes(item.checkSub)) {
                    continue;
                }

                const regex = buildTermRegex(item.searchWord);

                // Collect plain text nodes not inside an existing mark or measure banner
                const walker = document.createTreeWalker(textBody, NodeFilter.SHOW_TEXT, {
                    acceptNode(node) {
                        let p = node.parentNode;
                        while (p && p !== textBody) {
                            if (p.tagName === 'MARK' || p.classList?.contains('measure-title-text') || p.classList?.contains('measure-banner')) {
                                return NodeFilter.FILTER_REJECT;
                            }
                            p = p.parentNode;
                        }
                        return NodeFilter.FILTER_ACCEPT;
                    }
                });

                const textNodes = [];
                let n;
                while ((n = walker.nextNode())) textNodes.push(n);

                for (const textNode of textNodes) {
                    const text = textNode.nodeValue;
                    regex.lastIndex = 0;
                    const matches = [...text.matchAll(regex)];
                    if (matches.length === 0) continue;

                    const frag = document.createDocumentFragment();
                    let last = 0;

                    for (const match of matches) {
                        // Safety: never match the preposition 'wegen' as 'Weg'
                        if (match[0].toLowerCase() === 'wegen') continue;

                        if (match.index > last) {
                            frag.appendChild(document.createTextNode(text.slice(last, match.index)));
                        }
                        const m = document.createElement('mark');
                        m.className = `${item.category} pending-annotation`;
                        m.setAttribute('data-skos', item.conceptLabel);
                        m.setAttribute('data-pending', 'true');
                        m.title = `${item.conceptLabel} [vorläufig]`;
                        m.textContent = match[0];
                        frag.appendChild(m);
                        totalCount++;
                        last = match.index + match[0].length;
                    }
                    if (last < text.length) {
                        frag.appendChild(document.createTextNode(text.slice(last)));
                    }
                    textNode.parentNode.replaceChild(frag, textNode);
                }
            }
            return totalCount;
        }

        // Commit all marks and pending terms in the section of rowId (up to nextRowId) into the table row
        function commitMeasureSection(rowId, nextRowId = null) {
            if (!rowId) return;

            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const activeRows = (currentAnnotationMode === 'manual') 
                ? (docData.manual_table_rows || []) 
                : (docData.table_rows || []);

            const row = activeRows.find(r => r.id === rowId);
            if (!row) return;

            const myBanner = document.getElementById(`banner_${rowId}`);
            if (!myBanner) return;

            const nextBanner = nextRowId ? document.getElementById(`banner_${nextRowId}`) : null;

            // Find all marks inside #textBody
            const marks = Array.from(document.querySelectorAll('#textBody mark'));

            for (const m of marks) {
                // Non-SKOS marks are managed separately
                if (m.classList.contains('non-skos')) continue;

                const markRow = m.getAttribute('data-row');
                const isExplicitlyForThisRow = (markRow === rowId);

                let inThisSection = false;
                if (isExplicitlyForThisRow) {
                    inThisSection = true;
                } else if (!markRow || markRow === '') {
                    // Check if positioned between myBanner and nextBanner
                    const isAfter = (myBanner.compareDocumentPosition(m) & Node.DOCUMENT_POSITION_FOLLOWING);
                    const isBefore = nextBanner ? (m.compareDocumentPosition(nextBanner) & Node.DOCUMENT_POSITION_FOLLOWING) : true;
                    if (isAfter && isBefore) inThisSection = true;
                }

                if (!inThisSection) continue;

                // COMMIT THIS MARK!
                m.setAttribute('data-row', rowId);
                m.classList.remove('pending-annotation');
                m.classList.add('has-skos-direct');
                m.removeAttribute('data-pending');
                m.title = m.getAttribute('data-skos') || m.title.replace(' [ausstehend]', '').replace(' [vorläufig]', '');

                const conceptLabel = m.getAttribute('data-skos');
                const cat = (m.className.includes('datierung')) ? 'datierung' 
                          : (m.className.includes('befund')) ? 'befund' 
                          : (m.className.includes('fund')) ? 'fund' : null;

                if (conceptLabel && cat) {
                    if (cat === 'datierung' && !row.datierung.includes(conceptLabel)) {
                        row.datierung.push(conceptLabel);
                    } else if (cat === 'befund' && !row.befunde.includes(conceptLabel)) {
                        row.befunde.push(conceptLabel);
                    } else if (cat === 'fund' && !row.funde.includes(conceptLabel)) {
                        row.funde.push(conceptLabel);
                    }
                }
            }

            // Also commit anything that was manually registered in pendingAnnotations[rowId]
            if (pendingAnnotations[rowId]) {
                for (const ann of pendingAnnotations[rowId]) {
                    if (ann.category === 'datierung' && !row.datierung.includes(ann.conceptLabel)) {
                        row.datierung.push(ann.conceptLabel);
                    } else if (ann.category === 'befund' && !row.befunde.includes(ann.conceptLabel)) {
                        row.befunde.push(ann.conceptLabel);
                    } else if (ann.category === 'fund' && !row.funde.includes(ann.conceptLabel)) {
                        row.funde.push(ann.conceptLabel);
                    }
                }
                delete pendingAnnotations[rowId];
            }

            renderPipelineTable();
            saveManualState();
        }

        // =====================================================================
        // NON-SKOS CANDIDATES MANAGEMENT (LISTE NEUER BEGRIFFE)
        // =====================================================================

        function updateProposalLabel(val) {
            const lbl = document.getElementById('labelTermToRescan');
            if (lbl) lbl.innerText = val || 'Begriff';
        }

        function updateBroaderSuggestions() {
            const catRadio = document.querySelector('input[name="nonSkosCat"]:checked');
            const cat = catRadio ? catRadio.value : 'Befund';
            const dl = document.getElementById('broaderConceptList');
            if (!dl) return;
            dl.innerHTML = '';

            const matching = currentSkosConcepts.filter(c => c.category === cat);
            matching.sort((a, b) => a.prefLabel.localeCompare(b.prefLabel, 'de'));

            const defaultBroaders = {
                'Befund': ['Grube', 'Gebäude', 'Siedlung', 'Gräberfeld', 'Grab', 'Wallanlage', 'Pfostengrube', 'Graben', 'Ofen', 'Estrich', 'Keller'],
                'Fund': ['Keramik', 'Gefäß', 'Fibel', 'Münze', 'Waffe', 'Werkzeug', 'Schmuck', 'Glas', 'Silex', 'Knochen', 'Schlacke'],
                'Datierung': ['Eisenzeit', 'Römische Zeit', 'Bronzezeit', 'Neolithikum', 'Mittelalter', 'Frühe Neuzeit', 'Kaiserzeit', 'Latènezeit']
            };

            const broadersSet = new Set(defaultBroaders[cat] || []);
            matching.forEach(c => {
                if (c.prefLabel && c.prefLabel.length < 25) broadersSet.add(c.prefLabel);
            });

            broadersSet.forEach(term => {
                const opt = document.createElement('option');
                opt.value = term;
                dl.appendChild(opt);
            });
        }

        function openNonSkosModalForSelection() {
            closeSuggestionPopover();
            const term = currentSelectedText.trim();
            document.getElementById('nonSkosTermInput').value = term;
            updateProposalLabel(term);

            const docData = EMBEDDED_DOCS[activeDocKey];
            const activeRows = (currentAnnotationMode === 'manual') ? docData?.manual_table_rows : docData?.table_rows;
            const targetRowId = currentSelectionRange ? findEnclosingMeasureRowId(currentSelectionRange) : currentActiveRowId;
            const row = (activeRows || []).find(r => r.id === targetRowId) || (activeRows || [])[0];

            document.getElementById('nonSkosMeasureDisplay').value = row ? `${row.ort || '-'} (${row.massnahme || '-'})` : 'Keine Maßnahme';
            document.getElementById('nonSkosNoteInput').value = '';
            document.getElementById('nonSkosBroaderInput').value = '';
            updateBroaderSuggestions();
            document.getElementById('nonSkosModal').style.display = 'flex';
            document.getElementById('nonSkosTermInput').focus();
        }

        function closeNonSkosModal() {
            document.getElementById('nonSkosModal').style.display = 'none';
        }

        function confirmSaveNonSkosCandidate(integrateIntoSkos = false) {
            const term = document.getElementById('nonSkosTermInput').value.trim();
            if (!term) {
                alert("Bitte einen Begriff eingeben!");
                return;
            }
            const catRadio = document.querySelector('input[name="nonSkosCat"]:checked');
            const cat = catRadio ? catRadio.value : 'Befund';
            const broaderTerm = (document.getElementById('nonSkosBroaderInput')?.value || '').trim();
            const note = document.getElementById('nonSkosNoteInput').value.trim();
            const rescan = document.getElementById('chkAutoRescanDocument')?.checked ?? true;

            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            if (!docData.non_skos_candidates) docData.non_skos_candidates = [];

            const activeRows = (currentAnnotationMode === 'manual') ? docData.manual_table_rows : docData.table_rows;
            const targetRowId = currentSelectionRange ? findEnclosingMeasureRowId(currentSelectionRange) : currentActiveRowId;
            const row = (activeRows || []).find(r => r.id === targetRowId) || (activeRows || [])[0];

            const candidateId = 'nskos_' + Date.now();
            const cand = {
                id: candidateId,
                term: term,
                category: cat,
                broader: broaderTerm,
                rowId: row ? row.id : '',
                ort: row ? row.ort : '-',
                massnahme: row ? row.massnahme : '-',
                page: row ? row.page : '-',
                note: note,
                timestamp: new Date().toISOString()
            };

            docData.non_skos_candidates.push(cand);

            if (integrateIntoSkos) {
                // 1-Click SKOS Proposal: Add concept to active vocabulary
                const newConcept = {
                    prefLabel: term,
                    altLabel: [],
                    category: cat,
                    broader: broaderTerm || null,
                    uri: `http://vocabs.bcdh.uni-bonn.de/hector/concept_user_${Date.now()}`
                };
                currentSkosConcepts.push(newConcept);

                // Save to localStorage
                try {
                    const customList = JSON.parse(localStorage.getItem('custom_skos_concepts') || '[]');
                    customList.push(newConcept);
                    localStorage.setItem('custom_skos_concepts', JSON.stringify(customList));
                } catch(e) {}

                // Wrap selection in standard category mark
                const catClass = cat.toLowerCase();
                if (currentSelectionRange) {
                    const mark = document.createElement('mark');
                    mark.className = `${catClass} has-skos-direct`;
                    mark.title = `${cat}: ${term} [Überbegriff: ${broaderTerm || 'Wurzel'}]`;
                    mark.setAttribute('data-concept', term);
                    mark.setAttribute('data-category', catClass);
                    try {
                        currentSelectionRange.surroundContents(mark);
                    } catch(e) {
                        const frag = currentSelectionRange.extractContents();
                        mark.appendChild(frag);
                        currentSelectionRange.insertNode(mark);
                    }
                }

                // Add term to active row's entity array
                if (row) {
                    const fieldMap = { 'Befund': 'befunde', 'Fund': 'funde', 'Datierung': 'datierung' };
                    const field = fieldMap[cat];
                    if (field && Array.isArray(row[field]) && !row[field].includes(term)) {
                        row[field].push(term);
                    }
                }

                let scanMatches = 1;
                if (rescan) {
                    scanMatches = scanDocumentForNewConcept(term, cat, broaderTerm);
                }

                closeNonSkosModal();
                if (window.getSelection()) window.getSelection().removeAllRanges();

                renderCandidatesTable();
                renderPipelineTable();
                renderVocabExplorer('');
                saveManualState();

                showToast(`💡 Begriff «${term}» (Überbegriff: ${broaderTerm || 'Wurzel'}) in SKOS übernommen & ${scanMatches} Stelle(n) annotiert!`, 'success');
                return;
            }

            // Normal candidate logging without immediate SKOS integration
            if (currentSelectionRange) {
                const mark = document.createElement('mark');
                mark.id = candidateId;
                mark.className = 'non-skos';
                mark.setAttribute('data-candidate-id', candidateId);
                mark.title = `🟣 ${cat}: ${term} [Ohne SKOS]`;
                mark.onclick = (e) => { e.stopPropagation(); switchSidebarTab('candidates'); };
                try {
                    currentSelectionRange.surroundContents(mark);
                } catch(e) {
                    const frag = currentSelectionRange.extractContents();
                    mark.appendChild(frag);
                    currentSelectionRange.insertNode(mark);
                }
            }

            closeNonSkosModal();
            if (window.getSelection()) window.getSelection().removeAllRanges();

            renderCandidatesTable();
            renderPipelineTable();
            saveManualState();

            showToast(`🟣 Begriff «${term}» in Liste für neue Begriffe eingetragen!`, 'success');
        }

        function scanDocumentForNewConcept(term, cat, broaderTerm) {
            const textBody = document.getElementById('textBody');
            if (!textBody) return 1;

            const catClass = cat.toLowerCase();
            const fieldMap = { 'Befund': 'befunde', 'Fund': 'funde', 'Datierung': 'datierung' };
            const field = fieldMap[cat];

            const regex = new RegExp(`\\b(${escapeRegExp(term)})\\b`, 'gi');
            let matchCount = 0;

            const paras = textBody.querySelectorAll('.reading-para, p');
            paras.forEach(para => {
                const walker = document.createTreeWalker(para, NodeFilter.SHOW_TEXT, null, false);
                const nodesToReplace = [];
                let node;
                while (node = walker.nextNode()) {
                    if (node.parentNode && node.parentNode.tagName === 'MARK') continue;
                    if (regex.test(node.nodeValue)) {
                        nodesToReplace.push(node);
                    }
                }

                nodesToReplace.forEach(textNode => {
                    const parent = textNode.parentNode;
                    const text = textNode.nodeValue;
                    const frag = document.createDocumentFragment();
                    let lastIdx = 0;
                    let m;
                    regex.lastIndex = 0;
                    while ((m = regex.exec(text)) !== null) {
                        matchCount++;
                        if (m.index > lastIdx) {
                            frag.appendChild(document.createTextNode(text.substring(lastIdx, m.index)));
                        }
                        const mark = document.createElement('mark');
                        mark.className = `${catClass} has-skos-direct`;
                        mark.title = `${cat}: ${term} [Überbegriff: ${broaderTerm || 'Wurzel'}]`;
                        mark.setAttribute('data-concept', term);
                        mark.setAttribute('data-category', catClass);
                        mark.appendChild(document.createTextNode(m[0]));
                        frag.appendChild(mark);
                        lastIdx = regex.lastIndex;

                        const prevBanner = findPrecedingMeasureBanner(mark);
                        if (prevBanner) {
                            const rowId = prevBanner.getAttribute('data-row-id');
                            const docData = EMBEDDED_DOCS[activeDocKey];
                            const activeRows = (currentAnnotationMode === 'manual') ? (docData?.manual_table_rows || []) : (docData?.table_rows || []);
                            const r = activeRows.find(x => x.id === rowId);
                            if (r && field && Array.isArray(r[field]) && !r[field].includes(term)) {
                                r[field].push(term);
                            }
                        }
                    }
                    if (lastIdx < text.length) {
                        frag.appendChild(document.createTextNode(text.substring(lastIdx)));
                    }
                    parent.replaceChild(frag, textNode);
                });
            });

            return Math.max(1, matchCount);
        }

        function findPrecedingMeasureBanner(node) {
            let cur = node;
            while (cur && cur.id !== 'textBody') {
                let prev = cur.previousElementSibling;
                while (prev) {
                    if (prev.classList && prev.classList.contains('measure-banner')) return prev;
                    const sub = prev.querySelector && prev.querySelector('.measure-banner');
                    if (sub) return sub;
                    prev = prev.previousElementSibling;
                }
                cur = cur.parentElement;
            }
            return null;
        }

        function deleteCandidate(candId, evt) {
            if (evt) evt.stopPropagation();
            if (!confirm("Diesen Begriff aus der Liste löschen?")) return;

            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData || !docData.non_skos_candidates) return;

            docData.non_skos_candidates = docData.non_skos_candidates.filter(c => c.id !== candId);

            // Remove mark in text or unwrap
            const mark = document.getElementById(candId) || document.querySelector(`mark[data-candidate-id="${candId}"]`);
            if (mark) {
                const parent = mark.parentNode;
                while (mark.firstChild) parent.insertBefore(mark.firstChild, mark);
                parent.removeChild(mark);
            }

            renderCandidatesTable();
            renderPipelineTable();
            saveManualState();
            showToast("Begriff entfernt.", "info");
        }

        function focusCandidateInText(candId) {
            const mark = document.getElementById(candId) || document.querySelector(`mark[data-candidate-id="${candId}"]`);
            if (mark) {
                mark.scrollIntoView({ behavior: 'smooth', block: 'center' });
                mark.style.outline = '3px solid #7e22ce';
                setTimeout(() => { mark.style.outline = ''; }, 2000);
            } else {
                showToast("Begriff im Text nicht gefunden.", "info");
            }
        }

        function renderCandidatesTable() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            const candidates = docData?.non_skos_candidates || [];
            const tbody = document.getElementById('candidatesTableBody');
            const countEl = document.getElementById('candidateCountDisplay');
            if (countEl) countEl.innerText = candidates.length;
            if (!tbody) return;
            tbody.innerHTML = '';

            if (candidates.length === 0) {
                tbody.innerHTML = `
                    <tr>
                        <td colspan="5" style="text-align:center; padding:30px; color:var(--text-muted);">
                            Noch keine Begriffe ohne SKOS erfasst.<br>
                            <small style="color:var(--text-subtle);">Markieren Sie ein Wort im Text und wählen Sie «🟣 Ohne SKOS».</small>
                        </td>
                    </tr>
                `;
                return;
            }

            candidates.forEach((c) => {
                const tr = document.createElement('tr');
                const catPill = `<span class="badge-tag" style="background:#f3e8ff; color:#7e22ce; border-color:#d8b4fe;">${escapeHtml(c.category)}</span>`;
                tr.innerHTML = `
                    <td><strong>${escapeHtml(c.page || '-')}</strong></td>
                    <td><strong>${escapeHtml(c.ort || '-')}</strong><br><small style="color:var(--text-muted);">${escapeHtml(c.massnahme && c.massnahme !== '-' ? c.massnahme : '')}</small></td>
                    <td>${catPill}</td>
                    <td>
                        <strong style="color:#7e22ce; cursor:pointer;" onclick="focusCandidateInText('${c.id}')" title="Klick springt zur Textstelle">
                            🟣 ${escapeHtml(c.term)}
                        </strong>
                        ${c.note ? `<br><small style="color:var(--text-muted); font-style:italic;">${escapeHtml(c.note)}</small>` : ''}
                    </td>
                    <td style="text-align:center;">
                        <button class="btn-icon" onclick="focusCandidateInText('${c.id}')" title="Im Text fokussieren">🔍</button>
                        <button class="btn-icon btn-delete" onclick="deleteCandidate('${c.id}', event)" title="Löschen">🗑️</button>
                    </td>
                `;
                tbody.appendChild(tr);
            });
        }

        function exportNonSkosCandidatesCSV() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            const candidates = docData?.non_skos_candidates || [];
            if (candidates.length === 0) {
                alert("Keine neuen Begriffe ohne SKOS vorhanden.");
                return;
            }

            let csv = "\uFEFFSeite;Ort;Massnahme;Kategorie;Neuer_Begriff;Notiz;Dokument\n";
            candidates.forEach(c => {
                csv += `"${c.page || ''}";"${c.ort || ''}";"${c.massnahme || ''}";"${c.category || ''}";"${c.term || ''}";"${c.note || ''}";"${docData.title || activeDocKey}"\n`;
            });

            downloadFileBlob(csv, `${activeDocKey}_Neue_Begriffe_ohne_SKOS.csv`, 'text/csv;charset=utf-8;');
            showToast("📥 CSV mit neuen Begriffen erfolgreich heruntergeladen!", "success");
        }

        function copyNonSkosCandidatesTSV() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            const candidates = docData?.non_skos_candidates || [];
            if (candidates.length === 0) {
                alert("Keine neuen Begriffe ohne SKOS vorhanden.");
                return;
            }

            let tsv = "Seite\tOrt\tMaßnahme\tKategorie\tNeuer_Begriff\tNotiz\n";
            candidates.forEach(c => {
                tsv += `${c.page || ''}\t${c.ort || ''}\t${c.massnahme || ''}\t${c.category || ''}\t${c.term || ''}\t${c.note || ''}\n`;
            });

            navigator.clipboard.writeText(tsv).then(() => {
                showToast("📋 Liste neuer Begriffe in Zwischenablage kopiert!", "success");
            });
        }

        // =====================================================================
        // APPLY ANNOTATION: Highlight selected text + all occurrences in text
        // Add to pending (not to table yet!) until next measure closes this one
        // =====================================================================
        function applyAnnotationToMeasure(category, conceptLabel) {
            if (!currentSelectionRange) return;

            // 1. Find enclosing measure from DOM position
            const targetRowId = findEnclosingMeasureRowId(currentSelectionRange);

            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            if (!docData.manual_table_rows) initManualTableRows(docData);

            const activeRows = (currentAnnotationMode === 'manual')
                ? docData.manual_table_rows
                : (docData.table_rows || []);

            // Guard: no measure defined yet
            if (!targetRowId || activeRows.length === 0) {
                alert("⚠️ Für diesen Textabschnitt existiert noch keine Maßnahme!\n\nBitte markieren Sie zuerst die Fundstelle und klicken Sie auf «📍 Als Maßnahme festlegen».");
                markAsNewMeasureFromSelection();
                return;
            }

            let row = activeRows.find(r => r.id === targetRowId)
                || activeRows.find(r => r.id === currentActiveRowId)
                || activeRows[0];

            if (!row) { alert("Bitte legen Sie zuerst eine Maßnahme an."); return; }

            // 2. Get the selected text as the search base
            const baseTerm = currentSelectedText.trim();

            // 3. Wrap the exact user-selection immediately (committed mark for the exact hit)
            const markId = 'mark_exact_' + Date.now();
            const exactMark = document.createElement('mark');
            exactMark.id = markId;
            exactMark.className = `${category} pending-annotation`;
            exactMark.setAttribute('data-row', row.id);
            exactMark.setAttribute('data-skos', conceptLabel);
            exactMark.setAttribute('data-pending', 'true');
            exactMark.title = `${conceptLabel} [ausstehend]`;
            exactMark.onclick = (e) => handleMarkClick(e, markId);

            try {
                currentSelectionRange.surroundContents(exactMark);
            } catch (err) {
                const fragment = currentSelectionRange.extractContents();
                exactMark.appendChild(fragment);
                currentSelectionRange.insertNode(exactMark);
            }

            closeSuggestionPopover();
            if (window.getSelection()) window.getSelection().removeAllRanges();

            // 4. Auto-highlight ALL remaining occurrences (inflected forms) in the text
            const extraCount = highlightTermInTextBody(baseTerm, category, conceptLabel, row.id);

            // 5. Add to pending annotations (deferred table entry)
            if (!pendingAnnotations[row.id]) pendingAnnotations[row.id] = [];
            // Deduplicate: only add if not already pending with same label
            const alreadyPending = pendingAnnotations[row.id].some(
                a => a.category === category && a.conceptLabel === conceptLabel
            );
            if (!alreadyPending) {
                pendingAnnotations[row.id].push({ category, conceptLabel });
            }

            // If the measure is ALREADY completed (i.e. has a next banner), commit immediately!
            const myBanner = document.getElementById(`banner_${row.id}`);
            const allBanners = Array.from(document.querySelectorAll('#textBody .measure-banner'));
            const myIdx = allBanners.indexOf(myBanner);
            const isAlreadyClosed = (myIdx >= 0 && myIdx + 1 < allBanners.length);

            if (isAlreadyClosed) {
                const nextBanner = allBanners[myIdx + 1];
                commitMeasureSection(row.id, nextBanner.getAttribute('data-row'));
                showToast(`✓ «${conceptLabel}» zu abgeschlossener Maßnahme [${row.ort}] hinzugefügt`, 'success');
            } else {
                renderPipelineTable();
                setActiveMeasure(row.id);
                saveManualState();
                const totalCount = extraCount + 1;
                showToast(`⏳ «${conceptLabel}» → ${totalCount} Stelle${totalCount !== 1 ? 'n' : ''} vorläufig markiert (in Tabelle bei nächster Maßnahme)`, 'info');
            }
        }

        // Mark as New Measure / Ort from selection
        function markAsNewMeasureFromSelection() {
            closeSuggestionPopover();
            const text = currentSelectedText.trim();
            
            // Smart auto-parse of Ort, Kreis, Maßnahme-ID
            let ort = text;
            let kreis = '';
            let mid = '';

            // Check sub-measure: e.g. "1. (1394/014)(NW 2010/1081)"
            const mSub = text.match(/^([0-9]+)\.\s*(?:\(([^)]+)\))?(?:\(([^)]+)\))?/);
            if (mSub) {
                const docData = EMBEDDED_DOCS[activeDocKey];
                const activeRows = (currentAnnotationMode === 'manual') ? docData?.manual_table_rows : docData?.table_rows;
                const lastRow = activeRows && activeRows.length > 0 ? activeRows[activeRows.length - 1] : null;
                if (lastRow) {
                    ort = lastRow.ort;
                    kreis = lastRow.kreis;
                }
                mid = mSub[1];
                if (mSub[2]) mid += ` (${mSub[2]})`;
                if (mSub[3]) mid += ` (${mSub[3]})`;
            } else {
                // Check format "Ort, Kreis (ID1)(ID2)"
                const mMain = text.match(/^([^,(]+)(?:,\s*([^(\n]+))?(?:\s*\(([^)\n]+)\))?(?:\s*\(([^)\n]+)\))?/);
                if (mMain) {
                    ort = mMain[1].trim();
                    if (mMain[2]) kreis = mMain[2].trim();
                    if (mMain[3]) mid = mMain[3].trim();
                    if (mMain[4]) mid += ` (${mMain[4].trim()})`;
                }
            }

            // Check gazetteer if kreis empty
            if (!kreis) {
                const g = GAZETTEER_DATA[ort.toLowerCase()];
                if (g && g.landkreis) kreis = g.landkreis;
            }

            // Detect page from preceding text
            let detectedPage = '1';
            const fullText = document.getElementById('textBody')?.innerText || '';
            const idx = fullText.indexOf(text);
            if (idx > -1) {
                const preText = fullText.substring(0, idx);
                const pageMatches = [...preText.matchAll(/--- SEITE\s+(\d+)\s*---|\b(3\d{2}|4\d{2}|5\d{2}|6\d{2})\s+Ausgrabungen/gi)];
                if (pageMatches.length > 0) {
                    const lastMatch = pageMatches[pageMatches.length - 1];
                    detectedPage = lastMatch[1] || lastMatch[2] || '1';
                }
            }

            document.getElementById('modalOrtInput').value = ort;
            document.getElementById('modalKreisInput').value = kreis;
            document.getElementById('modalMassnahmeInput').value = mid;
            document.getElementById('modalPageInput').value = detectedPage;

            document.getElementById('newMeasureModal').style.display = 'flex';
        }

        function openNewMeasureModal() {
            document.getElementById('modalOrtInput').value = '';
            document.getElementById('modalMassnahmeInput').value = '';
            document.getElementById('modalPageInput').value = '';
            document.getElementById('modalKreisInput').value = '';
            document.getElementById('newMeasureModal').style.display = 'flex';
        }

        function closeNewMeasureModal() {
            document.getElementById('newMeasureModal').style.display = 'none';
        }

        // Confirm New Measure: Inserts Banner in text + new row in table!
        // Also COMMITS all pending annotations of the PRECEDING measure!
        function confirmSaveNewMeasure() {
            const ort = document.getElementById('modalOrtInput').value.trim() || 'Unbekannt';
            const mid = document.getElementById('modalMassnahmeInput').value.trim();
            const page = document.getElementById('modalPageInput').value.trim() || '-';
            const kreis = document.getElementById('modalKreisInput').value.trim() || '-';

            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            if (!docData.manual_table_rows) initManualTableRows(docData);

            const activeRows = (currentAnnotationMode === 'manual') 
                ? docData.manual_table_rows 
                : (docData.table_rows || []);

            // Identify any preceding measure before inserting new banner
            const existingBanners = Array.from(document.querySelectorAll('#textBody .measure-banner'));
            const lastExistingBanner = existingBanners.length > 0 ? existingBanners[existingBanners.length - 1] : null;
            const precRowId = lastExistingBanner ? lastExistingBanner.getAttribute('data-row') : null;

            const newRowId = `row_${Date.now()}`;
            const newRow = {
                id: newRowId,
                page: page,
                ort: ort,
                kreis: kreis,
                massnahme: mid,
                datierung: [],
                befunde: [],
                funde: [],
                autor: "-"
            };

            activeRows.push(newRow);

            // Insert measure banner into text at current selection if available
            if (currentSelectionRange) {
                const banner = document.createElement('div');
                banner.className = 'measure-banner active-measure';
                banner.id = `banner_${newRowId}`;
                banner.setAttribute('data-row', newRowId);
                banner.onclick = () => setActiveMeasure(newRowId);
                banner.innerHTML = `
                    <span style="display:flex; align-items:center; gap:6px;">
                        <span>📍</span>
                        <span>Maßnahme: ${escapeHtml(ort)} ${mid ? '(' + escapeHtml(mid) + ')' : ''}</span>
                    </span>
                    <span class="m-badge">S. ${escapeHtml(page)}</span>
                `;

                // Wrap selection as title span
                const span = document.createElement('span');
                span.className = 'measure-title-text';
                span.setAttribute('data-row', newRowId);
                span.title = `Maßnahme: ${ort} (${mid})`;
                
                try {
                    currentSelectionRange.surroundContents(span);
                    span.parentElement.insertBefore(banner, span);
                } catch(e) {
                    const frag = currentSelectionRange.extractContents();
                    span.appendChild(frag);
                    currentSelectionRange.insertNode(span);
                    span.parentElement.insertBefore(banner, span);
                }
            }

            closeNewMeasureModal();

            // COMMIT ALL preceding measures: every measure created before newRowId is completed!
            const allBannersNow = Array.from(document.querySelectorAll('#textBody .measure-banner'));
            const newIdx = allBannersNow.findIndex(b => b.getAttribute('data-row') === newRowId);
            for (let i = 0; i < newIdx; i++) {
                const bId = allBannersNow[i].getAttribute('data-row');
                const nextBId = allBannersNow[i + 1].getAttribute('data-row');
                commitMeasureSection(bId, nextBId);
            }

            renderPipelineTable();
            renderCandidatesTable();
            setActiveMeasure(newRowId);
            saveManualState();

            showToast(`📍 Maßnahme [${ort} ${mid}] angelegt & aktiviert!`, 'success');
        }

        // Custom Types (Ort, Freitext)
        function confirmCustomType(type) {
            if (type === 'ort') {
                applyAnnotationToMeasure('ort', currentSelectedText);
            } else {
                const custom = prompt(`Freitext für «${currentSelectedText}»:`, currentSelectedText);
                if (custom && custom.trim()) {
                    applyAnnotationToMeasure(currentCategory, custom.trim());
                }
            }
        }

        // Render Pipeline Table
        function renderPipelineTable() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            if (!docData.manual_table_rows) {
                initManualTableRows(docData);
            }

            const activeRows = (currentAnnotationMode === 'manual') 
                ? docData.manual_table_rows 
                : (docData.table_rows || []);

            const tbody = document.getElementById('tableBody');
            tbody.innerHTML = '';
            document.getElementById('rowCountDisplay').innerText = activeRows.length;

            const filterQuery = document.getElementById('tableSearchInput').value.toLowerCase().trim();

            activeRows.forEach(r => {
                const tr = document.createElement('tr');
                tr.className = `table-row ${r.id === currentActiveRowId ? 'active-row' : ''}`;
                tr.id = `tbl_${r.id}`;
                tr.onclick = (e) => {
                    if (e.target.tagName !== 'BUTTON' && !e.target.classList.contains('tag-del-btn')) {
                        setActiveMeasure(r.id);
                        scrollToMeasureInText(r.id);
                    }
                };

                // Check filter
                if (filterQuery) {
                    const str = `${r.page} ${r.ort} ${r.kreis} ${r.massnahme} ${r.datierung.join(' ')} ${r.befunde.join(' ')} ${r.funde.join(' ')}`.toLowerCase();
                    if (!str.includes(filterQuery)) {
                        tr.style.display = 'none';
                    }
                }

                // Render badges (shows pending info if pending annotations exist for this row)
                const pending = pendingAnnotations[r.id] || [];
                const renderBadges = (arr, cat) => {
                    const pendingForCat = pending.filter(p => p.category === cat || (cat === 'befund' && p.category === 'befund'));
                    const allBadges = [];

                    // Committed badges (with delete), filtering out generic placeholders like 'Fund (SKOS)' or '-'
                    const genericBad = new Set(['-', 'none', 'nan', 'fund', 'fund (skos)', 'befund', 'befund (skos)', 'datierung', 'datierung (skos)']);
                    (arr || []).forEach((item, idx) => {
                        if (!item || genericBad.has(String(item).trim().toLowerCase())) return;
                        allBadges.push(`
                            <span class="badge-tag ${cat}" title="Klick springt zur Textstelle" onclick="focusTermInText('${r.id}', '${escapeHtml(item)}')">
                                ${escapeHtml(item)}
                                <button class="tag-del-btn" title="Entfernen" onclick="removeTermFromRow('${r.id}', '${cat}', ${idx}, event)">✕</button>
                            </span>
                        `);
                    });

                    // Pending badges (greyed out, with ⏳)
                    pendingForCat.forEach((ann, pi) => {
                        allBadges.push(`
                            <span class="badge-tag ${cat}" style="opacity:0.55; border-style:dashed;" title="Ausstehend – wird bei nächster Maßnahme eingetragen">
                                ⏳ ${escapeHtml(ann.conceptLabel)}
                            </span>
                        `);
                    });

                    if (allBadges.length === 0) {
                        const emptyLbl = cat === 'fund' ? 'keine Funde' : (cat === 'befund' ? 'keine Befunde' : '–');
                        return `<span style="color:var(--text-subtle); font-style:italic; font-size:11px;">${emptyLbl}</span>`;
                    }
                    return allBadges.join('');
                };

                // Check if row is georeferenced (explicit coords or offline Tier 0/1 Gazetteer)
                let hasGeo = Boolean(r.lat && r.lon && !isNaN(parseFloat(r.lat)) && !isNaN(parseFloat(r.lon)));
                if (!hasGeo && typeof resolveRowCoordinatesOffline === 'function') {
                    const resolved = resolveRowCoordinatesOffline(r);
                    if (resolved && resolved.lat && resolved.lon) {
                        r.lat = resolved.lat;
                        r.lon = resolved.lon;
                        r.coord_tier = resolved.tierDesc;
                        r.coord_tier_num = resolved.tier;
                        r.uncertainty_m = resolved.uncertainty_m;
                        r.coord_source = resolved.coord_source;
                        if (resolved.pleiades_uri) r.pleiades_uri = resolved.pleiades_uri;
                        if (resolved.provenance_type) r.provenance_type = resolved.provenance_type;
                        hasGeo = true;
                    }
                }
                const mapStatusBadge = hasGeo
                    ? `<button type="button" class="geo-badge geo-badge-on" onclick="event.stopPropagation(); jumpToRowOnMap('${r.id}')" title="Auf GIS-Karte anzeigen (${r.lat}, ${r.lon})">📍 Auf Karte</button>`
                    : `<button type="button" class="geo-badge geo-badge-off" onclick="event.stopPropagation(); jumpToRowOnMap('${r.id}')" title="Noch nicht verortet – Klick öffnet GIS-Suche">⚠️ Nicht auf Karte</button>`;

                tr.innerHTML = `
                    <td><strong>${escapeHtml(r.page || '-')}</strong></td>
                    <td>
                        <strong style="color:var(--text-main);">${escapeHtml(r.ort || '-')}</strong><br>
                        <small style="color:var(--text-muted);">${escapeHtml(r.kreis && r.kreis !== '-' ? r.kreis : '')}</small><br>
                        ${mapStatusBadge}
                    </td>
                    <td>
                        <span class="badge-tag aktivitaet">${escapeHtml(r.massnahme && r.massnahme !== '-' ? r.massnahme : '-')}</span>
                        ${r.massnahme_art && r.massnahme_art !== '-' ? `<div style="margin-top:3px; font-size:10.5px; color:var(--primary); font-weight:600;">${escapeHtml(r.massnahme_art)}</div>` : ''}
                    </td>
                    <td>${renderBadges(r.datierung, 'datierung')}</td>
                    <td>${renderBadges(r.befunde, 'befund')}</td>
                    <td>${renderBadges(r.funde, 'fund')}</td>
                    <td style="text-align:center; white-space:nowrap;">
                        <button class="btn-icon" onclick="event.stopPropagation(); openQuickEditRowModal('${r.id}')" title="Zeile bearbeiten">✏️</button>
                        <button class="btn-icon" onclick="event.stopPropagation(); toggleRowVerified('${r.id}')" title="Als geprüft markieren" style="${r.verified ? 'color:#059669; font-weight:700;' : ''}">${r.verified ? '✓' : '☐'}</button>
                        <button class="btn-icon" onclick="event.stopPropagation(); openMeasureGraphModal('${r.id}')" title="Kontext-Graph öffnen">🕸️</button>
                        <button class="btn-icon" onclick="event.stopPropagation(); scrollToMeasureInText('${r.id}')" title="Im Text fokussieren">🔍</button>
                        <button class="btn-icon btn-delete" onclick="event.stopPropagation(); deleteMeasureRow('${r.id}')" title="Maßnahme löschen">🗑️</button>
                    </td>
                `;
                tbody.appendChild(tr);
            });

            // Sync modern Site Cards view
            if (typeof renderSiteCardsView === 'function') {
                renderSiteCardsView(activeRows, filterQuery);
            }

            // Auto-save manual state after every table update
            saveManualState();
        }

        function filterTableRows(val) {
            renderPipelineTable();
        }

        // Remove a specific term from a row (works for both manual and pipeline mode)
        function removeTermFromRow(rowId, cat, idx, evt) {
            if (evt) {
                evt.preventDefault();
                evt.stopPropagation();
            }
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;

            // Get the right row set based on current mode
            const activeRows = (currentAnnotationMode === 'manual')
                ? (docData.manual_table_rows || [])
                : (docData.table_rows || []);

            const row = activeRows.find(r => r.id === rowId);
            if (!row) return;

            // Ensure column arrays are real arrays (not legacy strings)
            if (typeof row.datierung === 'string') row.datierung = normalizeRowTerms(row.datierung);
            if (typeof row.befunde === 'string') row.befunde = normalizeRowTerms(row.befunde);
            if (typeof row.funde === 'string') row.funde = normalizeRowTerms(row.funde);
            if (!Array.isArray(row.datierung)) row.datierung = [];
            if (!Array.isArray(row.befunde)) row.befunde = [];
            if (!Array.isArray(row.funde)) row.funde = [];

            let col;
            if (cat === 'datierung') col = row.datierung;
            else if (cat === 'befund' || cat === 'befunde') col = row.befunde;
            else col = row.funde;

            if (!col || idx < 0 || idx >= col.length) return;

            const removed = col[idx];
            col.splice(idx, 1);

            // Also clean up from pendingAnnotations if present
            if (pendingAnnotations[rowId]) {
                pendingAnnotations[rowId] = pendingAnnotations[rowId].filter(p => p.conceptLabel !== removed);
            }

            // Remove and unwrap the mark from the text body
            const cleanRemoved = removed.replace(/\s*\(SKOS\)/gi, '').trim().toLowerCase();
            const marks = document.querySelectorAll(`#textBody mark`);
            for (const m of marks) {
                const mSkos = (m.getAttribute('data-skos') || '').replace(/\s*\(SKOS\)/gi, '').trim().toLowerCase();
                const mRow = m.getAttribute('data-row');
                if (mSkos === cleanRemoved && (!mRow || mRow === rowId)) {
                    const parent = m.parentNode;
                    while (m.firstChild) parent.insertBefore(m.firstChild, m);
                    parent.removeChild(m);
                    break;
                }
            }

            renderPipelineTable();
            saveManualState();
            setActiveMeasure(currentActiveRowId);
            showToast(`✕ «${removed}» entfernt.`, "info");
        }

        // Delete an entire measure row
        function deleteMeasureRow(rowId) {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const activeRows = (currentAnnotationMode === 'manual') 
                ? docData.manual_table_rows 
                : docData.table_rows;
            if (!activeRows) return;

            if (confirm("Möchten Sie diese Maßnahme und alle ihre Einträge wirklich löschen?")) {
                if (currentAnnotationMode === 'manual') {
                    docData.manual_table_rows = docData.manual_table_rows.filter(r => r.id !== rowId);
                } else {
                    docData.table_rows = docData.table_rows.filter(r => r.id !== rowId);
                }
                const b = document.getElementById(`banner_${rowId}`);
                if (b) b.remove();
                document.querySelectorAll(`[data-row="${rowId}"]`).forEach(el => {
                    if (el.tagName === 'MARK') {
                        el.replaceWith(...el.childNodes);
                    } else if (el.classList.contains('measure-title-text')) {
                        el.replaceWith(...el.childNodes);
                    }
                });
                renderPipelineTable();
                setActiveMeasure(null);
                showToast("Maßnahme gelöscht.");
            }
        }

        // Scroll to measure in text
        function scrollToMeasureInText(rowId) {
            window._suppressScrollSyncUntil = Date.now() + 1200;
            const flashEl = (el, cls = 'active-measure') => {
                if (!el) return false;
                el.scrollIntoView({ behavior: 'smooth', block: 'center' });
                el.classList.add(cls);
                setTimeout(() => el.classList.remove(cls), 2200);
                return true;
            };

            // 1. Direct measure banner
            const banner = document.getElementById(`banner_${rowId}`);
            if (flashEl(banner, 'active-measure')) return;

            // 2. Any mark tagged with this rowId
            const marks = document.querySelectorAll(`mark[data-row="${rowId}"]`);
            if (marks.length > 0 && flashEl(marks[0], 'active-mark')) return;

            // 3. Reliable fallback: search for row.ort / row.massnahme in banners, marks, or text nodes
            const docData = EMBEDDED_DOCS[activeDocKey];
            const activeRows = (currentAnnotationMode === 'manual' && (docData?.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData?.table_rows || []);
            const row = activeRows.find(r => r.id === rowId);
            if (!row) return;

            const needles = [row.massnahme, row.ort].filter(x => x && x !== '-' && x !== 'nan' && x.length >= 2);
            const textBody = document.getElementById('textBody');
            if (!textBody) return;

            for (const needle of needles) {
                const nl = needle.toLowerCase();
                // Check banners first
                for (const b of textBody.querySelectorAll('.measure-banner')) {
                    if ((b.innerText || '').toLowerCase().includes(nl)) {
                        if (flashEl(b, 'active-measure')) return;
                    }
                }
                // Check any mark
                for (const m of textBody.querySelectorAll('mark')) {
                    if ((m.innerText || '').toLowerCase().includes(nl)) {
                        if (flashEl(m, 'active-mark')) return;
                    }
                }
                // Check text nodes via TreeWalker
                const walker = document.createTreeWalker(textBody, NodeFilter.SHOW_TEXT);
                let node;
                while ((node = walker.nextNode())) {
                    if ((node.nodeValue || '').toLowerCase().includes(nl) && node.parentElement) {
                        if (flashEl(node.parentElement, 'active-mark')) return;
                    }
                }
            }
        }

        // Focus and visibly pulse a term inside the measure's DOM section in #textBody
        function focusTermInText(rowId, term) {
            window._suppressScrollSyncUntil = Date.now() + 1200;
            const cleanTerm = String(term || '').replace(/\s*\(SKOS\)/gi, '').trim().toLowerCase();
            if (!cleanTerm) { scrollToMeasureInText(rowId); return; }

            const pulseMark = (m) => {
                document.querySelectorAll('#textBody mark.active-mark').forEach(el => el.classList.remove('active-mark'));
                m.scrollIntoView({ behavior: 'smooth', block: 'center' });
                m.classList.add('active-mark');
                setTimeout(() => m.classList.remove('active-mark'), 3000);
            };

            const textBody = document.getElementById('textBody');
            if (!textBody) return;

            // Collect marks inside this measure's DOM span (between #banner_<rowId> and the next .measure-banner)
            const banner = document.getElementById(`banner_${rowId}`);
            let candidateMarks = Array.from(textBody.querySelectorAll(`mark[data-row="${rowId}"]`));
            if (banner) {
                const allBanners = Array.from(textBody.querySelectorAll('.measure-banner'));
                const bIdx = allBanners.indexOf(banner);
                const nextBanner = (bIdx !== -1 && bIdx + 1 < allBanners.length) ? allBanners[bIdx + 1] : null;
                const allMarks = Array.from(textBody.querySelectorAll('mark'));
                const sectionMarks = allMarks.filter(m => {
                    const afterStart = Boolean(banner.compareDocumentPosition(m) & Node.DOCUMENT_POSITION_FOLLOWING);
                    const beforeEnd = !nextBanner || Boolean(m.compareDocumentPosition(nextBanner) & Node.DOCUMENT_POSITION_FOLLOWING);
                    return afterStart && beforeEnd;
                });
                if (sectionMarks.length > 0) candidateMarks = sectionMarks;
            }

            // 1. Exact or substring match on mark text or SKOS label within this measure
            const termBase = cleanTerm.replace(/\s*\([^)]*\)/g, '').trim();
            for (const m of candidateMarks) {
                const mTxt = (m.innerText || '').trim().toLowerCase();
                const mSkos = (m.getAttribute('data-skos') || '').replace(/\s*\(skos\)/gi, '').trim().toLowerCase();
                if (
                    mTxt === cleanTerm || mSkos === cleanTerm
                    || (termBase.length >= 3 && (mTxt.includes(termBase) || mSkos.includes(termBase) || termBase.includes(mTxt)))
                ) {
                    pulseMark(m);
                    return;
                }
            }

            // 2. Fallback: search anywhere in #textBody marks
            for (const m of textBody.querySelectorAll('mark')) {
                const mTxt = (m.innerText || '').trim().toLowerCase();
                const mSkos = (m.getAttribute('data-skos') || '').replace(/\s*\(skos\)/gi, '').trim().toLowerCase();
                if (mTxt === cleanTerm || mSkos === cleanTerm) {
                    pulseMark(m);
                    return;
                }
            }

            scrollToMeasureInText(rowId);
        }

        // Remove a term by its clean label from a row AND unwrap its <mark> in the reading text
        function removeTermByLabel(rowId, cat, termLabel) {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData) return;
            const activeRows = (currentAnnotationMode === 'manual' && (docData.manual_table_rows || []).length > 0)
                ? docData.manual_table_rows : (docData.table_rows || []);
            const row = activeRows.find(r => r.id === rowId);
            if (!row) return;

            const cleanTarget = String(termLabel || '').replace(/\s*\(SKOS\)/gi, '').trim().toLowerCase();
            const field = (cat === 'datierung') ? 'datierung' : ((cat === 'befund' || cat === 'befunde') ? 'befunde' : 'funde');
            const arr = Array.isArray(row[field])
                ? row[field]
                : String(row[field] || '').split(/[,;]/).map(s => s.trim()).filter(Boolean);
            const filtered = arr.filter(x => x.replace(/\s*\(SKOS\)/gi, '').trim().toLowerCase() !== cleanTarget);
            row[field] = Array.isArray(row[field]) ? filtered : (filtered.join(', ') || '-');
            if (field === 'datierung' && typeof recomputeRowChronology === 'function') recomputeRowChronology(row);

            // Unwrap matching <mark> elements in the text body
            document.querySelectorAll('#textBody mark').forEach(m => {
                const mRow = m.getAttribute('data-row');
                const mSkos = (m.getAttribute('data-skos') || '').replace(/\s*\(SKOS\)/gi, '').trim().toLowerCase();
                const mTxt = (m.innerText || '').trim().toLowerCase();
                if ((!mRow || mRow === rowId) && (mSkos === cleanTarget || mTxt === cleanTarget)) {
                    const parent = m.parentNode;
                    if (parent) {
                        while (m.firstChild) parent.insertBefore(m.firstChild, m);
                        parent.removeChild(m);
                    }
                }
            });

            renderPipelineTable();
            if (typeof showToast === 'function') showToast(`✕ «${termLabel}» entfernt & im Text demarkiert`, 'info');
        }

        // Right-click (or Alt+Click) on any <mark> in the text -> unwrap mark & remove from enclosing measure
        function findEnclosingMeasureRowId(el) {
            if (!el) return currentActiveRowId;
            const direct = el.getAttribute && el.getAttribute('data-row');
            if (direct) return direct;
            // Walk backwards across preceding measure banners in #textBody
            const textBody = document.getElementById('textBody');
            if (!textBody) return currentActiveRowId;
            const banners = Array.from(textBody.querySelectorAll('.measure-divider-banner[data-row], .measure-banner[data-row], mark.aktivitaet[data-row]'));
            let bestRow = currentActiveRowId;
            for (const b of banners) {
                const rel = b.compareDocumentPosition(el);
                if (rel & Node.DOCUMENT_POSITION_FOLLOWING) {
                    bestRow = b.getAttribute('data-row') || bestRow;
                } else {
                    break;
                }
            }
            return bestRow;
        }

        function handleMarkUnmark(evt, markId) {
            evt.preventDefault();
            evt.stopPropagation();
            const mark = document.getElementById(markId);
            if (!mark) return;
            const rawText = (mark.innerText || '').trim();
            const skosLabel = (mark.getAttribute('data-skos') || rawText || '').replace(/\s*\(SKOS\)/gi, '').trim();
            const cat = mark.classList.contains('datierung') ? 'datierung'
                : (mark.classList.contains('befund') ? 'befund' : 'fund');
            const rowId = findEnclosingMeasureRowId(mark);

            // 1. Permanently remove this span from docData.spans (by exact start/end) so re-renders never restore it
            const docData = EMBEDDED_DOCS[activeDocKey];
            const spStart = parseInt(mark.getAttribute('data-span-start') || '-1', 10);
            const spEnd = parseInt(mark.getAttribute('data-span-end') || '-1', 10);
            if (docData && Array.isArray(docData.spans) && spStart >= 0 && spEnd >= 0) {
                for (const sp of docData.spans) {
                    if (sp && sp.start === spStart && sp.end === spEnd) {
                        sp._removed = true;
                    }
                }
            }

            // 2. Unwrap this exact mark from DOM immediately (keeping plain text intact)
            const parent = mark.parentNode;
            if (parent) {
                while (mark.firstChild) parent.insertBefore(mark.firstChild, mark);
                parent.removeChild(mark);
            }

            // 3. Remove BOTH the SKOS label and the raw text token from the enclosing measure card
            let removedFromCard = false;
            if (rowId) {
                if (skosLabel && typeof removeTermByLabel === 'function') {
                    removeTermByLabel(rowId, cat, skosLabel);
                    removedFromCard = true;
                }
                if (rawText && rawText.toLowerCase() !== skosLabel.toLowerCase() && typeof removeTermByLabel === 'function') {
                    removeTermByLabel(rowId, cat, rawText);
                }
            }
            if (typeof showToast === 'function') {
                showToast(`✕ «${skosLabel || rawText}» demarkiert${removedFromCard ? ' & aus Karte entfernt' : ''}`, 'info');
            }
        }

        function handleMarkClick(evt, markId) {
            if (evt && evt.altKey) {
                handleMarkUnmark(evt, markId);
                return;
            }
            evt.stopPropagation();
            const mark = document.getElementById(markId);
            if (!mark) return;

            const rowId = mark.getAttribute('data-row');
            if (rowId) {
                setActiveMeasure(rowId);
                const cardEl = document.getElementById(`card_${rowId}`) || document.getElementById(`tbl_${rowId}`);
                if (cardEl) {
                    cardEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                }
            }

            // Activity codes jump to their linked Maßnahme and should never be added as SKOS concepts
            if (mark.classList.contains('aktivitaet')) {
                return;
            }

            // 1-Click SKOS-Export collector (allow click even if user had a tiny 1-2 char mouse jitter)
            const sel = window.getSelection();
            if (!sel || sel.toString().trim().length < 3) {
                if (typeof handleMarkSkosExportClick === 'function') {
                    handleMarkSkosExportClick(mark);
                }
            }
        }

