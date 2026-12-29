from pycchat.engine.ordering import BodyRecord, Historesis, order_avatars, update_historesis


def test_order_avatars_returns_all_and_sets_flip():
    hist = {}
    bdys = [BodyRecord('alice'), BodyRecord('bob'), BodyRecord('carol')]
    placed = order_avatars(bdys, hist)
    assert len(placed) == 3
    assert {r.avatar_key for r in placed} == {'alice', 'bob', 'carol'}
    assert all(isinstance(r.flip, bool) for r in placed)


def test_update_historesis_records_neighbors_and_dir():
    hist = {}
    placed = [BodyRecord('a', flip=False), BodyRecord('b', flip=True), BodyRecord('c', flip=False)]
    update_historesis(placed, hist)
    assert hist['a'].last_dir is False
    assert hist['a'].last_left == 'b'
    assert hist['a'].last_right is None
    assert hist['b'].last_left == 'c'
    assert hist['b'].last_right == 'a'
    assert hist['c'].last_right == 'b'
    assert hist['c'].last_left is None


def test_ordering_uses_historesis_for_stability():
    # With existing historesis, ordering should prefer previous neighbors (lower penalty)
    hist = {
        'alice': Historesis(last_dir=False, last_left='bob', last_right=None),
        'bob': Historesis(last_dir=True, last_left=None, last_right='alice'),
    }
    bdys = [BodyRecord('alice'), BodyRecord('bob')]
    placed = order_avatars(bdys, hist)
    assert [r.avatar_key for r in placed] == ['alice', 'bob']


def test_eval_pair_talk_to_penalizes_facing_away():
    # Ported from EvalPair: if talking to b2 and facing away, heavy penalty.
    from pycchat.engine.ordering import eval_pair, BodyRecord
    a = BodyRecord('alice', flip=True, talk_to=['bob'])   # facing "left" (True) in our representation
    b = BodyRecord('bob', flip=False)
    # delta_placement > 0 means desired_dir False (facing right)
    penalty_facing_away = eval_pair(BodyRecord('alice', flip=True, talk_to=['bob']), b, 1)
    penalty_facing_toward = eval_pair(BodyRecord('alice', flip=False, talk_to=['bob']), b, 1)
    assert penalty_facing_away > penalty_facing_toward
