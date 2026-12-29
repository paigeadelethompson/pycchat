from pycchat.engine.textlayout import (
    FormatRun,
    PullFormattingOffsets,
    PushFormattingOffsets,
    CutFormattingArray,
    bURLPresent,
    create_url_array,
    wLink,
)


def test_pull_push_cut_formatting_offsets():
    runs = [FormatRun(offset=0, format=0), FormatRun(offset=5, format=wLink), FormatRun(offset=10, format=0)]
    pulled = PullFormattingOffsets(runs, 5)
    assert pulled is not None
    assert [(r.offset, r.format) for r in pulled] == [(0, wLink), (5, 0)]

    # PushFormattingOffsets mutates in place
    runs2 = [FormatRun(offset=0, format=0), FormatRun(offset=2, format=wLink)]
    PushFormattingOffsets(runs2, 3)
    assert [(r.offset, r.format) for r in runs2] == [(3, 0), (5, wLink)]

    cut = CutFormattingArray(runs, 6)
    assert [(r.offset, r.format) for r in cut] == [(0, 0), (5, wLink)]


def test_burlpresent_and_create_url_array():
    text = "see http://example.com now"
    runs = [FormatRun(offset=0, format=0), FormatRun(offset=4, format=wLink), FormatRun(offset=22, format=0)]
    assert bURLPresent(runs) is True
    urls = create_url_array(text, runs, szURLStart=None)
    assert urls[0] == "http://example.com"
