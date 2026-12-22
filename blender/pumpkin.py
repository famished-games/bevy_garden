"""The pumpkin: one huge ribbed fruit lying on the earth, under large leaves held up like umbrellas."""
import math
from collections import namedtuple

from mathutils import Matrix, Vector

from style import COLORS, UP, Model, around, bend, broad

COLORS["pumpkin"] = "E5822C"
COLORS["pumpkin_green"] = "6FAE3A"
COLORS["pumpkin_stalk"] = "74873F"
COLORS["petal_pumpkin"] = "FBE262"

# ---- Its leaves.

# Half of the outline of a leaf, from its notch to its tip, around the point its stalk holds it by: degrees
# from the tip, how far for a young leaf, with five clear points, and for an old one, rounder.
OUTLINE = ((180, 0.13, 0.15), (173, 0.55, 0.62), (155, 0.84, 0.85), (132, 0.93, 0.95), (112, 0.81, 0.89),
           (96, 0.76, 0.86), (80, 0.92, 0.97), (64, 1.09, 1.09), (55, 1.09, 1.10), (43, 0.95, 1.0), (32, 0.83, 0.93),
           (19, 0.99, 1.04), (6, 1.17, 1.14), (0, 1.18, 1.15))
# Those of its points which have another one half way to the middle, for the leaf to be round.
RING = (0, 2, 5, 8, 10, 13)
# Its lobes: up to which angle, and where they go.
LOBES = ((32, 10), (96, 60), (181, 130))

# The light and the dark half of a leaf. Of two greens, they are told apart in the shade too.
PALE, PLAIN = ("leaf_light", "leaf"), ("leaf", "leaf_dark")


def umbrella(m, at, heading, wide, roll=0.0, paints=PLAIN, old=0.4, flip=False, luck=0.0, under=True):
    """A large leaf held by a stalk from below: its tip towards `heading`, its rim hanging. `flip`: its light
    half on the other side. `under`: with a dark sheet below."""
    size = wide * 0.5
    # Near the earth, it lies flat.
    droop = min(0.36, max(at[2] - 0.045, 0.0) / size * 0.5)
    ahead = around(heading)
    side = UP.cross(ahead)
    turn = Matrix.Rotation(roll, 3, ahead) @ Matrix.Rotation(0.05, 3, side)
    ahead, side, face = turn @ ahead, turn @ side, turn @ UP
    at = Vector(at)
    tone, normal = m._of_mass(at, face, None, None)
    tone = m._shifted(tone, luck)

    def place(degrees, far, hang=1.0):
        a = math.radians(degrees)
        # Its tip falls the most, what is behind its stalk the least.
        c = math.cos(a)
        hang *= 0.8 + (0.7 * c ** 1.5 if c > 0 else -0.25 * (-c) ** 1.5)
        return at + ((ahead * c + side * math.sin(a)) * far - face * droop * hang * far ** 1.8) * size

    middle = m.point(at)
    # The dark sheet is smaller than the leaf, and lower: they never touch.
    below = m.point(at - face * 0.10 * size) if under else None
    shared = {}
    for hand in (1, -1):
        # Each lobe has its own length, and hangs in its own way.
        moods = [(m.between(0.93, 1.05), m.between(0.75, 1.3)) for _ in LOBES]
        rim, ring, dark = [], {}, []
        for i, (degrees, young, late) in enumerate(OUTLINE):
            far = young + (late - young) * old
            lobe = next(k for k, (end, _) in enumerate(LOBES) if degrees <= end)
            long, hang = moods[lobe] if degrees not in (0, 180) else (1.0, 1.0)

            def put(part, hang=1.0):
                if degrees not in (0, 180):
                    return m.point(place(degrees * hand, far * long * part, hang))
                if (degrees, part) not in shared:
                    shared[degrees, part] = m.point(place(degrees, far * part, hang))
                return shared[degrees, part]
            rim.append(put(1.0, hang))
            if under:
                dark.append(m.point(place(degrees * hand, far * long * 0.84, hang) - face * 0.11 * size))
            if i in RING:
                ring[i] = put(0.55)
        light = (hand > 0) != flip
        shade = m._shifted(tone, 0.05 if light else -0.05)

        def face_of(material, corners, along, tone, normal):
            corners, along = (corners, along) if hand < 0 else (corners[::-1], along[::-1])
            m.face(material, corners, tone, [(0.5, v) for v in along], normal)
        for i, j in zip(RING, RING[1:]):
            degrees = (OUTLINE[i][0] + OUTLINE[j][0]) / 2
            way = math.radians(next(to for end, to in LOBES if degrees <= end)) * hand
            way = ahead * math.cos(way) + side * math.sin(way)

            def lit(mass, way=way):
                return (normal(mass) + way * 0.25).normalized()
            paint = paints[0 if light else 1]
            face_of(paint, (middle, ring[i], ring[j]), (0, 0.5, 0.5), shade, lit)
            face_of(paint, (ring[i], *rim[i:j + 1], ring[j]), (0.5, *[1.0] * (j - i + 1), 0.5), shade, lit)
            if under:
                # V is that of the leaf above: both nod together in the wind.
                face_of("leaf_dark", (below, *dark[i:j + 1][::-1]), (0, *[1.0] * (j - i + 1)), 0.1,
                        (way * 0.5 - face * 0.7).normalized())
    return face


# The first leaves of a sprout, as in style.py: how far along, how far aside.
ROUND = ((0.0, 0.16), (0.28, 0.72), (0.58, 1.0), (0.86, 0.80), (0.98, 0.38), (1.0, 0.0))


# ---- Its fruit and its flower.

# The side of a fruit, from below to the hollow of its stalk: how far out, how high, how much darker. What
# lies in the earth has no underside.
LYING = ((0.64, 0.0, 0.0), (0.82, 0.055, 0.0), (0.93, 0.15, 0.0), (0.99, 0.28, 0.0), (1.0, 0.44, 0.0),
         (0.97, 0.60, 0.0), (0.885, 0.745, 0.0), (0.75, 0.87, 0.0), (0.60, 0.945, 0.0), (0.44, 0.975, 0.03),
         (0.23, 0.92, 0.2), (0.09, 0.82, 0.4))
TIPPED = ((0.0, 0.06, 0.2), (0.36, 0.01, 0.1), *LYING[1:])
PICKED = ((0.0, 0.05, 0.42), (0.46, 0.01, 0.30), (0.91, 0.14, 0.12), (1.0, 0.47, 0.0), (0.79, 0.84, 0.0),
          (0.42, 0.97, 0.05), (0.10, 0.83, 0.4))
SMALL = ((0.55, 0.0, 0.1), (0.94, 0.22, 0.0), (1.0, 0.5, 0.0), (0.76, 0.86, 0.0), (0.40, 0.97, 0.05), (0.10, 0.84, 0.3))


def ribbed(m, middle, wide, tall, up=UP, ribs=9, stalk=(0.09, 0.05), side=LYING, material="pumpkin", tone=0.42,
          cuts=(0.0, 0.17, 0.5, 0.83), groove=0.16, earth=True):
    """A fruit. `wide` and `tall`: from one side to the other, and its height. `stalk`: where it bends to.
    `cuts`: the points across a rib, from its groove. `earth`: it lies on it, and is dark there."""
    up = Vector(up).normalized()
    u = up.orthogonal().normalized()
    v = up.cross(u)
    half, at = wide * 0.5, Vector(middle) - up * tall * 0.5
    widths = [m.between(0.84, 1.16) for _ in range(ribs)]
    total, start = sum(widths), m.between(0, math.tau)
    columns = []
    for k in range(ribs):
        luck, swell = m.between(-0.07, 0.07), m.between(0.96, 1.03)
        for cut in cuts:
            angle = start + (sum(widths[:k]) + cut * widths[k]) / total * math.tau
            hollow = (1 - math.sin(math.pi * cut)) ** 2
            columns.append((u * math.cos(angle) + v * math.sin(angle), hollow, luck, swell if cut else 1.0))

    grid = []
    for n, (out, high, dark) in enumerate(side):
        before, after = side[max(n - 1, 0)], side[min(n + 1, len(side) - 1)]
        dx, dz = (after[0] - before[0]) * half, (after[1] - before[1]) * tall
        length = math.hypot(dx, dz)
        ring = []
        for way, hollow, _, swell in columns:
            # Where the skin of the whole fruit looks; a groove goes in square to it.
            skin = (way * dz - up * dx) / length
            deep = groove * half * hollow if out else 0.0
            x = max(out * half * swell - dz / length * deep, 0.0)
            ring.append((at + way * x + up * (high * tall + dx / length * deep), skin))
        grid.append(ring)
    count = len(columns)
    rows = []
    for n, ring in enumerate(grid):
        if not side[n][0]:
            rows.append([(m.point(ring[0][0]), -up, tone - side[n][2], 0.5)] * count)
            continue
        row = []
        for i, (p, skin) in enumerate(ring):
            _, hollow, luck, _ = columns[i]
            aside = ring[(i + 1) % count][0] - ring[i - 1][0]
            along = grid[min(n + 1, len(grid) - 1)][i][0] - grid[max(n - 1, 0)][i][0]
            low = max(0.0, min(1.0, (0.17 - p.z) / 0.12)) if earth else 0.0
            # A rib is a bump on the whole fruit, as a clump is on a tree.
            normal = (aside.cross(along).normalized() + skin * 2.0 - UP * 1.6 * low).normalized()
            row.append((m.point(p), normal, tone + luck - 0.42 * hollow - 0.4 * low - side[n][2], 1.0 - hollow))
        rows.append(row)
    for low, high in zip(rows, rows[1:]):
        for i in range(count):
            j = (i + 1) % count
            corners = [low[i], *([low[j]] if low[j][0] != low[i][0] else []), high[j], high[i]]
            m.face(material, [c[0] for c in corners], [c[2] for c in corners], [(0.5, c[3]) for c in corners],
                   [c[1] for c in corners])
    foot = at + up * tall * 0.80
    end = foot + u * stalk[0] + v * stalk[1]
    if wide > 0.4:
        way, radii, sides = bend(foot, foot + up * 0.12, end + up * 0.15, 3), (0.05, 0.033, 0.028, 0.032), 7
    else:
        way, radii, sides = bend(foot, foot + up * 0.05, end + up * 0.06, 2), (0.02, 0.0135, 0.0125), 5
    m.tube(way, radii, sides, tone=0.4, material="pumpkin_stalk")


def trumpet(m, at, facing, radius, material="petal_pumpkin"):
    """A flower: a trumpet which opens in a star of five points. `at`: where its stalk ends."""
    facing = Vector(facing).normalized()
    u = facing.orthogonal().normalized()
    v = facing.cross(u)
    at, turn, fifth = Vector(at), m.between(0, math.tau), math.tau / 5

    def put(a, far, high):
        return m.point(at + ((u * math.cos(a) + v * math.sin(a)) * far + facing * high) * radius)
    throat = [put(turn + (k + 0.5) * fifth, 0.17, 0.0) for k in range(5)]
    notches = [put(turn + (k + 0.5) * fifth, m.between(0.47, 0.55), 0.62) for k in range(5)]
    for k in range(5):
        a = turn + (k + m.between(-0.06, 0.06)) * fifth
        out = u * math.cos(a) + v * math.sin(a)
        long, luck = m.between(0.92, 1.06), m.between(-0.06, 0.06)
        foot, middle, tip = put(a, 0.14, 0.0), put(a, 0.45, 0.58), put(a, long, 0.72)
        for hand, low, notch, shift in ((1, throat[k], notches[k], 0.12), (-1, throat[k - 1], notches[k - 1], -0.14)):
            side = put(a + hand * 0.3 * fifth, long * 0.76, 0.76)
            normal = (facing * 0.75 + out * 0.4 + UP * 0.2).normalized()
            for corners, along, tone in (((foot, middle, notch, low), (0, 0.6, 0.6, 0), 0.2),
                                         ((middle, tip, side, notch), (0.6, 1, 1, 0.6), 0.55 + luck + shift)):
                m.face(material, corners[::-hand], tone, [(0.5, w) for w in along[::-hand]], normal)
    m.face("heart", [put(turn + (k + 0.5) * fifth, 0.2, 0.34) for k in range(5)], 0.5, [(0.5, 1)] * 5, facing)


# ---- The plants. A place around the root: degrees, how far, how high.

# `foot`: the point of the vine its stalk comes from. `at`: where it is held.
Leaf = namedtuple("Leaf", "foot at heading wide roll paints old flip luck",
                  defaults=(0.0, PLAIN, 0.4, False, 0.0))

RIPE = (
    # Wide and low.
    dict(fruit=dict(middle=(0, -0.01, 0.20), wide=0.68, tall=0.42),
         vine=((-0.36, -0.30, 0.05), (-0.45, -0.02, 0.055), (-0.30, 0.24, 0.05), (0.0, 0.06, -0.06),
               (0.34, 0.12, 0.045), (0.45, -0.06, 0.055), (0.36, -0.30, 0.05), (0.20, -0.44, 0.05)),
         leaves=(Leaf(4, (122, 0.38, 0.60), -48, 0.50, 0.12, PALE, 0.6),
                 Leaf(3, (158, 0.45, 0.24), 132, 0.36, 0.0, PLAIN, 0.5, luck=-0.15),
                 Leaf(8, (30, 0.41, 0.46), 48, 0.41, -0.1, flip=True),
                 Leaf(9, (-2, 0.45, 0.23), 4, 0.35, 0.0, PLAIN, 0.4, True, -0.15),
                 Leaf(2, (200, 0.46, 0.32), 214, 0.39, 0.1, old=0.7),
                 Leaf(0, (230, 0.48, 0.13), 240, 0.31, 0.0, PLAIN, 0.3, True, -0.05),
                 Leaf(11, (-36, 0.48, 0.15), -44, 0.33, 0.0, PLAIN, 0.2, False, -0.05),
                 Leaf(14, (-72, 0.49, 0.10), -84, 0.20, 0.0, PLAIN, 0.0, True, 0.05),
                 Leaf(4, (92, 0.46, 0.11), 84, 0.31, 0.0, PLAIN, 0.4, False, -0.10))),
    # Rounder, taller.
    dict(fruit=dict(middle=(0.01, 0, 0.215), wide=0.60, tall=0.46, ribs=8, stalk=(-0.07, 0.08)),
         vine=((0.08, -0.47, 0.05), (0.27, -0.39, 0.05), (0.42, -0.16, 0.055), (0.30, 0.22, 0.05),
               (0.05, 0.04, -0.06), (-0.32, 0.12, 0.045), (-0.43, -0.04, 0.055), (-0.36, -0.28, 0.05)),
         leaves=(Leaf(6, (62, 0.31, 0.63), -86, 0.49, -0.12, PALE, 0.5, True),
                 Leaf(6, (18, 0.44, 0.24), 28, 0.36, 0.0, PLAIN, 0.5, luck=-0.15),
                 Leaf(10, (148, 0.40, 0.46), 132, 0.41, 0.1, old=0.6),
                 Leaf(4, (-18, 0.45, 0.33), -28, 0.39, -0.1, flip=True),
                 Leaf(11, (180, 0.44, 0.23), 176, 0.35, 0.0, PLAIN, 0.4, True, -0.15),
                 Leaf(13, (212, 0.48, 0.15), 222, 0.32, 0.0, PLAIN, 0.2, True, -0.05),
                 Leaf(2, (-54, 0.48, 0.12), -60, 0.31, 0.0, PLAIN, 0.3, False, -0.05),
                 Leaf(0, (-88, 0.50, 0.10), -110, 0.20, 0.0, PLAIN, 0.0, False, 0.05),
                 Leaf(9, (100, 0.45, 0.12), 104, 0.32, 0.0, PLAIN, 0.4, False, -0.10))),
    # Lying a little on its side, all its leaves on the other one.
    dict(fruit=dict(middle=(0.06, -0.05, 0.23), wide=0.64, tall=0.42, up=(0.458, -0.321, 0.829), side=TIPPED,
                    stalk=(0.05, -0.10)),
         vine=((0.38, 0.30, 0.05), (0.14, 0.40, 0.055), (-0.16, 0.34, 0.05), (-0.36, 0.16, 0.055),
               (-0.43, -0.10, 0.05), (-0.32, -0.34, 0.05), (-0.18, -0.45, 0.05)),
         root=((0.02, 0.06, -0.06), (-0.06, 0.20, 0.02), (-0.16, 0.34, 0.05)),
         leaves=(Leaf(4, (128, 0.33, 0.61), -24, 0.50, 0.1, PALE, 0.7),
                 Leaf(3, (100, 0.47, 0.17), 98, 0.37, 0.0, PLAIN, 0.5, luck=-0.15),
                 Leaf(2, (62, 0.46, 0.36), 54, 0.42, -0.1, flip=True),
                 Leaf(6, (156, 0.46, 0.22), 160, 0.36, 0.0, PLAIN, 0.4, True, -0.15),
                 Leaf(7, (190, 0.44, 0.38), 202, 0.41, 0.1, old=0.6),
                 Leaf(0, (33, 0.49, 0.14), 14, 0.32, 0.0, PLAIN, 0.2, False, -0.05),
                 Leaf(10, (222, 0.48, 0.14), 236, 0.31, 0.0, PLAIN, 0.3, True, -0.05),
                 Leaf(12, (-112, 0.50, 0.10), -86, 0.20, 0.0, PLAIN, 0.0, False, 0.05))),
)

GREEN = dict(ribs=7, cuts=(0.0, 0.28, 0.72), side=SMALL, material="pumpkin_green", tone=0.5)

GROWN = (
    dict(fruit=dict(GREEN, middle=(-0.11, -0.22, 0.12), wide=0.27, tall=0.20, up=(-0.2, -0.25, 1), stalk=(0.03, 0.02)),
         flower=(5, (-46, 0.20, 0.28), (0.25, -0.25, 1), 0.10),
         vine=((-0.36, -0.12, 0.05), (-0.24, 0.05, 0.055), (0.0, 0.02, -0.06), (0.22, 0.07, 0.05), (0.38, -0.04, 0.05)),
         leaves=(Leaf(3, (110, 0.13, 0.41), -64, 0.37, 0.12, PALE),
                 Leaf(5, (22, 0.29, 0.31), 30, 0.32, -0.1, PLAIN, 0.3, True),
                 Leaf(2, (172, 0.29, 0.25), 180, 0.34, 0.1),
                 Leaf(5, (62, 0.32, 0.15), 70, 0.30, 0.0, PLAIN, 0.3, luck=-0.15),
                 Leaf(0, (212, 0.42, 0.12), 222, 0.26, 0.0, PLAIN, 0.2, True, -0.05),
                 Leaf(8, (-12, 0.42, 0.12), -20, 0.21, 0.0, PLAIN, 0.1))),
    dict(fruit=dict(GREEN, middle=(0.08, -0.25, 0.12), wide=0.26, tall=0.20, up=(0.25, -0.2, 1), stalk=(-0.03, 0.02)),
         flower=(5, (214, 0.20, 0.26), (-0.25, -0.22, 1), 0.10),
         vine=((0.36, -0.22, 0.05), (0.27, 0.02, 0.055), (0.0, 0.02, -0.06), (-0.2, 0.11, 0.05), (-0.38, 0.0, 0.05)),
         leaves=(Leaf(5, (66, 0.13, 0.42), -114, 0.36, -0.12, PALE, 0.5, True),
                 Leaf(6, (152, 0.29, 0.32), 144, 0.32, 0.1, PLAIN, 0.3),
                 Leaf(2, (4, 0.30, 0.25), 2, 0.34, -0.1, flip=True),
                 Leaf(3, (42, 0.34, 0.14), 40, 0.30, 0.0, PLAIN, 0.3, luck=-0.15),
                 Leaf(0, (-34, 0.44, 0.12), -44, 0.27, 0.0, PLAIN, 0.2, luck=-0.05),
                 Leaf(8, (184, 0.42, 0.11), 192, 0.21, 0.0, PLAIN, 0.1, True))),
    dict(fruit=dict(GREEN, middle=(0.02, -0.25, 0.115), wide=0.27, tall=0.19, up=(0.1, -0.3, 1), stalk=(0.0, -0.035)),
         flower=(6, (-26, 0.26, 0.23), (0.3, -0.2, 1), 0.10),
         vine=((-0.36, 0.20, 0.05), (-0.22, 0.03, 0.055), (0.0, 0.02, -0.06), (0.22, 0.02, 0.05), (0.42, -0.12, 0.05)),
         leaves=(Leaf(3, (134, 0.16, 0.41), -46, 0.37, 0.1, PALE, 0.5),
                 Leaf(5, (80, 0.27, 0.27), 76, 0.32, -0.1, PLAIN, 0.3, True),
                 Leaf(2, (190, 0.29, 0.31), 200, 0.33, 0.1),
                 Leaf(1, (150, 0.36, 0.14), 146, 0.31, 0.0, PLAIN, 0.3, luck=-0.15),
                 Leaf(6, (32, 0.37, 0.15), 28, 0.28, 0.0, PLAIN, 0.2, luck=-0.05),
                 Leaf(8, (-18, 0.46, 0.11), -30, 0.21, 0.0, PLAIN, 0.1, True))),
)

YOUNG = (
    dict(vine=((0, 0, -0.06), (0.01, 0.01, 0.03), (0.05, 0.02, 0.055)),
         leaves=(Leaf(2, (100, 0.07, 0.25), -62, 0.23, 0.12, PALE, 0.2),
                 Leaf(4, (14, 0.17, 0.18), 10, 0.20, -0.1, PLAIN, 0.2, True),
                 Leaf(2, (172, 0.17, 0.155), 186, 0.19, 0.1, PLAIN, 0.1),
                 Leaf(2, (250, 0.16, 0.10), 246, 0.14, 0.0, PALE, 0.0, True))),
    dict(vine=((0, 0, -0.06), (-0.01, 0.0, 0.03), (-0.05, 0.03, 0.055)),
         leaves=(Leaf(2, (60, 0.08, 0.25), -110, 0.22, -0.12, PALE, 0.2, True),
                 Leaf(4, (160, 0.17, 0.19), 154, 0.21, 0.1, PLAIN, 0.2),
                 Leaf(2, (-6, 0.17, 0.14), -14, 0.18, -0.1, PLAIN, 0.1, True))),
    dict(vine=((0, 0, -0.06), (0.0, 0.01, 0.03), (0.04, 0.05, 0.055)),
         leaves=(Leaf(2, (130, 0.09, 0.24), -40, 0.23, 0.1, PALE, 0.2),
                 Leaf(4, (50, 0.17, 0.16), 46, 0.20, -0.1, PLAIN, 0.2, True),
                 Leaf(2, (200, 0.17, 0.18), 210, 0.19, 0.1, PLAIN, 0.1),
                 Leaf(2, (-50, 0.16, 0.10), -56, 0.14, 0.0, PALE, 0.0))),
)


def smooth_way(points, steps=2):
    """More points along a way, which goes through all of these."""
    points = [Vector(p) for p in points]
    out = []
    for i in range(len(points) - 1):
        a, b, c, d = points[max(i - 1, 0)], points[i], points[i + 1], points[min(i + 2, len(points) - 1)]
        for k in range(steps):
            t = k / steps
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2
                              + (3 * b - a - 3 * c + d) * t ** 3))
    return out + [points[-1]]


def rising(foot, end, face, steps):
    """The way of a stalk: up from the vine, then square into its leaf."""
    long = (end - foot).length
    a, b = foot + UP * long * 0.4, end - face * long * 0.4
    return [foot * (1 - t) ** 3 + a * 3 * t * (1 - t) ** 2 + b * 3 * t * t * (1 - t) + end * t ** 3
            for t in (k / steps for k in range(steps + 1))]


def place(at):
    degrees, far, high = at
    return around(math.radians(degrees), far, high)


def plant(m, vine, leaves, fruit=None, flower=None, root=None, thick=0.022, stalk=(0.017, 0.0125), steps=3,
          covered=0.3):
    """`thick`: of the vine; `stalk`: of the stalks, at both ends. Above `covered`, a leaf has an underside."""
    vine = smooth_way(vine)
    m.tube(vine, thick, 4, tone=0.1)
    if root:
        m.tube(root, thick, 4, tone=0.1, closed=False)
    for leaf in leaves:
        foot, held = vine[leaf.foot], place(leaf.at)
        face = umbrella(m, held, math.radians(leaf.heading), *leaf[3:], under=held.z > covered)
        m.tube(rising(foot, held - face * 0.014, face, steps + (held.z > 0.3)), stalk, 4, tone=0.1)
    if flower:
        foot, at, facing, radius = flower
        foot, at, facing = vine[foot], place(at), Vector(facing).normalized()
        m.tube(bend(foot, at - facing * (at - foot).length * 0.6, at + facing * 0.012, 3),
               (0.0135, 0.0125, 0.0125, 0.024), 5, tone=0.3)
        trumpet(m, at, facing, radius)
    if fruit:
        ribbed(m, **fruit)


def sprout(m, variant):
    """Its two first leaves, thick and round, and the small one which follows."""
    turn, lean = (0.2, 2.4, 4.4)[variant], (0.30, 0.42, 0.18)[variant]
    top = around(turn + 1.4, 0.010, 0.080)
    m.tube([(0, 0, -0.06), top], (0.010, 0.008), 5, tone=0.3, closed=False)
    for side, long, rise in ((0.0, 0.092, 0.42), (math.pi + 0.35, 0.080, 0.60)):
        way = around(turn + side)
        m.leaf(top, way + UP * rise, long, 0.072, material=PALE, outline=ROUND, lean=lean, fold=0.12, tone=0.55,
                   normal=(UP + way * 0.35).normalized())
    way = around(turn + 1.7, 0.3, 1.0)
    m.tube([top, top + way * 0.03], (0.006, 0.005), 3, tone=0.3, closed=False)
    m.leaf(top + way * 0.026, around(turn + 1.7, 1.0, 0.8), 0.046, 0.052, material=PLAIN, outline=broad(), lean=0.45)


def build(stage, variant):
    m = Model(seed=variant + 1)
    if stage == "sprout":
        sprout(m, variant)
    elif stage == "young":
        plant(m, **YOUNG[variant], thick=0.0125, stalk=(0.0125, 0.0105), steps=2, covered=0.12)
    elif stage == "grown":
        plant(m, **GROWN[variant], thick=0.0185, stalk=(0.0145, 0.0125), covered=0.2)
    else:
        plant(m, **RIPE[variant])
    return m


def produce():
    m = Model(seed=1)
    ribbed(m, (0, 0, -0.04), 0.68, 0.43, stalk=(0.10, -0.08), side=PICKED, earth=False)
    return m
