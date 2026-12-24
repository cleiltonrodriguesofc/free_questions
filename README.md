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

## Recuperar o PostgreSQL

Se aparecer "tenant/user ... not found", confira a organização, o estado do projeto
e a URL do Session pooler no painel Supabase em Connect. Use host, região,
porta e usuário do mesmo projeto. Atualize DATABASE_URL no ambiente do serviço,
sem registrar segredos no Git. Preserve JWT_SECRET. Reinicie e confira /health.

Para trocar de instância, suspenda escritas, faça backup da base antiga e restaure
o esquema da aplicação com dados e sequências em um destino vazio de teste.
Confira contagens de usuários, questões, alternativas, tentativas e revisões,
login e histórico antes de mudar DATABASE_URL. Mantenha o original para reversão.
Uma inicialização vazia só cria tabelas. Não remova DATABASE_URL em produção.

## TI bancária

Execute no ambiente configurado para a base desejada. A simulação requer tabelas
existentes e reverte as inserções ao terminar. Sequências PostgreSQL podem avançar.

```sh
python import_bank_it.py ti_bancaria.json
python import_bank_it.py ti_bancaria.json --apply
```

A carga explícita cria as tabelas ausentes. Os atalhos aparecem em /questions/
após importar. O arquivo inicial contém exercícios autorais para treino comum
de TI, sem atribuição a editais ou bancas. Para importar provas autorizadas,
use outro JSON com a mesma estrutura, kind igual a "prova", year inteiro e
reference com banca, cargo, caderno e número da questão. Revise o gabarito
antes da carga. A ferramenta lê arquivos locais, sem baixar provas.
