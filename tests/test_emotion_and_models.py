from PIL import Image

from pycchat.engine.emotion import (
    EM_ANGRY,
    EM_HAPPY,
    EM_LAUGH,
    EM_NEUTRAL,
    EM_SCARED,
    EM_SHOUT,
    EM_WAVE,
    infer_emotion,
)
from pycchat.models import Message, Panel, Strip


def test_infer_emotion_explicit():
    r = infer_emotion('anything', explicit='happy')
    assert r.label == 'happy'
    assert r.emotion == EM_HAPPY


def test_infer_emotion_keywords_and_punct():
    assert infer_emotion('hello there').emotion == EM_WAVE
    assert infer_emotion('HAHA that is funny').emotion == EM_LAUGH
    assert infer_emotion('WHAT!!').emotion == EM_SHOUT
    assert infer_emotion('hmm...').emotion != EM_NEUTRAL
    assert infer_emotion('ok then').label in ('happy','sad','coy','neutral','wave','bored','scared','shout','laugh','pointother','pointself','shrug')


def test_infer_emotion_all_caps_and_question():
    assert infer_emotion('THIS IS LOUD').emotion == EM_SHOUT
    assert infer_emotion('really?').label == 'coy'


def test_models_defaults():
    m = Message('Alice', 'hi')
    assert m.mode == 'say'
    assert m.action is False
    assert m.talk_to is None
    p = Panel(image=Image.new('RGB',(10,10),'white'), speakers=['Alice'])
    s = Strip(panels=[p], image=p.image)
    assert s.panels[0].speakers == ['Alice']
