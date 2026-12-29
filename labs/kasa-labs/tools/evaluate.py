"""Intelligibility check: synthesize test sentences, transcribe them with a speech recognizer, report word errors."""
import re, sys, time, json
import numpy as np
from kasa_labs.engine import synthesize, Voice

SENTENCES = [
    "The birch canoe slid on the smooth planks.",
    "Glue the sheet to the dark blue background.",
    "It's easy to tell the depth of a well.",
    "These days a chicken leg is a rare dish.",
    "Rice is often served in round bowls.",
    "The juice of lemons makes fine punch.",
    "The box was thrown beside the parked truck.",
    "The hogs were fed chopped corn and garbage.",
    "Four hours of steady work faced us.",
    "A large size in stockings is hard to sell.",
    "Open the file menu and choose save as.",
    "You have three new messages from Kofi.",
    "Press enter to activate the button.",
    "The battery is at forty two percent.",
    "Heading level two, settings and privacy.",
    "Link, read more about this story.",
    "The small pup gnawed a hole in the sock.",
    "The fish twisted and turned on the bent hook.",
    "Press the pants and sew a button on the vest.",
    "The swan dive was far short of perfect.",
    "The beauty of the view stunned the young boy.",
    "Two blue fish swam in the tank.",
    "Her purse was full of useless trash.",
    "The colt reared and threw the tall rider.",
    "It snowed, rained, and hailed the same morning.",
    "Read verse out loud for pleasure.",
    "Checkbox, remember me, not checked.",
    "Downloading update, fifty percent complete.",
    "Kasa screen reader is ready.",
    "Close the window and go back to the desktop.",
    "The wide road shimmered in the hot sun.",
    "The lazy cow lay in the cool grass.",
    "Lift the square stone over the fence.",
    "The rope will bind the seven books at once.",
    "Hop over the fence and plunge in.",
    "The friendly gang left the drug store.",
    "Mesh wire keeps chicks inside.",
    "The frosty air passed through the coat.",
    "The crooked maze failed to fool the mouse.",
    "Adding fast leads to wrong sums.",
    "The show was a flop from the very start.",
    "A saw is a tool used for making boards.",
    "The wagon moved on well oiled wheels.",
    "March the soldiers past the next hill.",
    "A cup of sugar makes sweet fudge.",
    "Place a rosebush near the porch steps.",
    "Both lost their lives in the raging storm.",
    "We talked of the side show in the circus.",
    "Use a pencil to write the first draft.",
    "He ran half way to the hardware store.",
    "Edit box, type your password.",
    "Menu bar, file, edit, view, help.",
    "Twelve unread emails in your inbox.",
    "The volume is set to eighty.",
    "Search results, ten items found.",
    "Shutting down your computer.",
    "Opening Microsoft Word document.",
    "Tab key moves to the next control.",
    "Insert the disk and wait a moment.",
    "Wi-Fi connected, signal strength good.",
]

def words(s):
    from kasa_labs.text import normalize
    return re.sub(r"[^a-z ]", " ", normalize(s.lower().replace("%", " percent"))).split()

def wer(ref, hyp):
    r, h = words(ref), words(hyp)
    d = np.zeros((len(r) + 1, len(h) + 1), int); d[:, 0] = range(len(r) + 1); d[0, :] = range(len(h) + 1)
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            d[i, j] = min(d[i-1, j] + 1, d[i, j-1] + 1, d[i-1, j-1] + (r[i-1] != h[j-1]))
    return d[-1, -1], len(r)

def run(voice=None, show=True, model=None):
    from faster_whisper import WhisperModel
    model = model or WhisperModel("base.en", device="cpu", compute_type="int8")
    errs = total = 0; synth_ms = audio_s = 0.0
    for s in SENTENCES:
        t = time.time(); pcm = synthesize(s, voice); synth_ms += (time.time() - t) * 1000
        audio_s += len(pcm) / 22050
        audio = pcm.astype(np.float32) / 32768.0
        # Whisper wants 16 kHz.
        idx = np.arange(0, len(audio), 22050 / 16000); audio16 = np.interp(idx, np.arange(len(audio)), audio).astype(np.float32)
        segs, _ = model.transcribe(audio16, language="en", beam_size=5, without_timestamps=True,
                                   condition_on_previous_text=False, initial_prompt=None)
        hyp = " ".join(x.text for x in segs).strip()
        e, n = wer(s, hyp); errs += e; total += n
        if show: print(f"{e:2d}/{n:2d}  {s}  ->  {hyp}")
    print(f"WER {errs/total:.1%}  ({errs}/{total}); synth {synth_ms/audio_s:.1f} ms per second of audio")
    return errs / total, model

if __name__ == "__main__":
    run()
