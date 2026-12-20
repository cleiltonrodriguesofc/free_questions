# FreeQuestions

Plataforma de estudo para concursos: banco filtrável, treino com correção imediata, simulados, revisão espaçada e painel de desempenho.

## Rodar localmente

1. Crie um ambiente virtual com Python 3.12 e rode `pip install -r requirements.txt`.
2. Copie `.env.example` para `.env` se quiser personalizar. Sem configuração, o app usa SQLite local. Use uma base já populada ou os materiais que tens autorização para importar. Evite rodar scripts de importação contra a base publicada durante os testes.
3. Rode `uvicorn main:app --reload` e abra `http://127.0.0.1:8000/`.
4. Rode `python -m pytest -q tests`. Use esse caminho: os scripts `test_*.py` soltos na raiz são utilitários manuais antigos, não testes automatizados isolados.

## Como ler o painel

- A contagem considera respostas registradas no banco de questões e em simulados concluídos. Questões deixadas em branco não contam como respostas no painel, mas continuam no denominador da nota do simulado.
- Respostas avulsas do banco só passam a contar a partir desta versão. Respostas históricas de simulados concluídos continuam no painel.
- O indicador diário usa `STUDY_TIMEZONE` (padrão: `America/Rio_Branco`). A meta é configurável por conta.
- O simulado geral distribui até 100 questões pelo acervo disponível. Ele não reproduz a matriz de um edital específico.

## Publicação

A inicialização cria as novas tabelas de forma aditiva, sem excluir as tabelas existentes. Para produção, configure `DATABASE_URL` e um `JWT_SECRET` próprio. Use `GET /health` para conferir a conexão com o banco.
