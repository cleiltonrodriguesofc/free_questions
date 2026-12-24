from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.core.infrastructure.database.models import Base, StudyAnswerModel, QuestionModel, SubjectModel
from app.core.application.use_cases.contest import band, education, matches, selection


def test_profiles():
    for profile in ('bnb-dev','bnb-infra'):
        assert matches(profile,'Português','')
        assert matches(profile,'Estatística','Probabilidade')
        assert not matches(profile,'Estatística','Regressão')
    assert matches('bnb-dev','Engenharia de Software','')
    assert not matches('bnb-infra','Engenharia de Software','')
    assert matches('bnb-infra','Redes de Computadores','')
    assert education('(CESPE / PF / 2018)\nNível superior', 2018) == 'unknown'
    assert education('(FCC / Nível médio / 2017)', 2017) == 'lower'
    assert band(4,0) == 'unknown'
    assert band(10,5) == 'medium'
    assert band(10,8) == 'easy'


def test_independent_filters():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(SubjectModel(id=1,name='Português',slug='pt',phase='1',day=1))
        for n in (1,2):
            db.add(QuestionModel(id=n,subject_id=1,year=2022,statement='(CESPE / BNB / 2022)' if n==1 else 'Texto'))
        for i in range(1,6):
            db.add(StudyAnswerModel(user_id=i,question_id=2,is_correct=i<3))
        db.add(StudyAnswerModel(user_id=5,question_id=2,is_correct=True))
        db.commit()
        assert selection(db,'bnb-dev','higher','') == [1]
        assert selection(db,'bnb-dev','','medium') == [2]
        assert selection(db,'bnb-dev','higher','hard') == []
        assert selection(db,'','higher','unknown') == [1]
