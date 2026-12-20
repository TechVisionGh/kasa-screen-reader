"""Builds the Kasa Screen Reader hub (kasa.netwavesolution.net) as one Cloudflare Worker: three accessible pages,
and /download, which streams the newest installer (from the pinned GitHub commit) under this address."""
import html, json, pathlib

import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from kasa_sr.core.input_manager import InputManager  # noqa: E402  the keys Kasa really uses, never a copy

# Groups for the keys page, by command. Anything not listed goes under "More tools".
GROUPS = [
    ("Basics", {"stop_speech", "pause_resume_speech", "restart_speech", "reset_speech", "quit", "open_settings",
                "open_help_search", "toggle_keyboard_help", "check_update", "toggle_start_at_sign_in",
                "keyboard_profile_chooser", "kasa_modifier_settings", "pass_through_next", "open_community",
                "send_problem_report", "toggle_share_diagnostics", "toggle_usage_hints"}),
    ("Reading", {"say_focus", "say_all", "read_line", "read_word", "read_char", "where_am_i", "read_window_title",
                 "time_and_battery", "say_time", "repeat_last_spoken", "repeat_interrupted", "open_speech_history",
                 "speech_history_older", "speech_history_newer", "report_formatting", "what_changed",
                 "return_to_last_place", "read_edit_selection"}),
    ("Speech and voice", {"speech_rate_up", "speech_rate_down", "cycle_punctuation", "cycle_studio_voice",
                          "cycle_system_voice", "toggle_echo_characters", "toggle_echo_words", "app_profile",
                          "open_dictionary", "settings_ring_next", "settings_ring_previous", "settings_ring_increase",
                          "settings_ring_decrease", "toggle_private_mode"}),
    ("Web pages", {"toggle_browse_focus", "elements_list", "find_text", "find_next", "find_previous", "tab_list",
                   "copy_mark", "copy_to_here", "remember_app_mode"}),
    ("WhatsApp", None),  # every description that starts with "WhatsApp:"
    ("Kasa Assistant (voice commands)", {"assistant_summon", "assistant_wake_phrase", "offline_assistant"}),
    ("Pictures and text recognition", {"ocr_focused", "ocr_watch", "read_pdf", "read_paper", "describe_scene",
                                       "ai_describe", "ai_recognize", "ai_ask", "ai_accept_label", "ai_cloud_toggle",
                                       "ai_set_key", "name_control"}),
]


def key_groups():
    im = InputManager()
    groups = {name: [] for name, _ in GROUPS}
    groups["More tools"] = []
    for b in im.bindings.values():
        if "not ready yet" in b.description:
            continue
        where = "More tools"
        for name, commands in GROUPS:
            if (commands is None and b.description.startswith("WhatsApp")) or (commands and b.command in commands):
                where = name
                break
        groups[where].append((b.gesture.replace("Kasa+,", "Kasa+Comma").replace("Kasa+.", "Kasa+Full stop"),
                              b.description.removeprefix("WhatsApp: ")))
    return [(name, rows) for name, rows in groups.items() if rows]


BROWSE_KEYS = [
    ("Down and Up arrows", "Next or previous line"), ("Ctrl+Left, Ctrl+Right", "Move by word"),
    ("Ctrl+Up, Ctrl+Down", "Move by paragraph"),
    ("H, K, F, B, T, L, I, G, D, E, X, C, R", "Next heading, link, form field, button, table, list, list item, "
     "graphic, landmark, edit box, check box, combo box, radio button. Add Shift to go back"),
    ("1 to 6", "Next heading at that level"), ("Enter or Space", "Press a link or button; on a text box, start typing"),
    ("Escape", "Leave a text box and go back to reading"), ("Shift with the arrows", "Select text"),
    ("Ctrl+C", "Copy the selection"), ("Ctrl+Alt with the arrows", "Move around a table"),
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
<p>A free screen reader for Windows 10 and 11, built in Ghana for our community. Kasa reads the screen aloud with
Eloquence, Windows voices or natural voices that run on your own computer. It reads websites, WhatsApp, Word,
scanned PDFs and coding tools, describes pictures, and understands spoken requests.</p>
{{NOTICE}}
<div class="card"><h2 id="get">Get Kasa</h2>
<p>Version <strong>{{VERSION}}</strong>. About 14 MB. Windows 10 or 11.</p>
<p><a class="button" href="/download">Download Kasa {{VERSION}}</a></p>
<p>What is new: {{NOTES}}</p>
<details><summary>Check that your download is genuine</summary>
<p>The SHA-256 fingerprint of this version is <span class="mono">{{SHA}}</span>. Kasa's own updater checks it for you.</p></details></div>
<div class="card note"><h2>Please read: Kasa is still being tested</h2>
<p>Kasa is young. It is not yet as complete or as polished as NVDA or JAWS, and you will meet things that do not
work well. Keep your main screen reader installed and switch to Kasa when you want to test. Kasa updates often,
and your feedback decides what is fixed next.</p></div>
<h2>Install</h2>
<ol><li>Close NVDA or JAWS first: they use the same keys.</li>
<li>Download Kasa and open the file.</li>
<li>Windows may say it does not recognise the app, because Kasa is not signed yet. Choose <strong>More info</strong>, then <strong>Run anyway</strong>.</li>
<li>The setup asks a few questions: start Kasa by itself when you sign in, which Kasa key to use, updates and
pictures. Choose with Space and the arrows, then press Enter.</li>
<li>Press <strong>Ctrl+Alt+K</strong> to start Kasa. You hear a chime, then Kasa speaks.</li>
<li>Kasa then asks which keys are familiar to you: Kasa Standard (Kasa's own keys), Kasa Navigator (NVDA keys)
or Kasa Classic (JAWS keys). You can change it later with Kasa+Ctrl+Shift+K.</li>
<li>When an update is ready, Kasa tells you what is new and asks before installing it. Kasa+U checks any time.</li></ol>
<h2>Coming from NVDA or JAWS</h2>
<p>Choose Kasa Navigator for NVDA keys or Kasa Classic for JAWS keys, and the keys you know work as you expect: Insert+F12 says the time
and, pressed twice quickly, the date; Insert+N or Insert+J opens the settings; Insert+T reads the title. Kasa then
also uses the words those screen readers use, such as "unavailable" and "read only". Kasa reads web pages in browse
mode and lists, menus and tree items without repeating their role, as NVDA and JAWS do.</p>
<h2>What Kasa does today</h2>
<ul><li>Speaks with Eloquence (with pronunciation dictionaries), Windows voices, or natural voices that work offline: Linda, Grace, Ruth, Hannah, David, Samuel, Daniel and Cori start quickly; ten more natural voices sound richer but start more slowly on older computers</li>
<li>Browse mode for websites in Chrome, Edge, Firefox, Brave, Opera, Vivaldi and others, with quick keys, word and paragraph moves, selecting and copying</li>
<li>Reads search suggestions as you type: Windows Start search and the browser address bar</li>
<li>WhatsApp: new messages, long messages read in full with Read more opened for you, replies, calls, voice messages and stickers</li>
<li>Kasa Assistant (Kasa+A): say a request such as "what time is it", "read the latest message", "turn it up" or "send a WhatsApp message"</li>
<li>Emoji read by name, for example "face with tears of joy" or "Ghana flag"</li>
<li>Pictures, stickers and GIFs described out loud, and words in pictures read</li>
<li>Scanned PDFs read page by page, offline</li>
<li>Number and amount boxes, with Kasa+4 to check an amount in words and digits</li>
<li>Terminals and coding tools</li>
<li>Notification and clipboard history, talking clock, battery alerts</li>
<li>Remembers your place on pages you visit again</li></ul>
<p><a href="/keys">See every key</a>.</p>
<h2>Picture descriptions</h2>
<p>For this testing period, pictures are described through a free online service. Only the picture is sent,
never your whole screen or a password field, and it is not stored. It may be busy at times or switched off later.
You can add your own free Gemini key with Kasa+Shift+K.</p>
<div class="card note"><h2 id="feedback">Join the testers community</h2>
<p>Use Kasa for a few days, then tell us what works, what failed (where you were and what you pressed), and
<strong>what you rely on in NVDA, JAWS, Narrator or TalkBack that you miss in Kasa</strong>. In Kasa, Kasa+Alt+J
opens the community, and Kasa+Ctrl+F12 sends a problem report straight to the maker (it asks first, and nothing
you read is sent).</p>
<p><a href="https://chat.whatsapp.com/BhE5xVMjQtr3GaxWLgdz4w" rel="noopener">Join the Kasa testers community on WhatsApp</a></p></div>
""")

def key_table(caption, pairs):
    trs = "".join(f'<tr><th scope="row">{html.escape(k)}</th><td>{html.escape(d)}</td></tr>' for k, d in pairs)
    return (f'<table><caption>{html.escape(caption)}</caption><thead><tr><th scope="col">Keys</th>'
            f'<th scope="col">What it does</th></tr></thead><tbody>{trs}</tbody></table>')


rows = [key_table(cat, pairs) for cat, pairs in key_groups()]
names = [cat for cat, _ in key_groups()]
rows.insert(names.index("Web pages") + 1 if "Web pages" in names else len(rows),
            key_table("Keys inside a web page (browse mode)", BROWSE_KEYS))
keys = page("/keys", "Kasa keys", "<h1>Kasa keys</h1><p>These are the keys of Kasa's own keyboard style. The Kasa key "
            "is <strong>CapsLock</strong> or <strong>Insert</strong>: hold it and press the other key. Press CapsLock "
            "twice quickly for real Caps Lock. If you chose Kasa Navigator (NVDA keys) or Kasa Classic (JAWS keys), "
            "the keys you know from those screen readers work instead. In Kasa, press Kasa+F1 to search the keys of the style you use, or Kasa+1 to "
            "hear what any key does.</p>" + "".join(rows))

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
