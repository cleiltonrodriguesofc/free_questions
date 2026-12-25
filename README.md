# FreeQuestions

Plataforma de estudo para concursos: banco filtrável, treino com correção imediata, simulados, revisão espaçada e painel de desempenho.

## Modo concurso

Em Questões, escolha Desenvolvimento ou Infraestrutura e Segurança. A referência é o [edital BNB 2022, seção 14.2](https://cdn.cebraspe.org.br/concursos/BANCO_DO_NORDESTE_22/arquivos/ED_1_2022_BNB_ABERTURA.PDF#page=27). A triagem por matéria e tópico é aproximada. As regras estão em `app/core/application/use_cases/contest.py`.

- Escolaridade usa o cabeçalho e a identificação do BNB 2022. Questões sem evidência ficam em “Sem identificação”.
- Dificuldade considera a primeira resposta de cada conta. Com cinco ou mais contas, os cortes de acerto são 50% para média e 80% para fácil. Abaixo de 50% a questão é difícil. Os filtros são independentes.
- A seleção se aplica ao banco de questões. O simulado geral continua abrangendo o acervo inteiro.

## Contas

O cadastro em `/register` é aberto e não envia confirmação de e-mail. Qualquer conta pode consultar os recortes e as questões. Use apenas materiais que possam ser compartilhados com esse público. O e-mail ocupa o identificador existente de até 80 caracteres e o nome é salvo em `study_profiles`. Usuários antigos continuam com o mesmo identificador.

No Render, configure `JWT_SECRET` aleatório com pelo menos 32 caracteres antes de publicar. A aplicação lê `DATABASE_URL`. A variável `PROD_DATABASE_URL` é uma opção do utilitário de migração.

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

## Apostilas e provas anteriores

Use a raiz do repositório e ajuste os caminhos. Guarde PDFs e lotes privados
fora do Git. As pastas podem ter subpastas de fase, dia, matéria e aula.
O banco indica o alvo do treino. A fonte continua identificada como apostila.

```sh
python extract_bank_it.py BNB "../BNB TI - Pre-Edital" ../bnb-aulas.json
python extract_bank_it.py BASA "../BASA TC TI - Estudo por Fases" ../basa-aulas.json
```

Para restringir a matérias, acrescente por exemplo
`--filter "Dados|Software|Programacao|Redes"`. Sem filtro entram também
as matérias básicas. As pastas provas ficam separadas. O extrator v2 requer texto
selecionável. Confira o relatório de arquivos sem questões, alternativas,
comentários e gabaritos antes de importar. Use um nome de saída novo por execução.

### Provas

```sh
python extract_exam.py ../bnb-revisao.json --bnb2022 ../provas/bnb
python extract_exam.py ../bb-revisao.json --pdf ../provas/bb/prova.pdf --key ../bb.txt --bank BB --year 2023 --reference "Cesgranrio TI versão 1"
```

O primeiro comando baixa do Cebraspe o caderno 772_BNB_001_01 e o gabarito
definitivo. A correção usa a transcrição do gabarito desse caderno no código.
O segundo é um exemplo para provas com alternativas (A) a (E) em linhas
separadas. Informe um TXT com pares como 1 A, 2 B, 3 X (anulada), somente
da versão e das questões desejadas. Ajuste --columns 1 para coluna única
e --ce para certo/errado. Confira sempre os enunciados na página indicada,
incluindo textos de apoio, figuras, tabelas e código. Corrija os recortes,
defina topic e marque review como false em cada item conferido. Remova
itens incompletos. A importação recusa pendências.

- [BASA 2024](https://www.qconcursos.com/questoes-de-concursos/provas/cesgranrio-2024-banco-da-amazonia-tecnico-cientifico-tecnologia-da-informacao)
- [BB 2023](https://www.qconcursos.com/questoes-de-concursos/provas/cesgranrio-2023-banco-do-brasil-agente-de-tecnologia-microrregiao-158-ti)
- [Caixa 2024](https://www.qconcursos.com/questoes-de-concursos/provas/cesgranrio-2024-caixa-tecnico-bancario-novo-tecnologia-da-informacao)

### Importação após revisão

```sh
python import_bank_it.py ../bnb-aulas.json
python import_bank_it.py ../bnb-aulas.json --apply
```

Repita para cada lote conferido. Para um banco novo, inicialize a aplicação
antes da simulação. Não publique material privado sem autorização.


## Revisão dos gabaritos

O sistema preserva a resposta importada. Na prática e no simulado, um gabarito definitivo ou retificado com fonte prevalece. Na ausência dele, vale a resposta importada com aviso de que não há confirmação oficial. A resposta técnica e o comentário do professor são informativos. Anuladas e pendentes ficam fora de novos sorteios, do banco de treino e das revisões agendadas. Se a situação mudar durante um simulado, a entrega é recusada e o usuário precisa iniciar outro.

Novas entregas guardam a justificativa e a alternativa usadas na correção. As notas antigas permanecem como foram registradas. A questão de pilhas da SEED-PR é reconhecida pelo texto completo e pelas alternativas, independentemente do ID. A referência é a [questão 12](https://cdn.cebraspe.org.br/concursos/seed_pr_20_professor/arquivos/566_SEED_030_01.PDF#page=2) e seu [gabarito definitivo](https://cdn.cebraspe.org.br/concursos/seed_pr_20_professor/arquivos/GAB_DEFINITIVO_566_SEED_030_01.PDF).

### Recuperar comentários sem refazer a migração

Use o ambiente virtual com as dependências do projeto e PyMuPDF 1.26.6. O extrator lê os PDFs locais. Refaça o lote em uma pasta separada, com as mesmas pastas e os mesmos bancos selecionados originalmente.

```bash
python batch_v3.py "/media/cleilton/CLEILTON/ESTUDOS" --out ~/freequestions_revisao
```

O arquivo `comentarios.json` contém sugestões vinculadas por enunciado, alternativas e origem. A marcação `flagged` destaca palavras associadas a controvérsias, conflitos de texto e outras pendências. Pode haver falsos positivos e omissões. Nenhum comentário é publicado automaticamente.

O utilitário de revisão usa `DATABASE_URL`. A aplicação atualizada precisa ter inicializado a base para criar as tabelas adicionais. Se o PostgreSQL estiver somente em `PROD_DATABASE_URL` no .env, use uma função limitada a esse comando.

```bash
revisar_gabaritos() {
    DATABASE_URL="$(python -c "from dotenv import dotenv_values; print(dotenv_values('.env')['PROD_DATABASE_URL'])")" python review_keys.py "$@"
}
revisar_gabaritos ~/revisoes.json --comments ~/freequestions_revisao/comentarios.json
revisar_gabaritos ~/questao190.json --ids 190
```

Cada exportação cria um arquivo novo. Confira o enunciado e as alternativas. Edite apenas `review` e `approved`. No objeto `review`, use os seguintes campos.

| Campo | Uso |
|---|---|
| status | unverified para apostila, final para definitivo, changed para retificação, void para anulada ou pending para separar |
| official | Letra da banca apenas para final ou changed |
| source | Documento, caderno e número da questão. Obrigatório para final, changed e void |
| technical e rationale | Letra técnica e justificativa |
| teacher_comment e comment_source | Trecho conferido e autorizado para publicação, com apostila e página |

Defina `approved` como `true` somente nos itens revisados. Rode primeiro sem gravar. Não edite a assinatura ou o campo `current`. A operação recusa questões alteradas desde a exportação.

```bash
revisar_gabaritos ~/revisoes.json
revisar_gabaritos ~/revisoes.json --apply
```

Guarde os arquivos de revisão fora do Git. Não use `migrate_v3.py` para atualizar uma base existente.


## Explicações por IA

No Render, em **Environment**, adicione `OPENAI_API_KEY` como segredo e publique novamente.
Sem a chave, a correção funciona normalmente e a IA fica desligada. Para desativar mantendo a chave, use `FQ_AI_ENABLED=0`.
O servidor cria `fq_ai_explanations` e `fq_ai_usage` na inicialização. Não recarregue o acervo.

| Variável opcional | Padrão | Uso |
|---|---|---|
| FQ_AI_MODEL | gpt-4.1-mini | Modelo da Responses API |
| FQ_AI_PER_USER | 15 | Chamadas novas por conta por dia UTC |
| FQ_AI_DAILY | 60 | Chamadas novas de toda a aplicação por dia UTC |
| FQ_AI_IMAGES | 0 | Use 1 para enviar até dois recortes PNG de questões com indícios de figura, somando até 1,5 MB |

Erros em questões avulsas e treinos acionam a explicação depois da correção se não houver comentário ou justificativa. No resultado do simulado, use **Explicar com IA** em erros com gabarito registrado e ainda vigente. O pedido assinado expira em duas horas. Reabra o resultado para renovar. A explicação não modifica o gabarito nem o histórico.

A integração envia à OpenAI o conteúdo da questão, opções, alternativa marcada, chave e situação da correção. Não inclui perfil, e-mail da conta, histórico ou comentários do professor. Confira se o material pode ser enviado ao serviço antes de ativar. O pedido usa `store=false`. As explicações ficam na base da aplicação e são reaproveitadas quando o conteúdo enviado, escolha, modelo e instrução coincidem. Chamadas com falha consomem cota local. Acertos e reaproveitamento de cache não consomem cota. A cobrança do provedor depende do uso, e essas cotas limitam chamadas, não valores monetários.

Para testar sem consumir créditos, execute `python -m pytest -q tests/test_ai_explanations.py`.
