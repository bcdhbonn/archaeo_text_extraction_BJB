        // Injected data
        const EMBEDDED_VOCAB = __VOCAB_JSON__;
        const EMBEDDED_DOCS = __DOCS_JSON__;
        const GAZETTEER_DATA = __GAZETTEER_JSON__;
        const INJECTED_DEFAULT_GEMINI_KEY = __DEFAULT_GEMINI_KEY__;
        const INJECTED_DEFAULT_CLAUDE_KEY = __DEFAULT_CLAUDE_KEY__;

        // State
        let activeDocKey = '';
        let currentActiveRowId = 'row_0';
        let currentCategory = 'fund';
        let currentFontSize = 16.5;

        // Selection Range
        let currentSelectionRange = null;
        let currentSelectedText = '';
        let currentSuggestions = [];
        let activeSuggestionIndex = 0;

        // SKOS Source & Vocab State (defaults to live BCDH HECTOR Skosmos)
        const DEFAULT_HECTOR_ENDPOINT = 'https://vocabs.bcdh.uni-bonn.de/rest/v1/hector';
        const DEFAULT_HECTOR_LABEL = 'HECTOR SKOS (vocabs.bcdh.uni-bonn.de/hector)';
        let skosSourceMode = localStorage.getItem('skos_source_mode') || 'server'; // 'server' (live HECTOR) | 'local'
        let skosServerEndpoint = localStorage.getItem('skos_server_endpoint') || DEFAULT_HECTOR_ENDPOINT;
        if (skosServerEndpoint.includes('LVR_Fundansprachen')) {
            skosServerEndpoint = DEFAULT_HECTOR_ENDPOINT;
            localStorage.setItem('skos_server_endpoint', DEFAULT_HECTOR_ENDPOINT);
        }
        let activeLocalVocab = EMBEDDED_VOCAB;
        let currentVocabFileName = localStorage.getItem('skos_local_file_name') || DEFAULT_HECTOR_LABEL;
        let popoverServerDebounceTimer = null;
        let serverConnectionStatus = 'unknown'; // 'unknown' | 'online' | 'error'

        // Flattened Vocab Array
        let ALL_VOCAB_ITEMS = [];
        let DIRECT_THESAURUS_CONCEPTS = [];

        function initVocabIndex() {
            ALL_VOCAB_ITEMS = [];
            for (let cat in activeLocalVocab) {
                for (let item of activeLocalVocab[cat]) {
                    ALL_VOCAB_ITEMS.push({
                        term: item.term,
                        alt: item.alt || [],
                        category: cat,
                        uri: item.uri || '',
                        termLower: item.term.toLowerCase(),
                        altLowers: (item.alt || []).map(a => a.toLowerCase())
                    });
                }
            }
            const countEl = document.getElementById('vocabTotalCount');
            if (countEl) countEl.innerText = ALL_VOCAB_ITEMS.length;
            const localCountEl = document.getElementById('localConceptCountDisplay');
            if (localCountEl) localCountEl.innerText = ALL_VOCAB_ITEMS.length;
            initDirectThesaurusConcepts();
        }

        // =====================================================================
        // SKOS SOURCE SWITCHING & SERVER INTEGRATION
        // =====================================================================

        function initSkosSource() {
            // Default to live HECTOR Skosmos server (auto-migrating legacy LVR_Fundansprachen settings)
            skosSourceMode = localStorage.getItem('skos_source_mode') || 'server';
            skosServerEndpoint = localStorage.getItem('skos_server_endpoint') || DEFAULT_HECTOR_ENDPOINT;
            if (skosServerEndpoint.includes('LVR_Fundansprachen')) {
                skosServerEndpoint = DEFAULT_HECTOR_ENDPOINT;
                localStorage.setItem('skos_server_endpoint', DEFAULT_HECTOR_ENDPOINT);
                skosSourceMode = 'server';
                localStorage.setItem('skos_source_mode', 'server');
            }
            currentVocabFileName = localStorage.getItem('skos_local_file_name') || DEFAULT_HECTOR_LABEL;
            if (currentVocabFileName.includes('arch_vocab_rhineland.ttl')) {
                currentVocabFileName = DEFAULT_HECTOR_LABEL;
                localStorage.setItem('skos_local_file_name', DEFAULT_HECTOR_LABEL);
            }
            
            // Check if user has a custom cached local vocab in localStorage
            try {
                const savedCustom = localStorage.getItem('custom_local_vocab_data');
                if (savedCustom) {
                    const parsed = JSON.parse(savedCustom);
                    // Check for flawed legacy classification (e.g. Grube or Mauer in Fund):
                    const hasFlawedFund = (parsed.Fund || []).some(item => {
                        const t = (item.term || '').toLowerCase();
                        return t === 'grube' || t === 'mauer' || t === 'siedlung' || t === 'pfostengrube' || t === 'befund';
                    });
                    if (hasFlawedFund) {
                        console.warn('Alte fehlerhafte Vokabular-Zwischenspeicherung erkannt (Grube im Fund). Setze auf sauberes Original-Vokabular zurück.');
                        localStorage.removeItem('custom_local_vocab_data');
                        currentVocabFileName = DEFAULT_HECTOR_LABEL;
                        localStorage.setItem('skos_local_file_name', currentVocabFileName);
                        activeLocalVocab = EMBEDDED_VOCAB;
                    } else {
                        activeLocalVocab = parsed;
                    }
                    initVocabIndex();
                } else {
                    activeLocalVocab = EMBEDDED_VOCAB;
                    initVocabIndex();
                }
            } catch(e) {
                console.warn('Could not restore custom vocab from localStorage:', e);
                activeLocalVocab = EMBEDDED_VOCAB;
                initVocabIndex();
            }

            const inputEl = document.getElementById('skosServerUrlInput');
            if (inputEl) inputEl.value = skosServerEndpoint;
            const fnameEl = document.getElementById('localFileNameDisplay');
            if (fnameEl) fnameEl.innerText = currentVocabFileName;

            updateSkosUiState();
            if (skosSourceMode === 'server') {
                testServerConnection(false); // passive background ping
            }
        }

        // Switch between 'local' and 'server'
        function switchSkosSource(mode, notify = true) {
            if (mode !== 'local' && mode !== 'server') return;
            skosSourceMode = mode;
            localStorage.setItem('skos_source_mode', mode);

            updateSkosUiState();

            if (mode === 'server') {
                if (notify) showToast(`🌐 SKOSMOS Server aktiv: ${skosServerEndpoint.split('/').slice(-1)[0]}`, 'info');
                testServerConnection(false);
            } else {
                if (notify) showToast(`📁 Lokale Vokabular-Datei aktiv (${ALL_VOCAB_ITEMS.length} Begriffe geladen)`, 'success');
            }

            // Re-render Vocab tab if active
            const vocabTab = document.getElementById('tabContentVocab');
            if (vocabTab && vocabTab.classList.contains('active')) {
                renderVocabExplorer(document.getElementById('vocabSearchInput').value || '');
            }
        }

        function updateSkosUiState() {
            const isServer = (skosSourceMode === 'server');

            // Header Switcher Buttons
            const btnLocal = document.getElementById('btnSkosLocal');
            const btnServer = document.getElementById('btnSkosServer');
            if (btnLocal && btnServer) {
                btnLocal.classList.toggle('active', !isServer);
                btnLocal.classList.toggle('active-local', !isServer);
                btnServer.classList.toggle('active', isServer);
                btnServer.classList.toggle('active-server', isServer);
            }

            // Subheader Bar Badge
            const dot = document.getElementById('skosStatusDot');
            const label = document.getElementById('skosStatusLabel');
            if (dot && label) {
                if (isServer) {
                    dot.style.background = (serverConnectionStatus === 'error') ? '#ef4444' : '#0284c7';
                    label.innerText = (serverConnectionStatus === 'error') ? '⚠️ SKOS: Server-Fehler' : '🌐 SKOS: SKOSMOS Server';
                } else {
                    dot.style.background = '#10b981';
                    label.innerText = `📁 SKOS: Lokale Datei (${ALL_VOCAB_ITEMS.length})`;
                }
            }

            // Vocab Tab Header
            const tabDot = document.getElementById('tabVocabSourceDot');
            const tabTitle = document.getElementById('tabVocabSourceTitle');
            const tabSub = document.getElementById('tabVocabSourceSub');
            if (tabDot && tabTitle && tabSub) {
                if (isServer) {
                    tabDot.style.background = (serverConnectionStatus === 'error') ? '#ef4444' : '#0284c7';
                    tabTitle.innerText = '🌐 SKOSMOS Server (Online)';
                    tabSub.innerText = `${skosServerEndpoint}`;
                } else {
                    tabDot.style.background = '#10b981';
                    tabTitle.innerText = '📁 Lokale Datei (Offline)';
                    tabSub.innerText = `${currentVocabFileName} (${ALL_VOCAB_ITEMS.length} Begriffe)`;
                }
            }

            // Radio inside Settings Modal
            const rLocal = document.getElementById('radioSkosLocal');
            const rServer = document.getElementById('radioSkosServer');
            if (rLocal && rServer) {
                rLocal.checked = !isServer;
                rServer.checked = isServer;
            }
            const cardLocal = document.getElementById('cardOptionLocal');
            const cardServer = document.getElementById('cardOptionServer');
            if (cardLocal && cardServer) {
                cardLocal.classList.toggle('selected', !isServer);
                cardServer.classList.toggle('selected', isServer);
            }
            const badgeLocal = document.getElementById('badgeLocalStatus');
            const badgeServer = document.getElementById('badgeServerStatus');
            if (badgeLocal && badgeServer) {
                badgeLocal.style.display = !isServer ? 'inline-block' : 'none';
                badgeServer.style.display = isServer ? 'inline-block' : 'none';
            }
        }

        // Modal Controls
        function openSkosSourceModal() {
            selectSkosSourceRadio(skosSourceMode);
            const inputEl = document.getElementById('skosServerUrlInput');
            if (inputEl) inputEl.value = skosServerEndpoint;
            const fnameEl = document.getElementById('localFileNameDisplay');
            if (fnameEl) fnameEl.innerText = currentVocabFileName;
            const countEl = document.getElementById('localConceptCountDisplay');
            if (countEl) countEl.innerText = ALL_VOCAB_ITEMS.length;

            document.getElementById('skosSourceModal').style.display = 'flex';
        }

        function closeSkosSourceModal() {
            document.getElementById('skosSourceModal').style.display = 'none';
        }

        function selectSkosSourceRadio(mode) {
            const isServer = (mode === 'server');
            const rLocal = document.getElementById('radioSkosLocal');
            const rServer = document.getElementById('radioSkosServer');
            if (rLocal && rServer) {
                rLocal.checked = !isServer;
                rServer.checked = isServer;
            }
            const cardLocal = document.getElementById('cardOptionLocal');
            const cardServer = document.getElementById('cardOptionServer');
            if (cardLocal && cardServer) {
                cardLocal.classList.toggle('selected', !isServer);
                cardServer.classList.toggle('selected', isServer);
            }
        }

        function confirmSkosSourceChange() {
            const rServer = document.getElementById('radioSkosServer');
            const newMode = (rServer && rServer.checked) ? 'server' : 'local';
            const urlInput = document.getElementById('skosServerUrlInput');
            if (urlInput && urlInput.value.trim()) {
                skosServerEndpoint = urlInput.value.trim().replace(/\/+$/, '');
                localStorage.setItem('skos_server_endpoint', skosServerEndpoint);
            }
            switchSkosSource(newMode, true);
            closeSkosSourceModal();
        }

        // Test Skosmos Connection
        async function testServerConnection(showFeedback = true) {
            const feedbackEl = document.getElementById('serverTestFeedback');
            const urlInput = document.getElementById('skosServerUrlInput');
            const endpoint = (urlInput && urlInput.value.trim()) ? urlInput.value.trim().replace(/\/+$/, '') : skosServerEndpoint;

            if (showFeedback && feedbackEl) {
                feedbackEl.style.display = 'block';
                feedbackEl.style.background = '#e0f2fe';
                feedbackEl.style.color = '#0369a1';
                feedbackEl.innerHTML = '⏳ Teste Verbindung zu SKOSMOS Server...';
            }

            const startTime = performance.now();
            try {
                const testUrl = `${endpoint}/search?query=mauer&maxhits=3`;
                const resp = await fetch(testUrl, { headers: { 'Accept': 'application/json' } });
                const elapsed = Math.round(performance.now() - startTime);

                if (resp.ok) {
                    serverConnectionStatus = 'online';
                    if (showFeedback && feedbackEl) {
                        feedbackEl.style.background = '#dcfce7';
                        feedbackEl.style.color = '#166534';
                        feedbackEl.innerHTML = `✅ Server erreichbar (${elapsed} ms)! REST-API antwortet einwandfrei.`;
                    }
                } else {
                    serverConnectionStatus = 'error';
                    if (showFeedback && feedbackEl) {
                        feedbackEl.style.background = '#fee2e2';
                        feedbackEl.style.color = '#991b1b';
                        feedbackEl.innerHTML = `⚠️ Server antwortet mit Status HTTP ${resp.status} (${resp.statusText}). Tipp: Nutzen Sie die lokale Datei.`;
                    }
                }
            } catch (err) {
                serverConnectionStatus = 'error';
                if (showFeedback && feedbackEl) {
                    feedbackEl.style.background = '#fee2e2';
                    feedbackEl.style.color = '#991b1b';
                    feedbackEl.innerHTML = `❌ Verbindung fehlgeschlagen: ${err.message}. Prüfen Sie URL oder CORS. Schalten Sie auf die lokale Datei um.`;
                }
            }
            updateSkosUiState();
        }

        // Reset to embedded default local vocabulary
        function resetToDefaultLocalVocab() {
            activeLocalVocab = EMBEDDED_VOCAB;
            currentVocabFileName = DEFAULT_HECTOR_LABEL;
            localStorage.removeItem('custom_local_vocab_data');
            localStorage.setItem('skos_local_file_name', currentVocabFileName);
            initVocabIndex();
            updateSkosUiState();
            showToast(`🔄 Standard-Vokabular wiederhergestellt (${ALL_VOCAB_ITEMS.length} Begriffe)`, 'info');
            const fnameEl = document.getElementById('localFileNameDisplay');
            if (fnameEl) fnameEl.innerText = currentVocabFileName;
        }

        // Local Vocab File Loader (.json or .ttl)
        function handleLocalVocabFileLoad(evt) {
            const file = evt.target.files[0];
            if (!file) return;

            const fname = file.name;
            const reader = new FileReader();

            reader.onload = (e) => {
                const content = e.target.result;
                try {
                    let parsedData = null;
                    if (fname.toLowerCase().endsWith('.json')) {
                        const parsed = JSON.parse(content);
                        if (parsed.Datierung || parsed.Befund || parsed.Fund) {
                            parsedData = parsed;
                        } else if (Array.isArray(parsed)) {
                            parsedData = { 'Datierung': [], 'Befund': [], 'Fund': [] };
                            for (let item of parsed) {
                                const cat = item.category || 'Fund';
                                if (!parsedData[cat]) parsedData[cat] = [];
                                parsedData[cat].push(item);
                            }
                        } else {
                            throw new Error('JSON enthält keine bekannten Kategorien (Datierung, Befund, Fund).');
                        }
                    } else if (fname.toLowerCase().endsWith('.ttl') || fname.toLowerCase().endsWith('.txt')) {
                        parsedData = parseTurtleVocab(content);
                    } else {
                        throw new Error('Nicht unterstütztes Format. Bitte .json oder .ttl wählen.');
                    }

                    activeLocalVocab = parsedData;
                    currentVocabFileName = fname;
                    localStorage.setItem('skos_local_file_name', fname);
                    try {
                        localStorage.setItem('custom_local_vocab_data', JSON.stringify(parsedData));
                    } catch(quotaErr) {
                        console.warn('Vocab too large for localStorage, kept in memory session.');
                    }

                    initVocabIndex();
                    switchSkosSource('local', false);
                    showToast(`✅ Vokabular aus ${fname} erfolgreich geladen (${ALL_VOCAB_ITEMS.length} Begriffe)!`, 'success');
                    
                    const fnameEl = document.getElementById('localFileNameDisplay');
                    if (fnameEl) fnameEl.innerText = currentVocabFileName;
                    const countEl = document.getElementById('localConceptCountDisplay');
                    if (countEl) countEl.innerText = ALL_VOCAB_ITEMS.length;
                } catch(err) {
                    alert(`Fehler beim Laden des Vokabulars: ${err.message}`);
                }
            };

            reader.readAsText(file, 'utf-8');
            evt.target.value = '';
        }

        // Client-side SKOS Turtle Parser for local .ttl files with broader hierarchy traversal
        function parseTurtleVocab(ttlText) {
            const concepts = [];
            const broaderMap = new Map();
            const conceptBlocks = ttlText.split(/(?=\n<[^\n>]+>\s+a\s+skos:Concept)/g);

            const ROOT_CATEGORIES = {
                'concept_4de8f3b0': 'Datierung',
                'concept_4c5049c7': 'Befund',
                'concept_e9dddde8': 'Fund'
            };

            for (const block of conceptBlocks) {
                if (!block.includes('skos:Concept')) continue;
                const uriM = block.match(/<([^>]+)>\s+a\s+skos:Concept/);
                if (!uriM) continue;
                const uri = uriM[1];

                const prefM = block.match(/skos:prefLabel\s+"([^"]+)"/);
                if (!prefM) continue;
                const term = prefM[1];

                const altMatches = [...block.matchAll(/skos:altLabel\s+"([^"]+)"/g)];
                const alt = altMatches.map(m => m[1]);

                const broaders = [];
                const broaderMatches = [...block.matchAll(/skos:broader\s+<([^>]+)>/g)];
                for (const bm of broaderMatches) {
                    broaders.push(bm[1]);
                }
                broaderMap.set(uri, broaders);

                concepts.push({ uri, term, alt, broaders });
            }

            // Category resolution by walking broader concepts up to root
            const catMemo = new Map();
            function resolveCategory(uri, visited = new Set()) {
                if (catMemo.has(uri)) return catMemo.get(uri);
                if (visited.has(uri)) return null;
                visited.add(uri);

                for (const [code, cat] of Object.entries(ROOT_CATEGORIES)) {
                    if (uri.includes(code)) {
                        catMemo.set(uri, cat);
                        return cat;
                    }
                }

                const broaders = broaderMap.get(uri) || [];
                for (const bUri of broaders) {
                    const cat = resolveCategory(bUri, visited);
                    if (cat) {
                        catMemo.set(uri, cat);
                        return cat;
                    }
                }
                return null;
            }

            const data = { 'Datierung': [], 'Befund': [], 'Fund': [] };
            for (const c of concepts) {
                let category = resolveCategory(c.uri);
                if (!category) {
                    const tLow = c.term.toLowerCase();
                    if (ALL_SKOS_CAT_MAP[tLow]) {
                        category = ALL_SKOS_CAT_MAP[tLow];
                    } else if (/zeit|alter|jahrhundert|\bjh\b|epoche|kaiserzeit|latène|hallstatt|neolith|bronzezeit|eisenzeit|frühgeschichte/i.test(tLow)) {
                        category = 'Datierung';
                    } else if (/grube|mauer|graben|befund|anlage|bau|ofen|kanal|straße|haus|keller|spuren|platz|friedhof|siedlung|turm|tor|lager|kastell/i.test(tLow)) {
                        category = 'Befund';
                    } else {
                        category = 'Fund';
                    }
                }

                data[category].push({
                    term: c.term,
                    alt: c.alt,
                    category: category,
                    uri: c.uri
                });
            }

            return data;
        }

        // Live Search Query against SKOSMOS REST API
        async function querySkosmosServer(query, maxhits = 15) {
            if (!query || !query.trim()) return [];
            const cleanQ = query.trim();
            const url = `${skosServerEndpoint}/search?query=${encodeURIComponent(cleanQ)}*&lang=de&maxhits=${maxhits}`;
            
            try {
                const resp = await fetch(url, { headers: { 'Accept': 'application/json' } });
                if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
                const data = await resp.json();
                const list = data.results || [];

                return list.map(item => {
                    const term = item.prefLabel || cleanQ;
                    const uri = item.uri || '';
                    let cat = 'Fund';
                    const termLow = term.toLowerCase();

                    if (ALL_SKOS_CAT_MAP[termLow]) {
                        cat = ALL_SKOS_CAT_MAP[termLow];
                    } else if (uri.includes('Datierung') || uri.includes('concept_4de8f3b0') || /\b\d+\.?\s*jh/i.test(term)) {
                        cat = 'Datierung';
                    } else if (uri.includes('Befund') || uri.includes('concept_4c5049c7') || /grube|mauer|grab|brunnen|fundament|graben|straße|ofen|kanal/i.test(term)) {
                        cat = 'Befund';
                    } else {
                        for (let v of ALL_VOCAB_ITEMS) {
                            if (v.termLower === termLow) {
                                cat = v.category;
                                break;
                            }
                        }
                    }

                    return {
                        term: term,
                        displayLabel: term,
                        alt: item.altLabel ? [item.altLabel] : [],
                        category: cat,
                        uri: uri,
                        score: item.prefLabel && item.prefLabel.toLowerCase() === cleanQ.toLowerCase() ? 100 : 92,
                        reason: 'SKOSMOS Server-Treffer',
                        isServer: true
                    };
                });
            } catch (err) {
                console.warn('SKOSMOS query error:', err);
                throw err;
            }
        }

