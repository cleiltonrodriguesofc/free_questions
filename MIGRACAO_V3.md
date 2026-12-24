# Carga inicial para teste privado

Use a pasta do lote já extraído, contendo index.json, alertas.json, relatorio.json e as subpastas originais com os PNGs. A carga usa o PostgreSQL definido em DATABASE_URL no .env da raiz do projeto. Confirme que é uma instância de testes vazia. Mantenha o arquivo .env e os materiais fora do Git. Use JWT_SECRET próprio. Em provedores com API de dados, restrinja o acesso público às tabelas antes de carregar conteúdo privado.

Feche o servidor durante a primeira carga. A simulação cria tabelas dentro da transação, confere a base, insere o lote, confere contagens e reverte a operação. Exige permissão de criação de tabelas e sequências. O destino deve estar vazio em todas as tabelas da aplicação. A verificação impede repetir a carga em uma base preenchida.

```bash
python migrate_v3.py ~/freequestions_lote
```

Confira o destino, as contagens e o espaço disponível. O tamanho dos arquivos PNG é apenas parte do armazenamento necessário. Depois de ver a mensagem de simulação revertida, execute para gravar.

```bash
python migrate_v3.py ~/freequestions_lote --apply
python -m uvicorn main:app --reload
```

Crie uma conta de teste local. Confira uma questão com recorte, registre uma resposta e confira o painel. O histórico começa vazio. O treino inclui só os registros elegíveis do índice do lote, sem copiar usuários, respostas ou o SQLite antigo. Alertas e itens rejeitados permanecem nos arquivos locais. Uma questão compartilhada recebe a matéria da primeira fonte e conserva as referências e os concursos em fq_imports. Os recortes da primeira ocorrência ficam em fq_crops e são acessíveis a usuários autenticados. Mantenha a instância privada durante os testes. Não há sincronização incremental nem atualização automática do Render.

Para experimentar a reextração, use outro diretório de saída. O OCR opcional usa o executável tesseract com por ou eng. Todo item proveniente de OCR fica para revisão. O processamento de imagens é mais lento.

Se DATABASE_URL aponta para SQLite, acrescente `--db-var PROD_DATABASE_URL` à simulação e à carga somente após confirmar o destino. A opção vale apenas para a migração. O servidor continua usando DATABASE_URL.
