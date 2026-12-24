"""Prévia local de listas de questões. Não escreve no banco."""
import argparse
import hashlib
import json
import re
from collections import defaultdict
from html import escape
from pathlib import Path
import pymupdf as fitz

HEADER = re.compile(r"^LISTA DE QUESTÕES\s*[-–—]", re.I)
START = re.compile(r"^(\d{1,3})\.\s*(?=\(|CEBRASPE\b|CESPE\b|$)")
KEY = re.compile(r"\b(\d{1,3})(?:\.\s*|\s+)(?:(?:LETRA\s+)?([A-E])|((?:IN)?CORRET[AO]|ERRAD[AO]|CERT[AO]))\b", re.I)


NUMBER = re.compile(r"^(\d{1,3})\.\s*")
SEP = r"(?:\s*[/–—]\s*|\s+-\s+)"
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
COMMENT = re.compile(r"(?im)^(?:coment[aá]rios?|resolu[cç][aã]o)\s*:")


def identity(raw):
    """Lê só o cabeçalho. Mantém hífens internos em DPE-DF e PC-GO."""
    text = NUMBER.sub("", raw, count=1).lstrip()
    if text.startswith("("):
        end = text.find(")", 0, 180)
        if end < 0:
            return None
        header, body = text[1:end], text[end+1:]
    else:
        header, _, body = text.partition("\n")
    fields = re.split(SEP, " ".join(header.split()))
    if len(fields) < 3 or not re.fullmatch(r"[A-Za-zÀ-ÿ0-9 ._-]{2,40}", fields[0]):
        return None
    years = [v for v in fields[1:] if YEAR.fullmatch(v)]
    orgs = [v for v in fields[1:] if not YEAR.fullmatch(v)]
    if len(years)!=1 or not orgs or not orgs[0]:
        return None
    return fields[0].upper(), orgs[0].upper(), int(years[0]), body.strip()


def fingerprint(info):
    if not info or len(info[3]) < 15:
        return None
    # Conserva pontuação e caixa do enunciado, alternativas e texto de apoio.
    return hashlib.sha256(json.dumps([*info[:3], " ".join(info[3].split())],
                                      ensure_ascii=False).encode()).hexdigest()


def controversial(text):
    return bool(re.search(
        r"(?i)\b(?:questão|item|banca)\b.{0,45}\banulad[ao]\b|anulação (?:d[ao] )?(?:questão|item)|"
        r"(?:cabe|caberia|interpor|entrou com|após|passível de) recursos?\b|"
        r"discord(?:o|amos).{0,40}(?:banca|gabarito)|divergência.{0,30}(?:gabarito|banca)|"
        r"questão (?:polêmica|controversa)|gabarito.{0,30}(?:alterad[ao]|equivocad[ao])|"
        r"gabarito (?:oficial )?(?:(?:está|estava|é|foi considerado) )?(?:incorreto|errado)\b|"
        r"erro da banca|banca (?:errou|anulou|alterou)", text))


def commented(items, notes=None):
    evidence = defaultdict(set)
    block = []
    for item in [*items, (0,0,0,"LISTA DE QUESTÕES - FIM")]:
        text = item[-1]
        if HEADER.match(text) or START.match(text) or identity(text):
            if block:
                raw = "\n".join(x[-1] for x in block)
                chunks = COMMENT.split(raw, maxsplit=1)
                key = fingerprint(identity(chunks[0]))
                if key and len(chunks)==2:
                    if notes is not None:
                        comment = chunks[1].strip()
                        if comment:
                            notes[key].append(dict(text=comment, page=block[0][0]+1,
                                flagged=controversial(comment)))
                    marks = re.findall(r"(?i)\bquestão\s+(incorreta|correta)\b", chunks[1])
                    for mark in marks:
                        evidence[key].add(("C" if mark.lower()=="correta" else "E", True))
                    for letter in re.findall(r"(?i)gabarito\s*:?\s*(?:letra|alternativa)\s+([a-e])\b",chunks[1]):
                        evidence[key].add((letter.upper(),False))
            block = [] if HEADER.match(text) else [item]
        elif block:
            block.append(item)
    return evidence


def lines(doc):
    for page in doc:
        rows = []
        for block in page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
            for line in block.get("lines", []):
                x,y,_,bottom = line["bbox"]
                text = "".join(s["text"] for s in line["spans"]).strip()
                if y < 49 or y > page.rect.height-55 or not text or re.fullmatch(r"==\w+==", text):
                    continue
                rows.append((y,x,text))
        for y,x,text in sorted(rows):
            yield page.number, y, x, text


def sections(items):
    active = None
    for item in items:
        text = item[-1]
        if HEADER.match(text):
            if active:
                yield active
            active = [item]
        elif active:
            active.append(item)
    if active:
        yield active


def split(section):
    pos = next((i for i,t in enumerate(section) if t[-1].upper()=="GABARITO"),len(section))
    starts = [i for i,t in enumerate(section[:pos]) if START.match(t[-1]) or identity(t[-1])]
    return starts, pos


def keys(items):
    rows = []
    for page,y,x,text in items:
        if not rows or rows[-1][0]!=page or y-rows[-1][1]>4:
            rows.append((page,y,[]))
        rows[-1][2].append((x,text))
    result = defaultdict(list)
    for _,_,cells in rows:
        for num,letter,word in KEY.findall(" ".join(t for _,t in sorted(cells)).upper()):
            result[int(num)].append((letter or ("C" if word.startswith(("COR","CER")) else "E"), bool(word)))
    return result


def inferred(items):
    """Reconhece uma lista sem título só com sequência completa e grade isolada."""
    grid = re.compile(r"^(\d{1,3})\.\s*([A-E])$")
    for i, item in enumerate(items):
        if not grid.fullmatch(item[-1]):
            continue
        end = i
        while end < len(items) and grid.fullmatch(items[end][-1]):
            end += 1
        count = end-i
        if count < 5 or {int(grid.fullmatch(x[-1])[1]) for x in items[i:end]} != set(range(1,count+1)):
            continue
        candidates = [j for j in range(i) if NUMBER.match(items[j][-1]) and identity(items[j][-1])]
        starts = candidates[-count:]
        if [int(NUMBER.match(items[j][-1])[1]) for j in starts] != list(range(1,count+1)):
            continue
        first = items[starts[0]]
        yield [(*first[:3],"Lista identificada pela grade")] + items[starts[0]:i] + [
            (*item[:3],"GABARITO")] + items[i:end]
        return


def scanned(doc, items):
    """OCR local opcional nas páginas sem corpo de texto, sempre em revisão."""
    import shutil
    import subprocess
    import csv
    if not any(HEADER.match(t[-1]) for t in items) or len(items)>len(doc)*5:
        return items, set()
    if not shutil.which("tesseract"):
        return items,set()
    langs = subprocess.check_output(["tesseract","--list-langs"],text=True).splitlines()
    lang = "por" if "por" in langs else "eng"
    first = next(t[0] for t in items if HEADER.match(t[-1]))
    pages = set()
    for p in range(first,len(doc)):
        if sum(len(t[-1]) for t in items if t[0]==p)>130:
            continue
        page=doc[p]
        png=page.get_pixmap(matrix=fitz.Matrix(2,2),annots=False).tobytes("png")
        tsv=subprocess.run(["tesseract","stdin","stdout","-l",lang,"--psm","6","tsv"],
                           input=png,capture_output=True,check=True,timeout=60).stdout.decode()
        rows=defaultdict(list)
        for word in csv.DictReader(tsv.splitlines(),delimiter="\t",quoting=csv.QUOTE_NONE):
            if word["level"]=="5" and word["text"]:
                rows[word["block_num"],word["par_num"],word["line_num"]].append(word)
        markers=[t for t in items if t[0]==p and (HEADER.match(t[-1]) or t[-1]=="GABARITO")]
        boundary=max([50]+[t[1]+17 for t in markers])
        for words in rows.values():
            y=min(int(w["top"]) for w in words)/2
            text=" ".join(w["text"] for w in words)
            if boundary<y<page.rect.height-55 and text!="GABARITO":
                items.append((p,y,int(words[0]["left"])/2,text))
                pages.add(p)
    return sorted(items),pages


def preview(path, out):
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with fitz.open(path) as doc:
        items = []
        for item in lines(doc):
            if items and re.fullmatch(r"\d{1,3}\.", items[-1][-1]) and identity(item[-1]) and not NUMBER.match(item[-1]):
                prev = items.pop()
                item = (*prev[:3], prev[-1] + " " + item[-1])
            items.append(item)
        items, ocr_pages = scanned(doc,items)
        notes = defaultdict(list)
        evidence = commented(items, notes)
        blocks = list(sections(items)) or list(inferred(items))
        for sec, section in enumerate(blocks,1):
            starts,pos = split(section)
            if not starts:
                continue
            topic = " ".join(t[-1] for t in section[:starts[0]])
            answers = keys(section[pos:])
            numbers = [int(m[1]) if (m:=NUMBER.match(section[j][-1])) else None for j in starts]
            complete = (set(answers)==set(range(1,len(starts)+1))
                        and all(len(v)==1 for v in answers.values()))
            for index,(a,b) in enumerate(zip(starts,starts[1:]+[pos])):
                num = numbers[index]
                raw = "\n".join(t[-1] for t in section[a:b])
                info = identity(raw)
                signature = fingerprint(info)
                corroboration = evidence.get(signature, set())
                body = NUMBER.sub("", raw, count=1).strip()
                year = YEAR.search(body.split(")")[0][:125])
                problems = []
                if ocr_pages:
                    problems.append("Conferir OCR e gabarito no PDF")
                answer = binary = None
                method = "pendente"
                candidate = answers.get(index+1, [])
                if len(candidate)==1:
                    if corroboration and corroboration != set(candidate):
                        problems.append("Divergência com a resolução comentada")
                    elif num==index+1 and numbers.count(num)==1:
                        answer,binary = candidate[0]
                        method = "número na seção"
                    elif complete and corroboration == set(candidate):
                        answer,binary = candidate[0]
                        method = "posição confirmada pela resolução comentada"
                if not answer:
                    problems.append("Numeração ou gabarito ambíguo")
                if not complete:
                    problems.append("Conferir sequência da seção")
                parts = re.split(r"(?mi)^[ \t]*\(?([a-e])\)[ \t]*",body)
                labels = "".join(parts[1::2]).upper()
                if not labels and answer in ("C","E") and topic=="Lista identificada pela grade":
                    binary=True
                    problems.append("Confirmar julgamento C/E sem alternativas")
                if labels:
                    opts = [s.strip() for s in parts[2::2]]
                    if (answer and binary) or labels not in ("ABCD","ABCDE") or (answer or "?") not in labels or not all(opts):
                        problems.append("Alternativas incompletas")
                elif answer and binary:
                    opts = ["Certo","Errado"]
                else:
                    opts = []
                    problems.append("Verificar tipo de questão")
                p0,y0 = section[a][:2]
                p1,y1 = section[b][:2] if b<len(section) else (section[b-1][0],doc[section[b-1][0]].rect.height-55)
                images = []
                for page_num in range(p0,p1+1):
                    page = doc[page_num]
                    top = y0-2 if page_num==p0 else 49
                    bottom = y1-2 if page_num==p1 else page.rect.height-55
                    if bottom-top<8:
                        continue
                    clip = fitz.Rect(0,top,page.rect.width,bottom)
                    if not page.get_text(clip=clip).strip() and not any(clip.intersects(fitz.Rect(img["bbox"])) for img in page.get_image_info()):
                        continue
                    filename = f"{sec}-{index+1}-{page_num+1}.png"
                    page.get_pixmap(matrix=fitz.Matrix(1.6,1.6),clip=clip,annots=False).save(out/filename)
                    images.append(filename)
                rows.append(dict(section=sec,topic=topic,number=num,page=p0+1,
                                 position=index+1, board=info[0] if info else None,
                                 organization=info[1] if info else None, fingerprint=signature,
                                 match_method=method, comments=notes.get(signature, []),
                                 year=info[2] if info else (int(year[0]) if year else None),statement=parts[0].strip(),
                                 options=opts,answer=answer,review=True,
                                 reasons=problems,images=images))
    return rows


def run(files, out):
    out.mkdir(parents=True,exist_ok=True)
    groups = defaultdict(list)
    for path in files:
        with path.open("rb") as stream:
            groups[hashlib.file_digest(stream,"sha256").hexdigest()].append(path)
    html = ['<!doctype html><meta charset="utf-8"><title>Revisão V3</title>',
            '<style>body{max-width:900px;margin:auto;font:17px system-ui;color:#142d40}img{width:100%}article{border-top:2px solid #198477;padding:1em}strong{color:#9b4017}pre{white-space:pre-wrap}</style><h1>Revisão de apostilas</h1>']
    for digest,paths in groups.items():
        folder = out / ("headers-v3-" + digest)
        folder.mkdir(exist_ok=True)
        data = folder / "preview.json"
        if data.exists():
            rows = json.loads(data.read_text(encoding="utf8"))
        else:
            rows = preview(paths[0], folder)
            tmp = data.with_suffix(".tmp")
            tmp.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
            tmp.replace(data)
        summary = (f"{len(rows)} itens · {sum(bool(r['answer']) for r in rows)} respostas associadas"
                   f" · {sum(bool(r['reasons']) for r in rows)} alertas · {len(paths)} arquivo(s)")
        print(paths[0],summary)
        html.append(f"<h2>{escape(str(paths[0]))}</h2><p>{summary}</p>")
        for row in rows:
            html.append(f"<article><b>{escape(row['topic'])} · posição {row['position']} · nº original {row['number'] or 'ausente'} · pág. {row['page']}</b>")
            metadata = " / ".join(str(row[k]) for k in ("board","organization","year") if row[k])
            html.append(f"<p>{escape(metadata)} · {escape(row['match_method'])}</p>")
            html.append("<p><strong>"+escape(" / ".join(row['reasons']))+"</strong></p>")
            for name in row["images"]:
                html.append(f'<img loading="lazy" alt="Recorte original" src="{folder.name}/{escape(name)}">')
            text = "\n".join([row["statement"], *row["options"]])
            html.append("<details><summary>Texto e gabarito para conferência</summary><pre>"+
                        escape(text)+"</pre>Gabarito: "+(row["answer"] or "pendente")+"</details></article>")
    (out/"index.html").write_text("\n".join(html),encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files",type=Path,nargs="+")
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    run(args.files,args.out)


