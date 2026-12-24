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
KEY = re.compile(r"\b(\d{1,3})\.?\s+(?:LETRA\s+([A-E])|((?:IN)?CORRET[AO]|ERRAD[AO]|CERT[AO]))\b", re.I)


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


def sections(doc):
    active = None
    for item in lines(doc):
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
    starts = [i for i,t in enumerate(section[:pos]) if START.match(t[-1])]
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


def preview(path, out):
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with fitz.open(path) as doc:
        for sec, section in enumerate(sections(doc),1):
            starts,pos = split(section)
            if not starts:
                continue
            topic = " ".join(t[-1] for t in section[:starts[0]])
            answers = keys(section[pos:])
            numbers = [int(START.match(section[j][-1])[1]) for j in starts]
            for index,(a,b) in enumerate(zip(starts,starts[1:]+[pos])):
                num = numbers[index]
                raw = "\n".join(t[-1] for t in section[a:b])
                problems = []
                answer = None
                if numbers.count(num)!=1 or num!=index+1 or len(answers[num])!=1:
                    problems.append("Numeração ou gabarito ambíguo")
                else:
                    answer, binary = answers[num][0]
                if set(numbers) != set(answers) or len(numbers)!=len(set(numbers)):
                    problems.append("Conferir sequência da seção")
                body = START.sub("", raw, count=1).strip()
                year = re.search(r"\b(?:19|20)\d{2}\b",body.split(")")[0][:125])
                parts = re.split(r"(?mi)^[ \t]*\(?([a-e])\)[ \t]*",body)
                labels = "".join(parts[1::2]).upper()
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
                    page.get_pixmap(matrix=fitz.Matrix(1.6,1.6),clip=clip).save(out/filename)
                    images.append(filename)
                rows.append(dict(section=sec,topic=topic,number=num,page=p0+1,
                                 year=int(year[0]) if year else None,statement=parts[0].strip(),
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
        folder = out / digest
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
            html.append(f"<article><b>{escape(row['topic'])} · nº {row['number']} · pág. {row['page']}</b>")
            html.append("<p><strong>"+escape(" / ".join(row['reasons']))+"</strong></p>")
            for name in row["images"]:
                html.append(f'<img loading="lazy" alt="Recorte original" src="{digest}/{escape(name)}">')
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
