        // =====================================================================
        // IN-BROWSER PDF ENGINE (Page selection, 1-col / 2-col, AI Extraction)
        // =====================================================================

        let currentPdfDoc = null;
        let currentPdfFile = null;
        let currentPdfFileName = '';
        let currentPdfTotalPages = 0;
        let currentPdfSelectedPages = new Set();
        let currentPdfColumnLayout = 'auto'; // 'auto' | '2col' | '1col'
        let currentPdfActionMode = 'text'; // 'text' | 'ai'
        let isAiExtractionCancelled = false;

        function openPdfProcessingModal() {
            document.getElementById('pdfProcessingModal').style.display = 'flex';
            updateLlmUiState();
        }

        function closePdfProcessingModal() {
            document.getElementById('pdfProcessingModal').style.display = 'none';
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

            document.getElementById('pdfModalFileName').innerText = file.name;
            document.getElementById('pdfModalFileInfo').innerText = `Lade PDF-Seiten (${(file.size / (1024*1024)).toFixed(1)} MB)...`;

            try {
                const arrayBuffer = await file.arrayBuffer();
                currentPdfDoc = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;
                currentPdfTotalPages = currentPdfDoc.numPages;

                document.getElementById('pdfModalFileInfo').innerText = `PDF geladen: ${currentPdfTotalPages} Seiten.`;

                // Show options
                document.getElementById('pdfPageSelectionGroup').style.display = 'block';
                document.getElementById('pdfColumnLayoutGroup').style.display = 'block';
                document.getElementById('pdfActionModeGroup').style.display = 'block';
                document.getElementById('btnRunPdfExtraction').disabled = false;

                // Initial selection: first 10 pages or all if <= 10
                const initialEnd = Math.min(10, currentPdfTotalPages);
                document.getElementById('pdfPageRangeInput').value = `1-${initialEnd}`;
                setPdfRangePreset(`1-${initialEnd}`);
            } catch(err) {
                alert(`Fehler beim Öffnen der PDF: ${err.message}`);
            }
        }

        function setPdfRangePreset(preset) {
            if (!currentPdfTotalPages) return;
            currentPdfSelectedPages.clear();

            if (preset === 'all') {
                for (let i = 1; i <= currentPdfTotalPages; i++) currentPdfSelectedPages.add(i);
                document.getElementById('pdfPageRangeInput').value = `1-${currentPdfTotalPages}`;
            } else if (preset === 'first5') {
                const maxP = Math.min(5, currentPdfTotalPages);
                for (let i = 1; i <= maxP; i++) currentPdfSelectedPages.add(i);
                document.getElementById('pdfPageRangeInput').value = `1-${maxP}`;
            } else if (preset === 'first10') {
                const maxP = Math.min(10, currentPdfTotalPages);
                for (let i = 1; i <= maxP; i++) currentPdfSelectedPages.add(i);
                document.getElementById('pdfPageRangeInput').value = `1-${maxP}`;
            } else if (preset === 'first20') {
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

            // Sort top-to-bottom (y descending in PDF coords), left-to-right (x ascending)
            colItems.sort((a, b) => {
                const ay = a.transform[5], by = b.transform[5];
                if (Math.abs(ay - by) <= 3.5) {
                    return a.transform[4] - b.transform[4];
                }
                return by - ay;
            });

            // Group into lines
            const lines = [];
            let curLineItems = [];
            let curY = null;

            for (const it of colItems) {
                const y = it.transform[5];
                if (curY === null || Math.abs(y - curY) <= 3.5) {
                    curLineItems.push(it);
                    if (curY === null) curY = y;
                } else {
                    lines.push({ items: curLineItems, y: curY });
                    curLineItems = [it];
                    curY = y;
                }
            }
            if (curLineItems.length > 0) lines.push({ items: curLineItems, y: curY });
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

                        if (gap >= 2.0) {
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
                    if (dehyphenate && /[\wöäüß]-[­]?$/i.test(curPara)) {
                        curPara = curPara.replace(/-[­]?$/, '') + curLine.text;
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

            if (currentPdfActionMode === 'text') {
                showToast(`📖 Extrahiere ${selectedPages.length} Seiten (Layout: ${colLayout})...`, 'info');
                try {
                    let fullDocText = "";
                    for (let idx = 0; idx < selectedPages.length; idx++) {
                        const pNum = selectedPages[idx];
                        const page = await currentPdfDoc.getPage(pNum);
                        const pageTextObj = await extractSinglePageFromPdf(page, pNum, colLayout, dehyphenate, detectBookPages);
                        fullDocText += `\n\n--- SEITE ${pageTextObj.label} ---\n\n` + pageTextObj.text;
                    }
                    const docTitle = currentPdfFileName.replace(/\.pdf$/i, '');
                    loadParsedTextIntoEditor(docTitle, fullDocText.trim());
                    showToast(`✅ ${selectedPages.length} Seiten erfolgreich geladen!`, 'success');
                } catch(err) {
                    alert(`Fehler bei der PDF-Extraktion: ${err.message}`);
                }
            } else {
                startAiExtractionWorkflow(selectedPages, colLayout, dehyphenate, detectBookPages);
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
1. ORT & KREIS: Fundort (Gemeinde/Stadt, z. B. Bergheim, Thorr), ggf. Landkreis (z. B. Rhein-Erft-Kreis).
2. MASSNAHME: Fundstellen- oder Maßnahmennummer (z. B. 25, NW97/102).
3. NEGATIVE BEFUNDE ("keine Funde", "ohne Befund") NIEMALS als Fund/Befund extrahieren!
4. SKOS-NORMALISIERUNG: Passende Begriffe aus der obigen Vokabularliste bevorzugen und "(SKOS)" anhängen.
5. FORMAT: Antworte AUSSCHLIESSLICH mit einem JSON-Objekt ohne Markdown:
{
  "eintraege": [
    {
      "ort": "Ortsname",
      "kreis": "Kreisname oder leer",
      "massnahme": "Maßnahmennummer oder Flurname",
      "datierung": ["Römisch (SKOS)"],
      "befund": ["Mauer (SKOS)"],
      "fund": ["Terra Sigillata (SKOS)"],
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

