"""Offline handwriting transcription using the packaged TrOCR line model."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable, Iterator

MAX_LINES = 64
MAX_TOKENS = 64
LOW_TOKEN_PROBABILITY = 0.36


def _use_vision_pack() -> None:
    """OpenCV, NumPy and ONNX Runtime come from the downloadable vision pack (see vision_pack.py)."""
    from .vision_pack import activate
    activate()


def handwriting_rows(mask) -> Iterator[tuple[int, int]]:
    """Find separate bands containing ink in one straight column of text."""
    _use_vision_pack()
    import numpy as np
    active = np.count_nonzero(mask, axis=1) >= max(2, round(mask.shape[1] * 0.003))
    gap = max(2, round(mask.shape[0] * 0.003))
    start = end = None
    for y, ink in enumerate(active):
        if ink:
            if start is None:
                start = y
            end = y + 1
        elif start is not None and y - end >= gap:
            if end - start >= 5:
                yield start, end
            start = end = None
    if start is not None and end - start >= 5:
        yield start, end


def line_images(image):
    _use_vision_pack()
    import cv2
    import numpy as np

    grey = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    if grey.shape[0] < 12 or grey.shape[1] < 12:
        return
    if grey.shape[1] >= grey.shape[0] * 6:
        # A saved line crop can be much wider than a page. Preserve descenders
        # and the full writing band instead of applying the page margin rules.
        if float(grey.std()) >= 7:
            yield image
        return
    # Ignore the outer border, where a desk or the edge of the paper often appears.
    margin = max(1, int(min(grey.shape) * 0.012))
    block = min(51, max(11, (min(grey.shape) // 2) * 2 - 1))
    mask = cv2.adaptiveThreshold(grey, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, block, 17)
    mask[:margin] = mask[-margin:] = 0
    mask[:, :margin] = mask[:, -margin:] = 0
    # Remove ruled notebook lines without dropping handwritten strokes of ordinary length.
    rule = cv2.morphologyEx(mask, cv2.MORPH_OPEN,
                            cv2.getStructuringElement(cv2.MORPH_RECT, (max(25, grey.shape[1] // 2), 1)))
    mask = cv2.subtract(mask, rule)
    rows = list(handwriting_rows(mask))
    # Detached punctuation and descenders can leave a small gap inside a line.
    for index, (top, bottom) in enumerate(rows):
        left_candidates = np.flatnonzero(mask[top:bottom].any(axis=0))
        if len(left_candidates) < 8:
            continue
        height = bottom - top
        if height > max(55, grey.shape[0] * 0.22):
            # The page is not segmented reliably. Ask for a straighter, tighter capture.
            continue
        pad = max(3, height // 5)
        previous = rows[index - 1][1] if index else 0
        following = rows[index + 1][0] if index + 1 < len(rows) else grey.shape[0]
        y0, y1 = max((previous + top) // 2, top - pad), min((bottom + following + 1) // 2, bottom + pad)
        x0, x1 = max(0, int(left_candidates[0]) - pad), min(grey.shape[1], int(left_candidates[-1]) + pad + 1)
        if x1 > x0 and y1 > y0:
            yield image[y0:y1, x0:x1]


class HandwritingReader:
    def __init__(self, folder: Path | None = None) -> None:
        from .vision_pack import handwriting_model_dir
        _use_vision_pack()
        import onnxruntime as ort
        from tokenizers import Tokenizer

        # Official Windows builds can emit ONNX Runtime telemetry. Set this
        # before creating a session or passing any document to it.
        ort.disable_telemetry_events()
        root = folder or handwriting_model_dir()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.encoder = ort.InferenceSession(str(root / "encoder_model_quantized.onnx"), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        self.decoder = ort.InferenceSession(str(root / "decoder_model_quantized.onnx"), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))

    def read_line(self, image, canceled: Callable[[], bool]) -> tuple[str, bool]:
        import cv2
        import numpy as np

        if canceled():
            return "", True
        rgb = cv2.cvtColor(cv2.resize(image, (384, 384), interpolation=cv2.INTER_CUBIC), cv2.COLOR_BGR2RGB)
        pixels = np.ascontiguousarray((rgb.astype(np.float32) / 127.5 - 1.0).transpose(2, 0, 1)[None])
        if canceled():
            return "", True
        hidden = self.encoder.run(["last_hidden_state"], {"pixel_values": pixels})[0]
        if canceled():
            return "", True
        ids = [2]  # decoder start; EOS is also token 2 in this checkpoint
        uncertain = False
        complete = False
        for _ in range(MAX_TOKENS):
            if canceled():
                return "", True
            raw = self.decoder.run(["logits"], {"input_ids": np.array([ids], dtype=np.int64),
                                                "encoder_hidden_states": hidden})[0][0, -1]
            token = int(raw.argmax())
            if token == 2:
                complete = True
                break
            if token not in (0, 1):
                probability = 1.0 / float(np.exp(raw - raw[token]).sum())
                uncertain |= not math.isfinite(probability) or probability < LOW_TOKEN_PROBABILITY
            ids.append(token)
        if canceled():
            return "", True
        words = self.tokenizer.decode(ids[1:], skip_special_tokens=True).strip()
        return ("", True) if canceled() else (words, uncertain or not complete)

    def read_page(self, png: bytes, canceled: Callable[[], bool] = lambda: False) -> list[str]:
        import cv2
        import numpy as np

        if canceled():
            return []
        image = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("The selected file did not contain a readable image.")
        if max(image.shape[:2]) > 1800:
            scale = 1800 / max(image.shape[:2])
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        out = []
        for index, line in enumerate(line_images(image)):
            if canceled():
                return []
            if index >= MAX_LINES:
                out.append("Page limit reached. Capture the remaining lines separately.")
                break
            text, uncertain = self.read_line(line, canceled)
            if canceled():
                return []
            out.append(f"Uncertain line. {text}" if text and uncertain else text or "Unreadable line.")
        return out



def smoke_handwriting(folder: Path | None = None) -> list[str]:
    """Exercise preprocessing, both packaged ONNX graphs, and local decoding."""
    _use_vision_pack()
    import cv2
    import numpy as np

    page = np.full((220, 900, 3), 255, dtype=np.uint8)
    for index, text in enumerate(("Please read this note.", "Meet me on Monday.")):
        cv2.putText(page, text, (35, 75 + index * 85), cv2.FONT_HERSHEY_SCRIPT_COMPLEX,
                    1.55, (10, 10, 10), 2, cv2.LINE_AA)
    ok, png = cv2.imencode(".png", page)
    if not ok:
        raise RuntimeError("Could not prepare the document self-test.")
    result = HandwritingReader(folder).read_page(png.tobytes())
    if (len(result) != 2 or "please read this note" not in result[0].casefold()
            or "meet me on monday" not in result[1].casefold()):
        raise RuntimeError(f"The handwriting self-test could not verify both lines: {result}")
    return result


def find_uncertain_line(items, start: int, *, backwards: bool = False) -> int | None:
    step = -1 if backwards else 1
    for index in range(start + step, -1 if backwards else len(items), step):
        if items[index].name.startswith(("Uncertain line.", "Unreadable line.")):
            return index
    return None
