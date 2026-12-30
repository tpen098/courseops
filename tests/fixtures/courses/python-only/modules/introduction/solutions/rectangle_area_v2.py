def rectangle_area(width: float, height: float) -> float:
    """Return the area of a rectangle, rejecting negative sides."""
    if width < 0 or height < 0:
        raise ValueError("sides must not be negative")
    return width * height
