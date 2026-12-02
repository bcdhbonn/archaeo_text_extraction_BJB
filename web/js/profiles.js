        // =====================================================================
        // DECLARATIVE EXTRACTION PROFILES (Loaded from profiles/*.json + Custom)
        // =====================================================================

        const EMBEDDED_PROFILES = __PROFILES_JSON__;

        function loadCustomProfiles() {
            try {
                return JSON.parse(localStorage.getItem('archaeo_custom_profiles') || '{}');
            } catch (e) {
                return {};
            }
        }

        function getAllExtractionProfiles() {
            return { ...EMBEDDED_PROFILES, ...loadCustomProfiles() };
        }

        let currentExtractionProfile = localStorage.getItem('archaeo_extraction_profile') || 'bjb';
        if (!getAllExtractionProfiles()[currentExtractionProfile]) {
            currentExtractionProfile = 'bjb';
        }

        function refreshProfileDropdown() {
            const sel = document.getElementById('profileSelect');
            if (!sel) return;
            const all = getAllExtractionProfiles();
            sel.innerHTML = Object.values(all)
                .map(p => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.label || p.id)}</option>`)
                .join('') + `<option value="__manage__">➕ Profil importieren / verwalten...</option>`;
            sel.value = currentExtractionProfile;
        }

        function setExtractionProfile(profileId, silent = false) {
            if (profileId === '__manage__') {
                refreshProfileDropdown();
                openProfileManagerModal();
                return;
            }
            const all = getAllExtractionProfiles();
            const prof = all[profileId] || all.bjb;
            if (!prof) return;
            currentExtractionProfile = prof.id;
            localStorage.setItem('archaeo_extraction_profile', prof.id);

            const sel = document.getElementById('profileSelect');
            if (sel && sel.value !== prof.id) sel.value = prof.id;

            const tag = document.getElementById('headerProfileTag');
            if (tag) tag.innerText = prof.tagText || prof.shortLabel || prof.id.toUpperCase();

            const cols = prof.columns || {};
            const colMap = {
                thColPage: cols.page || 'Seite',
                thColOrt: cols.ort || 'Ort / Kreis',
                thColMassnahme: cols.massnahme || 'Maßnahme',
                thColDatierung: cols.datierung || 'Datierung',
                thColBefund: cols.befund || 'Befund',
                thColFund: cols.fund || 'Fund'
            };
            Object.entries(colMap).forEach(([id, text]) => {
                const el = document.getElementById(id);
                if (el) el.innerText = text;
            });

            const searchEl = document.getElementById('tableSearchInput');
            if (searchEl && prof.searchPlaceholder) searchEl.placeholder = prof.searchPlaceholder;

            const addBtn = document.getElementById('btnAddMeasureRow');
            if (addBtn && prof.addButtonLabel) addBtn.innerText = prof.addButtonLabel;

            if (!silent && typeof showToast === 'function') {
                showToast(`Profil gewechselt: ${prof.label || prof.id}`, 'info');
            }
            if (typeof renderGisMarkers === 'function' && leafletMapInstance) {
                renderGisMarkers();
            }
        }

        function getActiveProfileConfig() {
            const all = getAllExtractionProfiles();
            return all[currentExtractionProfile] || all.bjb;
        }

        function buildProfileSystemPrompt() {
            const prof = getActiveProfileConfig();
            if (prof && prof.systemPrompt) {
                let prompt = prof.systemPrompt;
                if (Array.isArray(prof.fewShotExamples) && prof.fewShotExamples.length > 0) {
                    prompt += `\n\nVERIFIZIERTE BEISPIELE (ACTIVE LEARNING):\n${JSON.stringify(prof.fewShotExamples.slice(-5))}`;
                }
                if (prof.id === 'bjb' && typeof activeLocalVocab !== 'undefined') {
                    const dTerms = (activeLocalVocab.Datierung || []).map(i => i.term).slice(0, 70).join(', ');
                    const bTerms = (activeLocalVocab.Befund || []).map(i => i.term).slice(0, 90).join(', ');
                    const fTerms = (activeLocalVocab.Fund || []).map(i => i.term).slice(0, 110).join(', ');
                    prompt += `\n\nOFFIZIELLES SKOS-VOKABULAR:\n- DATIERUNG: ${dTerms}\n- BEFUND: ${bTerms}\n- FUND: ${fTerms}`;
                }
                return prompt;
            }
            return '';
        }

        // --- Profile Manager Modal (Import / Export / Create custom JSON profiles) ---
        function openProfileManagerModal() {
            const modal = document.getElementById('profileManagerModal');
            if (!modal) return;
            const prof = getActiveProfileConfig();
            const editor = document.getElementById('profileJsonEditor');
            if (editor) editor.value = JSON.stringify(prof, null, 2);
            modal.classList.add('open');
        }

        function closeProfileManagerModal() {
            const modal = document.getElementById('profileManagerModal');
            if (modal) modal.classList.remove('open');
        }

        function saveCustomProfileFromModal() {
            const editor = document.getElementById('profileJsonEditor');
            if (!editor) return;
            try {
                const parsed = JSON.parse(editor.value);
                if (!parsed.id || !/^[a-z0-9_-]+$/i.test(parsed.id)) {
                    throw new Error("Bitte eine gültige 'id' angeben (z. B. 'germania' oder 'fmrd').");
                }
                parsed.id = parsed.id.toLowerCase();
                const custom = loadCustomProfiles();
                custom[parsed.id] = parsed;
                localStorage.setItem('archaeo_custom_profiles', JSON.stringify(custom));
                refreshProfileDropdown();
                setExtractionProfile(parsed.id);
                closeProfileManagerModal();
                showToast(`✅ Profil «${parsed.label || parsed.id}» gespeichert & aktiviert!`, 'success');
            } catch (err) {
                alert(`Ungültiges Profil-JSON: ${err.message}`);
            }
        }

        function exportActiveProfileJson() {
            const prof = getActiveProfileConfig();
            const blob = new Blob([JSON.stringify(prof, null, 2)], { type: 'application/json;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `profile_${prof.id}.json`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
        }

        function handleProfileFileImport(evt) {
            const file = evt.target.files?.[0];
            if (!file) return;
            const reader = new FileReader();
            reader.onload = (e) => {
                const editor = document.getElementById('profileJsonEditor');
                if (editor) editor.value = e.target.result;
                showToast(`📂 Profil-JSON «${file.name}» geladen – zum Aktivieren auf Speichern klicken.`, 'info');
            };
            reader.readAsText(file);
            evt.target.value = '';
        }

        document.addEventListener('DOMContentLoaded', () => {
            refreshProfileDropdown();
            setExtractionProfile(currentExtractionProfile, true);
        });
