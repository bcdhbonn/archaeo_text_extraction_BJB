        // =====================================================================
        // MULTI-LLM MANAGEMENT (Gemini 2.5 Flash vs Claude 3.5 Sonnet)
        // =====================================================================

        let currentLlmProvider = localStorage.getItem('llm_provider') || 'gemini'; // 'gemini' | 'claude'
        const _storedGeminiModel = localStorage.getItem('llm_gemini_model');
        let currentGeminiModel = (!_storedGeminiModel || _storedGeminiModel === 'gemini-3.8-flash' || _storedGeminiModel === 'gemini-1.5-flash') ? 'gemini-2.5-flash' : _storedGeminiModel;
        let currentClaudeModel = localStorage.getItem('llm_claude_model') || 'claude-3-5-sonnet-20241022';
        let geminiApiKey = localStorage.getItem('llm_gemini_key') || (typeof INJECTED_DEFAULT_GEMINI_KEY !== 'undefined' && INJECTED_DEFAULT_GEMINI_KEY ? INJECTED_DEFAULT_GEMINI_KEY : '');
        let claudeApiKey = localStorage.getItem('llm_claude_key') || (typeof INJECTED_DEFAULT_CLAUDE_KEY !== 'undefined' && INJECTED_DEFAULT_CLAUDE_KEY ? INJECTED_DEFAULT_CLAUDE_KEY : '');

        function initLlmSettings() {
            currentLlmProvider = localStorage.getItem('llm_provider') || 'gemini';
            const savedGemini = localStorage.getItem('llm_gemini_model');
            currentGeminiModel = (!savedGemini || savedGemini === 'gemini-3.8-flash' || savedGemini === 'gemini-1.5-flash') ? 'gemini-2.5-flash' : savedGemini;
            if (savedGemini === 'gemini-3.8-flash' || savedGemini === 'gemini-1.5-flash') {
                localStorage.setItem('llm_gemini_model', 'gemini-2.5-flash');
            }
            currentClaudeModel = localStorage.getItem('llm_claude_model') || 'claude-3-5-sonnet-20241022';

            if (!localStorage.getItem('llm_gemini_key') && typeof INJECTED_DEFAULT_GEMINI_KEY !== 'undefined' && INJECTED_DEFAULT_GEMINI_KEY) {
                geminiApiKey = INJECTED_DEFAULT_GEMINI_KEY;
            } else {
                geminiApiKey = localStorage.getItem('llm_gemini_key') || '';
            }

            if (!localStorage.getItem('llm_claude_key') && typeof INJECTED_DEFAULT_CLAUDE_KEY !== 'undefined' && INJECTED_DEFAULT_CLAUDE_KEY) {
                claudeApiKey = INJECTED_DEFAULT_CLAUDE_KEY;
            } else {
                claudeApiKey = localStorage.getItem('llm_claude_key') || '';
            }

            updateLlmUiState();
        }

        function updateLlmUiState() {
            const isClaude = (currentLlmProvider === 'claude');
            
            // Subheader Badge
            const badgeLabel = document.getElementById('llmModelLabel');
            const badgeDot = document.getElementById('llmModelDot');
            if (badgeLabel && badgeDot) {
                if (isClaude) {
                    badgeDot.style.background = '#d97706';
                    badgeLabel.innerText = `🤖 KI: Claude 3.5 Sonnet`;
                } else {
                    badgeDot.style.background = '#0284c7';
                    badgeLabel.innerText = `🤖 KI: ${currentGeminiModel}`;
                }
            }

            // PDF Modal model label
            const pdfModelLabel = document.getElementById('pdfActiveModelNameDisplay');
            if (pdfModelLabel) {
                pdfModelLabel.innerText = isClaude ? `Claude 3.5 Sonnet` : currentGeminiModel;
            }

            // Modal Radio and Cards
            const rGemini = document.getElementById('radioProviderGemini');
            const rClaude = document.getElementById('radioProviderClaude');
            if (rGemini && rClaude) {
                rGemini.checked = !isClaude;
                rClaude.checked = isClaude;
            }
            const cardGem = document.getElementById('cardProviderGemini');
            const cardClaud = document.getElementById('cardProviderClaude');
            if (cardGem && cardClaud) {
                cardGem.classList.toggle('selected', !isClaude);
                cardClaud.classList.toggle('selected', isClaude);
            }

            const boxGem = document.getElementById('geminiSettingsBox');
            const boxClaud = document.getElementById('claudeSettingsBox');
            if (boxGem && boxClaud) {
                boxGem.style.display = !isClaude ? 'block' : 'none';
                boxClaud.style.display = isClaude ? 'block' : 'none';
            }

            // Status badges in settings modal
            const gemBadge = document.getElementById('geminiKeyStatusBadge');
            if (gemBadge) {
                gemBadge.innerText = geminiApiKey ? 'Geprüft' : 'Fehlt';
                gemBadge.style.background = geminiApiKey ? '#dcfce7' : '#fee2e2';
                gemBadge.style.color = geminiApiKey ? '#166534' : '#991b1b';
            }
            const claudBadge = document.getElementById('claudeKeyStatusBadge');
            if (claudBadge) {
                claudBadge.innerText = claudeApiKey ? 'Geprüft' : 'Fehlt';
                claudBadge.style.background = claudeApiKey ? '#dcfce7' : '#fee2e2';
                claudBadge.style.color = claudeApiKey ? '#166534' : '#991b1b';
            }
        }

        function openLlmSettingsModal() {
            selectLlmProvider(currentLlmProvider);
            
            const selGem = document.getElementById('selGeminiModel');
            if (selGem) selGem.value = currentGeminiModel;
            const inputGem = document.getElementById('inputGeminiApiKey');
            if (inputGem) inputGem.value = geminiApiKey;

            const selClaud = document.getElementById('selClaudeModel');
            if (selClaud) selClaud.value = currentClaudeModel;
            const inputClaud = document.getElementById('inputClaudeApiKey');
            if (inputClaud) inputClaud.value = claudeApiKey;

            updateLlmUiState();
            document.getElementById('llmSettingsModal').style.display = 'flex';
        }

        function closeLlmSettingsModal() {
            document.getElementById('llmSettingsModal').style.display = 'none';
        }

        function selectLlmProvider(provider) {
            currentLlmProvider = provider;
            const rGem = document.getElementById('radioProviderGemini');
            const rClaud = document.getElementById('radioProviderClaude');
            if (rGem && rClaud) {
                rGem.checked = (provider === 'gemini');
                rClaud.checked = (provider === 'claude');
            }
            const cardGem = document.getElementById('cardProviderGemini');
            const cardClaud = document.getElementById('cardProviderClaude');
            if (cardGem && cardClaud) {
                cardGem.classList.toggle('selected', provider === 'gemini');
                cardClaud.classList.toggle('selected', provider === 'claude');
            }
            const boxGem = document.getElementById('geminiSettingsBox');
            const boxClaud = document.getElementById('claudeSettingsBox');
            if (boxGem && boxClaud) {
                boxGem.style.display = (provider === 'gemini') ? 'block' : 'none';
                boxClaud.style.display = (provider === 'claude') ? 'block' : 'none';
            }
        }

        function saveLlmSettings() {
            const rClaude = document.getElementById('radioProviderClaude');
            currentLlmProvider = (rClaude && rClaude.checked) ? 'claude' : 'gemini';
            localStorage.setItem('llm_provider', currentLlmProvider);

            const selGem = document.getElementById('selGeminiModel');
            if (selGem) {
                currentGeminiModel = selGem.value;
                localStorage.setItem('llm_gemini_model', currentGeminiModel);
            }
            const inputGem = document.getElementById('inputGeminiApiKey');
            if (inputGem) {
                geminiApiKey = inputGem.value.trim();
                localStorage.setItem('llm_gemini_key', geminiApiKey);
            }

            const selClaud = document.getElementById('selClaudeModel');
            if (selClaud) {
                currentClaudeModel = selClaud.value;
                localStorage.setItem('llm_claude_model', currentClaudeModel);
            }
            const inputClaud = document.getElementById('inputClaudeApiKey');
            if (inputClaud) {
                claudeApiKey = inputClaud.value.trim();
                localStorage.setItem('llm_claude_key', claudeApiKey);
            }

            updateLlmUiState();
            closeLlmSettingsModal();
            showToast(`💾 KI-Einstellungen gespeichert (${currentLlmProvider === 'claude' ? 'Claude' : currentGeminiModel})`, 'success');
        }

        function togglePasswordVisibility(inputId) {
            const el = document.getElementById(inputId);
            if (!el) return;
            el.type = (el.type === 'password') ? 'text' : 'password';
        }

        async function testGeminiApiKey() {
            const input = document.getElementById('inputGeminiApiKey');
            const key = input ? input.value.trim() : geminiApiKey;
            const feedback = document.getElementById('geminiTestFeedback');
            if (!key) {
                if (feedback) {
                    feedback.style.display = 'block';
                    feedback.style.color = '#991b1b';
                    feedback.innerText = 'Bitte zuerst einen Gemini API-Key eingeben.';
                }
                return;
            }
            if (feedback) {
                feedback.style.display = 'block';
                feedback.style.color = '#0284c7';
                feedback.innerText = '⏳ Teste Gemini API-Key...';
            }

            try {
                const model = document.getElementById('selGeminiModel')?.value || currentGeminiModel;
                const testUrl = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${key}`;
                const resp = await fetch(testUrl, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        contents: [{ parts: [{ text: "Antworte kurz mit OK" }] }]
                    })
                });
                if (resp.ok) {
                    feedback.style.color = '#166534';
                    feedback.innerText = '✅ Gemini API-Key ist gültig und aktiv!';
                    geminiApiKey = key;
                    localStorage.setItem('llm_gemini_key', key);
                    updateLlmUiState();
                } else {
                    const errData = await resp.json().catch(() => ({}));
                    feedback.style.color = '#991b1b';
                    feedback.innerText = `❌ Fehler HTTP ${resp.status}: ${errData.error?.message || resp.statusText}`;
                }
            } catch(e) {
                feedback.style.color = '#991b1b';
                feedback.innerText = `❌ Netzwerkfehler: ${e.message}`;
            }
        }

        async function testClaudeApiKey() {
            const input = document.getElementById('inputClaudeApiKey');
            const key = input ? input.value.trim() : claudeApiKey;
            const feedback = document.getElementById('claudeTestFeedback');
            if (!key) {
                if (feedback) {
                    feedback.style.display = 'block';
                    feedback.style.color = '#991b1b';
                    feedback.innerText = 'Bitte zuerst einen Claude API-Key eingeben.';
                }
                return;
            }
            if (feedback) {
                feedback.style.display = 'block';
                feedback.style.color = '#0284c7';
                feedback.innerText = '⏳ Teste Anthropic Claude API-Key...';
            }

            try {
                const model = document.getElementById('selClaudeModel')?.value || currentClaudeModel;
                const testUrl = `https://api.anthropic.com/v1/messages`;
                const resp = await fetch(testUrl, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'x-api-key': key,
                        'anthropic-version': '2023-06-01',
                        'anthropic-dangerous-direct-browser-access': 'true'
                    },
                    body: JSON.stringify({
                        model: model,
                        max_tokens: 10,
                        messages: [{ role: 'user', content: 'Antworte kurz mit OK' }]
                    })
                });
                if (resp.ok) {
                    feedback.style.color = '#166534';
                    feedback.innerText = '✅ Anthropic Claude API-Key ist gültig und aktiv!';
                    claudeApiKey = key;
                    localStorage.setItem('llm_claude_key', key);
                    updateLlmUiState();
                } else {
                    const errData = await resp.json().catch(() => ({}));
                    feedback.style.color = '#991b1b';
                    feedback.innerText = `❌ Fehler HTTP ${resp.status}: ${errData.error?.message || resp.statusText}`;
                }
            } catch(e) {
                feedback.style.color = '#991b1b';
                feedback.innerText = `❌ Netzwerkfehler: ${e.message}`;
            }
        }

