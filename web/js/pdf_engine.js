        // =====================================================================
        // IN-BROWSER PDF ENGINE (Page selection, 1-col / 2-col, AI Extraction)
        // =====================================================================

        let currentPdfDoc = null;
        let currentPdfFile = null;
        let currentPdfFileName = '';
        let currentPdfTotalPages = 0;
        let currentPdfSelectedPages = new Set();
        let currentPdfRomanRange = null; // { start, end } when auto-detected
        let currentPdfDetectedLayout = 'auto'; // '2col' | '1col' | 'auto'
        let currentPdfColumnLayout = 'auto'; // 'auto' | '2col' | '1col'
        let currentPdfActionMode = 'text'; // kept for legacy compatibility
        let isAiExtractionCancelled = false;

        function openPdfProcessingModal() {
            document.getElementById('pdfProcessingModal').style.display = 'flex';
            updateLlmUiState();
        }

        function closePdfProcessingModal() {
            document.getElementById('pdfProcessingModal').style.display = 'none';
        }

        async function autoScanPdfRomanAndLayout() {
            if (!currentPdfDoc || !currentPdfTotalPages) return;
            const banner = document.getElementById('pdfAutoDetectBanner');
            const romanEl = document.getElementById('pdfAutoRomanStatus');
            const layoutEl = document.getElementById('pdfAutoLayoutStatus');
            const btnRoman = document.getElementById('btnPresetRoman');

            if (banner) banner.style.display = 'flex';
            if (romanEl) romanEl.innerText = `🔍 Scanne ${currentPdfTotalPages} Seiten nach Kapitel „Römische Zeit“…`;
            if (layoutEl) layoutEl.innerText = '📐 Prüfe Spalten-Layout…';

            // Ported 1:1 from src/archaeo_extract/epoch_slicer.py (visual-line heading detection!)
            const romanInlineRe = /^\s*(?:(?:\d{2,4}\s+)?(?:Hallstatt-\s*und\s+Lat[eè]nezeit\s*\/\s*)?)?R\s*[oö0bed6]\s*m\s*i\s*s\s*c\s*h\s*e\s+(?:K\s*a\s*i\s*s\s*e\s*r\s*)?Z\s*e\s*i\s*t(?:\s*\d{2,4})?\s*$/i;
            const romanCompactRe = /^(?:[\d.\-–—/]+)?(?:hallstatt-?undlat[eè]nezeit\/)?r[oö0bed6]mische(?:kaiser)?zeit(?:\/[a-zäöüß]+)?(?:[\d.\-–—]+)?$|^(?:[\d.\-–—/]+)?r[oö0bed6]merzeit(?:[\d.\-–—]+)?$/i;
            const postRomanInlineRe = /^\s*(?:\d{2,4}\s+)?(?:Fr\s*[aäde]\s*n\s*k\s*i\s*s\s*c\s*h\s*e\s+Z\s*e\s*i\s*t(?:\s*\([^)]*\))?|M\s*e\s*r\s*o\s*w\s*i\s*n\s*g\s*e\s*r\s*z\s*e\s*i\s*t|M\s*i\s*t\s*t\s*e\s*l\s*a\s*l\s*t\s*e\s*r(?:\s+und\s+(?:fr[uüi]{1,2}he\s+)?N\s*e\s*u\s*z\s*e\s*i\s*t)?|F\s*r\s*[uüi]{1,2}\s*h\s*e\s*s\s+M\s*i\s*t\s*t\s*e\s*l\s*a\s*l\s*t\s*e\s*r|U\s*n\s*b\s*e\s*s\s*t\s*i\s*m\s*m\s*t\s*e\s+Z\s*e\s*i\s*t|N\s*e\s*u\s*z\s*e\s*i\s*t)(?:\s*\d{2,4})?\s*$/i;
            const frontmatterExclRe = /\b(sammlung|abteilung|museum|jahresbericht|tätigkeitsbericht|lehrveranstaltung|vorlesung|publikation)\b/i;
            const romanRunningRe = /R[oö0be]mische\s+(?:Kaiser)?[Zz]eit|R[oö0be]merzeit/i;
            const tocLineRe = /R[oö0be]mische\s+Zeit\s*[.\s·]{3,}\s*\d+/i;

            const isRomanHeadingLine = (line) => {
                const s = line.trim();
                if (!s || s.length > 65 || frontmatterExclRe.test(s) || tocLineRe.test(s)) return false;
                if (romanInlineRe.test(s)) return true;
                const compact = s.replace(/\s+/g, '').toLowerCase();
                return romanCompactRe.test(compact);
            };
            const isPostRomanHeadingLine = (line) => {
                const s = line.trim();
                if (!s || s.length > 65 || frontmatterExclRe.test(s)) return false;
                return postRomanInlineRe.test(s);
            };

            let romanStart = null;
            let romanEnd = null;
            const romanRunningPages = [];

            // 1. Scan all pages using visual Y-grouped lines (matches epoch_slicer.py)
            for (let p = 1; p <= currentPdfTotalPages; p++) {
                try {
                    const page = await currentPdfDoc.getPage(p);
                    const tc = await page.getTextContent({ normalizeWhitespace: false });
                    const lineMap = new Map();
                    for (const it of tc.items) {
                        if (!it.str || !it.str.trim()) continue;
                        const yKey = Math.round(it.transform[5] / 4.0) * 4.0;
                        if (!lineMap.has(yKey)) lineMap.set(yKey, []);
                        lineMap.get(yKey).push(it);
                    }
                    const sortedYs = Array.from(lineMap.keys()).sort((a, b) => b - a); // top-to-bottom
                    const lines = sortedYs.map(y =>
                        lineMap.get(y).sort((a, b) => a.transform[4] - b.transform[4]).map(it => it.str).join(' ').replace(/\s+/g, ' ').trim()
                    );

                    // Check top 2 lines for running header ("Römische Zeit" / "Hallstatt- und Latenezeit/Römische Zeit")
                    const topText = lines.slice(0, 2).join(' ');
                    if (romanRunningRe.test(topText) && !frontmatterExclRe.test(topText) && !tocLineRe.test(topText)) {
                        romanRunningPages.push(p);
                    }

                    for (const ln of lines) {
                        if (romanStart === null && isRomanHeadingLine(ln)) {
                            romanStart = p;
                            break;
                        }
                        if (romanStart !== null && p > romanStart && isPostRomanHeadingLine(ln)) {
                            romanEnd = p; // include transition page (matches epoch_slicer.py)
                            break;
                        }
                    }
                    if (romanStart !== null && romanEnd !== null) break;
                } catch (_e) { /* skip unreadable page */ }
            }

            // Fallback / refinement using running header pages (handles split headings like "Hallstatt- und Latenezeit / Römische Zeit")
            if (romanRunningPages.length > 0) {
                if (romanStart === null || romanRunningPages[0] < romanStart) {
                    romanStart = romanRunningPages[0];
                }
                const lastRun = romanRunningPages[romanRunningPages.length - 1];
                if (romanEnd === null || (lastRun > romanEnd && lastRun - romanEnd <= 3)) {
                    romanEnd = lastRun;
                }
            }
            if (romanStart !== null && romanEnd === null) {
                romanEnd = Math.min(currentPdfTotalPages, romanStart + 25);
            }

            if (romanStart !== null) {
                currentPdfRomanRange = { start: romanStart, end: romanEnd };
                const cnt = romanEnd - romanStart + 1;
                if (romanEl) romanEl.innerText = `✓ Römische Zeit automatisch erkannt: PDF-S. ${romanStart}–${romanEnd} (${cnt} von ${currentPdfTotalPages} Seiten)`;
                if (btnRoman) {
                    btnRoman.disabled = false;
                    btnRoman.innerText = `🏛️ Römische Zeit (${romanStart}-${romanEnd})`;
                }
                document.getElementById('pdfPageRangeInput').value = `${romanStart}-${romanEnd}`;
                setPdfRangePreset(`${romanStart}-${romanEnd}`);
            } else {
                currentPdfRomanRange = null;
                if (romanEl) romanEl.innerText = `ℹ️ Kein eigenes Kapitel „Römische Zeit“ erkannt — Seiten bitte manuell wählen`;
                if (btnRoman) btnRoman.disabled = true;
            }

            // 2. Auto-detect 1-column vs 2-column layout on up to 3 sample pages
            const samplePages = romanStart !== null
                ? [romanStart, Math.min(romanStart + 1, romanEnd), Math.min(romanStart + 2, romanEnd)]
                : [1, Math.min(2, currentPdfTotalPages), Math.min(3, currentPdfTotalPages)];
            const uniqueSamples = Array.from(new Set(samplePages));
            let twoColVotes = 0;
            let oneColVotes = 0;

            for (const sp of uniqueSamples) {
                try {
                    const page = await currentPdfDoc.getPage(sp);
                    const vp = page.getViewport({ scale: 1.0 });
                    const tc = await page.getTextContent({ normalizeWhitespace: false });
                    const items = tc.items.filter(it => it.str && it.str.trim().length > 0);
                    if (items.length < 25) continue;
                    const gutter = analyzePageColumns(items, vp.width, 'auto');
                    if (gutter !== null) twoColVotes++;
                    else oneColVotes++;
                } catch (_e) {}
            }

            if (twoColVotes > oneColVotes) {
                currentPdfDetectedLayout = '2col';
                if (layoutEl) layoutEl.innerText = `✓ Layout automatisch erkannt: 2-spaltig (Spaltenschnitt aktiv, manuell änderbar)`;
                setPdfColumnLayout('2col');
            } else {
                currentPdfDetectedLayout = '1col';
                if (layoutEl) layoutEl.innerText = `✓ Layout automatisch erkannt: 1-spaltig (Seitenbreite, manuell änderbar)`;
                setPdfColumnLayout('1col');
            }
        }

        async function handlePdfSelectedForModal(evt) {
            const file = evt.target.files[0];
            if (!file) return;

            if (typeof pdfjsLib === 'undefined') {
                alert("PDF.js ist im Browser nicht verfügbar.");
                return;
            }

            currentPdfFile = file;
            currentPdfFileName = file.name;
            currentPdfRomanRange = null;

            document.getElementById('pdfModalFileName').innerText = file.name;
            document.getElementById('pdfModalFileInfo').innerText = `Lade PDF-Seiten (${(file.size / (1024*1024)).toFixed(1)} MB)...`;

            try {
                const arrayBuffer = await file.arrayBuffer();
                currentPdfDoc = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;
                currentPdfTotalPages = currentPdfDoc.numPages;

                document.getElementById('pdfModalFileInfo').innerText = `PDF geladen: ${currentPdfTotalPages} Seiten.`;

                // Show options + live PDF preview column
                document.getElementById('pdfPageSelectionGroup').style.display = 'block';
                document.getElementById('pdfColumnLayoutGroup').style.display = 'block';
                document.getElementById('pdfActionModeGroup').style.display = 'block';
                const prevCol = document.getElementById('pdfModalPreviewCol');
                if (prevCol) prevCol.style.display = 'flex';
                document.getElementById('btnRunPdfExtraction').disabled = false;

                // Initial fallback selection while auto-scan runs
                const initialEnd = Math.min(10, currentPdfTotalPages);
                document.getElementById('pdfPageRangeInput').value = `1-${initialEnd}`;
                setPdfRangePreset(`1-${initialEnd}`);

                // Automatically detect "Römische Zeit" chapter & 1/2-column layout
                await autoScanPdfRomanAndLayout();

                // Preview the first selected page (e.g. start of "Römische Zeit") immediately
                const firstSel = Array.from(currentPdfSelectedPages).sort((a, b) => a - b)[0] || 1;
                renderPdfModalPreviewPage(firstSel);
            } catch(err) {
                alert(`Fehler beim Öffnen der PDF: ${err.message}`);
            }
        }

        let currentModalPreviewPage = 1;
        let modalPreviewRenderSeq = 0;

        function updateModalPreviewSelectButton() {
            const btn = document.getElementById('btnTogglePreviewPageSelect');
            if (!btn) return;
            const isSel = currentPdfSelectedPages.has(currentModalPreviewPage);
            btn.innerText = isSel ? '✓ Gewählt' : '+ Auswählen';
            btn.style.background = isSel ? '#16a34a' : '#1e293b';
            btn.style.borderColor = isSel ? '#22c55e' : '#475569';
        }

        async function renderPdfModalPreviewPage(pNum) {
            if (!currentPdfDoc || !currentPdfTotalPages) return;
            const targetPage = Math.max(1, Math.min(pNum, currentPdfTotalPages));
            currentModalPreviewPage = targetPage;

            const lbl = document.getElementById('pdfModalPreviewLabel');
            if (lbl) lbl.innerText = `Seite ${targetPage} / ${currentPdfTotalPages}`;
            updateModalPreviewSelectButton();

            const canvas = document.getElementById('pdfModalPreviewCanvas');
            if (!canvas) return;
            const seq = ++modalPreviewRenderSeq;

            try {
                const page = await currentPdfDoc.getPage(targetPage);
                if (seq !== modalPreviewRenderSeq) return;
                const baseVp = page.getViewport({ scale: 1.0 });
                const scale = Math.min(1.6, Math.max(0.75, 420 / baseVp.width));
                const vp = page.getViewport({ scale });
                canvas.width = vp.width;
                canvas.height = vp.height;
                const ctx = canvas.getContext('2d');
                await page.render({ canvasContext: ctx, viewport: vp }).promise;
            } catch (_e) { /* ignore cancelled render */ }
        }

        function stepPdfModalPreview(delta) {
            renderPdfModalPreviewPage(currentModalPreviewPage + delta);
        }

        function toggleCurrentPreviewPageSelection() {
            togglePdfPageTile(currentModalPreviewPage);
        }

        function setPdfRangePreset(preset) {
            if (!currentPdfTotalPages) return;
            currentPdfSelectedPages.clear();

            if (preset === 'roman' && currentPdfRomanRange) {
                for (let i = currentPdfRomanRange.start; i <= currentPdfRomanRange.end; i++) currentPdfSelectedPages.add(i);
                document.getElementById('pdfPageRangeInput').value = `${currentPdfRomanRange.start}-${currentPdfRomanRange.end}`;
            } else if (preset === 'all') {
                for (let i = 1; i <= currentPdfTotalPages; i++) currentPdfSelectedPages.add(i);
                document.getElementById('pdfPageRangeInput').value = `1-${currentPdfTotalPages}`;
            } else if (preset === 'first5' || preset === '1-5') {
                const maxP = Math.min(5, currentPdfTotalPages);
                for (let i = 1; i <= maxP; i++) currentPdfSelectedPages.add(i);
                document.getElementById('pdfPageRangeInput').value = `1-${maxP}`;
            } else if (preset === 'first10' || preset === '1-10') {
                const maxP = Math.min(10, currentPdfTotalPages);
                for (let i = 1; i <= maxP; i++) currentPdfSelectedPages.add(i);
                document.getElementById('pdfPageRangeInput').value = `1-${maxP}`;
            } else if (preset === 'first20' || preset === '1-20') {
                const maxP = Math.min(20, currentPdfTotalPages);
                for (let i = 1; i <= maxP; i++) currentPdfSelectedPages.add(i);
                document.getElementById('pdfPageRangeInput').value = `1-${maxP}`;
            } else if (preset.includes('-')) {
                const parts = preset.split('-');
                const s = parseInt(parts[0], 10);
                const e = Math.min(parseInt(parts[1], 10), currentPdfTotalPages);
                for (let i = s; i <= e; i++) currentPdfSelectedPages.add(i);
            }
            renderPdfPageTiles();
            const firstSel = Array.from(currentPdfSelectedPages).sort((a, b) => a - b)[0];
            if (firstSel && currentPdfDoc) renderPdfModalPreviewPage(firstSel);
        }

        function handlePdfRangeInput(val) {
            if (!currentPdfTotalPages) return;
            const rangeStr = val.trim();
            if (!rangeStr) return;

            currentPdfSelectedPages.clear();
            const segments = rangeStr.split(/[,;\s]+/);
            for (const seg of segments) {
                if (seg.includes('-')) {
                    const [sStr, eStr] = seg.split('-');
                    let s = parseInt(sStr, 10);
                    let e = parseInt(eStr, 10);
                    if (!isNaN(s) && !isNaN(e)) {
                        s = Math.max(1, Math.min(s, currentPdfTotalPages));
                        e = Math.max(1, Math.min(e, currentPdfTotalPages));
                        for (let i = Math.min(s, e); i <= Math.max(s, e); i++) {
                            currentPdfSelectedPages.add(i);
                        }
                    }
                } else {
                    const p = parseInt(seg, 10);
                    if (!isNaN(p) && p >= 1 && p <= currentPdfTotalPages) {
                        currentPdfSelectedPages.add(p);
                    }
                }
            }
            renderPdfPageTiles();
        }

        function togglePdfPageTile(pNum) {
            if (currentPdfSelectedPages.has(pNum)) {
                currentPdfSelectedPages.delete(pNum);
            } else {
                currentPdfSelectedPages.add(pNum);
            }
            const sorted = Array.from(currentPdfSelectedPages).sort((a,b) => a - b);
            if (sorted.length > 0) {
                document.getElementById('pdfPageRangeInput').value = formatPageRangeList(sorted);
            }
            renderPdfPageTiles();
            renderPdfModalPreviewPage(pNum);
        }

        function formatPageRangeList(arr) {
            if (arr.length === 0) return '';
            let ranges = [];
            let start = arr[0], prev = arr[0];
            for (let i = 1; i < arr.length; i++) {
                if (arr[i] === prev + 1) {
                    prev = arr[i];
                } else {
                    ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
                    start = prev = arr[i];
                }
            }
            ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
            return ranges.join(', ');
        }

        function renderPdfPageTiles() {
            const grid = document.getElementById('pdfPageTilesGrid');
            if (!grid) return;
            grid.innerHTML = '';

            const maxRender = Math.min(currentPdfTotalPages, 120);
            for (let i = 1; i <= maxRender; i++) {
                const tile = document.createElement('div');
                tile.className = `page-tile ${currentPdfSelectedPages.has(i) ? 'selected' : ''}`;
                tile.innerText = i;
                    tile.onclick = () => togglePdfPageTile(i);
                grid.appendChild(tile);
            }
            if (currentPdfTotalPages > 120) {
                const moreNote = document.createElement('span');
                moreNote.style.cssText = 'font-size:10.5px; color:var(--text-muted); align-self:center; margin-left:4px;';
                moreNote.innerText = `(+ ${currentPdfTotalPages - 120} weitere)`;
                grid.appendChild(moreNote);
            }

            const countLabel = document.getElementById('pdfSelectedPageCountLabel');
            if (countLabel) {
                countLabel.innerText = `${currentPdfSelectedPages.size} von ${currentPdfTotalPages} Seiten gewählt`;
            }
        }

        function setPdfColumnLayout(layout) {
            currentPdfColumnLayout = layout;
            const rAuto = document.getElementById('radioColAuto');
            const r1 = document.getElementById('radioCol1');
            const r2 = document.getElementById('radioCol2');
            if (rAuto) rAuto.checked = (layout === 'auto');
            if (r1) r1.checked = (layout === '1col');
            if (r2) r2.checked = (layout === '2col');

            const cAuto = document.getElementById('cardColLayoutAuto');
            const c1 = document.getElementById('cardColLayout1');
            const c2 = document.getElementById('cardColLayout2');
            if (cAuto) cAuto.classList.toggle('selected', layout === 'auto');
            if (c1) c1.classList.toggle('selected', layout === '1col');
            if (c2) c2.classList.toggle('selected', layout === '2col');
        }

        // Intelligently repair OCR glued words & missing spaces around punctuation
        function repairGluedWords(str) {
            if (!str) return '';
            return str
                // Missing space after sentence-ending punctuation when followed by uppercase: "Museum.Das" -> "Museum. Das"
                .replace(/([a-zäöüß0-9]{2,})([.!?])([A-ZÄÖÜ])/g, '$1$2 $3')
                // Missing space after comma/colon/semicolon: "Scherben,Münzen" -> "Scherben, Münzen", "einzelnen,8" -> "einzelnen, 8"
                .replace(/([a-zäöüß0-9])([,;:])([A-ZÄÖÜa-zäöüß0-9])/g, '$1$2 $3')
                // Missing space around dashes/em-dashes: "nachgewiesen.–Aus" -> "nachgewiesen. – Aus"
                .replace(/([a-zäöüß0-9])([–—])([A-ZÄÖÜa-zäöüß])/g, '$1 $2 $3')
                // Run-together prepositions followed by word: "Sachverhaltsermittlungbei Siersdorf" -> "Sachverhaltsermittlung bei Siersdorf"
                .replace(/([a-zäöüß]{3,})(bei|auf|in|im|aus|nach|vor|unter|über|vom|von|mit|durch|zu|zur|zum|und|oder)\s+([A-ZÄÖÜ])/g, '$1 $2 $3')
                // Run-together word and s.o. / s.u. / vgl.: "Haarens.o." -> "Haaren s. o."
                .replace(/([a-zäöüß]{3,})(s\.o\.|s\.u\.|vgl\.)/g, '$1 $2')
                .replace(/\bs\.o\./g, 's. o.')
                .replace(/\bs\.u\./g, 's. u.')
                .replace(/\bd\.h\./g, 'd. h.')
                // S.296 -> S. 296
                .replace(/(\b[A-Za-zäöüÄÖÜß]+)\.(\d+)/g, '$1. $2')
                // Lowercase directly glued to uppercase: "MuseumDuisburg" -> "Museum Duisburg" (min 3 lowercase, min 2 uppercase)
                .replace(/([a-zäöüß]{3,})([A-ZÄÖÜ][a-zäöüß]{2,})/g, '$1 $2')
                // Clean multiple spaces
                .replace(/[ \t]{2,}/g, ' ');
        }

        // Clean, de-hyphenate and reflow raw text streams into true readable paragraphs
        function cleanAndReflowText(rawText) {
            if (!rawText) return '';
            let text = repairGluedWords(rawText);
            // Rejoin line-broken hyphens: "geschich-\n tem" -> "geschichtetem"
            text = text.replace(/(\b[\wöäüß]+)-[­]?\s*\n\s*([\wöäüß]+)/gi, '$1$2');

            // Split into lines and reconstruct clean paragraphs
            const lines = text.split('\n');
            const outParagraphs = [];
            let curPara = "";

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                if (!line) {
                    if (curPara) { outParagraphs.push(curPara); curPara = ""; }
                    continue;
                }

                // Page divider line: --- SEITE X ---
                if (/^---\s*SEITE\s*\d+\s*---$/i.test(line)) {
                    if (curPara) { outParagraphs.push(curPara); curPara = ""; }
                    outParagraphs.push(line);
                    continue;
                }

                if (!curPara) {
                    curPara = line;
                } else {
                    // Check if current paragraph should break before this line
                    const prevEndsPunct = /[.!?]$/.test(curPara);
                    const nextIsMeasure = /^\d+\.\s+[A-ZÄÖÜ]/.test(line);
                    const nextIsLocation = /^[A-ZÄÖÜ][a-zäöüß]+,\s+[A-ZÄÖÜ]/.test(line);
                    const nextIsVerbleib = /^Verbleib:/i.test(line);

                    if (prevEndsPunct && (nextIsMeasure || nextIsLocation || nextIsVerbleib)) {
                        outParagraphs.push(curPara);
                        curPara = line;
                    } else if (nextIsMeasure || nextIsLocation) {
                        outParagraphs.push(curPara);
                        curPara = line;
                    } else {
                        // Join into same flowing paragraph with space
                        curPara += ' ' + line;
                    }
                }
            }
            if (curPara) outParagraphs.push(curPara);

            return outParagraphs.join('\n\n');
        }

        // Analyze page items to find true vertical column gutter
        function analyzePageColumns(items, pageWidth, colLayoutSetting) {
            if (colLayoutSetting === '1col') return null; // forced single column
            if (colLayoutSetting === '2col') return pageWidth / 2.0; // forced two column

            // AUTO-DETECTION:
            const centerStart = pageWidth * 0.38;
            const centerEnd = pageWidth * 0.62;
            const validItems = items.filter(it => it.str && it.str.trim().length > 0 && (it.width || 0) > 3);

            if (validItems.length < 10) return null;

            // Filter out obvious wide banner/divider lines for gutter detection
            const nonBanner = validItems.filter(it => !it.str.startsWith('Abb.') && (it.width || 0) < pageWidth * 0.40);

            let bestX = null;
            let minCrossing = 999;
            let maxGutter = 0;

            for (let cx = centerStart; cx <= centerEnd; cx += 2) {
                let minLeftDist = 999;
                let minRightDist = 999;
                let crossing = 0;

                for (const it of nonBanner) {
                    const x0 = it.transform[4];
                    const x1 = x0 + (it.width || 0);
                    if (x0 < cx && x1 > cx) {
                        crossing++;
                    }
                    if (x1 < cx) {
                        const d = cx - x1;
                        if (d < minLeftDist) minLeftDist = d;
                    } else if (x0 > cx) {
                        const d = x0 - cx;
                        if (d < minRightDist) minRightDist = d;
                    }
                }

                const gutter = minLeftDist + minRightDist;
                if (crossing < minCrossing || (crossing === minCrossing && gutter > maxGutter)) {
                    minCrossing = crossing;
                    maxGutter = gutter;
                    bestX = cx;
                }
            }

            // If a distinct gutter of >= 6px exists and crossing is minimal (<= 3 words), it's 2-column!
            if (maxGutter >= 6.0 && minCrossing <= 3 && bestX !== null) {
                return bestX;
            }
            return null; // Otherwise 1-column full width
        }

        // Assemble text items of a column into fluid, de-hyphenated paragraphs
        function assembleColumnParagraphs(colItems, dehyphenate) {
            if (!colItems || colItems.length === 0) return "";

            // 1) Strictly transitive top-to-bottom sort (never mix abs(y)<=3.5 inside Array.sort — V8 TimSort scrambles skewed scans!)
            colItems.sort((a, b) => b.transform[5] - a.transform[5]);

            // 2) Group into visual lines (tolerance 4.5pt for slightly skewed 1990s scans)
            const lines = [];
            let curLineItems = [];
            let curY = null;

            for (const it of colItems) {
                const y = it.transform[5];
                if (curY === null || Math.abs(y - curY) <= 4.5) {
                    curLineItems.push(it);
                    if (curY === null) curY = y;
                } else {
                    curLineItems.sort((a, b) => a.transform[4] - b.transform[4]);
                    lines.push({ items: curLineItems, y: curY });
                    curLineItems = [it];
                    curY = y;
                }
            }
            if (curLineItems.length > 0) {
                curLineItems.sort((a, b) => a.transform[4] - b.transform[4]);
                lines.push({ items: curLineItems, y: curY });
            }
            if (lines.length === 0) return "";

            // Assemble line texts with horizontal space detection
            const assembledLines = [];
            for (const line of lines) {
                let lineText = "";
                let prevItem = null;

                for (const it of line.items) {
                    const str = it.str;
                    if (!str) continue;

                    if (prevItem) {
                        const prevX1 = prevItem.transform[4] + (prevItem.width || 0);
                        const currX0 = it.transform[4];
                        const gap = currX0 - prevX1;

                        if (gap >= 1.3) {
                            if (!lineText.endsWith(' ') && !str.startsWith(' ')) {
                                lineText += ' ';
                            }
                        }
                    }
                    lineText += str;
                    prevItem = it;
                }

                lineText = repairGluedWords(lineText.trim());
                if (lineText) {
                    assembledLines.push({
                        text: lineText,
                        y: line.y,
                        x: line.items[0]?.transform[4] || 0
                    });
                }
            }

            if (assembledLines.length === 0) return "";

            // Compute average line delta-y
            let totalDy = 0, countDy = 0;
            for (let i = 1; i < assembledLines.length; i++) {
                const dy = assembledLines[i-1].y - assembledLines[i].y;
                if (dy > 0 && dy < 35) {
                    totalDy += dy;
                    countDy++;
                }
            }
            const avgDy = countDy > 0 ? (totalDy / countDy) : 14;

            // Group assembled lines into PARAGRAPHS
            const paragraphs = [];
            let curPara = "";

            for (let i = 0; i < assembledLines.length; i++) {
                const curLine = assembledLines[i];
                const nextLine = (i + 1 < assembledLines.length) ? assembledLines[i+1] : null;

                if (!curPara) {
                    curPara = curLine.text;
                } else {
                    if (dehyphenate && /[A-Za-zÄÖÜäöüß][-\u00ad]$/.test(curPara) && /^[a-zäöüß]/.test(curLine.text)) {
                        curPara = curPara.replace(/[-\u00ad]$/, '') + curLine.text;
                    } else {
                        curPara += ' ' + curLine.text;
                    }
                }

                let isBoundary = false;
                if (nextLine) {
                    const dy = curLine.y - nextLine.y;
                    if (dy > avgDy * 1.38) {
                        isBoundary = true;
                    } else if (/[.!?]$/.test(curLine.text.trim())) {
                        const nextTrim = nextLine.text.trim();
                        if (/^\d+\.\s+[A-ZÄÖÜ]/.test(nextTrim) ||
                            /^[A-ZÄÖÜ][a-zäöüß]+,\s+[A-ZÄÖÜ]/.test(nextTrim) ||
                            /^Verbleib:/i.test(nextTrim) ||
                            /^Abb\.\s*\d+/i.test(nextTrim) ||
                            (nextLine.x - curLine.x >= 7.0)) {
                            isBoundary = true;
                        }
                    } else if (/^\d+\.\s+[A-ZÄÖÜ]/.test(nextLine.text.trim()) || /^Verbleib:/i.test(nextLine.text.trim())) {
                        isBoundary = true;
                    }
                } else {
                    isBoundary = true;
                }

                if (isBoundary) {
                    paragraphs.push(curPara.trim());
                    curPara = "";
                }
            }
            if (curPara.trim()) paragraphs.push(curPara.trim());

            return paragraphs.join('\n\n');
        }

        function setPdfActionMode(mode) {
            currentPdfActionMode = mode;
            const rText = document.getElementById('radioActionText');
            const rAi = document.getElementById('radioActionAi');
            if (rText && rAi) {
                rText.checked = (mode === 'text');
                rAi.checked = (mode === 'ai');
            }
            const cText = document.getElementById('cardActionTextOnly');
            const cAi = document.getElementById('cardActionAi');
            if (cText && cAi) {
                cText.classList.toggle('selected', mode === 'text');
                cAi.classList.toggle('selected', mode === 'ai');
            }
            const aiSec = document.getElementById('pdfAiSettingsSection');
            if (aiSec) aiSec.style.display = (mode === 'ai') ? 'block' : 'none';
        }

        function updatePipelineStepper(stepState) {
            const bar = document.getElementById('pipelineStepperBar');
            if (!bar) return;
            bar.style.display = 'flex';
            const b1 = document.getElementById('stepBtn1');
            const b2 = document.getElementById('stepBtn2');
            const b3 = document.getElementById('stepBtn3');
            const l1 = document.getElementById('step1Label');
            const l2 = document.getElementById('step2Label');
            const l3 = document.getElementById('step3Label');

            [b1, b2, b3].forEach(b => { if (b) b.classList.remove('active', 'done'); });
            if (stepState.s1Label && l1) l1.innerText = stepState.s1Label;
            if (stepState.s2Label && l2) l2.innerText = stepState.s2Label;
            if (stepState.s3Label && l3) l3.innerText = stepState.s3Label;

            if (stepState.active === 2) {
                if (b1) b1.classList.add('done');
                if (b2) b2.classList.add('active');
            } else if (stepState.active === 3) {
                if (b1) b1.classList.add('done');
                if (b2) b2.classList.add('done');
                if (b3) b3.classList.add('active');
            } else if (stepState.active === 4) {
                if (b1) b1.classList.add('done');
                if (b2) b2.classList.add('done');
                if (b3) b3.classList.add('done');
            }
        }

        function cleanBjbPageTextBrowserWithStats(txt) {
            if (!txt) return { text: '', fixes: 0 };
            let fixes = 0;
            const apply = (str, re, rep) => str.replace(re, (...args) => {
                fixes++;
                return typeof rep === 'function' ? rep(...args) : args[0].replace(re, rep);
            });

            // 1. Unicode NFKC (ligatures fi/fl/ff), soft hyphens, old-style PDF digits
            let s = txt.normalize('NFKC').replace(/\u00ad/g, '');
            const oldDigits = { '': '1', '': '2', '': '3', '': '4', '': '5', '': '6', '': '7', '': '8', '': '9', '': '0' };
            s = s.replace(/[\uf730-\uf739]/g, ch => { fixes++; return oldDigits[ch] || ch; });

            // 2. Strip BJB running headers ("526 Römische Zeit", "Römische Zeit 599", "442 Ausgrabungen, Funde und Befunde 1997")
            s = apply(s, /\b(?:R[öo]mische\s+Zeit\s+\d{1,4}|\d{1,4}\s+R[öo]mische\s+Zeit)\b/gi, '');
            s = apply(s, /\b(?:\d{1,4}\s+)?Ausgrabungen,\s+Funde\s+und\s+Befunde\s+\d{4}(?:\s+\d{1,4})?\b/gi, '');
            s = apply(s, /^\s*(?:\d{1,4}\s+)?(?:R[öo]mische\s+Zeit|Vorgeschichte|Mittelalter(?:\s+und\s+Neuzeit)?|Neuzeit)(?:\s+\d{1,4})?\s*$/gim, '');

            // 3. General 1970s OCR umlaut restoration: consonant + "ii" + consonant -> "ü"
            //    (preserves Latin -ii endings and Roman numerals II/III)
            s = apply(s, /(?<=[bcdfghklmnpqrstvwxzBCDFGHKLMNPQRSTVWXZ])ii(?=[bcdfghklmnpqrstvwxz])/g, 'ü');

            // 4. Systematic 1970s/1990s BJB OCR word & umlaut/ß restorations (mirrored 1:1 from ocr_cleaner.py)
            const wordFixes = [
                [/\b(des|im|ins|Anfang|Mitte|Ende|Viertel|Hälfte)\s+l\.(\s*(?:[-–/]\s*\d+\.\s*)?(?:Jhs?\.|Jahrh))/g, '$1 1.$2'],
                [/\bGefa\s*(?:E|B|ß|fi|h)(es|e|en|bruchstück\w*|beigaben|form\w*|fragment\w*|scherbe\w*|typ\w*|rest\w*|keramik)?\b/g, 'Gefäß$1'],
                [/\bAu\s*Eerdem\b/g, 'Außerdem'],
                [/\bUmri\s*E\b/g, 'Umriß'],
                [/\bFu\s*Estempel\b/g, 'Fußstempel'],
                [/\bgro\s*B(e|en|er|es|em)?\b/g, 'groß$1'],
                [/\bGro\s*B(e|en|er|es|em)?\b/g, 'Groß$1'],
                [/\b(?:rbmisch|romisch)(e|er|es|em|en)?\b/g, 'römisch$1'],
                [/\b(?:Rbmisch|Romisch)(e|er|es|em|en)?\b/g, 'Römisch$1'],
                [/\bSpatr(?:o|ö|d)misch(e|en|er|es|em)?\b/g, 'Spätrömisch$1'],
                [/\bspatr(?:o|ö|d)misch(e|en|er|es|em)?\b/g, 'spätrömisch$1'],
                [/\b(Trass|Kalk|Ziegel|Kalktrass)?mortel(n|s|reste|resten|estrich|putz)?\b/g, '$1mörtel$2'],
                [/\bM(?:b|o)rtel(n|s|reste|resten|estrich|putz)?\b/g, 'Mörtel$1'],
                [/\b(Holz|Stein|Neben|Haupt|Wohn|Wirtschafts)?gebaude(s|n)?\b/g, '$1gebäude$2'],
                [/\bGebaude(s|n)?\b/g, 'Gebäude$1'],
                [/\bArchaolog(ie|isch\w*)\b/g, 'Archäolog$1'],
                [/\barchaolog(ie|isch\w*)\b/g, 'archäolog$1'],
                [/\bGraber(feld\w*|komplex\w*|gruppe\w*|n)?\b/g, 'Gräber$1'],
                [/\bVerfarbung(en)?\b/g, 'Verfärbung$1'],
                [/bruchst(?:u|tt|ti)ck(e|en|es|s)?\b/g, 'bruchstück$1'],
                [/\bRauh\s+wand\s*ige(r|s|n|m)?\b/g, 'Rauhwandige$1'],
                [/\brauh\s+wand\s*ige(r|s|n|m)?\b/g, 'rauhwandige$1'],
                [/\bSchalchen(s)?\b/g, 'Schälchen$1'],
                [/\bTopfer(ei|eien|s|n|stempel)?\b/g, 'Töpfer$1'],
                [/\bMunz(e|en|fund\w*|schatz)?\b/g, 'Münz$1'],
                [/\bSchussel(n)?\b/g, 'Schüssel$1'],
                [/schussel(n)?\b/g, 'schüssel$1'],
                [/\bfur\b/g, 'für'],
                [/\buber\b/g, 'über'],
                [/\bsudlich(e|en|er|es)?\b/g, 'südlich$1'],
                [/\bostlich(e|en|er|es)?\b/g, 'östlich$1'],
                [/\bnordlich(e|en|er|es)?\b/g, 'nördlich$1'],
                [/\bHohe\b/g, 'Höhe'],
                [/\bStarke\b/g, 'Stärke'],
                [/\bTopfe(n)?\b/g, 'Töpfe$1'],
                [/([a-zäöüß])flache(n)?\b/g, '$1fläche$2'],
                [/([a-zäöüß])statte(n)?\b/g, '$1stätte$2'],
                [/\bBurg\s*[-–]\s*altendor\s*f\b/g, 'Burgaltendorf'],
                [/\bLangendor\s+f\b/g, 'Langendorf']
            ];
            for (const [re, rep] of wordFixes) {
                s = apply(s, re, rep);
            }

            // 5. Normalize OCR-split LVR activity prefixes: "(n W2008/0342 )" -> "(nW2008/0342)"
            s = apply(s, /\(\s*([nNoOpP])\s+([wWiIvVrR]\s*\d{2,4}\/\d{3,4})\s*\)/g, (_, a, b) => `(${a}${b.replace(/\s+/g, '')})`);
            s = s.replace(/[ \t]{2,}/g, ' ');
            return { text: s.trim(), fixes };
        }

        function cleanBjbPageTextBrowser(txt) {
            return cleanBjbPageTextBrowserWithStats(txt).text;
        }

        // STEP 1: Load selected pages, apply layout, and clean text (strictly separated from SKOS & AI)
        async function runPdfProcessing() {
            if (!currentPdfDoc || currentPdfSelectedPages.size === 0) {
                alert("Bitte wählen Sie mindestens eine PDF-Seite aus.");
                return;
            }

            const selectedPages = Array.from(currentPdfSelectedPages).sort((a,b) => a - b);
            const colLayout = currentPdfColumnLayout;
            const dehyphenate = document.getElementById('chkPdfDehyphenate')?.checked !== false;
            const detectBookPages = document.getElementById('chkDetectBookPages')?.checked !== false;

            closePdfProcessingModal();
            showToast(`📖 Schritt 1: Lade & bereinige ${selectedPages.length} Seiten (Layout: ${colLayout})...`, 'info');

            try {
                let fullDocText = "";
                let totalOcrFixes = 0;
                const pageMeta = [];
                for (let idx = 0; idx < selectedPages.length; idx++) {
                    const pNum = selectedPages[idx];
                    const page = await currentPdfDoc.getPage(pNum);
                    const pageTextObj = await extractSinglePageFromPdf(page, pNum, colLayout, dehyphenate, detectBookPages);
                    const cleaned = cleanBjbPageTextBrowserWithStats(pageTextObj.text);
                    totalOcrFixes += cleaned.fixes;
                    fullDocText += `\n\n--- SEITE ${pageTextObj.label} ---\n\n` + cleaned.text;
                    pageMeta.push({ pdfPage: pNum, label: pageTextObj.label });
                }
                const docTitle = currentPdfFileName.replace(/\.pdf$/i, '');
                loadParsedTextIntoEditor(docTitle, fullDocText.trim());

                const docData = EMBEDDED_DOCS[activeDocKey];
                if (docData) {
                    docData.pdf_pages_meta = pageMeta;
                    docData.exact_matches_by_page = {};
                    docData.spans = [];
                }

                const layoutLabel = colLayout === '2col' ? '2-spaltig' : (colLayout === '1col' ? '1-spaltig' : 'Auto');
                const ocrTag = totalOcrFixes > 0 ? ` · ${totalOcrFixes} OCR-Fixes` : '';
                updatePipelineStepper({
                    active: 2,
                    s1Label: `✓ ${selectedPages.length} S. (${layoutLabel}${ocrTag})`,
                    s2Label: '⚡ SKOS Exact-Match',
                    s3Label: '🤖 An KI senden'
                });
                showToast(`✅ Schritt 1 fertig (${selectedPages.length} Seiten, ${totalOcrFixes} OCR-Fehler bereinigt). Jetzt oben auf «2. ⚡ SKOS Exact-Match» klicken!`, 'success');
            } catch(err) {
                alert(`Fehler bei der PDF-Extraktion: ${err.message}`);
            }
        }

        // STEP 2: Local exact-match against the full SKOS vocabulary, gazetteer, and activity numbers
        function runStep2SkosExactMatch() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData || !docData.raw_text) {
                showToast("⚠️ Bitte zuerst ein Dokument oder PDF laden (Schritt 1).", "error");
                return;
            }

            const rawText = docData.raw_text;
            const stopwords = new Set([
                'zeit','rest','stelle','teil','lage','form','spur','seite','ende','mitte','anfang','fläche','raum',
                'höhe','tiefe','breite','länge','ort','stadt','dorf','feld','berg','wald','bach','fluss','bau','werk',
                'fund','befund','objekt','gegenstand','material','struktur','anlage','bereich','zone','ebene','linie',
                'punkt','gruppe','komplex','rand','wand','boden','band','weg','haus','stein','holz','erde','sand',
                'kies','lehm','kalk','ton','wasser','feuer','metall','ring','haken','nagel','deckel','henkel','fuß',
                'positiv','positive','negativ','negative','baugrube','acker','begehung','verfüllung','groß','klein'
            ]);
            const preNegRe = /\b(?:keine|kein|ohne|keinerlei|nicht|als\s+aus)\s+(?:[a-zäöüß]+\s+){0,2}$/i;
            const postNegRe = /^(?:[^.!?\n;]|\bu\.){0,80}\b(?:(?:wurde[n]?|konnte[n]?|sind|war(?:en)?)\s+(?:nicht|keine?)\s+(?:beobachtet|festgestellt|nachgewiesen|gefunden|belegt)|fehl(?:t|te|ten|en))\b/i;

            const isNegated = (st, en) =>
                preNegRe.test(rawText.slice(Math.max(0, st - 45), st)) ||
                postNegRe.test(rawText.slice(en, Math.min(rawText.length, en + 100)));

            const escRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
            const rawSpans = [];

            const genGermanUmlautStem = (w) => {
                if (!w || w.includes(' ') || w.length < 4) return null;
                const hasTail = w.length >= 5 && /(?:en|el|er)$/.test(w);
                const base = hasTail ? w.slice(0, -2) : w;
                const tail = hasTail ? w.slice(-2) : '';
                const m = base.match(/(au|[aou])([^aeiouäöüy]*)$/);
                if (!m) return null;
                const uml = { au: 'äu', a: 'ä', o: 'ö', u: 'ü' }[m[1]];
                const res = base.slice(0, m.index) + uml + m[2] + tail;
                return res !== w ? res : null;
            };

            // 1. Exact SKOS Vocabulary Scan (Datierung, Befund, Fund) with automatic German umlaut & inflection NLP
            const catMap = [['Datierung', 'datierung'], ['Befund', 'befund'], ['Fund', 'fund']];
            for (const [vCat, sCat] of catMap) {
                const items = (activeLocalVocab && activeLocalVocab[vCat]) ? activeLocalVocab[vCat] : [];
                const labelMap = new Map();
                for (const it of items) {
                    const pref = (it.term || '').trim();
                    if (!pref) continue;
                    const cands = [pref, pref.replace(/\s*\([^)]*\)/g, '').trim(), ...(it.alt || [])];
                    for (const c of cands) {
                        const cl = c.trim().toLowerCase();
                        if (cl.length < 4 || stopwords.has(cl) || /^\d+$/.test(cl)) continue;
                        if (!labelMap.has(cl)) labelMap.set(cl, pref);
                        const uStem = genGermanUmlautStem(cl);
                        if (uStem && uStem.length >= 4 && !stopwords.has(uStem) && !labelMap.has(uStem)) {
                            labelMap.set(uStem, pref);
                        }
                    }
                }
                const keys = Array.from(labelMap.keys()).sort((a, b) => b.length - a.length);
                // Chunk regex into groups of 250 for fast JS RegExp execution
                for (let i = 0; i < keys.length; i += 250) {
                    const chunk = keys.slice(i, i + 250);
                    const pat = new RegExp(`(?<![A-Za-zäöüÄÖÜß0-9])(${chunk.map(escRe).join('|')})(?:ern|en|er|es|em|e|n|s)?(?![A-Za-zäöüÄÖÜß0-9])`, 'gi');
                    let m;
                    while ((m = pat.exec(rawText)) !== null) {
                        const st = m.index, en = st + m[0].length;
                        if (isNegated(st, en)) continue;
                        const pref = labelMap.get(m[1].toLowerCase()) || m[0];
                        rawSpans.push({ start: st, end: en, category: sCat, text: m[0], row_id: '', skos: `${pref} (SKOS)`, skos_type: 'direct' });
                    }
                }
            }

            // 2. BJB Century / Epoch & Activity Code patterns
            const extraPats = [
                { re: /\b(?:(?:erste[ns]?|zweite[ns]?|Anfang|Mitte|Ende)\s+(?:Hälfte|Drittel|Viertel)?\s*(?:des\s+)?)?\d+\.\s*(?:(?:und|u\.|bis|[-–/])\s*\d+\.\s*)?(?:Jahrh\.|Jahrhundert[es]?|Jhs?\.|Jh\.)(?:\s*[nv]\.\s*Chr\.)?/gi, cat: 'datierung', skosFn: m => m },
                { re: /\b(?:frühröm\.|spätröm\.|röm\.)/gi, cat: 'datierung', skosFn: m => /spät/i.test(m) ? 'Spätrömische Zeit (SKOS)' : (/früh/i.test(m) ? 'Frührömische Zeit (SKOS)' : 'Römische Zeit (SKOS)') },
                { re: /\(\s*(?:[A-Za-z]{1,3}\s*\d{2,4}\/\d{3,4}(?:\s*(?:u\.|und|,|[-–])\s*\d{3,4})*|\d{3,4}\/\d{3,4}(?:\s*(?:u\.|und|,|[-–])\s*\d{3,4})*)\s*\)/g, cat: 'aktivitaet', skosFn: m => `Aktivitätsnr.: ${m.trim()}` }
            ];
            for (const ep of extraPats) {
                let m;
                while ((m = ep.re.exec(rawText)) !== null) {
                    const st = m.index, en = st + m[0].length;
                    if (ep.cat !== 'aktivitaet' && isNegated(st, en)) continue;
                    rawSpans.push({ start: st, end: en, category: ep.cat, text: m[0], row_id: '', skos: ep.skosFn(m[0]), skos_type: 'direct' });
                }
            }

            // 3. Rhineland Gazetteer exact place matches
            if (typeof GAZETTEER_DATA !== 'undefined' && GAZETTEER_DATA) {
                const placeNames = Object.values(GAZETTEER_DATA)
                    .map(g => (g.place || '').trim())
                    .filter(p => p.length >= 4)
                    .sort((a, b) => b.length - a.length);
                for (let i = 0; i < placeNames.length; i += 250) {
                    const chunk = placeNames.slice(i, i + 250);
                    const pat = new RegExp(`(?<![A-Za-zäöüÄÖÜß0-9])(${chunk.map(escRe).join('|')})(?![A-Za-zäöüÄÖÜß0-9])`, 'g');
                    let m;
                    while ((m = pat.exec(rawText)) !== null) {
                        rawSpans.push({ start: m.index, end: m.index + m[0].length, category: 'ort', text: m[0], row_id: '', skos: `Ort: ${m[0]}`, skos_type: 'direct' });
                    }
                }
            }

            // Deduplicate overlapping spans (aktivitaet > datierung > befund > fund > ort; longest wins)
            const prio = { aktivitaet: 10, datierung: 5, befund: 4, fund: 3, ort: 1 };
            rawSpans.sort((a, b) => (a.start - b.start) || ((prio[b.category] || 0) - (prio[a.category] || 0)) || ((b.end - b.start) - (a.end - a.start)));
            const filtered = [];
            let lastEnd = 0;
            for (const s of rawSpans) {
                if (s.start >= lastEnd) {
                    filtered.push(s);
                    lastEnd = s.end;
                }
            }

            // Group exact matches by page section for Step 3 AI context
            const pageSections = [];
            const pageRe = /---\s*SEITE\s*([^\s-]+)\s*---/gi;
            let pm;
            while ((pm = pageRe.exec(rawText)) !== null) {
                pageSections.push({ label: pm[1], start: pm.index });
            }
            const byPage = {};
            for (let i = 0; i < pageSections.length; i++) {
                const pStart = pageSections[i].start;
                const pEnd = (i + 1 < pageSections.length) ? pageSections[i + 1].start : rawText.length;
                const pLbl = pageSections[i].label;
                const bucket = { datierung: new Set(), befund: new Set(), fund: new Set(), ort: new Set(), aktivitaet: new Set() };
                for (const sp of filtered) {
                    if (sp.start >= pStart && sp.start < pEnd && bucket[sp.category]) {
                        bucket[sp.category].add(sp.skos || sp.text);
                    }
                }
                byPage[pLbl] = {
                    datierung: Array.from(bucket.datierung),
                    befund: Array.from(bucket.befund),
                    fund: Array.from(bucket.fund),
                    ort: Array.from(bucket.ort),
                    aktivitaet: Array.from(bucket.aktivitaet)
                };
            }

            docData.spans = filtered;
            docData.exact_matches_by_page = byPage;

            // Show highlights immediately in pipeline view
            currentAnnotationMode = 'pipeline';
            document.body.classList.add('mode-pipeline');
            const btnMan = document.getElementById('btnModeManual');
            const btnPipe = document.getElementById('btnModePipeline');
            if (btnMan) btnMan.classList.remove('active');
            if (btnPipe) btnPipe.classList.add('active');
            renderDocumentContent(docData);

            updatePipelineStepper({
                active: 3,
                s2Label: `✓ ${filtered.length} SKOS-Treffer`,
                s3Label: '🤖 3. An KI senden'
            });
            showToast(`⚡ Schritt 2 fertig: ${filtered.length} exakte SKOS- & Orts-Treffer markiert. Jetzt «3. 🤖 An KI senden» klicken!`, 'success');
        }

        // STEP 3: Send pre-annotated text + SKOS exact-match anchors page-by-page to the LLM
        async function runStep3AiExtractionFromEditor() {
            const docData = EMBEDDED_DOCS[activeDocKey];
            if (!docData || !docData.raw_text) {
                showToast("⚠️ Bitte zuerst ein PDF laden (Schritt 1).", "error");
                return;
            }

            const isClaude = (currentLlmProvider === 'claude');
            const activeKey = isClaude ? claudeApiKey : geminiApiKey;
            if (!activeKey) {
                alert(`Kein API-Key für ${isClaude ? 'Anthropic Claude' : 'Google Gemini'} hinterlegt.\nBitte tragen Sie zuerst Ihren Key oben rechts über «🤖 Gemini 3.5» ein.`);
                openLlmSettingsModal();
                return;
            }

            // If user skipped Step 2, run Exact-Match automatically first so the AI gets verified SKOS anchors!
            if (!docData.exact_matches_by_page || Object.keys(docData.exact_matches_by_page).length === 0) {
                runStep2SkosExactMatch();
            }

            // Split raw_text into page chunks by "--- SEITE X ---"
            const rawText = docData.raw_text;
            const chunks = [];
            const pageRe = /---\s*SEITE\s*([^\s-]+)\s*---/gi;
            const markers = [];
            let pm;
            while ((pm = pageRe.exec(rawText)) !== null) {
                markers.push({ label: pm[1], end: pm.index + pm[0].length, start: pm.index });
            }
            if (markers.length === 0) {
                chunks.push({ label: '1', text: rawText });
            } else {
                for (let i = 0; i < markers.length; i++) {
                    const bodyStart = markers[i].end;
                    const bodyEnd = (i + 1 < markers.length) ? markers[i + 1].start : rawText.length;
                    const body = rawText.slice(bodyStart, bodyEnd).trim();
                    if (body.length > 40) chunks.push({ label: markers[i].label, text: body });
                }
            }

            isAiExtractionCancelled = false;
            document.getElementById('aiProgressModal').style.display = 'flex';
            document.getElementById('aiProgressTitle').innerText = isClaude
                ? `🤖 Schritt 3: Claude Extraktion (${chunks.length} Seiten)...`
                : `🤖 Schritt 3: ${currentGeminiModel} Extraktion (${chunks.length} Seiten)...`;

            const progressBar = document.getElementById('aiProgressBarFill');
            const statusText = document.getElementById('aiProgressStatusText');
            const counterText = document.getElementById('aiProgressCounter');
            const logBox = document.getElementById('aiProgressLog');
            if (logBox) logBox.innerHTML = '';

            const allExtractedEntries = [];
            try {
                for (let idx = 0; idx < chunks.length; idx++) {
                    if (isAiExtractionCancelled) {
                        showToast("⚠️ KI-Extraktion abgebrochen.", "error");
                        break;
                    }
                    const ch = chunks[idx];
                    const pct = Math.round((idx / chunks.length) * 100);
                    if (progressBar) progressBar.style.width = `${pct}%`;
                    if (counterText) counterText.innerText = `Seite ${idx + 1} von ${chunks.length} (S. ${ch.label})`;
                    if (statusText) statusText.innerText = `Sende Text + SKOS-Exact-Matches an ${isClaude ? 'Claude' : currentGeminiModel}...`;

                    // Attach Step 2 verified SKOS exact matches as anchor context for the AI
                    const exact = (docData.exact_matches_by_page || {})[ch.label];
                    let enrichedText = ch.text;
                    if (exact) {
                        const anchorLines = [];
                        if (exact.ort?.length) anchorLines.push(`Orte: ${exact.ort.slice(0, 25).join(', ')}`);
                        if (exact.aktivitaet?.length) anchorLines.push(`Aktivitätsnummern: ${exact.aktivitaet.slice(0, 20).join(', ')}`);
                        if (exact.datierung?.length) anchorLines.push(`Datierung (SKOS): ${exact.datierung.slice(0, 20).join(', ')}`);
                        if (exact.befund?.length) anchorLines.push(`Befunde (SKOS): ${exact.befund.slice(0, 30).join(', ')}`);
                        if (exact.fund?.length) anchorLines.push(`Funde (SKOS): ${exact.fund.slice(0, 35).join(', ')}`);
                        if (anchorLines.length > 0) {
                            enrichedText = `[VORAB ERKANNTE SKOS-EXACT-MATCHES AUF SEITE ${ch.label} — bitte exakt übernehmen und den jeweiligen Maßnahmen zuordnen:]\n${anchorLines.join('\n')}\n\n[ORIGINALTEXT SEITE ${ch.label}:]\n${ch.text}`;
                        }
                    }

                    try {
                        const result = isClaude
                            ? await callClaudeExtraction(enrichedText, ch.label)
                            : await callGeminiExtraction(enrichedText, ch.label);
                        const entries = result.eintraege || [];
                        if (entries.length > 0) {
                            entries.forEach(e => { if (!e.seite) e.seite = ch.label; });
                            allExtractedEntries.push(...entries);
                            if (logBox) {
                                const itemLog = document.createElement('div');
                                itemLog.innerText = `✓ S. ${ch.label}: ${entries.length} Maßnahmen (${entries.map(e => e.ort || 'Ort').join(', ')})`;
                                logBox.appendChild(itemLog);
                                logBox.scrollTop = logBox.scrollHeight;
                            }
                        }
                    } catch (apiErr) {
                        console.warn(`KI-Fehler auf Seite ${ch.label}:`, apiErr);
                        if (logBox) {
                            const errLog = document.createElement('div');
                            errLog.style.color = '#ef4444';
                            errLog.innerText = `⚠️ S. ${ch.label}: ${apiErr.message}`;
                            logBox.appendChild(errLog);
                        }
                    }
                }

                if (progressBar) progressBar.style.width = '100%';
                if (statusText) statusText.innerText = 'KI-Erkennung abgeschlossen!';

                setTimeout(() => {
                    document.getElementById('aiProgressModal').style.display = 'none';

                    if (allExtractedEntries.length > 0) {
                        const existingSpans = (docData.spans || []).filter(s => !(s.category === 'aktivitaet' && s.skos && s.skos.includes('📍')));
                        const bannerSpans = [];
                        const usedBannerStarts = new Set();
                        const lastOrtPos = {};
                        let cursor = 0;

                        const escRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
                        const midToFuzzyRe = (midV) => {
                            const toks = midV.match(/[A-Za-zÄÖÜäöüß]+|\d+|[^\sA-Za-zÄÖÜäöüß\d]/g) || [];
                            return toks.map(t => (t.length === 2 && /^[A-Za-z]{2}$/.test(t)) ? `${escRe(t[0])}\\s*${escRe(t[1])}` : escRe(t)).join('\\s*');
                        };
                        const findBrowserMeasurePos = (ortV, midV, startFrom) => {
                            const hay = rawText.slice(startFrom);
                            const hasOrt = Boolean(ortV && ortV !== '-');
                            const hasMid = Boolean(midV && midV !== '-');
                            const subM = hasMid ? midV.match(/^(\d+\.)\s*(.*)$/) : null;
                            const subNum = subM ? subM[1] : '';
                            const isSubGt1 = Boolean(subNum && subNum !== '1.');

                            if (hasMid) {
                                const fuzzyMid = midToFuzzyRe(midV);
                                if (hasOrt && !isSubGt1) {
                                    const m = new RegExp(`(?<!Kr\\.\\s)(?<!Kreis\\s)\\b${escRe(ortV)}[\\s\\S]{0,90}?${fuzzyMid}`, 'i').exec(hay);
                                    if (m && !usedBannerStarts.has(startFrom + m.index)) return { pos: startFrom + m.index, len: ortV.length };
                                }
                                if (midV.length > 3) {
                                    const mFull = new RegExp(`(?:^|\\n|\\.\\s+|\\)\\s+|\\s)${fuzzyMid}`, 'i').exec(hay);
                                    if (mFull) {
                                        let pos = startFrom + mFull.index;
                                        while (pos < rawText.length && ' \t\n.)'.includes(rawText[pos])) pos++;
                                        if (!usedBannerStarts.has(pos)) return { pos, len: Math.min(midV.length, 14) };
                                    }
                                    const codeM = midV.match(/([A-Za-z]{0,3}\d{2,4}\/\d{3,4})/);
                                    if (codeM) {
                                        const lead = subNum ? `${escRe(subNum)}\\s*\\(?\\s*` : `\\(?\\s*`;
                                        const mCode = new RegExp(lead + midToFuzzyRe(codeM[1]), 'i').exec(hay);
                                        if (mCode && !usedBannerStarts.has(startFrom + mCode.index)) {
                                            return { pos: startFrom + mCode.index, len: Math.min(mCode[0].length, 14) };
                                        }
                                    }
                                }
                                const hasCode = /\d{2,4}\/\d{3,4}/.test(midV);
                                if (subNum && !hasCode) {
                                    const mSub = new RegExp(`(?:^|\\n|\\.\\s+|\\)\\s+|f\\.\\s+)${escRe(subNum)}\\s*(?:\\(|Bei|Im|In|Am|Auf|Zu|Zur|Der|Die|Das|Nach|An|Aus|Von|Ein|Westl|Östl|Nord|Süd)`, 'i').exec(hay.slice(0, 1800));
                                    if (mSub) {
                                        let pos = startFrom + mSub.index;
                                        while (pos < rawText.length && ' \t\n.)f'.includes(rawText[pos])) pos++;
                                        if (!usedBannerStarts.has(pos)) return { pos, len: Math.min(subNum.length + 3, 8) };
                                    }
                                }
                            }
                            if (hasOrt && !isSubGt1) {
                                const mOrt = new RegExp(`(?<!Kr\\.\\s)(?<!Kreis\\s)\\b${escRe(ortV)}\\b`, 'i').exec(hay);
                                if (mOrt && !usedBannerStarts.has(startFrom + mOrt.index)) {
                                    return { pos: startFrom + mOrt.index, len: mOrt[0].length };
                                }
                            }
                            return null;
                        };

                        docData.table_rows = allExtractedEntries.map((entry, rIdx) => {
                            const rowId = `row_${rIdx}`;
                            const ort = (entry.ort || '').trim();
                            const mid = (entry.massnahme || '').trim();
                            const ortLow = ort.toLowerCase();
                            const isSubGt1 = /^[2-9]\.|^\d{2,}\./.test(mid);
                            const datArr = Array.isArray(entry.datierung) ? entry.datierung : (entry.datierung ? [entry.datierung] : []);
                            const befArr = Array.isArray(entry.befund) ? entry.befund : (entry.befund ? [entry.befund] : []);
                            const funArr = Array.isArray(entry.fund) ? entry.fund : (entry.fund ? [entry.fund] : []);
                            const datStr = datArr.join(', ') || '-';
                            const befStr = befArr.join(', ') || '-';
                            const funStr = funArr.join(', ') || '-';

                            // Georeference via local gazetteer
                            let lat = null, lon = null, geoTier = 4, kreis = (entry.kreis || '').trim();
                            const gHit = (typeof GAZETTEER_DATA !== 'undefined' && ort) ? GAZETTEER_DATA[ortLow] : null;
                            if (gHit) {
                                lat = gHit.lat; lon = gHit.lon; geoTier = 1;
                                if (!kreis && gHit.landkreis) kreis = gHit.landkreis;
                            }

                            // Anchor measure banner (supports numbered sub-measures "2. (1482/008)", "3. (1543/001)")
                            const effStart = isSubGt1 ? Math.max(cursor, lastOrtPos[ortLow] || 0) : cursor;
                            let found = findBrowserMeasurePos(ort, mid, effStart);
                            if (!found && effStart > 0) {
                                found = findBrowserMeasurePos(ort, mid, isSubGt1 ? (lastOrtPos[ortLow] || 0) : 0);
                            }
                            if (found) {
                                usedBannerStarts.add(found.pos);
                                if (!isSubGt1 && ortLow) lastOrtPos[ortLow] = found.pos;
                                if (found.pos >= cursor) cursor = found.pos + 1;
                                const badge = `📍 Maßnahme: ${ort}${mid && mid !== '-' ? ` (${mid})` : ''}`;
                                bannerSpans.push({ start: found.pos, end: found.pos + Math.max(found.len, 4), category: 'aktivitaet', text: rawText.slice(found.pos, found.pos + Math.max(found.len, 4)), row_id: rowId, skos: badge });
                            }

                            const rowObj = {
                                id: rowId,
                                page: `${entry.seite || '1'}`,
                                ort: ort || '-',
                                kreis: kreis || '-',
                                massnahme: mid || '-',
                                massnahme_art: entry.massnahme_art || 'Ausgrabung',
                                datierung: datStr,
                                befunde: befStr,
                                funde: funStr,
                                start_year: null,
                                end_year: null,
                                lat, lon, geo_tier: geoTier,
                                is_literature_reference: (entry.massnahme_art === 'Literaturverweis'),
                                has_uncertainty: false
                            };
                            if (typeof recomputeRowChronology === 'function') {
                                recomputeRowChronology(rowObj);
                            }
                            return rowObj;
                        });

                        // Merge banner spans + Step 2 SKOS spans cleanly (banner priority 12 > activity code 10)
                        const merged = [...bannerSpans, ...existingSpans];
                        const getPrio = (s) => (s.category === 'aktivitaet' && s.skos && s.skos.includes('📍')) ? 12 : ({ aktivitaet: 10, datierung: 5, befund: 4, fund: 3, ort: 1 }[s.category] || 0);
                        merged.sort((a, b) => (a.start - b.start) || (getPrio(b) - getPrio(a)));
                        const deduped = [];
                        let le = 0;
                        for (const s of merged) {
                            if (s.start >= le) { deduped.push(s); le = s.end; }
                        }
                        docData.spans = deduped;

                        currentAnnotationMode = 'pipeline';
                        document.body.classList.add('mode-pipeline');
                        renderDocumentContent(docData);
                        renderPipelineTable();
                        renderGisMarkers();

                        updatePipelineStepper({
                            active: 4,
                            s3Label: `✓ ${allExtractedEntries.length} Maßnahmen`
                        });
                        showToast(`🎉 Schritt 3 fertig: ${allExtractedEntries.length} Maßnahmen mit SKOS-Ankern erkannt!`, 'success');
                    } else {
                        showToast(`⚠️ KI hat keine Maßnahmen zurückgegeben.`, 'error');
                    }
                }, 500);
            } catch (outerErr) {
                alert(`Fehler während Schritt 3: ${outerErr.message}`);
                document.getElementById('aiProgressModal').style.display = 'none';
            }
        }

        async function extractSinglePageFromPdf(page, pdfPageNum, colLayout, dehyphenate, detectBookPages) {
            const viewport = page.getViewport({ scale: 1.0 });
            const textContent = await page.getTextContent({ normalizeWhitespace: false });
            const items = textContent.items.filter(it => it.str && it.str.length > 0);

            let pageText = "";
            const gutterX = analyzePageColumns(items, viewport.width, colLayout);

            if (gutterX !== null) {
                // Group items into visual lines across the page to detect horizontal dividers
                const pageLines = new Map();
                for (const it of items) {
                    const y = Math.round(it.transform[5] / 4.0) * 4.0;
                    if (!pageLines.has(y)) pageLines.set(y, []);
                    pageLines.get(y).push(it);
                }

                const dividers = [];
                const sortedYs = Array.from(pageLines.keys()).sort((a, b) => b - a); // PDF Y is descending (top of page has highest Y)

                for (const y of sortedYs) {
                    const row = pageLines.get(y).sort((a, b) => a.transform[4] - b.transform[4]);
                    const rowText = row.map(it => it.str).join(' ').trim();
                    const minX = row[0].transform[4];
                    const lastIt = row[row.length - 1];
                    const maxX = lastIt.transform[4] + (lastIt.width || 0);

                    // Must cross or touch the gutter corridor
                    if (maxX < gutterX - 10 || minX > gutterX + 10) continue;

                    const touchesLeftMargin = (minX < viewport.width * 0.22);
                    const touchesRightMargin = (maxX > viewport.width * 0.78);

                    const isFigureCaption = /^(?:Abb\.|Taf\.|Karte|Fig\.)\s*\d+/i.test(rowText);
                    const isCenterHeading = (!touchesLeftMargin && !touchesRightMargin && row.length <= 6);
                    const isWideBanner = (!touchesLeftMargin && row.length <= 8 && /zeit|epoche|ausgrabung|jahrhundert/i.test(rowText));

                    if (isFigureCaption || isCenterHeading || isWideBanner) {
                        const divTop = Math.max(...row.map(it => it.transform[5]));
                        const divBot = Math.min(...row.map(it => it.transform[5]));
                        dividers.push({ divTop, divBot, rowText, row });
                    }
                }

                if (dividers.length === 0) {
                    const leftItems = items.filter(it => it.transform[4] < gutterX);
                    const rightItems = items.filter(it => it.transform[4] >= gutterX);
                    const leftText = assembleColumnParagraphs(leftItems, dehyphenate);
                    const rightText = assembleColumnParagraphs(rightItems, dehyphenate);
                    pageText = (leftText && rightText) ? `${leftText}\n\n${rightText}` : (leftText || rightText || "");
                } else {
                    // Segment into horizontal bands
                    // In PDF coords, higher Y is higher up on page!
                    const bandRanges = [];
                    let currY = 99999;

                    for (const div of dividers) {
                        if (currY > div.divTop + 8) {
                            bandRanges.push({ type: 'columns', yTop: currY, yBot: div.divTop + 2 });
                        }
                        bandRanges.push({ type: 'banner', yTop: div.divTop + 2, yBot: div.divBot - 2, content: div.row });
                        currY = div.divBot - 2;
                    }
                    bandRanges.push({ type: 'columns', yTop: currY, yBot: -9999 });

                    const reconstructedBands = [];
                    for (const band of bandRanges) {
                        if (band.type === 'banner') {
                            const bText = assembleColumnParagraphs(band.content, dehyphenate);
                            if (bText) reconstructedBands.push(bText);
                        } else {
                            const bandItems = items.filter(it => it.transform[5] <= band.yTop && it.transform[5] > band.yBot);
                            if (bandItems.length === 0) continue;
                            const leftItems = bandItems.filter(it => it.transform[4] < gutterX);
                            const rightItems = bandItems.filter(it => it.transform[4] >= gutterX);
                            const lt = assembleColumnParagraphs(leftItems, dehyphenate);
                            const rt = assembleColumnParagraphs(rightItems, dehyphenate);
                            if (lt) reconstructedBands.push(lt);
                            if (rt) reconstructedBands.push(rt);
                        }
                    }
                    pageText = reconstructedBands.join('\n\n');
                }
            } else {
                // 1-Column full width layout
                pageText = assembleColumnParagraphs(items, dehyphenate);
            }

            let pageLabel = `${pdfPageNum}`;
            if (detectBookPages) {
                const headerFooter = pageText.slice(0, 150) + " " + pageText.slice(-150);
                const m = headerFooter.match(/\b(\d{3,4})\b/);
                if (m) {
                    pageLabel = m[1];
                }
            }

            return { text: pageText.trim(), label: pageLabel };
        }

        async function startAiExtractionWorkflow(selectedPages, colLayout, dehyphenate, detectBookPages) {
            const isClaude = (currentLlmProvider === 'claude');
            const activeKey = isClaude ? claudeApiKey : geminiApiKey;

            if (!activeKey) {
                alert(`Kein API-Key für ${isClaude ? 'Anthropic Claude' : 'Google Gemini'} hinterlegt.\nBitte tragen Sie zuerst Ihren Key in «🔑 KI / API-Keys» ein.`);
                openLlmSettingsModal();
                return;
            }

            isAiExtractionCancelled = false;
            document.getElementById('aiProgressModal').style.display = 'flex';
            document.getElementById('aiProgressTitle').innerText = isClaude ? `🤖 Claude 3.5 Sonnet Extraktion...` : `🤖 ${currentGeminiModel} Extraktion...`;

            const progressBar = document.getElementById('aiProgressBarFill');
            const statusText = document.getElementById('aiProgressStatusText');
            const counterText = document.getElementById('aiProgressCounter');
            const logBox = document.getElementById('aiProgressLog');
            if (logBox) logBox.innerHTML = '';

            let allExtractedEntries = [];
            let fullDocText = "";
            const total = selectedPages.length;

            try {
                for (let idx = 0; idx < total; idx++) {
                    if (isAiExtractionCancelled) {
                        showToast("⚠️ Extraktion vom Benutzer abgebrochen.", "error");
                        break;
                    }

                    const pNum = selectedPages[idx];
                    const pct = Math.round(((idx) / total) * 100);
                    if (progressBar) progressBar.style.width = `${pct}%`;
                    if (counterText) counterText.innerText = `Seite ${idx + 1} von ${total} (PDF-S. ${pNum})`;
                    if (statusText) statusText.innerText = `Analysiere Seite mit ${isClaude ? 'Claude' : currentGeminiModel}...`;

                    const page = await currentPdfDoc.getPage(pNum);
                    const pageTextObj = await extractSinglePageFromPdf(page, pNum, colLayout, dehyphenate, detectBookPages);
                    fullDocText += `\n\n--- SEITE ${pageTextObj.label} ---\n` + pageTextObj.text;

                    if (pageTextObj.text.length > 50 || Boolean(document.getElementById('chkPdfVisionMode')?.checked)) {
                        try {
                            const useVision = Boolean(document.getElementById('chkPdfVisionMode')?.checked) && !isClaude && typeof callGeminiVisionExtraction === 'function';
                            const result = isClaude
                                ? await callClaudeExtraction(pageTextObj.text, pageTextObj.label)
                                : (useVision
                                    ? await callGeminiVisionExtraction(currentPdfDoc, pNum, pageTextObj.label)
                                    : await callGeminiExtraction(pageTextObj.text, pageTextObj.label));

                            const entries = result.eintraege || [];
                            if (entries.length > 0) {
                                allExtractedEntries.push(...entries);
                                if (logBox) {
                                    const itemLog = document.createElement('div');
                                    itemLog.innerText = `✓ S. ${pageTextObj.label}: ${entries.length} Maßnahmen (${entries.map(e => e.ort || 'Ort').join(', ')})`;
                                    logBox.appendChild(itemLog);
                                    logBox.scrollTop = logBox.scrollHeight;
                                }
                            }
                        } catch(apiErr) {
                            console.warn(`KI-Fehler auf Seite ${pageTextObj.label}:`, apiErr);
                            if (logBox) {
                                const errLog = document.createElement('div');
                                errLog.style.color = '#ef4444';
                                errLog.innerText = `⚠️ S. ${pageTextObj.label}: ${apiErr.message}`;
                                logBox.appendChild(errLog);
                            }
                        }
                    }
                }

                if (progressBar) progressBar.style.width = '100%';
                if (statusText) statusText.innerText = 'Extraktion abgeschlossen!';

                setTimeout(() => {
                    document.getElementById('aiProgressModal').style.display = 'none';

                    const docTitle = currentPdfFileName.replace(/\.pdf$/i, '');
                    loadParsedTextIntoEditor(docTitle, fullDocText.trim());

                    if (allExtractedEntries.length > 0) {
                        const targetRows = EMBEDDED_DOCS[activeDocKey]?.table_rows || [];
                        targetRows.length = 0;

                        allExtractedEntries.forEach((entry, rIdx) => {
                            targetRows.push({
                                row_id: `row_${rIdx}`,
                                page: `${entry.seite || '1'}`,
                                ort: entry.ort || '',
                                kreis: entry.kreis || '',
                                massnahme: entry.massnahme || '',
                                datierung: Array.isArray(entry.datierung) ? entry.datierung : (entry.datierung ? [entry.datierung] : []),
                                befund: Array.isArray(entry.befund) ? entry.befund : (entry.befund ? [entry.befund] : []),
                                fund: Array.isArray(entry.fund) ? entry.fund : (entry.fund ? [entry.fund] : []),
                                text_snippet: entry.text_snippet || ''
                            });
                        });

                        renderTable();
                        markDocumentText();
                        showToast(`🎉 Extraktion fertig: ${allExtractedEntries.length} Maßnahmen aus ${selectedPages.length} Seiten erkannt!`, 'success');
                    } else {
                        showToast(`Text geladen. Keine strukturierten Maßnahmen erkannt.`, 'info');
                    }
                }, 700);

            } catch(outerErr) {
                alert(`Fehler während der Extraktion: ${outerErr.message}`);
                document.getElementById('aiProgressModal').style.display = 'none';
            }
        }

        function cancelAiExtraction() {
            isAiExtractionCancelled = true;
            document.getElementById('aiProgressStatusText').innerText = 'Breche ab...';
        }

        function buildArchaeologySystemPrompt() {
            if (typeof buildProfileSystemPrompt === 'function') {
                const profPrompt = buildProfileSystemPrompt();
                if (profPrompt) return profPrompt;
            }
            const dTerms = (activeLocalVocab.Datierung || []).map(i => i.term).slice(0, 70).join(', ');
            const bTerms = (activeLocalVocab.Befund || []).map(i => i.term).slice(0, 90).join(', ');
            const fTerms = (activeLocalVocab.Fund || []).map(i => i.term).slice(0, 110).join(', ');

            return `Du bist ein spezialisierter archäologischer Datenextraktor für Ausgrabungsberichte der Bonner Jahrbücher (BJB).
Extrahiere alle archäologischen Maßnahmen, Fundstellen, Datierungen, Befunde und Funde exakt als JSON.

OFFIZIELLES KONTROLLIERTES SKOS-VOKABULAR:
- DATIERUNG: ${dTerms}
- BEFUND: ${bTerms}
- FUND: ${fTerms}

REGELN:
1. ORT & KREIS: Fundort (Gemeinde/Stadt, z. B. Selfkant, Bergheim), ggf. Landkreis (z. B. Kr. Heinsberg, Rhein-Erft-Kreis).
2. EINZELMASSNAHMEN STRIKT TRENNEN: Wenn unter einem Ort mehrere nummerierte Maßnahmen stehen (z. B. "1. (1423/010)", "2. (1482/008)", "3. (1543/001)"), MUSS für JEDE einzelne Maßnahme ein EIGENES Objekt im Array "eintraege" angelegt werden — mit demselben "ort" und "kreis", aber der jeweiligen "massnahme" ("1. (1423/010)", "2. (1482/008)", "3. (1543/001)")! NIEMALS zusammenfassen!
3. MASSNAHMENART: Nur einer der 6 Werte: "Ausgrabung", "Baubeobachtung", "Begehung", "Prospektion", "Zufallsfund", "Literaturverweis" (bei reinen "s. o. S. ..." / "vgl. ..." Einträgen).
4. NEGATIVE BEFUNDE ("keine Funde", "ohne Befund") NIEMALS als Fund/Befund extrahieren!
5. SKOS-NORMALISIERUNG: Vorab erkannte SKOS-Exact-Matches und passende Begriffe aus der obigen Vokabularliste bevorzugen und "(SKOS)" anhängen.
6. FORMAT: Antworte AUSSCHLIESSLICH mit einem JSON-Objekt ohne Markdown:
{
  "eintraege": [
    {
      "ort": "Ortsname",
      "kreis": "Kreisname oder leer",
      "massnahme": "z. B. 1. (1423/010)",
      "massnahme_art": "Begehung",
      "datierung": ["Römische Zeit (SKOS)"],
      "befund": ["Straße (SKOS)"],
      "fund": ["Scherbe (SKOS)"],
      "seite": 599
    }
  ]
}`;
        }

        async function callGeminiExtraction(pageText, pageLabel) {
            const model = currentGeminiModel || 'gemini-2.5-flash';
            const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${geminiApiKey}`;
            const sysPrompt = buildArchaeologySystemPrompt();

            const resp = await fetch(url, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    contents: [{
                        role: 'user',
                        parts: [{ text: `Analysiere exakt diesen Berichtstext von Seite ${pageLabel}:\n\n${pageText}` }]
                    }],
                    system_instruction: {
                        parts: [{ text: sysPrompt }]
                    },
                    generationConfig: {
                        temperature: 0.0,
                        response_mime_type: 'application/json'
                    }
                })
            });

            if (!resp.ok) {
                const errData = await resp.json().catch(() => ({}));
                throw new Error(errData.error?.message || `HTTP ${resp.status}`);
            }

            const jsonResp = await resp.json();
            const textContent = jsonResp.candidates?.[0]?.content?.parts?.[0]?.text || '{}';
            try {
                return JSON.parse(textContent);
            } catch(pe) {
                const cleaned = textContent.replace(/```json\s*/gi, '').replace(/```\s*$/gi, '').trim();
                return JSON.parse(cleaned);
            }
        }

        async function callClaudeExtraction(pageText, pageLabel) {
            const model = currentClaudeModel || 'claude-3-5-sonnet-20241022';
            const url = `https://api.anthropic.com/v1/messages`;
            const sysPrompt = buildArchaeologySystemPrompt() + "\nAntworte AUSSCHLIESSLICH mit gültigem JSON ohne jede Begrüßung oder Markdown-Tags.";

            const resp = await fetch(url, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'x-api-key': claudeApiKey,
                    'anthropic-version': '2023-06-01',
                    'anthropic-dangerous-direct-browser-access': 'true'
                },
                body: JSON.stringify({
                    model: model,
                    max_tokens: 4096,
                    temperature: 0.0,
                    system: sysPrompt,
                    messages: [
                        {
                            role: 'user',
                            content: `Analysiere exakt diesen Berichtstext von Seite ${pageLabel} und gib nur JSON zurück:\n\n${pageText}`
                        }
                    ]
                })
            });

            if (!resp.ok) {
                const errData = await resp.json().catch(() => ({}));
                throw new Error(errData.error?.message || `HTTP ${resp.status}`);
            }

            const jsonResp = await resp.json();
            const textContent = jsonResp.content?.[0]?.text || '{}';
            try {
                return JSON.parse(textContent);
            } catch(pe) {
                const cleaned = textContent.replace(/```json\s*/gi, '').replace(/```\s*$/gi, '').trim();
                return JSON.parse(cleaned);
            }
        }

        // Initialize fast lookup index for direct 1:1 thesaurus matches
        function initDirectThesaurusConcepts() {
            DIRECT_THESAURUS_CONCEPTS = [];
            const seen = new Set();
            const DIRECT_STOPWORDS = new Set([
                'befund', 'befunde', 'fund', 'funde', 'teil', 'teile', 'stelle', 'stellen',
                'jahr', 'jahre', 'jahren', 'seite', 'seiten', 'ausgrabung', 'ausgrabungen',
                'bericht', 'berichte', 'fundchronik', 'stadt', 'kreis', 'gemeinde', 'dorf',
                'ort', 'orte', 'lage', 'fläche', 'flächen', 'bereich', 'bereiche', 'zone',
                'nord', 'süd', 'ost', 'west', 'höhe', 'tiefe', 'breite', 'länge', 'meter',
                'zentimeter', 'cm', 'm', 'km', 'ha', 'abb', 'taf', 'kat', 'nr', 'inv',
                'der', 'die', 'das', 'den', 'dem', 'des', 'ein', 'eine', 'einer', 'eines',
                'einem', 'einen', 'und', 'oder', 'aber', 'von', 'aus', 'mit', 'nach', 'bei',
                'in', 'im', 'am', 'an', 'auf', 'für', 'über', 'unter', 'vor', 'zwischen',
                'nicht', 'nur', 'auch', 'als', 'wie', 'so', 'war', 'waren', 'ist', 'sind',
                'wurde', 'wurden', 'wird', 'werden', 'hat', 'hatte', 'haben', 'sich', 'sie',
                'er', 'es', 'wir', 'ihr', 'ihre', 'ihren', 'sein', 'seine', 'seiner',
                'wegen', 'weg', 'während', 'trotz', 'durch', 'bauen', 'neu', 'neue', 'neuer'
            ]);

            for (const item of ALL_VOCAB_ITEMS) {
                const canon = item.term;
                const cat = item.category.toLowerCase();
                const cleanTerm = canon.replace(/\s*\([^)]*\)/g, '').trim();
                const variants = [cleanTerm, canon, ...(item.alt || [])];

                for (let v of variants) {
                    v = v.trim();
                    const vLow = v.toLowerCase();
                    if (!v || v.length < 3 || DIRECT_STOPWORDS.has(vLow)) continue;
                    // Skip short terms (<4) if not capitalized
                    if (v.length < 4 && v[0] !== v[0].toUpperCase()) continue;

                    const key = `${vLow}__${canon}`;
                    if (seen.has(key)) continue;
                    seen.add(key);

                    // Check substring for fast pre-filtering
                    const words = v.split(/\s+/);
                    const longestWord = words.reduce((a, b) => a.length >= b.length ? a : b, '');
                    const checkSub = longestWord.length >= 4 ? longestWord.toLowerCase().slice(0, 4) : longestWord.toLowerCase();

                    DIRECT_THESAURUS_CONCEPTS.push({
                        searchWord: v,
                        cleanTerm: cleanTerm,
                        conceptLabel: `${canon} (SKOS)`,
                        category: cat,
                        checkSub: checkSub,
                        len: v.length
                    });
                }
            }

            // Longest matches first (e.g. "Römische Kaiserzeit", "Pfostengrube", "Terra Sigillata")
            DIRECT_THESAURUS_CONCEPTS.sort((a, b) => b.len - a.len);
        }

        // Fast Fuzzy Matcher
        function findSimilarSkosConcepts(queryText, limit = 6) {
            if (!queryText || !queryText.trim()) return [];
            const q = queryText.trim().toLowerCase();
            const qLen = q.length;
            const qWords = q.split(/[\s,.;:/\-–]+/).filter(w => w.length > 2);

            const isTS = /\bts\b|terra\s*sig/i.test(q);
            const isCentury = /\b(\d+)\.?\s*(?:jh|jahrh)/i.test(q);

            const scored = [];

            for (let i = 0; i < ALL_VOCAB_ITEMS.length; i++) {
                const item = ALL_VOCAB_ITEMS[i];
                const t = item.termLower;
                let bestScore = 0;
                let matchReason = '';
                let matchedLabel = item.term;

                // 1. Exact match in prefLabel
                if (t === q) {
                    bestScore = 100;
                    matchReason = 'Exakt';
                }
                // 2. Exact match in altLabel (Synonym)
                else if (item.altLowers.includes(q)) {
                    bestScore = 100;
                    const matchedAlt = item.alt[item.altLowers.indexOf(q)];
                    matchReason = `Synonym (${matchedAlt})`;
                    matchedLabel = `${item.term} (~ ${matchedAlt})`;
                }
                // 3. Substring / Prefix match in prefLabel
                else if (t.startsWith(q) || q.startsWith(t)) {
                    const ratio = Math.min(t.length, q.length) / Math.max(t.length, q.length);
                    bestScore = 88 + Math.round(ratio * 10);
                    matchReason = 'Präfix';
                }
                // 4. Substring / Prefix match in altLabel
                else {
                    for (let j = 0; j < item.altLowers.length; j++) {
                        const a = item.altLowers[j];
                        if (a.startsWith(q) || q.startsWith(a)) {
                            const ratio = Math.min(a.length, q.length) / Math.max(a.length, q.length);
                            const s = 86 + Math.round(ratio * 10);
                            if (s > bestScore) {
                                bestScore = s;
                                matchReason = `Synonym-Präfix (${item.alt[j]})`;
                                matchedLabel = `${item.term} (~ ${item.alt[j]})`;
                            }
                        } else if (a.includes(q)) {
                            const ratio = q.length / a.length;
                            const s = 78 + Math.round(ratio * 12);
                            if (s > bestScore) {
                                bestScore = s;
                                matchReason = `Synonym (${item.alt[j]})`;
                                matchedLabel = `${item.term} (~ ${item.alt[j]})`;
                            }
                        } else if (q.includes(a) && a.length >= 4) {
                            const ratio = a.length / q.length;
                            const s = 74 + Math.round(ratio * 12);
                            if (s > bestScore) {
                                bestScore = s;
                                matchReason = `Synonym-Teil (${item.alt[j]})`;
                                matchedLabel = `${item.term} (~ ${item.alt[j]})`;
                            }
                        }
                    }

                    if (t.includes(q)) {
                        const ratio = q.length / t.length;
                        const s = 78 + Math.round(ratio * 12);
                        if (s > bestScore) {
                            bestScore = s;
                            matchReason = 'Enthalten';
                        }
                    } else if (q.includes(t) && t.length >= 4) {
                        const ratio = t.length / q.length;
                        const s = 72 + Math.round(ratio * 12);
                        if (s > bestScore) {
                            bestScore = s;
                            matchReason = 'Teilbegriff';
                        }
                    }
                }

                // 5. Common Stem / Prefix Match for both term and altLabels
                if (bestScore < 82 && qLen >= 4) {
                    const targets = [t, ...item.altLowers];
                    for (let target of targets) {
                        if (target.length < 4) continue;
                        let commonPfx = 0;
                        while (commonPfx < qLen && commonPfx < target.length && q[commonPfx] === target[commonPfx]) {
                            commonPfx++;
                        }
                        if (commonPfx >= 4) {
                            const pfxScore = 74 + Math.round((commonPfx / Math.max(qLen, target.length)) * 22);
                            if (pfxScore > bestScore) {
                                bestScore = pfxScore;
                                matchReason = 'Wortstamm';
                                if (target !== t) {
                                    const altOriginal = item.alt[item.altLowers.indexOf(target)];
                                    matchedLabel = `${item.term} (~ ${altOriginal})`;
                                }
                            }
                        }
                    }
                }

                // 6. Token Overlap for both term and altLabels
                if (bestScore < 82 && qWords.length > 0) {
                    const targets = [t, ...item.altLowers];
                    for (let target of targets) {
                        let matchedWords = 0;
                        for (let w of qWords) {
                            if (target.includes(w)) matchedWords++;
                        }
                        if (matchedWords > 0) {
                            const tokenScore = 65 + Math.round((matchedWords / Math.max(qWords.length, 1)) * 22);
                            if (tokenScore > bestScore) {
                                bestScore = tokenScore;
                                matchReason = 'Wortübereinstimmung';
                                if (target !== t) {
                                    const altOriginal = item.alt[item.altLowers.indexOf(target)];
                                    matchedLabel = `${item.term} (~ ${altOriginal})`;
                                }
                            }
                        }
                    }
                }

                // 6. Archaeological Domain Heuristics & Boosts
                if (isTS && t.includes('terra sigillata')) {
                    bestScore = Math.max(bestScore, 95);
                    matchReason = 'Terra Sigillata';
                }
                if (q.includes('bade') && (t.includes('badehaus') || t.includes('thermen') || t.includes('gebäude'))) {
                    bestScore = Math.max(bestScore, 90);
                    matchReason = 'Badeanlage';
                }
                if (q.includes('schüssel') && t.includes('schüssel')) {
                    bestScore = Math.max(bestScore, 92);
                }
                if (q.includes('napf') && t.includes('napf')) {
                    bestScore = Math.max(bestScore, 92);
                }
                if (q.includes('teller') && t.includes('teller')) {
                    bestScore = Math.max(bestScore, 92);
                }
                if (q.includes('becher') && t.includes('becher')) {
                    bestScore = Math.max(bestScore, 92);
                }
                if ((q.includes('scherbe') || q.includes('bruchstück')) && (t.includes('scherbe') || t.includes('keramik') || t.includes('bruchstück'))) {
                    bestScore = Math.max(bestScore, 88);
                    matchReason = 'Keramikfragment';
                }
                if (q.includes('krug') && t.includes('krug')) {
                    bestScore = Math.max(bestScore, 90);
                }
                if ((q.includes('graben') || q.includes('kreisgraben') || q.includes('spitzgraben')) && (t.includes('graben') || t.includes('kreisgraben'))) {
                    bestScore = Math.max(bestScore, 92);
                    matchReason = 'Grabenbefund';
                }
                if ((q.includes('mauer') || q.includes('fundament')) && (t.includes('mauer') || t.includes('fundament'))) {
                    bestScore = Math.max(bestScore, 90);
                }
                if ((q.includes('münze') || q.includes('denar') || q.includes('sesterz') || q.includes('as')) && (t.includes('münze') || t.includes('denar') || t.includes('sesterz'))) {
                    bestScore = Math.max(bestScore, 92);
                    matchReason = 'Münze';
                }
                if (isCentury && item.category === 'Datierung' && (t.includes('jh.') || t.includes('jahrhundert'))) {
                    const mQ = q.match(/\b(\d+)\b/);
                    const mT = t.match(/\b(\d+)\b/);
                    if (mQ && mT && mQ[1] === mT[1]) {
                        bestScore = Math.max(bestScore, 94);
                        matchReason = 'Jahrhundert';
                    }
                }

                if (bestScore >= 45) {
                    scored.push({
                        term: item.term,
                        displayLabel: matchedLabel,
                        category: item.category,
                        uri: item.uri,
                        score: bestScore,
                        reason: matchReason
                    });
                }
            }

            scored.sort((a, b) => b.score - a.score);
            return scored.slice(0, limit);
        }

        // Helper to normalize terms in row
        function normalizeRowTerms(val) {
            if (!val || val === '-' || val === 'nan' || val === 'None') return [];
            if (Array.isArray(val)) return [...val];
            const s = String(val).trim();
            if (s.startsWith('[') && s.endsWith(']')) {
                try {
                    const parsed = JSON.parse(s.replace(/'/g, '"'));
                    if (Array.isArray(parsed)) return parsed.map(x => String(x).trim()).filter(Boolean);
                } catch(e) {}
            }
            return s.split(/[,|;]/).map(x => x.trim().replace(/^['"]|['"]$/g, '')).filter(x => x && x !== '-' && x !== 'None');
        }

        // Initialize Documents
        function initDocumentsDropdown() {
            const select = document.getElementById('docSelect');
            select.innerHTML = '';
            const keys = Object.keys(EMBEDDED_DOCS);
            if (keys.length === 0) {
                select.innerHTML = '<option value="">Keine Dokumente geladen</option>';
                return;
            }

            for (let k of keys) {
                const opt = document.createElement('option');
                opt.value = k;
                opt.innerText = EMBEDDED_DOCS[k].title || k;
                select.appendChild(opt);
            }

            activeDocKey = keys[0];
            select.value = activeDocKey;
            loadSelectedDocument(activeDocKey);
        }

