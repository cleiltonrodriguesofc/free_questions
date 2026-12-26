let topicsRequest;
async function loadTopics(subjectId) {
    const topicSelect = document.getElementById('topic');
    const status = document.getElementById('topic-status');
    topicsRequest?.abort();
    const controller = new AbortController();
    topicsRequest = controller;
    topicSelect.replaceChildren(new Option('Todos os conteúdos', ''));
    topicSelect.disabled = true;
    status.textContent = 'Carregando tópicos…';
    try {
        const endpoint = subjectId
            ? `/questions/api/subjects/${encodeURIComponent(subjectId)}/topics`
            : '/questions/api/topics';
        const params = new URLSearchParams(new FormData(topicSelect.form));
        for (const field of ['subject_id', 'topic', 'source']) params.delete(field);
        const res = await fetch(endpoint + '?' + params, { signal: controller.signal });
        if (!res.ok) throw new Error('Não foi possível carregar os tópicos.');
        const { topics } = await res.json();
        if (controller.signal.aborted) return;
        topicSelect.append(...topics.map(topic => new Option(topic, topic)));
        status.textContent = '';
    } catch (error) {
        if (!controller.signal.aborted) {
            status.textContent = 'Não foi possível carregar os tópicos. Toque em Filtrar para atualizar.';
        }
    } finally {
        if (!controller.signal.aborted) topicSelect.disabled = false;
    }
}

const selectedAnswers = {};
const inFlight = new Set();
const answered = new Set();

function selectOption(questionId, label) {
    if (inFlight.has(questionId) || answered.has(questionId)) return;
    // Remove selection visual dos outros
    document.querySelectorAll(`#opts-${questionId} .option-label`).forEach(el => {
        el.classList.remove('selected');
    });
    
    // Adiciona seleção no escolhido
    const lbl = document.getElementById(`lbl-${questionId}-${label}`);
    if (lbl) {
        lbl.classList.add('selected');
    }
    
    // Check radio
    const radio = document.getElementById(`radio-${questionId}-${label}`);
    if (radio) radio.checked = true;
    
    selectedAnswers[questionId] = label;
    
    // Enable submit button
    const btn = document.getElementById(`btn-submit-${questionId}`);
    if (btn) btn.disabled = false;
}

function submitAnswer(questionId) {
    const label = selectedAnswers[questionId];
    if (!label || inFlight.has(questionId) || answered.has(questionId)) return;
    inFlight.add(questionId);
    
    const btn = document.getElementById(`btn-submit-${questionId}`);
    btn.disabled = true;
    btn.innerHTML = 'Enviando...';
    
    fetch(`/questions/api/questions/${questionId}/check`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ selected_label: label })
    })
    .then(async res => {
        const data = await res.json();
        if (!res.ok) {
            throw new Error(res.status === 401 ? 'Sessão expirada. Entra novamente para responder.' :
                (typeof data.detail === 'string' ? data.detail : 'Não foi possível enviar a resposta.'));
        }
        return data;
    })
    .then(data => {
        answered.add(questionId);
        const more = document.getElementById('next-round');
        if (more) {
            const target = new URL(more.href);
            target.searchParams.delete('page');
            more.href = target.href;
            more.textContent = 'Continuar treino →';
        }
        btn.style.display = 'none';
        const card = document.getElementById('qcard-' + questionId);
        const next = document.createElement('button');
        next.className = 'btn btn-secondary';
        next.type = 'button';
        next.style.marginTop = '1rem';
        next.textContent = 'Continuar treino →';
        next.onclick = () => {
            const pending = [...card.parentElement.querySelectorAll('[id^="qcard-"]')]
                .find(el => !answered.has(Number(el.id.slice(6))));
            if (!pending) {
                const url = new URL(location.href);
                url.searchParams.delete('page');
                location.assign(url);
                return;
            }
            card.parentElement.append(card);
            next.remove();
            pending.scrollIntoView({block: 'center'});
        };
        card.append(next);
        document.querySelectorAll(`#opts-${questionId} input`).forEach(input => input.disabled = true);
        
        // Disable all options
        document.querySelectorAll(`#opts-${questionId} .option-label`).forEach(el => {
            el.style.pointerEvents = 'none';
            el.style.cursor = 'default';
        });
        
        // Highlight correct option
        if (data.correct_label) {
            const correctEl = document.getElementById(`lbl-${questionId}-${data.correct_label}`);
            if (correctEl) {
                correctEl.style.background = 'hsla(142,70%,45%,0.15)';
                correctEl.style.borderColor = 'hsla(142,70%,45%,0.5)';
                correctEl.style.color = 'var(--brand-success)';
            }
        }
        
        const selectedEl = document.getElementById(`lbl-${questionId}-${label}`);
        const badge = document.getElementById(`feedback-${questionId}`);
        badge.style.display = 'inline-flex';
        
        if (data.is_correct) {
            badge.textContent = '✅ Acertaste! Foi para o fim da fila.';
            badge.style.background = 'hsla(142,70%,45%,0.15)';
            badge.style.color = 'var(--brand-success)';
            badge.style.border = '1px solid hsla(142,70%,45%,0.3)';
        } else {
            if (selectedEl) {
                selectedEl.style.background = 'hsla(0,70%,55%,0.12)';
                selectedEl.style.borderColor = 'hsla(0,70%,55%,0.4)';
                selectedEl.style.color = 'var(--brand-danger)';
            }
            badge.textContent = '❌ Incorreta. Volta após 20 outras respostas.';
            badge.style.background = 'hsla(0,70%,55%,0.12)';
            badge.style.color = 'var(--brand-danger)';
            badge.style.border = '1px solid hsla(0,70%,55%,0.3)';
        }
        
        if (data.explanation) {
            const exp = document.getElementById(`explanation-${questionId}`);
            exp.style.display = 'block';
            exp.querySelector('.exp-text').textContent = data.explanation;
        }
        window.offerAIExplanation?.(document.getElementById(`explanation-${questionId}`), questionId, data.is_correct);
    })
    .catch(err => {
        console.error(err);
        btn.disabled = false;
        btn.innerHTML = 'Responder';
        const feedback = document.getElementById(`feedback-${questionId}`);
        feedback.style.display = 'inline-flex';
        feedback.textContent = err.message;
    })
    .finally(() => inFlight.delete(questionId));
}

