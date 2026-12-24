"""Carga inicial de treino em PostgreSQL vazio. Sem --apply termina com rollback."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from dotenv import dotenv_values
from sqlalchemy import create_engine, select, func, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from app.core.infrastructure.database.models import (
    Base, SubjectModel, QuestionModel, OptionModel, ImportedQuestion, QuestionCrop,
)

NAMES = {"BACEN - Math and Logic":"Raciocínio Lógico e Matemática",
         "BACEN - Statistics":"Estatística", "BACEN - Database and BI":"Bancos de Dados e BI",
         "Portugues":"Português", "Portugues - Manutencao":"Português",
         "Logica de Programacao":"Lógica de Programação",
         "Raciocinio Logico e Quantitativo":"Raciocínio Lógico e Quantitativo",
         "Engenharia de Software - Aprofundamento":"Engenharia de Software"}


def prepare(root):
    def read(file):
        return json.loads((root/file).read_text(encoding="utf8"))
    report = read("relatorio.json")
    docs = report["documents"]
    blocked = {q["id"] for q in read("alertas.json")}
    rows = read("index.json")
    if len(rows)!=report["summary"]["treino"] or len(blocked)!=report["summary"]["alertas"]:
        raise ValueError("Relatório incompatível com os arquivos de treino e alertas")
    seen = set()
    subjects,questions,options,origins,crops = [],[],[],[],[]
    subject_ids = {}
    excluded = Counter()
    for q in rows:
        key = q["id"]
        if key in seen or key in blocked or not re.fullmatch("[0-9a-f]{64}",key):
            raise ValueError("ID duplicado, inválido ou presente nos alertas")
        seen.add(key)
        opts = q["options"]
        labels = "CE" if opts==["Certo","Errado"] else "ABCDE"[:len(opts)]
        if (q["review"] or q["reasons"] or not q["statement"].strip() or
                len(opts) not in (2,4,5) or len(set(map(str.strip,opts)))!=len(opts)
                or not all(o.strip() for o in opts) or q["answer"] not in list(labels)):
            excluded["estrutura"]+=1
            continue
        if len(q["topic"])>120:
            excluded["assunto extenso"]+=1
            continue
        sources = q["sources"]
        paths = [p for s in sources for p in docs[s["document"]]]
        if {p["bank"] for p in paths}!=set(q["banks"]) or any(s["answer"]!=q["answer"] for s in sources):
            raise ValueError("Vínculo ou resposta inconsistente")
        name = paths[0]["path"].split("/")[3]
        name = NAMES.get(name,name.removeprefix("BACEN - "))
        if name not in subject_ids:
            sid = len(subjects)+1
            subject_ids[name] = sid
            subjects.append(dict(id=sid,name=name,slug=f"v3-{sid}",phase="Treino",day=(sid-1)%3+1))
        qid = len(questions)+1
        questions.append(dict(id=qid,subject_id=subject_ids[name],statement=q["statement"],
                              topic=q["topic"],year=q["year"],source=q["board"] or "Apostila"))
        first_id = len(options)+1
        options.extend(dict(id=first_id+idx,question_id=qid,label=l,text=o,is_correct=l==q["answer"])
                       for idx,(l,o) in enumerate(zip(labels,opts)))
        origins.append(dict(question_id=qid,fingerprint=key,banks=q["banks"],origins=sources))
        if not q["images"]:
            raise ValueError("Questão sem recorte")
        for idx,filename in enumerate(q["images"]):
            path = (root/sources[0]["document"]/filename).resolve()
            if not path.is_relative_to(root.resolve()) or path.suffix!=".png" or not path.is_file():
                raise ValueError("Recorte indisponível. Use a pasta original do lote.")
            crops.append((qid,idx,path))
    if not questions:
        raise ValueError("Lote sem questões elegíveis")
    print("Separadas na validação adicional:",dict(excluded))
    print("Recortes em MiB:",round(sum(p.stat().st_size for _,_,p in crops)/1048576,1))
    return [(SubjectModel,subjects),(QuestionModel,questions),(OptionModel,options),
            (ImportedQuestion,origins),(QuestionCrop,crops)]


def migrate(engine, batches, apply=False):
    if engine.dialect.name!="postgresql":
        raise ValueError("Use somente o PostgreSQL de teste")
    with engine.connect() as conn, conn.begin() as tx:
        conn.execute(text("SET LOCAL lock_timeout='5s'"))
        conn.execute(text("SELECT pg_advisory_xact_lock(63752029)"))
        Base.metadata.create_all(conn)
        for table in Base.metadata.sorted_tables:
            conn.execute(text(f'LOCK TABLE "{table.name}" IN SHARE ROW EXCLUSIVE MODE'))
            if conn.execute(select(1).select_from(table).limit(1)).first() is not None:
                raise ValueError("Carga cancelada. Já existem registros em "+table.name)
        for model,rows in batches:
            t = model.__table__
            for offset in range(0,len(rows),100):
                chunk = rows[offset:offset+100]
                if model is QuestionCrop:
                    chunk = [dict(question_id=i,position=n,content=p.read_bytes()) for i,n,p in chunk]
                    if any(not c["content"].startswith(b"\x89PNG\r\n\x1a\n") for c in chunk):
                        raise ValueError("Imagem inválida")
                conn.execute(t.insert(),chunk)
            count = conn.scalar(select(func.count()).select_from(t))
            if count!=len(rows):
                raise ValueError("Falha de conferência em "+t.name)
            print(t.name,count)
            if model in (SubjectModel,QuestionModel,OptionModel):
                conn.execute(text(f'ALTER SEQUENCE "{t.name}_id_seq" RESTART WITH {count+1}'))
        if not apply:
            tx.rollback()
            print("Simulação revertida")
    if apply:
        print("Carga confirmada")


def target_url(config, key="DATABASE_URL"):
    value = config.get(key)
    if not value:
        raise ValueError(f"{key} ausente no .env local")
    try:
        url = make_url("postgresql://" + value[11:] if value.startswith("postgres://") else value)
    except (SQLAlchemyError, ValueError):
        raise ValueError(f"Formato inválido em {key}") from None
    if url.drivername not in ("postgresql","postgresql+psycopg2"):
        raise ValueError(f"{key} não aponta para PostgreSQL. Confira --db-var.")
    return url


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--db-var", choices=("DATABASE_URL","PROD_DATABASE_URL"),
                        default="DATABASE_URL", help="Variável do .env local usada nesta execução")
    args = parser.parse_args()
    try:
        url = target_url(dotenv_values(Path(__file__).with_name(".env")), args.db_var)
        print("Destino:", args.db_var, "| PostgreSQL | porta", url.port or "padrão",
              "|", "GRAVAÇÃO" if args.apply else "SIMULAÇÃO")
        batches = prepare(args.folder)
        migrate(create_engine(url,hide_parameters=True,connect_args={"connect_timeout":12}),batches,args.apply)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    except SQLAlchemyError as exc:
        raise SystemExit("Falha no PostgreSQL. Confira destino, conexão e permissões. "+
                         type(exc).__name__+" "+str(getattr(getattr(exc,"orig",None),"pgcode","")))
