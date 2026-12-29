from __future__ import annotations

import math
import re
from dataclasses import dataclass

PI = math.pi

# Emotion values from original avatar.h
EM_HAPPY = 0 * 2 * PI / 8
EM_COY = 1 * 2 * PI / 8
EM_BORED = 2 * 2 * PI / 8
EM_SCARED = 3 * 2 * PI / 8
EM_SAD = 4 * 2 * PI / 8
EM_ANGRY = 5 * 2 * PI / 8
EM_SHOUT = 6 * 2 * PI / 8
EM_LAUGH = 7 * 2 * PI / 8
EM_NEUTRAL = 0.0

NEMOTIONS = 8

EM_WAVE = 1001.0
EM_POINTOTHER = 1002.0
EM_POINTSELF = 1003.0
EM_DOUBLEPOINT = 1004.0
EM_SHRUG = 1005.0
EM_3QRWALK = 1006.0
EM_SIDEWALK = 1007.0
EM_3QFWALK = 1008.0

NAME_TO_EMOTION = {
    'happy': EM_HAPPY,
    'coy': EM_COY,
    'bored': EM_BORED,
    'scared': EM_SCARED,
    'sad': EM_SAD,
    'angry': EM_ANGRY,
    'shout': EM_SHOUT,
    'laugh': EM_LAUGH,
    'neutral': EM_NEUTRAL,
    'wave': EM_WAVE,
    'pointother': EM_POINTOTHER,
    'pointself': EM_POINTSELF,
    'doublepoint': EM_DOUBLEPOINT,
    'shrug': EM_SHRUG,
    'walk': EM_3QFWALK,
    '3qfwalk': EM_3QFWALK,
    '3qrwalk': EM_3QRWALK,
    'sidewalk': EM_SIDEWALK,
}


@dataclass
class EmotionResult:
    emotion: float
    intensity: float
    label: str


# Text cues inspired by Comic Chat paper (section 4.1) and common Comic Chat behavior.
_EMOTICON_RULES = [
    (re.compile(r':-\)|:\)|:D|:>\]|:o\)|\^_\^'), (EM_HAPPY, 0.8, 'happy')),
    (re.compile(r':-\(|:\(|;\(|:\['), (EM_SAD, 0.8, 'sad')),
    (re.compile(r';-\)|;\)|;D'), (EM_COY, 0.7, 'coy')),
    (re.compile(r':-O|:O|:o|=-O', re.I), (EM_SCARED, 0.8, 'scared')),
    (re.compile(r'>:\(|:@|X-\(|X\('), (EM_ANGRY, 0.8, 'angry')),
    (re.compile(r':-P|:P|;P', re.I), (EM_COY, 0.6, 'coy')),
    (re.compile(r'LOL|ROFL|LMAO|HAHA|HEHE|TEEHEE', re.I), (EM_LAUGH, 0.9, 'laugh')),
]

_WORD_RULES = [
    (re.compile(r'\b(hi|hello|hey|howdy|welcome|bye|goodbye|cya|later)\b', re.I), (EM_WAVE, 1.0, 'wave')),
    (re.compile(r'\b(yes|yeah|yep|yup|ok|okay|sure)\b', re.I), (EM_HAPPY, 0.5, 'happy')),
    (re.compile(r'\b(no|nope|nah)\b', re.I), (EM_SAD, 0.4, 'sad')),
    (re.compile(r'\b(um+|uh+|hmm+|er+)\b', re.I), (EM_BORED, 0.5, 'bored')),
    (re.compile(r'\b(ouch|yikes|eek|gasp|wow)\b', re.I), (EM_SCARED, 0.7, 'scared')),
    (re.compile(r'\b(shrug|dunno)\b', re.I), (EM_SHRUG, 1.0, 'shrug')),
    (re.compile(r'\b(you)\b', re.I), (EM_POINTOTHER, 0.6, 'pointother')),
    (re.compile(r"\b(i|i'm|i'll|me|my|mine)\b", re.I), (EM_POINTSELF, 0.5, 'pointself')),
]


def infer_emotion(text: str, explicit: str | None = None) -> EmotionResult:
    if explicit:
        key = explicit.strip().lower()
        if key in NAME_TO_EMOTION:
            return EmotionResult(NAME_TO_EMOTION[key], 1.0, key)
        # try to parse numeric
        try:
            return EmotionResult(float(key), 1.0, key)
        except Exception:
            pass

    t = text or ''
    # Emoticons first
    for pat, (emo, inten, label) in _EMOTICON_RULES:
        if pat.search(t):
            return EmotionResult(emo, inten, label)

    # Punctuation / style cues
    if '!!' in t or re.search(r'!{2,}', t):
        return EmotionResult(EM_SHOUT, 1.0, 'shout')
    if re.search(r'\?\?+', t):
        return EmotionResult(EM_SCARED, 0.6, 'scared')
    if t.strip().endswith('!'):
        # shouting/excitement - but not as strong
        # ALL CAPS + exclamation = shout
        letters = [c for c in t if c.isalpha()]
        if letters and sum(1 for c in letters if c.isupper()) / len(letters) > 0.8 and len(letters) > 2:
            return EmotionResult(EM_SHOUT, 0.9, 'shout')
        return EmotionResult(EM_HAPPY, 0.7, 'happy')
    if t.strip().endswith('?'):
        return EmotionResult(EM_COY, 0.4, 'coy')

    # ALL CAPS indicates shouting (paper)
    letters = [c for c in t if c.isalpha()]
    if len(letters) >= 4 and sum(1 for c in letters if c.isupper()) / len(letters) > 0.9:
        return EmotionResult(EM_SHOUT, 0.8, 'shout')

    # Word rules
    for pat, (emo, inten, label) in _WORD_RULES:
        if pat.search(t):
            return EmotionResult(emo, inten, label)

    # default
    return EmotionResult(EM_NEUTRAL, 0.0, 'neutral')


def emotion_to_float(index: int) -> float:
    table = [0.0,
        EM_HAPPY, EM_COY, EM_BORED, EM_SCARED, EM_SAD, EM_ANGRY, EM_SHOUT, EM_LAUGH,
        EM_NEUTRAL, EM_WAVE, EM_POINTOTHER, EM_POINTSELF, EM_DOUBLEPOINT, EM_SHRUG,
        EM_3QRWALK, EM_SIDEWALK, EM_3QFWALK,
    ]
    if 0 <= index < len(table):
        return table[index]
    return 0.0
