from app.core.application.use_cases.practice_queue import rounds


def test_balanced_draw():
    rows = [(i, i//10) for i in range(23)]
    batches = rounds(rows, [], 1, True)
    assert [sum(i//10 == j for i in batches[0]) for j in range(3)] == [5,5,3]
    assert sorted(sum(batches, [])) == list(range(23))
    assert rounds(rows[::-1], [], 1, True) == batches
    assert rounds(rows, [], 2, True) != batches


def test_queue_and_retry():
    rows = [(i, 1) for i in range(42)]
    initial = rounds(rows, [], 1, False)
    first = initial[0][0]
    assert rounds(rows, [(first, True)], 1, False)[-1][-1] == first
    wrong = [(first, False)]
    answers = [(i, True) for i in range(100,120)]
    assert first not in sum(rounds(rows, answers[1:]+wrong, 1, False), [])
    assert rounds(rows, answers+wrong, 1, True)[0][0] == first
    assert rounds(rows, [(first, True)]+answers+wrong, 1, True)[-1][-1] == first
