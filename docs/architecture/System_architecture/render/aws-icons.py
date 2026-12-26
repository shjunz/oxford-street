"""
aws-icons.py - Put the AWS icons of a deployment-view SVG in the top-left corner of their boxes and centre the box titles at the top.

compact-labels.py writes each AWS icon above the box title, so PlantUML stacks icon and title in
the middle of the box, and ELK draws deployment-node titles near the left edge. For every box
that holds an icon or has a deployment-node title (red), this moves the icon (an embedded PNG
<image>) to the box's top-left corner, puts the title and the line under it at the top, centred
across the box, and shrinks a line that would run into the icon. Text further down moves up by
the same amount. Titles of boxes with an icon turn red like the deployment-node titles. Run by
`make diagrams` after fix-elk-arrowheads.py; an SVG without icons is left unchanged.

    uv run --no-project python docs/architecture/System_architecture/render/aws-icons.py <file.svg> [...]
"""

# %%
# Imports
import re
import sys

# %%
# SVG patterns

IMAGE = re.compile(r'<image height="([\d.]+)" width="([\d.]+)" x="([-\d.]+)" (xlink:href="data:image/png[^"]*") '
                   r'y="([-\d.]+)"/>')
RECT = re.compile(r'<rect [^>]*height="([\d.]+)"[^>]*width="([\d.]+)" x="([-\d.]+)" y="([-\d.]+)"/>')
TEXT = re.compile(r"<text [^>]*>")
TITLE_RED = "#C00000"
# Note line under a deployment-node title (compact-labels.py, node_notes): placed like a title, drawn red
NOTE_RED = "#C00001"
# Gap between the icon and the box edges, and between the title and the line under it
PAD = 10
LINE_GAP = 6

# %%
# Reading the SVG

# One attribute of a tag
def _attr(tag, name):
    """
    Value of one attribute of an SVG tag.

    Parameters
    ----------
    tag : str
        Opening tag.
    name : str
        Attribute name.

    Returns
    -------
    value : str or None
        None if the tag has no such attribute.
    """
    m = re.search(rf' {name}="([^"]*)"', tag)
    return m.group(1) if m else None


# Smallest rectangle around an area
def _box_around(rects, x, y, w, h):
    """
    Smallest rectangle that contains the given area.

    Parameters
    ----------
    rects : list of tuple
        Rectangles as (x, y, width, height).
    x, y, w, h : float
        The area.

    Returns
    -------
    box : tuple or None
        (x, y, width, height), None if no rectangle contains the area.
    """
    inside = [r for r in rects if r[0] <= x and r[1] <= y and x + w <= r[0] + r[2] and y + h <= r[1] + r[3]]
    return min(inside, key=lambda r: r[2] * r[3]) if inside else None


# Text lines of a box, above the first box nested in it
def _lines(tags, box, rects):
    """
    Text lines inside a box, above the first box nested in it.

    Parameters
    ----------
    tags : list of tuple
        (index, opening tag) per <text> tag of the SVG.
    box : tuple
        (x, y, width, height) of the box.
    rects : list of tuple
        All rectangles of the SVG.

    Returns
    -------
    lines : list of list
        (index, opening tag) per word, grouped by line from top to bottom.
    """
    bx, by, bw, bh = box
    nested = [r for r in rects if r != box and bx <= r[0] and by < r[1] and r[0] + r[2] <= bx + bw
              and r[1] + r[3] <= by + bh]
    bottom = min([r[1] for r in nested], default=by + bh)
    rows = {}
    for i, tag in tags:
        x, y = float(_attr(tag, "x")), float(_attr(tag, "y"))
        if bx <= x <= bx + bw and by < y < bottom:
            rows.setdefault(round(y, 1), []).append((i, tag))
    return [rows[y] for y in sorted(rows)]

# %%
# Moving icons and titles

# One line moved to a baseline, centred in its box and shrunk to fit a width
def _place(line, box, baseline, width, red):
    """
    Opening tags of one line moved to a baseline and centred in a box, shrunk to fit a width.

    Parameters
    ----------
    line : list of tuple
        (index, opening tag) per word.
    box : tuple
        (x, y, width, height) of the box.
    baseline : float or None
        New baseline of the line, None for top of the box plus the shrunk font size.
    width : float
        Widest the line may be.
    red : bool
        True to colour the line like a deployment-node title.

    Returns
    -------
    tags : dict of int to str
        New opening tag per index.
    size : float
        Font size of the line after shrinking.
    """
    left = min(float(_attr(t, "x")) for _, t in line)
    right = max(float(_attr(t, "x")) + float(_attr(t, "textLength") or 0) for _, t in line)
    scale = min(1.0, width / (right - left)) if right > left else 1.0
    start = box[0] + (box[2] - (right - left) * scale) / 2
    size = float(_attr(line[0][1], "font-size")) * scale
    out = {}
    for i, tag in line:
        new = tag
        values = {"x": start + (float(_attr(tag, "x")) - left) * scale, "y": baseline}
        for name in ("font-size", "textLength"):
            if _attr(tag, name):
                values[name] = float(_attr(tag, name)) * scale
        for name, value in values.items():
            new = re.sub(rf' {name}="[^"]*"', f' {name}="{value:.4f}"', new, count=1)
        if red:
            new = re.sub(r' fill="[^"]*"', f' fill="{TITLE_RED}"', new, count=1)
        out[i] = new
    return out, size


# Icons to the top-left corner; titles centred at the top
def move_icons(svg):
    """
    SVG with each AWS icon in the top-left corner of its box and the box titles centred at the top.

    Parameters
    ----------
    svg : str
        SVG text written by PlantUML.

    Returns
    -------
    svg : str
        SVG text with icons and titles moved.
    moved : int
        Number of icons moved.
    """
    icons = [(float(x), float(y), float(w), float(h)) for h, w, x, _, y in IMAGE.findall(svg)]
    if not icons:
        return svg, 0
    rects = [(float(x), float(y), float(w), float(h)) for h, w, x, y in RECT.findall(svg)]
    tags = list(enumerate(TEXT.findall(svg)))

    # Boxes to fix: those holding an icon, and deployment nodes (red titles)
    boxes = {}
    for icon in icons:
        box = _box_around(rects, *icon)
        if box:
            boxes[box] = icon
    for _, tag in tags:
        if _attr(tag, "fill") == TITLE_RED:
            box = _box_around(rects, float(_attr(tag, "x")), float(_attr(tag, "y")) - 1, 1, 1)
            if box:
                boxes.setdefault(box, None)

    new_tags = {}
    corners = {}  # icon (x, y) -> new (x, y)
    for box, icon in boxes.items():
        bx, by, bw, bh = box
        icon_w, icon_h = (icon[2], icon[3]) if icon else (0.0, 0.0)
        if icon:
            corners[(icon[0], icon[1])] = (bx + PAD, by + PAD)
        lines = _lines(tags, box, rects)
        # A deployment node's own title is its red lines; what is drawn inside it stays put
        if any(_attr(tag, "fill") == TITLE_RED for line in lines for _, tag in line):
            lines = [line for line in lines if _attr(line[0][1], "fill") in (TITLE_RED, NOTE_RED)]
        top, shift = by + PAD, 0.0
        for k, line in enumerate(lines):
            # Title, the line under it and any further red line: stacked at the top
            note = _attr(line[0][1], "fill") == NOTE_RED
            if k < 2 or note or _attr(line[0][1], "fill") == TITLE_RED:
                # Centred, shrunk beside the icon
                beside = icon is not None and top < by + PAD + icon_h
                width = bw - 2 * (2 * PAD + icon_w) if beside else bw - 2 * PAD
                _, size = _place(line, box, 0.0, width, False)
                placed, _ = _place(line, box, top + size, width, red=icon is not None or note)
                shift = float(_attr(line[0][1], "y")) - (top + size)
                top += size + LINE_GAP
            else:
                # Lines further down: up by the same amount as the line above them
                placed = {i: re.sub(r' y="[^"]*"', f' y="{float(_attr(t, "y")) - shift:.4f}"', t, count=1)
                          for i, t in line}
            new_tags.update(placed)

    # Rebuild the SVG with the new <text> tags, then move the icons
    parts = TEXT.split(svg)
    out = [parts[0]]
    for i, tag in tags:
        out.append(new_tags.get(i, tag))
        out.append(parts[i + 1])
    svg = "".join(out)

    def corner(m):
        x, y = corners.get((float(m.group(3)), float(m.group(5))), (float(m.group(3)), float(m.group(5))))
        return f'<image height="{m.group(1)}" width="{m.group(2)}" x="{x:.4f}" {m.group(4)} y="{y:.4f}"/>'
    return IMAGE.sub(corner, svg), len(corners)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        with open(path, encoding="utf-8") as f:
            text, n = move_icons(f.read())
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        if n:
            print(f"{path}: {n} AWS icon(s) moved, box titles centred")
