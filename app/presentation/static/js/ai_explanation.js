// Independent of grading: never modifies the selected answer or score.
window.showAIExplanation = function (anchor, questionId, payload = {}) {
    if (!anchor || anchor.parentElement.querySelector('.fq-ai-explanation')) return;
    const panel = document.createElement('section');
    panel.className = 'answer-explanation fq-ai-explanation';
    panel.style.marginTop = '1rem';
    const title = document.createElement('strong');
    title.textContent = 'Explicação complementar por IA';
    const note = document.createElement('p');
    note.textContent = 'Pode conter erros. Não altera o gabarito; analisa apenas o texto disponível.';
    note.style.fontSize = '0.85rem';
    const message = document.createElement('div');
    message.setAttribute('role', 'status');
    message.style.whiteSpace = 'pre-wrap';
    const retry = document.createElement('button');
    retry.type = 'button';
    retry.className = 'btn btn-secondary';
    retry.textContent = 'Tentar novamente';
    retry.style.display = 'none';
    retry.style.marginTop = '0.75rem';
    panel.append(title, note, message, retry);
    anchor.after(panel);

    async function load() {
        retry.style.display = 'none';
        retry.disabled = true;
        message.textContent = 'Gerando explicação…';
        try {
            const response = await fetch('/questions/api/questions/' + encodeURIComponent(questionId) + '/explanation', {
                method: 'POST',
                credentials: 'same-origin',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(payload)
            });
            const data = await response.json();
            if (!response.ok || !data.explanation) {
                message.textContent = typeof data.detail === 'string' ? data.detail : 'Explicação indisponível no momento.';
                retry.style.display = [409, 429, 503].includes(response.status) ? 'inline-flex' : 'none';
                return;
            }
            message.textContent = data.explanation;
        } catch {
            message.textContent = 'Não foi possível carregar a explicação. Podes continuar estudando.';
            retry.style.display = 'inline-flex';
        } finally {
            retry.disabled = false;
        }
    }
    retry.addEventListener('click', load);
    void load();
};

window.offerAIExplanation = function (anchor, questionId, isCorrect, payload = {}) {
    if (!anchor || anchor.parentElement.querySelector('.fq-ai-explanation, .fq-ai-request')) return;
    if (isCorrect === false) {
        window.showAIExplanation(anchor, questionId, payload);
        return;
    }
    if (isCorrect !== true) return;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-secondary fq-ai-request';
    button.style.marginTop = '0.75rem';
    button.textContent = 'Pedir explicação à IA';
    button.addEventListener('click', () => {
        button.remove();
        window.showAIExplanation(anchor, questionId, {...payload, requested: true});
    }, {once: true});
    anchor.after(button);
};
