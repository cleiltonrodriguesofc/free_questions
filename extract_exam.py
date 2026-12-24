"""Prévia para revisão de provas em PDF com texto selecionável."""
import argparse
import re
from pathlib import Path
from urllib.request import urlopen

import pdfplumber
from extract_bank_it import save
from import_bank_it import BANKS, parse

BASE = "https://cdn.cebraspe.org.br/concursos/BANCO_DO_NORDESTE_22/arquivos/"
# GAB_DEFINITIVO_772_BNB_001_01.PDF, itens 51 a 120, Perfil 1.
KEY = "EEEECECCCEECECECCCCEECEEEECCECECECCEXECCECECCEECCCEECXCCEEECCCCEEEXECX"


def download_bnb(folder):
    folder.mkdir(parents=True, exist_ok=True)
    name = "772_BNB_001_01.PDF"
    for file in (name, "GAB_DEFINITIVO_" + name):
        path = folder / file
        if not path.exists():
            with urlopen(BASE + file, timeout=45) as response:
                data = response.read(25000001)
            if len(data) > 25000000 or not data.startswith(b"%PDF"):
                raise ValueError("Resposta não é um PDF válido")
            with path.open("xb") as out:
                out.write(data)
    return folder / name


def read_key(text):
    answers = {}
    for n, a in re.findall(r"(?<!\w)(\d{1,3})\s*[-.):,;]?\s*([A-EX])\b", text.upper()):
        if int(n) in answers:
            raise ValueError("Use apenas um gabarito e uma versão de prova")
        answers[int(n)] = a
    if not answers:
        raise ValueError("Informe pares como 1 A, 2 B, 3 X")
    return answers


def pages(path, columns):
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            for col in range(columns):
                left = page.width * col / columns
                right = page.width * (col + 1) / columns
                yield i, page.crop((left, 0, right, page.height)).extract_text(x_tolerance=1.0) or ""


def extract(parts, key, bank, year, reference, ce):
    blocks = {}
    repeated = set()
    for page, text in parts:
        pattern = r"(?m)^[ \t]*(?:QUESTÃO[ \t]+)?(\d{1,3})[.)]?(?:[ \t]+|\n)"
        if reference == "Cebraspe 772_BNB_001_01":
            # No perfil 1 os números isolados também aparecem em saídas de código.
            pattern = r"(?m)^[ \t]*(\d{1,3})[ \t]+(?=\S)"
        markers = [m for m in re.finditer(pattern, text) if int(m[1]) in key]
        for i, m in enumerate(markers):
            n = int(m[1])
            if n in blocks:
                repeated.add(n)
            end = markers[i+1].start() if i+1 < len(markers) else len(text)
            blocks[n] = (page, text[m.end():end].strip())
    result = []
    for n, answer in sorted(key.items()):
        if answer == "X" or n in repeated or n not in blocks:
            continue
        page, block = blocks[n]
        if ce:
            statement, opts = block, ["Certo", "Errado"]
        else:
            split = re.split(r"(?m)^[ \t]*\(?([A-E])[.)][ \t]*", block)
            if split[1::2] != list("ABCDE"):
                continue
            statement, opts = split[0], split[2::2]
        if len(statement.strip()) < 15:
            continue
        row = dict(kind="prova", bank=bank, year=year, reference=f"{reference} Q{n}",
                   topic="Prova · revisar assunto", statement=statement.strip(),
                   options=[o.strip() for o in opts], answer=answer, page=page,
                   review=True)
        try:
            parse(row)
        except ValueError:
            continue
        result.append(row)
    print("Anuladas:", [n for n, a in key.items() if a == "X"])
    print("Sem extração segura:", len([a for a in key.values() if a != "X"]) - len(result))
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--bnb2022", type=Path, help="Pasta para os PDFs oficiais do perfil 1")
    cli.add_argument("--pdf", type=Path)
    cli.add_argument("--key", type=Path)
    cli.add_argument("--bank", choices=BANKS)
    cli.add_argument("--year", type=int)
    cli.add_argument("--reference")
    cli.add_argument("--columns", type=int, choices=[1, 2], default=2)
    cli.add_argument("--ce", action="store_true")
    args = cli.parse_args()
    if args.bnb2022:
        path = download_bnb(args.bnb2022)
        answers = dict(enumerate(KEY, 51))
        rows = extract(pages(path, 2), answers, "BNB", 2022, "Cebraspe 772_BNB_001_01", True)
    else:
        if not all((args.pdf, args.key, args.bank, args.year, args.reference)):
            cli.error("Informe --pdf --key --bank --year --reference ou --bnb2022")
        answers = read_key(args.key.read_text(encoding="utf8"))
        rows = extract(pages(args.pdf, args.columns), answers, args.bank, args.year,
                       args.reference, args.ce)
    save(rows, args.output)
