"""Point the arrowheads in an ELK-rendered PlantUML SVG along their lines.

PlantUML 1.2025.10 with `!pragma layout elk` (see layout-elk.puml) draws every arrowhead
pointing down, whatever the direction the arrow enters its target box: arrows that come in
from below or the side look reversed. This rotates each arrowhead about its tip so it points
along the last segment of its line. Arrowheads that already point the right way are left
unchanged, so running it twice is harmless.

    uv run --no-project python docs/3_architecture/System_architecture/render/fix-elk-arrowheads.py <file.svg> [...]
"""

import math
import re
import sys

LINE = re.compile(r'<line [^>]*x1="([-\d.]+)" x2="([-\d.]+)" y1="([-\d.]+)" y2="([-\d.]+)"')
POLYGON = re.compile(r'(<polygon [^>]*points=")([^"]+)(")')
EPS = 0.01


def fix(svg: str) -> tuple[str, int]:
    # end point -> direction of the segment arriving there
    ends = {}
    for x1, x2, y1, y2 in (tuple(map(float, m)) for m in LINE.findall(svg)):
        ends[(round(x2, 2), round(y2, 2))] = (x2 - x1, y2 - y1)

    fixed = 0

    def rotate(m: re.Match) -> str:
        nonlocal fixed
        nums = [float(v) for v in m.group(2).replace(" ", ",").split(",") if v]
        pts = list(zip(nums[0::2], nums[1::2]))
        # PlantUML arrowhead: tip, arm, inner notch, arm, tip
        if len(pts) != 5 or math.dist(pts[0], pts[4]) > EPS:
            return m.group(0)
        tip = pts[0]
        want = ends.get((round(tip[0], 2), round(tip[1], 2)))
        if not want or want == (0.0, 0.0):
            return m.group(0)
        have = (tip[0] - pts[2][0], tip[1] - pts[2][1])  # notch -> tip
        angle = math.atan2(want[1], want[0]) - math.atan2(have[1], have[0])
        if abs(math.remainder(angle, 2 * math.pi)) < 1e-3:
            return m.group(0)
        c, s = math.cos(angle), math.sin(angle)
        out = []
        for x, y in pts:
            dx, dy = x - tip[0], y - tip[1]
            out.append(f"{tip[0] + c * dx - s * dy:.4f},{tip[1] + s * dx + c * dy:.4f}")
        fixed += 1
        return m.group(1) + ",".join(out) + m.group(3)

    return POLYGON.sub(rotate, svg), fixed


if __name__ == "__main__":
    for path in sys.argv[1:]:
        with open(path, encoding="utf-8") as f:
            svg, n = fix(f.read())
        with open(path, "w", encoding="utf-8") as f:
            f.write(svg)
        print(f"{path}: {n} arrowhead(s) turned")
