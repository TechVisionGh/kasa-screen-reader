"""One-command Read Paper for overhead camera capture, handwriting/print recognition, and structured review."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

from ..core.security import SecurityManager


class CameraState(str, Enum):
    IDLE = "idle"
    SETUP_CHECK = "setup_check"
    GUIDING_PLACEMENT = "guiding_placement"
    CAPTURING = "capturing"
    RECOGNIZING = "recognizing"
    READING = "reading"
    CLOSED = "closed"


class CaptureMode(str, Enum):
    SINGLE_PAGE = "single_page"
    MULTIPAGE = "multipage"


@dataclass
class FrameQualityMetrics:
    edges_visible: bool = True
    steady: bool = True
    sharpness_score: float = 0.92
    glare_detected: bool = False
    heavy_shadow: bool = False
    hand_occluding: bool = False
    rotation_deg: float = 0.0
    working_distance_cm: float = 34.0

    def guidance_prompt(self) -> Optional[str]:
        if self.hand_occluding:
            return "Move hand away from page."
        if not self.edges_visible:
            return "Page edge cut off. Slide paper toward tactile corner guide."
        if self.glare_detected:
            return "Glare detected. Angle desk lamp slightly away."
        if self.heavy_shadow:
            return "Shadow across page. Increase overhead lighting."
        if abs(self.rotation_deg) > 12.0:
            direction = "clockwise" if self.rotation_deg < 0 else "counter-clockwise"
            return f"Rotate page slightly {direction}."
        if not self.steady:
            return "Hold page steady."
        if self.sharpness_score < 0.55:
            return "Image blurry. Wait for autofocus or adjust height."
        return None


@dataclass
class RecognizedField:
    field_id: str
    printed_label: str
    handwritten_value: str
    confidence: float
    alternatives: List[str] = field(default_factory=list)
    page_number: int = 1
    is_unreadable: bool = False

    def format_review(self) -> str:
        if self.is_unreadable:
            return f"{self.printed_label}: Unreadable (regional rescan recommended)"
        if self.confidence < 0.75:
            alts = f" (alternatives: {', '.join(self.alternatives)})" if self.alternatives else ""
            return f"{self.printed_label}: {self.handwritten_value} [Uncertain, {int(self.confidence * 100)}%]{alts}"
        return f"{self.printed_label}: {self.handwritten_value}"


@dataclass
class PaperDocument:
    doc_id: str
    pages: Dict[int, List[RecognizedField]] = field(default_factory=dict)
    source_type: str = "Overhead Camera Capture (Local OCR)"

    def search(self, query: str) -> List[RecognizedField]:
        q = query.lower()
        hits: List[RecognizedField] = []
        for fields in self.pages.values():
            for f in fields:
                if q in f.printed_label.lower() or q in f.handwritten_value.lower():
                    hits.append(f)
        return hits


class ReadPaperSession:
    """
    One-command Read Paper state machine supporting setup check, tactile corner guide,
    single/multipage auto-capture, local print+handwriting recognition, uncertainty flagging,
    and regional rescan.
    """

    TACTILE_GUIDE_INSTRUCTIONS = (
        "Place the bottom-left corner of the page flush against the tactile L-shaped corner guide "
        "centered 32 to 38 cm below the overhead camera lens."
    )

    def __init__(self, security: SecurityManager, mode: CaptureMode = CaptureMode.SINGLE_PAGE) -> None:
        self.security = security
        self.mode = mode
        self.state: CameraState = CameraState.IDLE
        self.current_page: int = 0
        self.captured_hashes: set[str] = set()
        self.document = PaperDocument(doc_id="paper-session-1")

    def start_one_command(self) -> str:
        if not self.security.policy.allow_camera_read_paper:
            return "Camera access for Read Paper is disabled by enterprise/user policy."
        self.state = CameraState.GUIDING_PLACEMENT
        return f"Read Paper camera open ({self.mode.value}). {self.TACTILE_GUIDE_INSTRUCTIONS}"

    def run_setup_check(self, metrics: FrameQualityMetrics) -> str:
        self.state = CameraState.SETUP_CHECK
        issue = metrics.guidance_prompt()
        if issue:
            return f"Setup check: {issue}"
        return (
            f"Setup check passed: distance {metrics.working_distance_cm:.0f} cm, "
            f"sharpness {int(metrics.sharpness_score * 100)}%, all 4 page edges visible."
        )

    def process_frame(
        self,
        metrics: FrameQualityMetrics,
        page_hash: str,
        recognized_fields: List[RecognizedField],
    ) -> str:
        guidance = metrics.guidance_prompt()
        if guidance:
            self.state = CameraState.GUIDING_PLACEMENT
            return guidance

        if page_hash in self.captured_hashes:
            return "Duplicate page detected; waiting for next page or finish command."

        self.state = CameraState.CAPTURING
        self.captured_hashes.add(page_hash)
        self.current_page += 1
        self.state = CameraState.RECOGNIZING
        for f in recognized_fields:
            f.page_number = self.current_page
        self.document.pages[self.current_page] = recognized_fields

        if self.mode == CaptureMode.SINGLE_PAGE:
            self.state = CameraState.CLOSED
            return f"Captured page {self.current_page}. Camera closed. Starting reading."
        self.state = CameraState.READING
        return f"Captured page {self.current_page}. Ready for next page or finish."

    def regional_rescan(self, field_id: str, updated_value: str, updated_confidence: float) -> Optional[RecognizedField]:
        for fields in self.document.pages.values():
            for f in fields:
                if f.field_id == field_id:
                    f.handwritten_value = updated_value
                    f.confidence = updated_confidence
                    f.is_unreadable = updated_confidence < 0.35
                    return f
        return None

    def cancel_or_finish(self) -> str:
        self.state = CameraState.CLOSED
        return f"Camera closed. {self.current_page} page(s) available in structured reader."

    def delete_captures(self) -> str:
        self.document.pages.clear()
        self.captured_hashes.clear()
        self.current_page = 0
        return "All Read Paper captures deleted from local session."


def capture_page_png(max_edge: int, camera_index: int = 0) -> bytes:
    """Take the sharpest frame from a brief camera capture without writing an image to disk."""
    import time
    from .vision_pack import activate

    activate()
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("Camera support is unavailable.") from exc

    camera = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    try:
        if not camera.isOpened():
            raise RuntimeError("Windows could not open the camera.")
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        deadline = time.monotonic() + 1.2
        best, sharpness = None, -1.0
        while time.monotonic() < deadline:
            ok, frame = camera.read()
            if not ok or frame is None:
                time.sleep(0.03)
                continue
            grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            sample = cv2.resize(grey, (640, max(1, round(640 * grey.shape[0] / grey.shape[1]))))
            score = float(cv2.Laplacian(sample, cv2.CV_64F).var())
            if score > sharpness:
                best, sharpness = frame, score
        if best is None or sharpness < 18:
            raise RuntimeError("The camera image was too blurry.")
        scale = min(1.0, (max_edge - 2) / max(best.shape[:2]))
        if scale < 1.0:
            best = cv2.resize(best, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        ok, encoded = cv2.imencode(".png", best)
        if not ok:
            raise RuntimeError("The camera image could not be transferred to local OCR.")
        return encoded.tobytes()
    except cv2.error as exc:
        raise RuntimeError("The camera could not capture a readable frame.") from exc
    finally:
        camera.release()



def resize_document_image(data: bytes, max_edge: int) -> bytes:
    from .vision_pack import activate
    activate()
    import cv2
    import numpy as np

    frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("The document image could not be opened.")
    scale = min(1.0, max_edge / max(frame.shape[:2]))
    if scale < 1:
        frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".png", frame)
    if not ok:
        raise ValueError("The document image could not be prepared for recognition.")
    return encoded.tobytes()


# ------------------------------------------------------------------ live camera with guidance, capture on request
def page_guidance(page, frame_w: int, frame_h: int, sharpness: float) -> str:
    """What to tell you about the page in the camera's view. ``page`` is the page's box (x, y, w, h) in the
    frame, or None when no page is seen. Spoken while you place the page; you choose Capture when it is ready."""
    if page is None:
        return "No page seen. Place the page under the camera."
    x, y, w, h = page
    margin_x, margin_y = frame_w * 0.02, frame_h * 0.02
    cut = [side for side, hit in (("left", x <= margin_x), ("right", x + w >= frame_w - margin_x),
                                  ("top", y <= margin_y), ("bottom", y + h >= frame_h - margin_y)) if hit]
    if len(cut) >= 3:
        return "The page fills the view. Move the camera higher, or the page further away."
    if cut:
        return f"The page is cut off at the {' and '.join(cut)}. Move it toward the middle."
    if w * h < 0.2 * frame_w * frame_h:
        return "The page is small. Move the camera closer, or the page nearer."
    if sharpness < 40:
        return "Hold steady. The picture is blurry."
    return "Page in view. Ready to capture."


def find_page(frame):
    """The largest page-like shape in a camera frame, as (x, y, w, h), or None."""
    import cv2
    import numpy as np
    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(grey, (480, max(1, round(480 * grey.shape[0] / grey.shape[1]))))
    scale = grey.shape[1] / 480
    blurred = cv2.GaussianBlur(small, (5, 5), 0)
    # Paper is usually brighter than the desk: the bright region finds a page even when it runs off the edge
    # of the view (an outline alone is never closed there). The outline finds it on a light desk.
    _, bright = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    kernel = np.ones((7, 7), np.uint8)
    bright = cv2.morphologyEx(bright, cv2.MORPH_OPEN, kernel)  # speckle and texture are not paper
    edges = cv2.morphologyEx(cv2.Canny(blurred, 25, 90), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    best, best_area = None, 0.02 * small.shape[0] * small.shape[1]
    total = small.shape[0] * small.shape[1]
    for mask in (bright, edges):
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            area = cv2.contourArea(c)
            if not best_area < area < 0.98 * total:
                continue
            x, y, w, h = cv2.boundingRect(c)
            if area < 0.55 * w * h:
                continue  # ragged shapes (texture, noise, a cluttered desk) are not a page
            inside = float(blurred[y:y + h, x:x + w].mean())
            outside_mask = np.ones(blurred.shape, bool)
            outside_mask[y:y + h, x:x + w] = False
            if outside_mask.any() and abs(inside - float(blurred[outside_mask].mean())) < 12:
                continue  # no clear difference from what is around it
            best, best_area = (x, y, w, h), area
        if best is not None:
            break
    if best is None:
        return None
    return tuple(int(v * scale) for v in best)


class CameraSession:
    """The camera stays open while you place the page; Kasa keeps the last second of frames and says how the
    page sits. Capture takes the sharpest recent frame, only when you ask."""

    def __init__(self, camera_index: int = 0):
        import threading
        import time
        from collections import deque
        from .vision_pack import activate
        activate()
        import cv2
        self._cv2, self._time = cv2, time
        self.camera = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        if not self.camera.isOpened():
            self.camera.release()
            raise RuntimeError("Windows could not open the camera.")
        self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        self.frames = deque(maxlen=20)
        self.guidance = "Starting the camera."
        self.page = None
        self.preview_path = None  # set by the caller: a picture of the view, shown full screen in the box
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="kasa-camera", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        cv2, time = self._cv2, self._time
        last_check = 0.0
        while not self._stop.is_set():
            ok, frame = self.camera.read()
            if self._stop.is_set():
                return
            if not ok or frame is None:
                time.sleep(0.05)
                continue
            grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            sample = cv2.resize(grey, (640, max(1, round(640 * grey.shape[0] / grey.shape[1]))))
            sharp = float(cv2.Laplacian(sample, cv2.CV_64F).var())
            now = time.monotonic()
            with self._lock:
                self.frames.append((now, sharp, frame))
            if now - last_check > 0.4:
                last_check = now
                try:
                    page = find_page(frame)
                except cv2.error:
                    page = None
                self.page = page
                self.guidance = page_guidance(page, frame.shape[1], frame.shape[0], sharp)
                self._write_preview(frame, page)

    def _write_preview(self, frame, page) -> None:
        """The camera's view, with the page Kasa found outlined in green, for the full-screen box: so a
        sighted helper (or low vision) can see what the camera sees. Replaced in place, deleted on close."""
        path = self.preview_path
        if not path or self._stop.is_set():
            return
        cv2 = self._cv2
        view = frame.copy()
        if page is not None:
            x, y, w, h = page
            cv2.rectangle(view, (x, y), (x + w, y + h), (0, 200, 0), max(4, view.shape[1] // 200))
        scale = min(1.0, 1280 / view.shape[1])
        if scale < 1.0:
            view = cv2.resize(view, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        ok, data = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            return
        import os
        tmp = path + ".part"
        try:
            with open(tmp, "wb") as out:
                out.write(data.tobytes())
            if self._stop.is_set():
                os.remove(tmp)
            else:
                os.replace(tmp, path)
        except OSError:
            pass

    def capture_png(self, max_edge: int, canceled=lambda: False) -> bytes | None:
        cv2, time = self._cv2, self._time
        requested = time.monotonic()
        deadline = requested + 1.5
        recent = []
        # Only frames delivered after confirmation, not the sharp desk image before the page was placed.
        while time.monotonic() < deadline:
            if canceled() or self._stop.is_set():
                return None
            with self._lock:
                recent = [f for f in self.frames if f[0] >= requested]
            if recent and time.monotonic() - requested >= 0.25:
                break
            time.sleep(0.05)
        if not recent:
            raise RuntimeError("The camera sent no picture.")
        _, sharp, best = max(recent, key=lambda f: f[1])
        if sharp < 18:
            raise RuntimeError("The camera image was too blurry.")
        scale = min(1.0, (max_edge - 2) / max(best.shape[:2]))
        if scale < 1.0:
            best = cv2.resize(best, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        ok, encoded = cv2.imencode(".png", best)
        if not ok:
            raise RuntimeError("The camera image could not be transferred to local OCR.")
        return None if canceled() or self._stop.is_set() else encoded.tobytes()

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1.0)
        self.camera.release()
        if self.preview_path:
            import os
            for p in (self.preview_path, self.preview_path + ".part"):
                try:
                    os.remove(p)
                except OSError:
                    pass
