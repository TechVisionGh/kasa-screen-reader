"""Speak colours reported by the provider as Windows COLORREF values."""

_NAMES = {
    (0, 0, 0): "black", (255, 255, 255): "white", (255, 0, 0): "red",
    (0, 128, 0): "green", (0, 255, 0): "lime green", (0, 0, 255): "blue",
    (255, 255, 0): "yellow", (0, 255, 255): "cyan", (255, 0, 255): "magenta",
    (128, 128, 128): "grey", (192, 192, 192): "silver", (128, 0, 0): "maroon",
    (0, 0, 128): "navy", (128, 0, 128): "purple", (255, 165, 0): "orange",
}


def colour_name(value):
    """Return None for unsupported/mixed/non-COLORREF values, including bool."""
    if type(value) is not int or not 0 <= value <= 0xFFFFFF:
        return None
    rgb = (value & 255, (value >> 8) & 255, (value >> 16) & 255)
    return _NAMES.get(rgb) or "RGB " + ", ".join(map(str, rgb))


def describe_colours(foreground, background):
    fg, bg = colour_name(foreground), colour_name(background)
    parts = []
    if fg:
        parts.append(f"Text colour {fg}")
    if bg:
        parts.append(f"background {bg}")
    return ", ".join(parts) + "." if parts else ""
