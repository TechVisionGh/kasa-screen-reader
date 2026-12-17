"""Screen regions used by local assistive recognition."""


def nearby_control_rect(bounds, window: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    x, y, width, height = window
    if bounds.width <= 0 or bounds.height <= 0:
        return None
    if (bounds.left >= x + width or bounds.top >= y + height
            or bounds.left + bounds.width <= x or bounds.top + bounds.height <= y):
        return None
    left = max(x, bounds.left - 110)
    top = max(y, bounds.top - 44)
    right = min(x + width, bounds.left + bounds.width + 110)
    bottom = min(y + height, bounds.top + bounds.height + 44)
    return left, top, right - left, bottom - top


def focused_control_rect(bounds, window: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    """Intersect control and foreground-window bounds, without capturing neighbouring content."""
    x, y, width, height = window
    left, top = max(x, bounds.left), max(y, bounds.top)
    right = min(x + width, bounds.left + bounds.width)
    bottom = min(y + height, bounds.top + bounds.height)
    return (left, top, right-left, bottom-top) if left < right and top < bottom else None
