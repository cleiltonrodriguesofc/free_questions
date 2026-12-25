(() => {
  function attach(container, token, auto) {
    if (!token) return;
    const section = document.createElement('section');
    section.className = 'fq-ai';
    const heading = document.createElement('strong');
    heading.textContent = 'Entenda o erro · IA';
    const note = document.createElement('small');
    note.textContent = 'A IA pode errar. O gabarito e a nota permanecem os mesmos.';
    const message = document.createElement('div');
    message.setAttribute('role', 'status');
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-ghost';
    button.textContent = 'Explicar com IA';
    section.append(heading, message, button, note);
    container.append(section);
    async function load() {
      if (button.disabled) return;
      button.disabled = true;
      message.textContent = 'Preparando a explicação…';
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 35000);
      try {
        const response = await fetch('/questions/api/explain', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({token}), signal: controller.signal
        });
        const data = await response.json();
        if (!response.ok || !data.text) {
          if (typeof data.detail === 'string') {
            message.textContent = data.detail;
          } else {
            throw new Error();
          }
          if ([401, 403, 422, 429].includes(response.status)) button.remove();
          return;
        }
        message.textContent = data.text;
        button.remove();
      } catch {
        message.textContent = 'Não foi possível carregar a explicação. A correção continua disponível.';
      } finally {
        clearTimeout(timer);
        button.textContent = 'Tentar novamente';
        button.disabled = false;
      }
    }
    button.addEventListener('click', load);
    if (auto) load();
  }
  window.explainMistake = (container, token) => attach(container, token, true);
  document.querySelectorAll('[data-ai-ticket]').forEach(el => attach(el, el.dataset.aiTicket, false));
})();
