"""Review of controls a supported studio application exposes through UI Automation.

No inferred mixer values, simulated clicks, shortcuts or background polling. This is a
snapshot of the foreground window, not a complete DAW project or an audio-engine bridge.
Only explicitly confirmed native adjustments and verified timeline-item selection may change a control.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
import threading
import time

# UIA ControlType IDs. Keep labels even for unsupported custom controls, but do not
# interpret their names as a state. Writes require an explicit native pattern.
ROLES = {
    50000: "button", 50002: "check box", 50003: "combo box", 50004: "edit",
    50005: "link", 50007: "list item", 50011: "menu item", 50012: "progress bar",
    50013: "radio button", 50015: "slider", 50016: "spin button",
    50019: "tab", 50020: "text", 50024: "tree item",
    50025: "custom control", 50029: "row", 50031: "split button",
    50028: "data grid", 50034: "header", 50035: "column header", 50036: "table",
}
CONTAINERS = {50008, 50009, 50010, 50018, 50023, 50026, 50028, 50032, 50033, 50036}
MAX_NODES = 1000
MAX_ITEMS = 160
MAX_DEPTH = 32
SECTIONS = ("Tracks and channels", "Mixer and effects", "Transport and timeline", "Other controls")
SECTION_KEYS = dict(zip("tmro", SECTIONS))
CUBASE_SECTIONS = (*SECTIONS[:3], "Instruments and MIDI", "Media and loops", "Other controls")
PRO_TOOLS_SECTIONS = ("Tracks and clips", "Mixer and inserts", "Edit timeline and transport",
                      "Routing and recording setup", "Automation and edit tools", "Import and export", "Other controls")
RESOLVE_SECTIONS = ("Media and bins", "Timeline and playback", "Inspector and effects", "Other controls")
ABLETON_SECTIONS = ("Tracks and clips", "Mixer and devices", "Transport and arrangement",
                    "Scenes and loops", "Browser and samples", "Other controls")
FL_SECTIONS = ("Channels and patterns", "Mixer and plugins", "Playlist and transport", "Piano roll and note editing", "Browser and samples", "Other controls")
VIDEO_SECTIONS = ("Media and clips", "Timeline and playback", "Effects and properties",
                  "Projects and navigation", "Text and captions", "Audio and music",
                  "Export and progress", "Other controls")
WORK_SECTIONS = ("Form fields", "Tables and records", "Actions and navigation", "Text and status", "Other controls")
BANK_SECTIONS = ("Customers and accounts", "Amounts and balances", "Transactions and payments",
                 "Records and enquiries", "Messages and status", "Other controls")
TELECOM_SECTIONS = ("Customers and subscribers", "SIM and service plans", "Billing and charging",
                    "Cases and requests", "Messages and status", "Records and tables", "Other controls")
MUSIC_SECTIONS = ("Stems and instruments", "Loops and song sections", "Tempo and click",
                  "Mixer and routing", "Tracks and transport", "Library and setlist", "Other controls")
VDJ_SECTIONS = ("Decks and playback", "Mixer and effects", "Browser and library", "Other controls")
STUDIO_STATUS_PROFILES = frozenset(("cubase", "fl", "protools", "ableton", "studioone", "reaper", "resolve", "live_music", "capcut", "cakewalk", "virtualdj"))
ADJUSTMENT_PROFILES = STUDIO_STATUS_PROFILES - {"live_music", "capcut", "cakewalk", "virtualdj"}
# Deliberately narrow: no record arm, transport, delete, export, routing or
# ambiguous/custom names. Role, provider pattern and live state must also match.
MIXER_SWITCH_NAMES = frozenset(("mute", "solo", "bypass", "track mute", "track solo",
                               "channel mute", "channel solo", "effect bypass", "fx bypass",
                               "plugin bypass", "plug-in bypass"))


def toggle_state_text(state):
    if type(state) is not int:
        return "unknown"
    return {0: "not checked", 1: "checked", 2: "mixed"}.get(state, "unknown")

STUDIO_VISUAL_PROFILES = {f"{key}_visual": key for key in
                          ("capcut", "cubase", "fl", "protools", "ableton", "studioone", "reaper", "resolve", "cakewalk", "virtualdj")}
STUDIO_VISUAL_PROFILES["access_visual"] = "access"
READ_ONLY_PROFILES = frozenset(("banking", "telecom"))
WORK_PROFILES = frozenset(("access", "office", "workplace")) | READ_ONLY_PROFILES
SPECIAL_PROFILES = {
    "banking": "Banking",
    "telecom": "Telecommunications",
    "live_music": "Loops and stems",
}



@dataclass(frozen=True)
class ReviewProfile:
    sections: tuple[str, ...]
    letters: str
    hint: str
    empty_tip: str

    @property
    def keys(self):
        return dict(zip(self.letters, self.sections))


PROFILES = {
    "cubase": ReviewProfile(CUBASE_SECTIONS, "tmribo", "T tracks, M mixer, R transport, I instruments and MIDI, B media and loops, O other.",
                            "Try opening MixConsole with F3."),
    "protools": ReviewProfile(PRO_TOOLS_SECTIONS, "tmrdabo", "T tracks and clips, M mixer and inserts, R timeline, D routing and recording setup, A automation and edit tools, B import and export, O other.",
                              "Try the Edit or Mix window."),
    "resolve": ReviewProfile(RESOLVE_SECTIONS, "btio", "B media and bins, T timeline and playback, I inspector and effects, O other.",
                             "Try the Media, Edit, Fairlight or Inspector panel."),
    "ableton": ReviewProfile(ABLETON_SECTIONS, "tmrsbo", "T tracks and clips, M mixer and devices, R transport and arrangement, S scenes and loops, B browser and samples, O other.",
                             "Try the Session, Arrangement, Clip or Device view."),
    "fl": ReviewProfile(FL_SECTIONS, "cmrpbo", "C channels and patterns, M mixer and plugins, R playlist and transport, P piano roll and notes, B browser and samples, O other.",
                        "Try the Channel Rack, Playlist or Mixer."),
    "studioone": ReviewProfile(SECTIONS, "tmro", "T tracks, M mixer, R transport, O other.",
                               "Try the arrangement or console."),
    "virtualdj": ReviewProfile(VDJ_SECTIONS, "dmbo", "D decks and playback, M mixer and effects, B browser and library, O other.",
                              "Use the Kasa VirtualDJ bridge for live deck state; visible text cannot establish playback state."),
    "cakewalk": ReviewProfile(SECTIONS, "tmro", "T tracks, M mixer, R transport, O other.",
                               "Try opening Track view with Alt 1 or the Inspector with I."),
    "reaper": ReviewProfile(SECTIONS, "tmro", "T tracks, M mixer, R transport, O other.",
                            "Try the track or mixer window. Use Kasa's REAPER bridge for deeper project access."),
    "capcut": ReviewProfile(VIDEO_SECTIONS, "btipcaeo",
                            "B media, T timeline, I effects and properties, P projects, C captions, A audio, E export, O other.",
                            "For text drawn on the screen, press Kasa plus Alt plus Shift plus E."),
    "banking": ReviewProfile(BANK_SECTIONS, "catdso",
                              "C customers, A amounts, T transactions, D records, S status, O other.",
                              "Open the customer, account, transaction or enquiry screen."),
    "telecom": ReviewProfile(TELECOM_SECTIONS, "cpbrsdo",
                              "C customers, P plans, B billing, R requests, S status, D records, O other.",
                              "Open the subscriber, service, charging or case screen."),
    "live_music": ReviewProfile(MUSIC_SECTIONS, "slcmrbo",
                              "S stems, L loops, C tempo and click, M mixer and routing, R tracks and transport, B library and setlist, O other.",
                              "Open the stem, loop, clip, mixer or setlist panel."),
    **{key: ReviewProfile(WORK_SECTIONS, "fdaro",
                           "F fields, D tables and records, A actions and navigation, R text and status, O other.",
                           "Try opening the form, table, report or dialog itself.")
       for key in WORK_PROFILES - READ_ONLY_PROFILES},
}


def review_profile(program: str) -> ReviewProfile:
    return PROFILES.get(STUDIO_VISUAL_PROFILES.get(program, program), PROFILES["cubase"])


class ReviewDeadline:
    """A watchdog can report a stalled provider even while its COM call is blocked.

    The worker still owns the single scan lock until it really returns. Never retry
    a focus action automatically or accumulate new COM threads on a hung provider.
    """
    def __init__(self, deadline, report, *, clock=time.monotonic):
        self.deadline, self.report, self.clock = deadline, report, clock
        self._lock = threading.Lock()
        self.finished = self.expired = False

    def check(self):
        with self._lock:
            if self.finished or self.expired or self.clock() < self.deadline:
                return False
            self.expired = True
            self.report(False, "provider_timeout")
            return True

    def finish(self, healthy=None, reason=""):
        with self._lock:
            if self.finished:
                return
            self.finished = True
            if not self.expired and healthy is not None:
                self.report(healthy, reason)



def clean(value) -> str:
    return " ".join(value.split())[:160] if isinstance(value, str) else ""


def section_for(name: str, context: tuple[str, ...], program: str = "cubase", role: int = 0) -> str:
    """Categories are navigation aids only. Never turn an ambiguous label into a control name."""
    program = STUDIO_VISUAL_PROFILES.get(program, program)
    words = " ".join((*context, name)).casefold()
    if program == "virtualdj":
        for label in (name.casefold(), " ".join(context).casefold()):
            for index, pattern in ((1, r"\b(mixer|fx|effects?|gain|volume|fader|crossfader|eq|filter|headphones?|cue mix)\b"),
                                   (2, r"\b(browser|library|folders?|files?|playlist|search|history|side ?view)\b"),
                                   (0, r"\b(deck|decks|play|pause|stop|cue|sync|bpm|tempo|pitch|loop|hot ?cue|position|timecode)\b")):
                if re.search(pattern, label):
                    return VDJ_SECTIONS[index]
        return VDJ_SECTIONS[-1]
    if program in SPECIAL_PROFILES:
        # These are optional task-oriented headings. Never infer actual customer data or
        # audio states, or identify the underlying vendor from a label.
        groups = {
            "banking": (
                (4, r"\b(status|error|errors|warning|validation|invalid|success|failed|pending|response|message)\b"),
                (1, r"\b(amount|balance|balances|currency|exchange rate|fees?|interest|charges?)\b"),
                (2, r"\b(transactions?|payments?|transfer|deposit|withdrawal|posting|beneficiary|approval|authorize|teller)\b"),
                (0, r"\b(customers?|accounts?|customer id|account holder|account number|kyc|branch)\b"),
                (3, r"\b(enquir(?:y|ies)|inquir(?:y|ies)|records?|reports?|statement|ledger|history|search|reference)\b"),
            ),
            "telecom": (
                (4, r"\b(status|error|errors|warning|validation|invalid|success|failed|pending|response|message)\b"),
                (2, r"\b(bill|billing|charging|charges?|invoices?|balance|amount|payment|recharge|top.up|wallet|momo)\b"),
                (1, r"\b(sim|iccid|imsi|imei|tariff|bundles?|plans?|packages?|provisioning|activation|services?|products?|subscriptions?)\b"),
                (3, r"\b(tickets?|cases?|requests?|complaints?|faults?|orders?|support|escalation)\b"),
                (0, r"\b(customers?|subscribers?|msisdn|mobile number|phone number|account holder|account number|kyc)\b"),
            ),
            "live_music": (
                (0, r"\b(stems?|vocals?|drums?|bass|instrumental|guitar|piano|keys|harmonics?|melody|unmix|isolate|acapella)\b"),
                (1, r"\b(loops?|looping|beat jump|hot.?cues?|markers?|scenes?|section|chorus|verse|bridge|intro|outro|sampler|pads?|quantiz\w*|quantis\w*)\b"),
                (2, r"\b(bpm|tempo|metronome|click|count.in|time signature|beatgrid|sync|guide track)\b"),
                (3, r"\b(mixers?|routing|outputs?|inputs?|cue mix|headphones?|monitor|master|fader|volume|pan|gain|solo|mute|effects?|eq|sends?|returns?)\b"),
                (5, r"\b(library|browser|set.?list|crates?|playlists?|import|search|presets?|samples?)\b"),
                (4, r"\b(tracks?|decks?|clips?|play|pause|stop|record|transport|playhead|timeline|position|timecode)\b"),
            ),
        }[program]
        # A specific control name wins over a broad parent panel name. E.g. "Balance"
        # in "Customer" stays an amount; "BPM" in "Deck" stays tempo.
        for text in (name.casefold(), " ".join(context).casefold()):
            for index, pattern in groups:
                if re.search(pattern, text):
                    return review_profile(program).sections[index]
        if role in (50028, 50029, 50034, 50035, 50036):
            if program == "banking":
                return BANK_SECTIONS[3]
            if program == "telecom":
                return TELECOM_SECTIONS[5]
        return review_profile(program).sections[-1]
    if program in WORK_PROFILES:
        # Classify by the actual UIA role, not guessed meanings of account or payment labels.
        if role in (50002, 50003, 50004, 50013, 50015, 50016):
            return WORK_SECTIONS[0]
        if role in (50028, 50029, 50034, 50035, 50036):
            return WORK_SECTIONS[1]
        if role in (50000, 50005, 50007, 50011, 50019, 50024, 50031):
            return WORK_SECTIONS[2]
        if role in (50012, 50020):
            return WORK_SECTIONS[3]
        return WORK_SECTIONS[4]
    # Explicit plugin panel context keeps otherwise ambiguous parameter labels together.
    # Never use this classification to infer a numeric scale or allow an adjustment.
    if program in ("cubase", "fl", "protools", "ableton", "studioone", "reaper", "resolve", "cakewalk") and re.search(
            r"\b(fx|vst3?|aax|plug[ -]?ins?|effects? rack|device rack|inserts?)\b", " ".join(context).casefold()):
        return RESOLVE_SECTIONS[2] if program == "resolve" else review_profile(program).sections[1]
    if program == "ableton":
        # Browser results may be named after instruments/effects; keep them in
        # the actual browser panel. Otherwise prefer the exposed control label.
        if re.search(r"\b(browser|places|collections|library|samples?|packs?|presets?)\b", words):
            return ABLETON_SECTIONS[4]
        groups = (
            (3, r"\b(scenes?|loops?|looping|clip launch|launch quantiz\w*|launch quantis\w*|follow actions?|clip slots?)\b"),
            (1, r"\b(mixer|devices?|plug.?ins?|effects?|volume|pan|gain|fader|mute|solo|sends?|returns?|routing|record arm|record enable|monitor(?:ing)?)\b"),
            (2, r"\b(transport|timeline|arrangement|tempo|bpm|play|stop|record|metronome|position|playhead|timecode)\b"),
            (0, r"\b(tracks?|clips?|session|instruments?)\b"),
        )
        for label in (name.casefold(), " ".join(context).casefold()):
            for index, pattern in groups:
                if re.search(pattern, label):
                    return ABLETON_SECTIONS[index]
        return ABLETON_SECTIONS[-1]
    if program == "fl":
        sections = FL_SECTIONS
        if re.search(r"\b(browser|sample library|packs?|presets?|samples?|plugin picker)\b", words):
            return sections[4]
        if re.search(r"\b(piano roll|note properties|note velocity|snap to grid|quantiz\w*|quantis\w*|note length)\b", words):
            return sections[3]
        if re.search(r"\b(mixer|device|devices|plugin|plug-in|effects?|volume|pan|gain|fader|mute|solo|sends?|returns?|routing|record arm|record enable)\b", words):
            return sections[1]
        if re.search(r"\b(transport|timeline|playlist|arrangement|tempo|play|stop|record|metronome|position|playhead|loop|timecode)\b", words):
            return sections[2]
        if re.search(r"\b(tracks?|clips?|session|channel rack|channels?|patterns?|piano roll|instruments?)\b", words):
            return sections[0]
        return sections[-1]
    if program in ("capcut", "capcut_visual"):
        # A label wins over the enclosing panel; unknown text is still reviewable.
        # Categories describe words, not actual control roles or inferred UI states.
        groups = (
            (6, r"\b(export|render|resolution|frame rate|bitrate|codec|format|encoding|progress)\b"),
            (4, r"\b(captions?|subtitles?|text|font|transcript|auto.?captions?|text.to.speech)\b"),
            (5, r"\b(audio|music|sound|voice.?over|volume|fade|noise reduction|mute|waveform|beat)\b"),
            (0, r"\b(media|import|library|assets?|stock|files?)\b"),
            (2, r"\b(effects?|inspector|properties|transform|crop|opacity|speed|colou?r|filters?|transitions?|mask|keyframes?|scale|rotation|position x|position y)\b"),
            (1, r"\b(timeline|playback|playhead|transport|play|pause|stop|trim|timecode|tracks?|split|clips?|zoom|duration)\b|^\d{1,2}:\d{2}(?::\d{2})?"),
            (3, r"\b(projects?|home|new project|create project|drafts?|settings|back|menu|save|open project)\b"),
        )
        for text in (name.casefold(), " ".join(context).casefold()):
            for index, pattern in groups:
                if re.search(pattern, text):
                    return VIDEO_SECTIONS[index]
        return VIDEO_SECTIONS[-1]
    if program == "resolve":
        # Specific control labels take precedence over broad panel names.
        if re.search(r"\b(inspector|effects?|transform|crop|opacity|zoom|position x|position y|rotation|"
                     r"color wheels?|nodes?|qualifier|equalizer|compressor|fader|pan|gain|mute|solo|mixer)\b", words):
            return RESOLVE_SECTIONS[2]
        if re.search(r"\b(timeline|playback|playhead|transport|timecode|play|pause|stop|record|"
                     r"trim|edit point|video track|audio track|marker|in point|out point)\b", words):
            return RESOLVE_SECTIONS[1]
        if re.search(r"\b(media pool|media storage|media bin|bin|bins|clip|clips|source viewer|import media)\b", words):
            return RESOLVE_SECTIONS[0]
        return RESOLVE_SECTIONS[3]
    if program == "protools":
        for label in (name.casefold(), " ".join(context).casefold()):
            if re.search(r"\b(i/o setup|audio input|audio output|input assignment|output assignment|recording mode|hardware setup|playback engine)\b", label):
                return PRO_TOOLS_SECTIONS[3]
            if re.search(r"\b(automation|trim tool|selector tool|grabber tool|smart tool|edit mode|elastic audio|fades?)\b", label):
                # Automation mode within the mixer remains a mixer control.
                if "automation mode" not in label:
                    return PRO_TOOLS_SECTIONS[4]
            if re.search(r"\b(import audio|import session|bounce|export|render)\b", label):
                return PRO_TOOLS_SECTIONS[5]
        if re.search(r"\b(mixer|mix window|inserts?|sends?|fader|volume|pan|mute|solo|"
                     r"record enable|record arm|input monitoring|automation mode|plug-in|plugin|routing)\b", words):
            return PRO_TOOLS_SECTIONS[1]
        if re.search(r"\b(transport|timeline|playhead|timecode|tempo|play|stop|record|"
                     r"pre-roll|post-roll|counter|selection start|selection end|edit cursor|marker)\b", words):
            return PRO_TOOLS_SECTIONS[2]
        if re.search(r"\b(track|tracks|clip|clips|region|regions|playlist|playlists|channel|channels)\b", words):
            return PRO_TOOLS_SECTIONS[0]
        return PRO_TOOLS_SECTIONS[-1]
    if program == "cubase":
        for label in (name.casefold(), " ".join(context).casefold()):
            if re.search(r"\b(vst instruments?|instrument rack|midi editor|key editor|drum editor|piano roll|note expression)\b", label):
                return CUBASE_SECTIONS[3]
            if re.search(r"\b(media bay|mediabay|media rack|loop browser|sample library|import audio|loop browser|audio pool)\b", label):
                return CUBASE_SECTIONS[4]
    if re.search(r"\b(play|stop|record|cycle|metronome|tempo|transport|locator|playhead|timecode|timeline|position)\b", words):
        # A track's Record Enable is not the transport's Record control.
        if not re.search(r"\b(record enable|record arm|record ready|track|channel)\b", words):
            return SECTIONS[2]
    if re.search(r"\b(mixconsole|mixer|fader|pan|panning|volume|gain|mute|solo|routing|inserts?|sends?|eq|"
                 r"equalizer|effect|effects|plugin|plug-in|channel settings|monitor|record enable|record arm)\b", words):
        return SECTIONS[1]
    if re.search(r"\b(track|tracks|channel|channels|inspector)\b", words):
        return SECTIONS[0]
    if re.search(r"\b(transport|timeline|locator|tempo|playhead|timecode|play|stop|record)\b", words):
        return SECTIONS[2]
    return SECTIONS[3]


def credential_label(name: str) -> bool:
    # UI labels and automation IDs may be written as customerPIN, otp_code, or
    # OneTimePassword. Normalize boundaries before checking; never speak an ID.
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    name = re.sub(r"([A-Z])([A-Z][a-z])", r"\1 \2", name)
    name = re.sub(r"[_./-]+", " ", name)
    return bool(re.search(r"\b(password|passcode|pin|otp|one.time (?:code|password)|"
                          r"security code|verification code|authentication code|"
                          r"cvv|cvc|card security code|secret key|pass word|pass code|api key|access token|recovery code)\b", name.casefold()))


def value_text(value, numeric) -> str:
    if isinstance(value, str) and clean(value):
        return clean(value)
    if type(numeric) in (int, float) and math.isfinite(numeric):
        return format(numeric, ".8g")
    return ""


@dataclass(frozen=True)
class NumericRange:
    value: float
    minimum: float
    maximum: float
    step: float

    @classmethod
    def from_provider(cls, value, minimum, maximum, step, read_only):
        values = (value, minimum, maximum, step)
        if read_only is not False or any(type(v) not in (int, float) for v in values):
            return None
        try:
            value, minimum, maximum, step = map(float, values)
        except (ValueError, OverflowError):
            return None
        if (not all(math.isfinite(v) for v in (value, minimum, maximum, step))
                or not math.isfinite(maximum - minimum)
                or not minimum <= value <= maximum or not 0 < step <= maximum - minimum):
            return None
        return cls(value, minimum, maximum, step)

    def target(self, direction):
        if type(direction) is not int or direction not in (-1, 1):
            return None
        target = max(self.minimum, min(self.maximum, self.value + direction * self.step))
        return target if target != self.value else None


def native_number(value):
    # Round-trip representation: do not invent decibels, percentages or precision.
    return str(value).removesuffix(".0")


@dataclass(frozen=True)
class ReviewItem:
    key: tuple[int, ...]
    role: int
    name: str
    context: tuple[str, ...] = ()
    value: str = ""
    toggle: int | None = None
    selected: bool | None = None
    enabled: bool = False
    focusable: bool = False
    focused: bool = False
    program: str = "cubase"
    grid_position: tuple[int, int] | None = None
    row_headers: tuple[str, ...] = ()
    column_headers: tuple[str, ...] = ()
    read_only: bool | None = None
    item_status: str = ""
    expand_state: int | None = None
    range_info: NumericRange | None = None
    toggle_available: bool = False
    timeline_container: tuple[tuple[int, ...], str, int] | None = None

    required: bool | None = None
    data_valid: bool | None = None
    descriptions: tuple[str, ...] = ()
    explicit_blank: bool = False
    grid_key: tuple[int, ...] = ()
    grid_name: str = ""
    linked_label: bool = False  # provider relationship, not the control’s own native name

    @property
    def section(self) -> str:
        if self.is_timeline_item:
            return VIDEO_SECTIONS[1]
        section = section_for(self.name, self.context, self.program, self.role)
        if self.grid_position and section == review_profile(self.program).sections[-1]:
            if self.program == "banking":
                return BANK_SECTIONS[3]
            if self.program == "telecom":
                return TELECOM_SECTIONS[5]
        return section

    def speech(self) -> str:
        role = ROLES.get(self.role, "control")
        if self.program in READ_ONLY_PROFILES and self.role == 50029:
            role = "cell" if self.grid_position else "data item"
        label = self.name or f"Unnamed {role}"
        parts = [self.section, *self.context]
        if self.grid_position:
            row, column = self.grid_position
            parts.extend((f"row {row}", f"column {column}"))
        if self.row_headers:
            parts.append("row header " + ", ".join(self.row_headers))
        if self.column_headers:
            parts.append("column header " + ", ".join(self.column_headers))
        parts.append(label)
        if self.name:
            parts.append(role)
        if self.linked_label:
            parts.append("linked label")
        if self.value and self.value.casefold() != label.casefold():
            parts.append(self.value)
        # Zero is only supplied when the provider explicitly supplies ToggleState.
        state = {0: "not checked", 1: "checked", 2: "mixed"}.get(self.toggle)
        if state:
            parts.append(state)
        if self.selected is True:
            parts.append("selected")
        elif self.selected is False and self.program in STUDIO_STATUS_PROFILES:
            parts.append("not selected")
        if self.item_status and self.item_status.casefold() not in {p.casefold() for p in parts}:
            parts.append(self.item_status)
        expanded = {0: "collapsed", 1: "expanded", 2: "partially expanded"}.get(self.expand_state)
        if expanded and expanded not in parts:
            parts.append(expanded)
        if self.read_only is True:
            parts.append("read only")
        elif self.read_only is False:
            parts.append("editable")
        if self.program in READ_ONLY_PROFILES:
            if self.explicit_blank:
                parts.append("blank")
            if self.required is True:
                parts.append("required")
            if self.data_valid is False:
                parts.append("field data reported invalid")
            if self.descriptions:
                parts.append("description: " + "; ".join(self.descriptions))
        if self.can_adjust:
            parts.append("adjustable slider")
        if self.can_toggle:
            parts.append("adjustable mixer switch")
        if self.is_timeline_item:
            parts.append("exposed timeline item")
            if self.can_select_timeline:
                parts.append("selection available")
        if self.focused:
            parts.append("focused")
        if not self.enabled:
            parts.append("unavailable")
        elif not self.focusable or self.program in READ_ONLY_PROFILES or self.linked_label:
            parts.append("review only")
        return ", ".join(parts)

    @property
    def can_focus(self) -> bool:
        if self.program in READ_ONLY_PROFILES or self.linked_label:
            return False
        return bool(self.key and self.enabled and self.focusable and self.name)

    @property
    def can_adjust(self) -> bool:
        return (self.program in ADJUSTMENT_PROFILES and self.role == 50015
                and self.can_focus and self.range_info is not None)

    @property
    def can_toggle(self) -> bool:
        return (self.program in ADJUSTMENT_PROFILES and self.role in (50000, 50002)
                and self.name.casefold() in MIXER_SWITCH_NAMES and self.can_focus
                and self.toggle_available is True and type(self.toggle) is int and self.toggle in (0, 1))

    @property
    def is_timeline_item(self) -> bool:
        return (self.program == "capcut" and self.role in (50007, 50029) and bool(self.key and self.name)
                and self.timeline_container is not None and type(self.selected) is bool)

    @property
    def can_select_timeline(self) -> bool:
        return self.is_timeline_item and self.can_focus and self.selected is False

    def same_control(self, other: ReviewItem) -> bool:
        return (bool(self.key) and self.key == other.key and self.role == other.role
                and self.name == other.name and self.context == other.context
                and self.program == other.program)


def ordered(items):
    """Preserve document order within each section; do not deduplicate identically named tracks."""
    return sorted(items, key=lambda item: review_profile(item.program).sections.index(item.section))
