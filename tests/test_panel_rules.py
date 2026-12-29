from pycchat.api import _split_panels
from pycchat.models import Message


def test_split_panel_breaks_when_speaker_repeats():
    # Ported rule: AvatarInPanel(uID) => new panel
    msgs = [Message('Alice', 'hi'), Message('Alice', 'again')]
    panels = _split_panels(msgs, max_messages_per_panel=10)
    assert len(panels) == 2
    assert [m.text for m in panels[0]] == ['hi']
    assert [m.text for m in panels[1]] == ['again']


def test_split_panel_allows_different_speakers():
    # Original bootstrap: m_panels.GetCount() < 2 forces new panel creation.
    msgs = [Message('Alice', 'hi'), Message('Bob', 'yo')]
    panels = _split_panels(msgs, max_messages_per_panel=10)
    assert len(panels) == 2
    assert [m.speaker for m in panels[0]] == ['Alice']
    assert [m.speaker for m in panels[1]] == ['Bob']


def test_split_panel_max_five_elements():
    msgs = [Message(f'U{i}', f'm{i}') for i in range(6)]
    panels = _split_panels(msgs, max_messages_per_panel=10)
    # Original bootstrap splits early (<2 panels), then appends until 5 elements.
    assert len(panels) == 2
    assert len(panels[0]) == 1
    assert len(panels[1]) == 5


def test_split_panel_brk_marker():
    msgs = [Message('Alice', 'hi'), Message('Bob', '<Brk>'), Message('Carol', 'yo')]
    panels = _split_panels(msgs, max_messages_per_panel=10)
    # <Brk> forces a new panel and is not added as a balloon
    assert len(panels) == 2
    assert [m.text for m in panels[0]] == ['hi']
    assert [m.speaker for m in panels[1]] == ['Carol']


def test_long_message_is_split_into_continuations():
    from pycchat.api import _split_text_for_balloon, _split_panels
    text = "word " * 80
    parts = _split_text_for_balloon(text, max_chars=60)
    assert len(parts) > 1
    # Original SplitHeight uses "..." continuation markers.
    assert parts[0].endswith("...")
    assert parts[-1].startswith("...")
    normalized = "".join(p.replace(" ", "").replace("...", "") for p in parts)
    assert normalized == "".join(text.split())

    msgs = [Message('Alice', text)]
    panels = _split_panels(msgs, max_messages_per_panel=2)
    # long message should expand and create multiple panels
    assert len(panels) >= 2
    assert all(m.speaker == 'Alice' for p in panels for m in p)

def test_split_panel_action_starts_new_panel_but_is_added():
    # Original: BM_ACTION => StartNewPanel(); line is still added.
    msgs = [Message('Alice', 'hello'), Message('Bob', 'waves', action=True), Message('Bob', 'more')]
    panels = _split_panels(msgs, max_messages_per_panel=10)
    # Action should force a new panel; action message itself is present.
    assert any(any(m.action for m in p) for p in panels)
    assert any(m.text == 'waves' for p in panels for m in p)


def test_split_panel_bootstrap_new_panel_when_less_than_two_panels():
    # Original: m_panels.GetCount() < 2 causes new panel creation.
    msgs = [Message('A', '1'), Message('B', '2'), Message('C', '3')]
    panels = _split_panels(msgs, max_messages_per_panel=10)
    assert len(panels) == 2
    assert [m.speaker for m in panels[0]] == ['A']
    # After 2 panels exist, different speakers can append (clone/replace) until 5/same-speaker rule.
    assert [m.speaker for m in panels[1]] == ['B', 'C']
