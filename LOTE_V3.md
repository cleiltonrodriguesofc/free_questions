# Treino local com apostilas

Use Python 3.12 e PyMuPDF 1.26.6 na branch feat/ti-bancaria.

```bash
python -m pip install PyMuPDF==1.26.6
python batch_v3.py /media/cleilton/CLEILTON/ESTUDOS --out ~/freequestions_lote
xdg-open ~/freequestions_lote/index.html
```

A raiz deve conter BNB TI - Pre-Edital, BASA TC TI - Estudo por Fases e BACEN_study.
Para processar apenas parte do acervo, acrescente `--bancos BNB BASA`.
A seleção inclui arquivos com Apostila no nome e aulas nomeadas como Aula 05 - SQL.
Provas avulsas, resumos, slides e mapas mentais ficam fora deste fluxo.

A cada execução os arquivos são lidos para cálculo do SHA-256. Cada PDF distinto
gera uma pasta de recortes e uma prévia reutilizável. Repita o comando para
retomar após uma interrupção. O relatório final cobre apenas a seleção atual.
Reserve espaço em disco para os recortes. Mantenha a pasta de saída privada.

- index.html traz o treino com filtro de concurso. As respostas duram enquanto a página fica aberta.
- alertas.html exibe as pendências separadas, sem respostas interativas.
- relatorio.json lista caminhos por documento e falhas de leitura ou listas não reconhecidas.
- index.json e alertas.json guardam os grupos de questões com as referências de origem.

Questões iguais após normalização de espaços e Unicode são agrupadas pelo
enunciado e alternativas na mesma ordem. Os vínculos permanecem disponíveis
em Origem e páginas. O detector de semelhança usa início ou final em comum e
pode deixar passar variações. Os alertas são heurísticos. Confira o original
antes de confiar na correção. Uma página sem lista reconhecida pode precisar
de outro extrator ou OCR. O modo local não altera o histórico do site nem o banco.

O V3 oculta anotações PDF nos recortes. Grifos incorporados permanentemente
ao conteúdo podem permanecer visíveis. O nome do arquivo e os grifos não
indicam quem estudou a aula ou o progresso do aluno.
