import numpy as np
from kasa_labs.engine import Voice, synthesize
from kasa_labs.text import normalize, phrases, pronounce


def test_speaks_audible_audio_quickly():
    import time
    synthesize("warm up")
    t = time.perf_counter()
    pcm = synthesize("You have three new messages.")
    assert (time.perf_counter() - t) < 0.2
    assert 1.0 < len(pcm) / 22050 < 4.0
    assert np.abs(pcm).max() > 3000 and np.abs(pcm).max() < 32767


def test_faster_rate_is_shorter():
    slow = len(synthesize("The quick brown fox jumps over the lazy dog."))
    fast = len(synthesize("The quick brown fox jumps over the lazy dog.", Voice(rate=2.0)))
    assert fast < slow * 0.65


def test_text_normalization():
    assert normalize("42%").split() == ["forty", "two", "percent"]
    assert normalize("3.5").split() == ["three", "point", "five"]
    assert phrases("Hello, world. Ready?") == [(["hello"], ","), (["world"], "."), (["ready"], "?")]


def test_pronunciation_dictionary_and_rules():
    assert pronounce("hello") == ("HH", "AH0", "L", "OW1")
    assert pronounce("kasascreen")  # not a word: split or rules, never empty
    assert pronounce("xyz")         # no vowels: spelled


def test_empty_text_is_silent():
    assert len(synthesize("")) == 0
    assert len(synthesize("...")) == 0


def test_british_english():
    from kasa_labs.accents import to_british
    assert to_british("car", pronounce("car")) == ["K", "AAB1"]
    assert to_british("hot", pronounce("hot"))[1] == "OH1"
    assert to_british("very", pronounce("very")) == ["V", "EH1", "R", "IY0"]   # r before a vowel stays
    assert len(synthesize("Can you hear the difference?", Voice(accent="uk"))) > 0
