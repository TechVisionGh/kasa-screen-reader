"""The Getting started tutorial: a readable, listenable guide to Kasa, opened from Kasa+F1 and the Help menu.

It is one self-contained HTML page. A new user can READ it by arrowing through the headings and paragraphs with
their screen reader, or LISTEN to it: the page has Play, Pause and Stop buttons that read the whole guide aloud in
the browser's own voice, so someone who cannot yet drive a screen reader can still learn how. The page holds its
place when the reader switches to another tab and comes back; listening pauses while the tab is away and offers to
carry on when they return. Modelled on NVDA's Basic Training / User Guide and the JAWS getting-started help.
"""

TITLE = "Kasa Screen Reader — Getting started"


# The sections, as (heading, list-of-paragraphs). Kept here as data so the page and the tests read the same source.
SECTIONS = (
    ("What is Kasa Screen Reader", (
        "Kasa is a free screen reader for Windows. A screen reader speaks what is on the screen, so you can use a "
        "computer by listening instead of looking. Kasa reads menus, buttons, web pages, documents and messages "
        "aloud, and tells you what you are typing.",
        "Kasa is free and open source. Anyone may use it, share it and build on it. It works alongside the programs "
        "you already use, like your web browser, WhatsApp and Microsoft Word.",
    )),
    ("The Kasa key", (
        "Most Kasa commands start with the Kasa key. On a desktop keyboard the Kasa key is the Insert key, near the "
        "Home and Delete keys. On a laptop the Kasa key is Caps Lock. Throughout this guide, when you read \"Kasa\" "
        "in a command, press that key.",
        "For example, \"Kasa plus T\" means hold the Kasa key and press the letter T. That command reads the title "
        "of the window you are in.",
        "You can choose which keyboard layout Kasa uses so its commands feel like the screen reader you already "
        "know. Open Kasa settings and look for Keyboard profile.",
    )),
    ("Starting Kasa", (
        "If Kasa is installed, you can start it from the Start menu: press the Windows key, type the word Kasa, and "
        "press Enter. Kasa says a short greeting when it is ready.",
        "You can also set Kasa to start by itself every time you sign in to Windows, so it is always waiting for "
        "you. That setting is in Kasa settings.",
        "To start or restart Kasa's speech at any time, press Control plus Alt plus K.",
    )),
    ("Stopping Kasa", (
        "To close Kasa, press Kasa plus F4, or open the Kasa menu and choose Exit Kasa. The Kasa menu opens with "
        "Kasa plus N.",
        "If speech ever stops or sounds stuck, you do not have to close Kasa. Press Control plus Alt plus K to "
        "restart just the speech, and keep working.",
    )),
    ("Reading what is on the screen", (
        "To hear the control you are on right now, such as the button or box that has focus, press Kasa plus Up "
        "Arrow.",
        "To read everything from where you are to the end, press Kasa plus Down Arrow. This is called Say All. "
        "Press any key to stop it.",
        "As you move with the arrow keys, the Tab key and the normal Windows keys, Kasa reads each line, link or "
        "button you land on. You do not need a special command for this; it happens as you move.",
    )),
    ("Moving around a program", (
        "Use the Tab key to move forward through the buttons and boxes in a window, and Shift plus Tab to move "
        "back. Kasa reads each one and whether it is a button, a check box, a menu and so on.",
        "In menus, use the Up and Down arrows to move through the choices and Enter to pick one. Press Escape to "
        "close a menu without choosing.",
        "To hear which window is in front, press Kasa plus T. To see a list of all open windows and switch between "
        "them, open the Kasa menu and choose Windows list.",
    )),
    ("Typing and spelling", (
        "As you type, Kasa can read each character, each word, both, or stay quiet. This is called typing echo, "
        "and you can change it in Kasa settings under Speech.",
        "To check what you have written, use the arrow keys to move through the text. Kasa reads the line, and you "
        "can move letter by letter with the Left and Right arrows to spell a word out.",
    )),
    ("Using the web", (
        "On a web page you can read with the Up and Down arrows, line by line. You can also jump by heading, by "
        "link and by other kinds of content using single letter keys, so you can skip to the part you want "
        "instead of reading the whole page.",
        "When you reach a box you need to type in, start typing; when you are done, carry on reading with the "
        "arrows. Kasa handles the switch for you.",
    )),
    ("Changing how Kasa sounds", (
        "Open Kasa settings with Kasa plus F2, or from the Kasa menu with Kasa plus N. In settings you can change "
        "the voice, how fast it talks, how much punctuation it reads, and much more.",
        "You can also download extra voices from the Kasa menu, under Download natural voices, if you would like a "
        "different sound.",
    )),
    ("Lessons and more help", (
        "This guide teaches the ideas. When you are ready to practise the keys with Kasa guiding you step by step, "
        "open the Kasa menu and choose Lessons.",
        "To see the full list of Kasa's commands and the keys that run them, open the Kasa menu and choose Read the "
        "command list. You can arrow through every command and type a letter to jump.",
        "You can open this Getting started guide again at any time by pressing Kasa plus F1, or from the Kasa menu "
        "under Help. Welcome to Kasa.",
    )),
)


def _escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _sections_html() -> str:
    blocks = []
    for index, (heading, paragraphs) in enumerate(SECTIONS, start=1):
        paras = "\n".join(f"      <p>{_escape(p)}</p>" for p in paragraphs)
        blocks.append(
            f'    <section aria-labelledby="h{index}">\n'
            f'      <h2 id="h{index}">{_escape(heading)}</h2>\n'
            f"{paras}\n"
            f"    </section>"
        )
    return "\n".join(blocks)


def page() -> str:
    """Return the complete tutorial page as one HTML string."""
    return _PAGE_TEMPLATE.replace("<!--SECTIONS-->", _sections_html()).replace("@@TITLE@@", _escape(TITLE))


# The listen controls use the browser's own speech (speechSynthesis), so the audio needs no files and works offline.
# Reading with a screen reader and the arrow keys works regardless, because the guide is ordinary headed HTML.
_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@@TITLE@@</title>
<style>
  :root { color-scheme: light dark; }
  body { font-family: Segoe UI, Arial, sans-serif; font-size: 1.15rem; line-height: 1.6;
         max-width: 44rem; margin: 0 auto; padding: 1.5rem; }
  h1 { font-size: 1.9rem; }
  h2 { font-size: 1.4rem; margin-top: 2rem; border-bottom: 2px solid currentColor; padding-bottom: .2rem; }
  p { margin: .6rem 0; }
  .listen { position: sticky; top: 0; background: Canvas; padding: .75rem 0; margin-bottom: 1rem;
            border-bottom: 3px solid currentColor; }
  .listen button { font-size: 1.1rem; padding: .5rem 1rem; margin: .2rem .4rem .2rem 0; cursor: pointer; }
  button:focus, a:focus, section:focus { outline: 3px solid Highlight; outline-offset: 2px; }
  .reading { outline: 3px solid Highlight; outline-offset: 2px; }
  #status { margin-top: .4rem; font-size: 1rem; }
</style>
</head>
<body>
  <h1>@@TITLE@@</h1>
  <div class="listen" role="region" aria-label="Listen to this guide">
    <button id="play" type="button">Play</button>
    <button id="pause" type="button">Pause</button>
    <button id="stop" type="button">Stop</button>
    <p id="status" role="status" aria-live="polite">You can read this guide with your arrow keys, or press Play to
      listen to it read aloud.</p>
  </div>
  <main>
<!--SECTIONS-->
  </main>
<script>
(function () {
  "use strict";
  var synth = window.speechSynthesis;
  var status = document.getElementById("status");
  var playBtn = document.getElementById("play");
  var pauseBtn = document.getElementById("pause");
  var stopBtn = document.getElementById("stop");
  var blocks = Array.prototype.slice.call(document.querySelectorAll("main h2, main p"));
  var current = 0;
  var playing = false;

  function say(msg) { if (status) { status.textContent = msg; } }

  if (!synth || typeof window.SpeechSynthesisUtterance === "undefined") {
    // No speech in this browser: the guide is still fully readable with a screen reader and the arrow keys.
    playBtn.disabled = pauseBtn.disabled = stopBtn.disabled = true;
    say("Listening is not available in this browser, but you can read the guide with your arrow keys.");
    return;
  }

  function clearMark() {
    blocks.forEach(function (b) { b.classList.remove("reading"); });
  }

  function speakFrom(index) {
    if (index >= blocks.length) { stopAll(); say("End of the guide."); return; }
    current = index;
    clearMark();
    var node = blocks[current];
    node.classList.add("reading");
    try { node.scrollIntoView({ block: "center" }); } catch (e) {}
    var u = new SpeechSynthesisUtterance(node.textContent);
    u.rate = 1.0;
    u.onend = function () { if (playing) { speakFrom(current + 1); } };
    synth.speak(u);
  }

  function startPlaying() {
    if (playing && synth.paused) { synth.resume(); say("Playing."); return; }
    if (playing) { return; }
    playing = true;
    say("Playing. Press Pause to pause, or Stop to stop.");
    try { synth.cancel(); } catch (e) {}
    speakFrom(current);
  }

  function pausePlaying() {
    if (playing && !synth.paused) { synth.pause(); say("Paused. Press Play to carry on."); }
  }

  function stopAll() {
    playing = false;
    try { synth.cancel(); } catch (e) {}
    clearMark();
    current = 0;
    say("Stopped. Press Play to listen from the start.");
  }

  playBtn.addEventListener("click", startPlaying);
  pauseBtn.addEventListener("click", pausePlaying);
  stopBtn.addEventListener("click", stopAll);

  // Hold the person's place: pause while the tab is away, and carry on reading when they come back.
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      if (playing && !synth.paused) { synth.pause(); }
    } else {
      if (playing && synth.paused) { synth.resume(); say("Welcome back. Carrying on."); }
    }
  });
})();
</script>
</body>
</html>
"""
