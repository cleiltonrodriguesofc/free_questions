"""FGV Senado 2022, cadernos brancos 09 e 10. Apenas itens objetivos válidos."""
import hashlib
import re

PDFS = ["https://conhecimento.fgv.br/sites/default/files/concursos/e1cns09_-_analista_legislativo_-_informatica_legislativa_analise_de_sistemase1cns09_tipo_1.pdf","https://conhecimento.fgv.br/sites/default/files/concursos/e1cns10_-_analista_legislativo_-_informatica_legislativa_analise_de_suporte_de_sistemase1cns10_tipo_1.pdf"]
KEY_URL = "https://conhecimento.fgv.br/sites/default/files/concursos/senado2022_gabarito_definitivo_edital01.pdf"
SHA = ["cc7ca77291a87c17e0d289fea028b5bb102c2731219c4e98b23b77846cbff0f0",
       "e68668b58aa1151631a16ea33081c27cb64deb1a42aa81c622e008e4d4259bb1"]
KEYS = ["EC*ABCDCCD*BDCAEDBCDAEAD*BACDCECBAABDBEEDB*EA**EABDEB***ED*A**BDBDBEAD","EC*ABCDCCD*BDCAEDBCDAEAD*BACDCECBAABDBEEDBEADDBE*AD*CDEDACCEBDCDCEBEAD"]
NAMES = ["Análise de Sistemas", "Análise de Suporte de Sistemas"]


def extract(book, raw):
    import pymupdf as pdf
    if hashlib.sha256(raw).hexdigest() != SHA[book]:
        raise ValueError("Caderno diferente da versão conferida")
    doc = pdf.open(stream=raw, filetype="pdf")
    areas = {}
    for pn in range(3, 21 if book else 19):
        page = doc[pn-1]
        for x in (36, 305):
            starts = [(int(w[4]), w[1]-2) for w in page.get_text("words")
                      if abs(w[0]-x-7)<3 and 51<w[1]<782 and w[4].isdigit()]
            for i,(num,y) in enumerate(starts):
                end = starts[i+1][1] if i+1<len(starts) else 788
                areas[num] = (pn,x,y,end)
    if list(areas) != list(range(1,71)):
        raise ValueError("Numeração inesperada")
    for num,key in enumerate(KEYS[book],1):
        if key == "*":
            continue
        pn,x,y,end = areas[num]
        parts = []
        if num in (5,6):
            parts.append((4,36,54,areas[5][2]))
        if 18<=num<=22:
            parts.append((6,305,87,areas[18][2]))
        if num in (23,24):
            parts.append((7,305,54,areas[23][2]))
        if num in (41,42):
            parts.append((12,36,100,areas[41][2]))
        if book and 51<=num<=53:
            parts.append((14,305,54,areas[51][2]))
        if book and num in (59,60):
            parts.append((16,305,54,788))
        parts.append((pn,x,y,369 if num==31 else end))
        texts,images=[],[]
        for page_no,left,top,bottom in parts:
            page = doc[page_no-1]
            rect = pdf.Rect(left,top,left+255,bottom)
            texts.append(page.get_text(clip=rect).strip())
            if any(rect.intersects(pdf.Rect(im["bbox"])) for im in page.get_image_info()):
                images.append(page.get_pixmap(clip=rect,matrix=pdf.Matrix(2.5,2.5)).tobytes())
        body = re.sub(r"^"+str(num)+r"\s+", "", texts.pop())
        fields = re.split(r"(?m)^\s*\(([A-E])\)\s*",body)
        if fields[1::2]!=list("ABCDE"):
            raise ValueError((book,num,fields[1::2]))
        opts = [part.strip() for part in fields[2::2]]
        statement = "\n\n".join(texts+[fields[0].strip()])
        if not all(opts) or len(set(opts))!=5 or not statement:
            raise ValueError((book,num,"incompleta"))
        if images:
            statement = "Figura no recorte original.\n" + statement
        yield num,statement,opts,key,images
    doc.close()

BASE = 202209000
COMMON = set(range(1,41)) | {67,68,69,70}


def mapping(book):
    return {BASE + (0 if n in COMMON else book*100) + n:n
            for n,key in enumerate(KEYS[book],1) if key != "*"}


def subject(n, book):
    for limit,name in [(10,"Português"),(17,"Raciocínio Lógico e Matemática"),
                       (24,"Inglês"),(31,"Direito Constitucional"),(40,"Direito Administrativo")]:
        if n<=limit:
            return name
    if n>=67:
        return "Direito Digital"
    if n in ({63,64,65,66} if book else {57,58}):
        return "Bancos de Dados e BI"
    if n<= (44 if book else 45):
        return "Gestão de TI"
    if book and n>=50 or not book and n in (53,65,66):
        return "Infraestrutura e Segurança da Informação"
    return "Engenharia de Software"


def seed(engine, fetch):
    from sqlalchemy import select, text
    from sqlalchemy.orm import Session
    from .models import AnswerReview, QuestionModel, SubjectModel, OptionModel, QuestionCrop
    ids = set(mapping(0)) | set(mapping(1))
    with Session(engine) as db, db.begin():
        if engine.dialect.name == "postgresql":
            if not db.scalar(text("SELECT pg_try_advisory_xact_lock(26261227)")):
                return
        present = set(db.scalars(select(QuestionModel.id).where(QuestionModel.id.in_(ids))))
        if present == ids:
            return
        if present:
            raise ValueError("IDs reservados ocupados")
        subjects = {s.name:s for s in db.scalars(select(SubjectModel))}
        seen = {}
        for book,url in enumerate(PDFS):
            for n,statement,opts,key,images in extract(book,fetch(url)):
                qid = BASE + (0 if n in COMMON else book*100) + n
                sig = (" ".join(statement.split()), tuple(" ".join(o.split()) for o in opts), key)
                if qid in seen:
                    if seen[qid]!=sig:
                        raise ValueError("Conflito entre cadernos")
                    continue
                seen[qid]=sig
                name = subject(n,book)
                if name not in subjects:
                    sid = 202200+len(subjects)
                    subjects[name]=SubjectModel(id=sid,name=name,slug=f"fgv-{sid}",phase="Treino",day=1)
                    db.add(subjects[name])
                title = "Senado 2022 · Tipo 1 · " + ("Ambos os cargos de informática" if n in COMMON else NAMES[book])
                src = f"{title} · Questão {n}"
                q = QuestionModel(id=qid,subject=subjects[name],statement=statement,
                    source="FGV",year=2022,topic=src,
                    options=[OptionModel(id=qid*5+i, label=l,text=o,is_correct=l==key)
                             for i,(l,o) in enumerate(zip("ABCDE",opts))],
                    review_key=AnswerReview(status="final",official=key,source=KEY_URL,
                                             rationale=src))
                db.add(q)
                db.flush()
                for pos,image in enumerate(images):
                    db.add(QuestionCrop(question_id=qid,position=pos,content=image))
        if set(seen)!=ids or len(seen)!=82:
            raise ValueError("Cadernos incompletos")


def populate(engine):
    import logging
    import httpx
    def fetch(url):
        response = httpx.get(url,timeout=20)
        response.raise_for_status()
        return response.content
    try:
        seed(engine,fetch)
    except Exception:
        logging.exception("Carga FGV revertida")
