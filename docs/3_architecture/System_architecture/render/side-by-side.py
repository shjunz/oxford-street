"""
side-by-side.py - Put the key table of an SVG (C1, C2 and the I diagrams) to the right of the diagram, or above it.

PlantUML stacks title, key table (legend) and diagram on top of each other and has no option to put them next
to each other. This splits the SVG by position (above the table's frame = title, inside = table, below = diagram)
and moves the parts: title centred at the top, diagram on the left, table on the right, both starting at the same
height. With --auto (the I diagrams), each SVG gets whichever of two layouts is closer to a 16:9 page: the table to the
right, or the table above the diagram (title, table, diagram, each centred); a wide, flat diagram gets its table above. With --stack, a second SVG without a table (the C2 read view) goes under the diagram of the first (the C2 write
view, whose table lists the rows of both) and the result is written to a new file. Run by `make diagrams` on the C1 and C2
views and by `make infra-diagrams` on every I diagram, after fix-elk-arrowheads.py, which needs the original coordinates; an SVG without a key table,
or one already arranged, is left unchanged.

    uv run --no-project python docs/3_architecture/System_architecture/render/side-by-side.py <file.svg> [...]
    uv run --no-project python docs/3_architecture/System_architecture/render/side-by-side.py --auto <file.svg> [...]
    uv run --no-project python docs/3_architecture/System_architecture/render/side-by-side.py --stack <top.svg> <below.svg> <out.svg>
"""

# %%
# Imports
import math
import re
import sys
import xml.etree.ElementTree as ET

# %%
# Layout

SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG)
ET.register_namespace("xlink", XLINK)
MARGIN = 12
GAP = 40  # between the diagram and the table, and between the title and both
SHAPE = 16 / 9  # width : height --auto aims at
LEGEND_RADIUS = "7.5"  # corner radius PlantUML gives only the table's frame
DONE = "side-by-side"


# %%
# Geometry

def bounds(element: ET.Element) -> tuple[float, float, float, float] | None:
    """Left, top, right, bottom of an element and everything in it; None if it draws nothing."""
    tag = element.tag.split("}")[-1]
    a = element.attrib
    xs, ys = [], []
    if tag in ("rect", "image"):
        x, y = float(a.get("x", 0)), float(a.get("y", 0))
        xs, ys = [x, x + float(a["width"])], [y, y + float(a["height"])]
    elif tag == "line":
        xs, ys = [float(a["x1"]), float(a["x2"])], [float(a["y1"]), float(a["y2"])]
    elif tag in ("ellipse", "circle"):
        rx, ry = float(a.get("rx", a.get("r", 0))), float(a.get("ry", a.get("r", 0)))
        xs, ys = [float(a["cx"]) - rx, float(a["cx"]) + rx], [float(a["cy"]) - ry, float(a["cy"]) + ry]
    elif tag == "text":
        x, y = float(a["x"]), float(a["y"])
        xs, ys = [x, x + float(a.get("textLength", 0))], [y - float(a.get("font-size", 0)), y]
    elif tag in ("polygon", "polyline"):
        n = [float(v) for v in re.findall(r"-?[\d.]+", a["points"])]
        xs, ys = n[0::2], n[1::2]
    elif tag == "path":
        # PlantUML paths use absolute M, L, C, A; only the end point of an arc counts
        for command, args in re.findall(r"([A-Za-z])([^A-Za-z]*)", a["d"]):
            n = [float(v) for v in re.findall(r"-?[\d.]+", args)]
            if command == "A":
                n = [v for i in range(0, len(n), 7) for v in n[i + 5:i + 7]]
            elif command not in "MLC":
                continue
            xs += n[0::2]
            ys += n[1::2]
    boxes = [b for b in map(bounds, element) if b]
    if xs:
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def union(elements: list[ET.Element]) -> tuple[float, float, float, float]:
    """Bounds of several elements together."""
    group = ET.Element("g")
    group.extend(elements)
    return bounds(group)


# %%
# Arrange

def arrange(path: str, below: str | None = None, out: str | None = None, auto: bool = False) -> str:
    """
    Rewrite one SVG with the key table on the right, or with --auto above the diagram when that is closer to SHAPE.

    Parameters
    ----------
    path : str
        SVG with a key table.
    below : str | None
        SVG without a key table, drawn under the diagram of `path`.
    out : str | None
        Where to write the result; None to rewrite `path`.
    auto : bool
        True to put the table above the diagram when the picture is then closer to SHAPE (not with `below`).

    Returns
    -------
    str
        What was done, for the log.
    """
    tree = ET.parse(path)
    root = tree.getroot()
    main = root.find(f"{{{SVG}}}g")
    if main.get("class") == DONE:
        return "already arranged"
    frame = next((r for r in main.iter(f"{{{SVG}}}rect") if r.get("rx") == LEGEND_RADIUS), None)
    if frame is None:
        return "no key table"
    _, top, _, bottom = bounds(frame)

    # Title above the frame, table inside, diagram below
    parts = {"title": [], "diagram": [], "key": []}
    for child in list(main):
        box = bounds(child)
        if box is None:
            continue
        middle = (box[1] + box[3]) / 2
        parts["title" if middle < top else "key" if middle <= bottom else "diagram"].append(child)

    # The second SVG, title and diagram together; its ids get a prefix so the two do not share one, the
    # references to them (url(#...), href="#...") follow, and its <defs> (the filters behind the coloured
    # backgrounds of the text) move into this SVG's <defs>
    if below:
        lower_root = ET.parse(below).getroot()
        for element in lower_root.iter():
            if "id" in element.attrib:
                element.set("id", "below-" + element.get("id"))
            for key, value in element.attrib.items():
                if "url(#" in value:
                    element.set(key, value.replace("url(#", "url(#below-"))
                elif key.endswith("href") and value.startswith("#"):
                    element.set(key, "#below-" + value[1:])
        defs = root.find(f"{{{SVG}}}defs")
        if defs is None:
            defs = ET.Element(f"{{{SVG}}}defs")
            root.insert(0, defs)
        for lower_defs in lower_root.findall(f"{{{SVG}}}defs"):
            defs.extend(list(lower_defs))
        lower = lower_root.find(f"{{{SVG}}}g")
        parts["below"] = [child for child in lower if bounds(child)]

    size = {name: union(elements) for name, elements in parts.items()}
    width = {name: b[2] - b[0] for name, b in size.items()}
    height = {name: b[3] - b[1] for name, b in size.items()}
    column = max(width["diagram"], width.get("below", 0))
    below_title = MARGIN + height["title"] + GAP

    # Size of the two layouts: table on the right, or table above the diagram; the one whose width : height is
    # nearer SHAPE (by ratio, so 2x too wide and 2x too tall count the same)
    right = (max(column + GAP + width["key"], width["title"]), max(height["diagram"], height["key"]))
    above = (max(width["diagram"], width["key"], width["title"]), height["key"] + GAP + height["diagram"])

    def off(size):
        return abs(math.log(size[0] / size[1] / SHAPE))

    on_top = auto and not below and off(above) < off(right)

    # Table above: title, table and diagram stacked, each centred
    if on_top:
        total = above[0]
        place = {
            "title": (MARGIN + (total - width["title"]) / 2, MARGIN),
            "key": (MARGIN + (total - width["key"]) / 2, below_title),
            "diagram": (MARGIN + (total - width["diagram"]) / 2, below_title + height["key"] + GAP),
        }
        content = above[1]

    # Table on the right: diagram and table side by side under the title
    else:
        total = right[0]
        left = MARGIN + (total - column - GAP - width["key"]) / 2
        place = {
            "title": (MARGIN + (total - width["title"]) / 2, MARGIN),
            "diagram": (left + (column - width["diagram"]) / 2, below_title),
            "key": (left + column + GAP, below_title),
        }
        left_height = height["diagram"]
        if below:
            place["below"] = (left + (column - width["below"]) / 2, below_title + height["diagram"] + 2 * GAP)
            left_height += 2 * GAP + height["below"]
        content = max(left_height, height["key"])

    for child in list(main):
        main.remove(child)
    main.set("class", DONE)
    for name, elements in parts.items():
        dx, dy = place[name][0] - size[name][0], place[name][1] - size[name][1]
        group = ET.SubElement(main, f"{{{SVG}}}g", {"transform": f"translate({dx:.4f},{dy:.4f})"})
        group.extend(elements)

    w = round(total + 2 * MARGIN)
    h = round(below_title + content + MARGIN)
    root.set("width", f"{w}px")
    root.set("height", f"{h}px")
    root.set("viewBox", f"0 0 {w} {h}")
    root.set("style", re.sub(r"width:[^;]*;height:[^;]*;", f"width:{w}px;height:{h}px;", root.get("style", "")))
    tree.write(out or path, encoding="utf-8", xml_declaration=False)
    where = "above the diagram" if on_top else "on the right"
    return f"key table {where}{', ' + below + ' below the diagram' if below else ''}, {w} x {h}"


if __name__ == "__main__":
    if sys.argv[1] == "--stack":
        top, lower, result = sys.argv[2:5]
        print(f"{result}: {arrange(top, lower, result)}")
    else:
        auto = sys.argv[1] == "--auto"
        for svg in sys.argv[1 + auto:]:
            print(f"{svg}: {arrange(svg, auto=auto)}")
