"""Builds the Kasa Screen Reader hub (kasa.netwavesolution.net) as one Cloudflare Worker: three accessible pages,
and /download, which streams the newest installer (from the pinned GitHub commit) under this address."""
import html, json, pathlib

KEYS = [
 ("Basics", [("Control","Stop speech"),("Shift","Pause or resume speech"),
   ("Ctrl+Alt+K","Start Kasa (if Kasa is on, restart the speech)"),("Kasa+Q","Turn Kasa off (press twice to confirm)"),
   ("Kasa+F1","Keyboard help"),("Kasa+1","Keyboard help mode: press keys to hear what they do"),
   ("Kasa+U","Check for updates"),("Kasa+Alt+S","Start Kasa by itself when you sign in to Windows (on or off)"),("Kasa+Ctrl+K","Restart speech"),("Kasa+Ctrl+S","Kasa settings: keyboard layout, start at sign in, mouse, hints and more"),("Kasa+Alt+J","Join the Kasa testers community on WhatsApp"),("Kasa+Shift+H","Usage hints on or off, for example Press Enter to open"),("Kasa+Ctrl+F12","Send a problem report to the maker (asks you first, nothing you read is sent)"),("Kasa+Alt+F12","Share a small daily health summary (on or off, off unless you turn it on)")]),
 ("Reading", [("Kasa+Up","Read the focused item again"),("Kasa+Down","Say all: read on until you press a key"),
   ("Kasa+L","Current line (twice: spell it)"),("Kasa+K","Current word (twice: spell it)"),
   ("Kasa+Full stop","Current letter (twice: phonetic, as in alpha)"),("Kasa+Tab","Where am I"),
   ("Kasa+T","Window title"),("Kasa+Shift+T","Time, date and battery"),("Kasa+R","Repeat the last thing said"),
   ("Kasa+Ctrl+R","Repeat what was interrupted"),("Kasa+H","Speech history"),
   ("Kasa+Shift+Up, Kasa+Shift+Down","Step through recent speech"),("Kasa+F","Formatting at the cursor")]),
 ("Speech and voice", [("Kasa+Page Up, Kasa+Page Down","Faster or slower"),
   ("Kasa+Ctrl+Left, Kasa+Ctrl+Right","Choose a voice setting"),("Kasa+Ctrl+Up, Kasa+Ctrl+Down","Change that setting"),
   ("Kasa+Shift+V","Choose another voice"),("Kasa+P","Punctuation level"),("Kasa+2","Echo each character on or off"),
   ("Kasa+3","Echo each word on or off"),("Kasa+Ctrl+P","Keep the current speech rate for this program"),
   ("Kasa+Shift+D","Pronunciation dictionary: teach Kasa how a word should sound, hear it, keep it")]),
 ("Web pages (browse mode)", [("Kasa+Space","Switch between browse mode and focus mode"),
   ("Enter on a text box","Start typing there; Escape goes back to browse mode"),
   ("H, K, F, B, T, L, G, D","Next heading, link, form field, button, table, list, graphic, landmark (add Shift to go back)"),
   ("Ctrl+Left, Ctrl+Right","Move by word"),("Ctrl+Up, Ctrl+Down","Move by paragraph"),
   ("Shift with the arrows","Select text"),("Ctrl+C","Copy the selection"),("Ctrl+Alt+arrows","Move around a table"),
   ("Kasa+F7","List of headings, links and fields"),("Kasa+Ctrl+F, Kasa+F3","Find, find next"),
   ("Kasa+F11","List of browser tabs"),("Kasa+F9, Kasa+F10","Mark the start of text, copy from the mark to here")]),
 ("WhatsApp", [("Kasa+Alt+W","Newest message received"),("Kasa+Shift+W","Messages received in this chat"),
   ("Kasa+Alt+H","Recent announcements from all chats"),("Kasa+Ctrl+W","Automatic chat reading on or off"),
   ("Ctrl+W","Close the chat"),("Ctrl+C on a message","Copy the whole message"),("Enter on a message","Reply to it (Shift+Enter: its options)"),("Kasa+Alt+A, Kasa+Alt+E","Answer a call, end or decline a call"),("Kasa+Alt+Space","Play or pause a voice message"),("Kasa+Alt+M, Kasa+Alt+Enter","Record a voice message, send it"),("Kasa+Shift+U","Say or hide the phone numbers of group senders not in your contacts")]),
 ("Pictures and text recognition", [("Automatic","Pictures, stickers and GIFs are described when you reach them"),
   ("Kasa+Shift+I","Describe the picture you are on"),("Kasa+O","Read the words in a picture or control"),
   ("Kasa+Alt+P","Read a scanned PDF, every page"),("Kasa+Alt+D","Describe the scene of the video you are watching"),("Kasa+Shift+O","Keep reading new text in this window")]),
 ("Exploring", [("Kasa+N","Explore the screen without moving focus"),("Kasa+Ctrl+M","Read what is under the mouse"),
   ("Kasa+Ctrl+L","Give a button your own name")]),
 ("History and tools", [("Kasa+Shift+N","Notification history"),("Kasa+Alt+V","Clipboard history"),
   ("Kasa+Ctrl+T","Talking clock"),("Kasa+4","Check an amount in words and digits"),
   ("Kasa+F12","Save a note of a problem at the exact place it happens")]),
]

CSS = """
:root{--bg:#0e1726;--panel:#16233a;--text:#f4f6fb;--muted:#c9d2e3;--accent:#ffcc4d;--link:#9fd0ff}
*{box-sizing:border-box}html{font-size:112.5%}
body{margin:0;background:var(--bg);color:var(--text);font-family:"Segoe UI",system-ui,Arial,sans-serif;line-height:1.6}
a{color:var(--link)}a:hover,a:focus{color:var(--accent)}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
.skip{position:absolute;left:-999px}.skip:focus{left:1rem;top:1rem;background:var(--accent);color:#000;padding:.5rem 1rem;z-index:9}
header,main,footer{max-width:60rem;margin:0 auto;padding:1rem 1.25rem}
header{display:flex;flex-wrap:wrap;gap:1rem;align-items:center;justify-content:space-between}
.brand{font-size:1.4rem;font-weight:700;color:var(--text);text-decoration:none}
nav ul{list-style:none;display:flex;flex-wrap:wrap;gap:1.25rem;margin:0;padding:0}
nav a[aria-current=page]{color:var(--accent);font-weight:700}
h1{font-size:2.2rem;line-height:1.2;margin:.5rem 0 1rem}h2{color:var(--accent);margin-top:2.2rem}
.card{background:var(--panel);border-radius:12px;padding:1.25rem 1.5rem;margin:1.25rem 0}.card h2{margin-top:0}
.button{display:inline-block;background:var(--accent);color:#111;font-weight:700;font-size:1.15rem;
 padding:.85rem 1.6rem;border-radius:10px;text-decoration:none}
.button:hover,.button:focus{background:#fff;color:#000}
.note{border-left:5px solid var(--accent);padding-left:1rem}
code,.mono{font-family:Consolas,monospace;word-break:break-all;color:var(--muted)}
table{width:100%;border-collapse:collapse;margin:.5rem 0 1.5rem}th,td{text-align:left;padding:.55rem .6rem;border-bottom:1px solid #2c3d5c;vertical-align:top}
th[scope=row]{white-space:nowrap;font-weight:600}caption{text-align:left;font-weight:700;color:var(--accent);font-size:1.15rem;padding:.4rem 0}
figure{margin:1rem 0}figcaption{color:var(--text);margin-top:.4rem}
footer{color:var(--muted);border-top:1px solid #2c3d5c;margin-top:2rem}
@media (prefers-reduced-motion:no-preference){.button{transition:background .15s}}
"""

def page(slug, title, body):
    nav = [("/", "Home"), ("/keys", "Keys"), ("/about", "About"), ("/download", "Download")]
    links = "".join(f'<li><a href="{h}"{" aria-current=page" if h == slug else ""}>{t}</a></li>' for h, t in nav)
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>
<meta name="description" content="Kasa Screen Reader: a free screen reader for Windows, built in Ghana for our community.">
<style>{CSS}</style></head><body>
<a class="skip" href="#main">Skip to main content</a>
<header><a class="brand" href="/">Kasa Screen Reader</a><nav aria-label="Main"><ul>{links}</ul></nav></header>
<main id="main" tabindex="-1">{body}</main>
<footer><p>Kasa Screen Reader is free. Made in Accra, Ghana by Benjamin Ofori (TechVision).
No tracking, no cookies, no adverts on this site.</p></footer></body></html>"""

home = page("/", "Kasa Screen Reader: free screen reader for Windows", """
<h1>Kasa Screen Reader</h1>
<p>A free screen reader for Windows 10 and 11, built in Ghana for our community. Kasa speaks what is on the screen
with the Eloquence voice, reads websites, WhatsApp, Word and scanned PDFs, and describes pictures.</p>
{{NOTICE}}
<div class="card"><h2 id="get">Get Kasa</h2>
<p>Version <strong>{{VERSION}}</strong>. About 13 MB. Windows 10 or 11.</p>
<p><a class="button" href="/download">Download Kasa {{VERSION}}</a></p>
<p>What is new: {{NOTES}}</p>
<details><summary>Check that your download is genuine</summary>
<p>The SHA-256 fingerprint of this version is <span class="mono">{{SHA}}</span>. Kasa's own updater checks it for you.</p></details></div>
<div class="card note"><h2>Please read: Kasa is still being tested</h2>
<p>Kasa is young. It is not yet as complete or as polished as NVDA or JAWS, and you will meet things that do not
work well. Keep your main screen reader installed and switch to Kasa when you want to test. Your feedback decides
what is fixed and built next.</p></div>
<h2>Install</h2>
<ol><li>Download Kasa and open the file.</li>
<li>Windows may say it does not recognise the app, because Kasa is not signed yet. Choose <strong>More info</strong>, then <strong>Run anyway</strong>.</li>
<li>The setup asks a few questions, as NVDA and JAWS do: start Kasa by itself when you sign in to Windows,
which Kasa key to use, updates and pictures. Choose with Space and the arrows, then press Enter.</li>
<li>Close NVDA or JAWS first: they use the same keys.</li>
<li>Press <strong>Ctrl+Alt+K</strong> to start Kasa. You hear a chime, then Kasa speaks.</li>
<li>From then on Kasa starts by itself when you sign in. When an update is ready, Kasa asks before installing it.
Kasa+U checks any time. The Kasa key is CapsLock or Insert.</li>
<li>Join the Kasa testers community on WhatsApp and tell us what works and what does not.</li></ol>
<div class="card note"><h2>Join the testers community</h2>
<p>After installing, please join our WhatsApp community and send your issues and ideas there. Tell us what you
expected, what Kasa did instead, and which program you were in. In Kasa, Kasa+Alt+J opens the community, and
Kasa+Ctrl+F12 sends a problem report straight to the maker.</p>
<p><a href="https://chat.whatsapp.com/BhE5xVMjQtr3GaxWLgdz4w" rel="noopener">Join the Kasa testers community on WhatsApp</a></p></div>
<h2>What Kasa does today</h2>
<ul><li>Speaks with the Eloquence voice, dictionaries included</li>
<li>Browse mode for websites, with quick keys for headings, links and fields, word and paragraph moves, selecting and copying</li>
<li>WhatsApp: new messages, Read more, stickers and emoji, Ctrl+W closes chats</li>
<li>Emoji read by name, for example "face with tears of joy" or "Ghana flag"</li>
<li>Pictures, stickers and GIFs described out loud, and words in pictures read</li>
<li>Pictures and text boxes in Word documents</li>
<li>Scanned PDFs read page by page, offline</li>
<li>Terminals and coding tools</li>
<li>Notification and clipboard history, talking clock, battery alerts</li>
<li>Notifications read in a different voice without moving you</li>
<li>Remembers your place on pages you visit again</li></ul>
<p><a href="/keys">See every key</a>.</p>
<h2>Picture descriptions</h2>
<p>For this testing period, pictures are described through a free online service. Only the picture is sent,
never your whole screen or a password field, and it is not stored. It may be busy at times or switched off later.
You can add your own free Gemini key with Kasa+Shift+K.</p>
<h2 id="feedback">Send feedback</h2>
<p>Use Kasa for a few days, then tell us what works, what failed (where you were and what you pressed), and
<strong>what you rely on in NVDA, JAWS, Narrator or TalkBack that you miss in Kasa</strong>. Press <strong>Kasa+F12</strong>
at the place a problem happens to save a note. Send feedback in the community group, or open an issue on
<a href="https://github.com/TechVisionGh/kasa-screen-reader/issues">the project page</a>.</p>
""")

rows = []
for cat, keys in KEYS:
    trs = "".join(f'<tr><th scope="row">{html.escape(k)}</th><td>{html.escape(d)}</td></tr>' for k, d in keys)
    rows.append(f'<table><caption>{html.escape(cat)}</caption><thead><tr><th scope="col">Keys</th>'
                f'<th scope="col">What it does</th></tr></thead><tbody>{trs}</tbody></table>')
keys = page("/keys", "Kasa keys", "<h1>Kasa keys</h1><p>The Kasa key is <strong>CapsLock</strong> or <strong>Insert</strong>: "
            "hold it and press the other key. Press CapsLock twice quickly for real Caps Lock. In Kasa, press "
            "Kasa+F1 to search these keys, or Kasa+1 to hear what any key does.</p>" + "".join(rows))

about = page("/about", "About Kasa and its maker", """
<h1>About Kasa</h1>
<p>Kasa means "speak" in Twi. Kasa Screen Reader is a free screen reader for Windows, made so that people in our
community can use computers fully, in the apps they really use: WhatsApp, the web, Word, PDFs and coding tools.</p>
<h2>The maker of Kasa</h2>
<p>Kasa Screen Reader is made by <strong>Benjamin Ofori</strong>, known as TechVision, in Accra, Ghana. Benjamin is a
developer, ICT educator and community builder.</p>
<h2>A brother from a different mother</h2>
<p><strong>Elikem Yaw Attipoe</strong> is the visionary behind <strong>Talkative</strong>, a screen reader for
Android, under Super High Enterprise. Elikem's work on Talkative, its focus, its speed and its everyday features,
has shaped much of what Kasa does on Windows. Kasa stands on the ideas of a brother from a different mother.</p>
<h2>Thanks</h2>
<p>The Eloquence pronunciation dictionaries in Kasa are the work of Mohamed00 (AltIBMTTSDictionaries), made
together with Benjamin. Emoji names come from the Unicode CLDR.</p>
<h2>How Kasa is built</h2>
<p>Kasa is written in Python and uses Windows' own accessibility interfaces (UI Automation), Windows text
recognition and the Eloquence voice. It is open source:
<a href="https://github.com/TechVisionGh/kasa-screen-reader">TechVisionGh/kasa-screen-reader</a>.</p>
<h2>Privacy</h2>
<p>Kasa keeps its notes on your own computer. Picture descriptions send only the single picture, never your
screen or passwords. This site uses no cookies and no tracking.</p>
""")

PAGES = {"/": home, "/keys": keys, "/about": about}
admin_js = pathlib.Path(__file__).with_name("admin.js").read_text().replace("export async function", "async function")
worker = admin_js + "\n" + pathlib.Path(__file__).with_name("router.js").read_text()  # pages live in KV ("pages")
pathlib.Path(__file__).with_name("pages.json").write_text(json.dumps(PAGES))
pathlib.Path(__file__).with_name("worker.js").write_text(worker)
print(len(worker), "bytes")
