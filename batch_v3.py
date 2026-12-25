"""Processamento local de apostilas. Não acessa .env nem banco de dados."""
import argparse
import hashlib
import json
import os
import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from extract_v3 import preview, identity

ROOTS = {"BNB": "BNB TI - Pre-Edital", "BASA": "BASA TC TI - Estudo por Fases",
         "BACEN": "BACEN_study"}
VERSION = "lote1-" + hashlib.sha256(Path(__file__).with_name("extract_v3.py").read_bytes()).hexdigest()[:12]


def write(path, content):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf8")
    tmp.replace(path)


def dump(data):
    return json.dumps(data, ensure_ascii=False)


def selected(path):
    return (path.suffix.lower() == ".pdf"
            and not re.search(r"slide|mapa mental|resumo|gabarito|[-_]prova\b", path.name, re.I)
            and bool(re.search(r"apostila|^aula\s*\d+\s*[-–]", path.name, re.I)))


def scan(base, targets, errors):
    groups = defaultdict(list)
    for bank in targets:
        root = base / ROOTS[bank]
        if not root.is_dir():
            raise SystemExit(f"Pasta ausente: {root}")
        for folder, _, names in os.walk(root, onerror=lambda e: errors.append(str(e))):
            for name in sorted(names):
                path = Path(folder)/name
                if not selected(path) or path.is_symlink():
                    continue
                try:
                    with path.open("rb") as stream:
                        digest = hashlib.file_digest(stream,"sha256").hexdigest()
                    groups[digest].append(dict(bank=bank,path=str(path.relative_to(base))))
                except OSError as exc:
                    errors.append(str(exc))
    return groups


def cached(path, folder):
    folder.mkdir(parents=True,exist_ok=True)
    data = folder/"preview.json"
    if data.exists():
        try:
            rows = json.loads(data.read_text(encoding="utf8"))
            if all((folder/name).is_file() for row in rows for name in row["images"]):
                return rows, True
        except (ValueError, KeyError, TypeError):
            pass
    rows = preview(path,folder)
    write(data,dump(rows))
    return rows, False


def normalized(s):
    return " ".join(unicodedata.normalize("NFC",s).split())


def classify(batches):
    groups = defaultdict(list)
    stems = defaultdict(set)
    for doc,rows in batches:
        for q in rows:
            info = identity(q["statement"])
            text = normalized(info[3] if info else q["statement"])
            options = tuple(map(normalized,q["options"]))
            key = hashlib.sha256(dump([text,options]).encode()).hexdigest()
            q["id"] = key
            q["comments"] = [dict(note, document=doc) for note in q.get("comments", [])]
            q["sources"] = [dict(document=doc,page=q["page"],position=q["position"],
                                 section=q["section"],number=q["number"],topic=q["topic"],
                                 board=q["board"],organization=q["organization"],year=q["year"],
                                 answer=q["answer"],images=q["images"])]
            if not q["images"] or not q["fingerprint"] or not q["answer"] or len(text)<15:
                q["reasons"].append("Enunciado, origem, recorte ou gabarito incompleto")
            if re.search(r"[^\W\d_]{25,}",text):
                q["reasons"].append("Possíveis palavras emendadas")
            if re.search(r"\b(?:texto (?:anterior|acima|precedente)|[pn]o texto|do texto|parágrafo)\b",text,re.I) and len(text)<350:
                q["reasons"].append("Conferir texto de apoio")
            groups[key].append(q)
            stems[text].add(key)
    # Divergências ficam fora do treino. Semelhança isolada nunca autoriza fusão.
    suspect = {k for keys in stems.values() if len(keys)>1 for k in keys}
    buckets = defaultdict(list)
    for text,keys in stems.items():
        if len(text)<65:
            continue
        for anchor in (text[:42],text[-42:]):
            for other in buckets[anchor][-30:]:
                if other!=text and abs(len(other)-len(text))<0.06*len(text) and SequenceMatcher(
                        None,other,text).ratio()>=0.96:
                    suspect.update(keys)
                    suspect.update(stems[other])
            buckets[anchor].append(text)
    clean,alerts = [],[]
    for key,items in groups.items():
        first = items[0]
        reasons = {reason for q in items for reason in q["reasons"]}
        answers = {q["answer"] for q in items if q["answer"]}
        if len(answers) > 1:
            reasons.add("Gabaritos divergentes")
        elif answers and any(not q["answer"] for q in items):
            reasons.add("Gabarito ausente em parte das fontes")
        if key in suspect:
            reasons.add("Enunciados próximos ou alternativas diferentes")
        if len(items)>1 and re.search(r"figura|diagrama|imagem|tabela|gráfico|a seguir",first["statement"],re.I):
            reasons.add("Comparar recortes antes de unificar")
        first["comments"] = [c for q in items for c in q["comments"]]
        first["sources"] = [source for q in items for source in q["sources"]]
        first["reasons"] = sorted(reasons)
        first["review"] = bool(reasons)
        (alerts if reasons else clean).append(first)
    return clean,alerts


def run(base, targets, out):
    errors = []
    docs = scan(base,targets,errors)
    if not docs:
        raise SystemExit("Nenhuma apostila encontrada")
    batches = []
    hits = 0
    for i,(digest,sources) in enumerate(docs.items(),1):
        doc = VERSION+"-"+digest
        print(f"[{i}/{len(docs)}] {sources[0]['path']}",flush=True)
        try:
            rows,hit = cached(base/sources[0]["path"],out/doc)
            hits += hit
            if not rows:
                errors.append("Sem lista reconhecida: "+sources[0]["path"])
            batches.append((doc,rows))
        except Exception as exc:
            errors.append(f"{sources[0]['path']}: {exc}")
    clean,alerts = classify(batches)
    manifest = {VERSION+"-"+d:paths for d,paths in docs.items()}
    summary = dict(arquivos=sum(map(len,docs.values())),pdfs_distintos=len(docs),
                   cache=hits,ocorrencias=sum(len(r) for _,r in batches),
                   treino=len(clean),alertas=len(alerts),pendencias=len(errors))
    write(out/"relatorio.json",dump(dict(summary=summary,documents=manifest,errors=errors)))
    candidates = [dict(fingerprint=q["id"], statement=q["statement"], options=q["options"],
                       imported=q["answer"], comments=q["comments"], reasons=q["reasons"],
                       flagged=bool(q["reasons"] or any(c["flagged"] for c in q["comments"])
                                    or len({c["text"] for c in q["comments"]}) > 1))
                  for q in clean + alerts if q["comments"]]
    write(out/"comentarios.json", dump(candidates))
    template = Path(__file__).with_name("batch_v3.html").read_text(encoding="utf8")
    for filename,rows in [("index",clean),("alertas",alerts)]:
        for q in rows:
            q["banks"] = sorted({p["bank"] for s in q["sources"] for p in manifest[s["document"]]})
        payload = dump(dict(rows=rows,docs=manifest,alerts=filename=="alertas",summary=summary))
        write(out/(filename+".json"),dump(rows))
        write(out/(filename+".html"),template.replace("__PAYLOAD__",payload.replace("<","\\u003c")))
    print(dump(summary))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--bancos",nargs="+",choices=ROOTS,default=list(ROOTS))
    args = parser.parse_args()
    run(args.root.resolve(),list(dict.fromkeys(args.bancos)),args.out.resolve())

