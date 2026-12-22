"""The sunflower: a great head on a tall bent stem, above heart-shaped leaves which hang.

The game turns it to the sun, which is thus always on its +X side.
"""
import math

from mathutils import Matrix, Vector

from contract import bounds
from style import COLORS, GOLDEN, UP, Model, around, pointed

# Lemon rather than yellow: the sun of the evening turns it to a warm yellow, never to orange.
COLORS["petal_sunflower"] = "F7E63E"
COLORS["petal_sunflower_dark"] = "F0C22C"
COLORS["seeds"] = "7A4A24"
COLORS["seeds_dark"] = "4E3018"

# The greens of a leaf, its lighter half first: two materials stay apart under any sun. From
# the ground up to the head.
DARK = ("leaf_dark", "leaf_dark")
PLAIN = ("leaf", "leaf_dark")
SUNNY = ("leaf_light", "leaf")
# How much a leaf is lit as a part of the whole plant, against by the way it looks itself.
AWAY = 0.5
# A leaf longer than this is painted with more than one tone a half.
LARGE = 0.32
# How far an edge waves from the foot of a leaf to its tip, in radians.
WAVES = 5.0

# The throws of the dice which were chosen, one for each variant.
SEEDS = {"sprout": (1, 2, 3), "young": (3, 1, 2), "grown": (1, 4, 1), "ripe": (1, 3, 1)}


# ---- Outlines, as in style.py.

def broad_heart():
    """Rounder than `heart`, its lobes further back: a large leaf, to be seen from afar."""
    return [(0.0, 0.0), (-0.14, 0.16), (-0.21, 0.32), (-0.23, 0.50), (-0.20, 0.70), (-0.11, 0.89), (0.04, 0.99),
            (0.20, 0.97), (0.36, 0.85), (0.52, 0.64), (0.68, 0.41), (0.84, 0.18), (1.0, 0.0)]


def slim_heart():
    """With small lobes: the leaves near the head, and the young ones."""
    return [(0.0, 0.0), (-0.06, 0.17), (-0.08, 0.36), (-0.06, 0.57), (0.01, 0.79), (0.12, 0.95), (0.27, 1.0),
            (0.44, 0.87), (0.61, 0.60), (0.80, 0.27), (1.0, 0.0)]


def ray():
    """A petal of the crown."""
    return [(0.0, 0.50), (0.50, 1.0), (0.80, 0.62), (1.0, 0.0)]


def sepal():
    """Wide at its foot, as a blade of grass."""
    return [(0.0, 0.60), (0.35, 1.0), (0.70, 0.60), (1.0, 0.0)]


def oval():
    """The first two leaves of a sprout."""
    return [(0.0, 0.22), (0.20, 0.82), (0.50, 1.0), (0.82, 0.74), (1.0, 0.0)]


# ---- Brushes of its own: stems, and leaves which hang.

def curve(points, steps=3):
    """A smooth way through all of these points."""
    p = [Vector(q) for q in points]
    p = [p[0] * 2 - p[1], *p, p[-1] * 2 - p[-2]]
    way = [p[1]]
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        for t in (i / steps for i in range(1, steps + 1)):
            way.append((b * 2 + (c - a) * t + (a * 2 - b * 5 + c * 4 - d) * t * t
                        + (b * 3 - a - c * 3 + d) * t ** 3) * 0.5)
    return way


def at_height(way, z):
    """Where a stem is at this height."""
    return next(p.lerp(q, (z - p.z) / (q.z - p.z)) for p, q in zip(way, way[1:]) if p.z <= z <= q.z)


def stem(m, points, foot, tip, sides=7):
    """From 6 cm into the ground, a little wider there, and wider again under the head."""
    way = curve([(0, 0, -0.06), *points])
    count = len(way) - 1
    radii = [foot + (tip - foot) * i / count for i in range(count + 1)]
    radii[0], radii[-1] = foot * 1.2, tip * 1.35
    m.tube(way, radii, sides=sides, tone=0.1)
    return way


def hanging_leaf(m, foot, out, length, width, rise, fall, drape, twist=0.0, swing=0.0, tone=0.5, paint=PLAIN,
                 outline=None):
    """A leaf along one curve: `rise` and `fall` are its slopes at its foot and at its tip, in
    radians. `drape`: how much its sides hang, as a cloth on a rope. `twist`: how far it turns on
    itself, and `swing`: how far aside its tip goes, in radians too. `paint`: the greens of its
    halves."""
    foot, out = Vector(foot), Vector((out[0], out[1], 0)).normalized()
    outline = outline or broad_heart()

    # Its middle, walked step by step.
    steps = 40
    places, ways, sides = [foot], [], []
    for i in range(steps + 1):
        t = i / steps
        slope, ahead = rise + (fall - rise) * t, Matrix.Rotation(swing * t, 3, UP) @ out
        ways.append(ahead * math.cos(slope) + UP * math.sin(slope))
        sides.append(Matrix.Rotation(twist * t, 3, ways[-1]) @ UP.cross(ahead))
        places.append(places[-1] + ways[-1] * length / steps)

    def middle(t):
        if t <= 0:
            return foot + ways[0] * t * length
        i = min(int(t * steps), steps - 1)
        return places[i].lerp(places[i + 1], t * steps - i)

    def frame(t):
        """Its side there, its upper side, and how much it hangs: its lobes lie flat."""
        i = round(max(0.0, t) * steps)
        return sides[i], ways[i].cross(sides[i]), -drape * max(0.0, min(1.0, (t + 0.15) / 0.45))

    def light(t, hand):
        """It turns along a large leaf, whose bend shows as a border of tones. Each half of a
        small one is a single tone."""
        t = t if length > LARGE else 0.4
        side, up, slope = frame(t)
        place, face = middle(t), (up - side * slope * hand).normalized()
        return lambda mass: mass.normal(place, ((place - mass.middle).normalized() * AWAY + face).normalized())

    # The half which looks at the sun is the lighter one: by its green, or else by its tone.
    lighter = 1 if UP.cross(out).x * drape > m.between(-0.06, 0.06) else -1
    apart = 0.11 if paint[0] == paint[1] else 0.0
    # Each point of the outline is tied to one of the middle: as in `Model.leaf`.
    ties = [max(0.0, min(t for t, _ in outline[i:])) for i in range(len(outline))]
    spine = {t: m.point(middle(t)) for t in sorted(set(ties))}
    for hand in (1, -1):
        # An edge is a single curve, which waves slowly.
        wide, start = m.between(0.93, 1.05), m.between(0, math.tau)
        rim = []
        for tie, (t, s) in zip(ties, outline):
            if s == 0.0:
                rim.append(spine[tie])
                continue
            side, up, slope = frame(t)
            wave = math.sin(start + t * WAVES)
            half = width * 0.5 * s * (wide + 0.05 * wave)
            rim.append(m.point(middle(t) + side * half * hand + up * (half * slope + 0.03 * wave * length)))
        for i in range(len(outline) - 1):
            corners = {}
            for index, t in ((spine[ties[i]], ties[i]), (rim[i], outline[i][0]), (rim[i + 1], outline[i + 1][0]),
                             (spine[ties[i + 1]], ties[i + 1])):
                corners.setdefault(index, max(0.0, t))
            if len(corners) > 2:
                order = list(corners)[::-hand]
                m.face(paint[hand != lighter], order, tone + apart * hand * lighter,
                       [(0.5, corners[c]) for c in order], [light(corners[c], hand) for c in order])


def leaf_on_stalk(m, way, z, angle, length, width, reach, lift, rise, **looks):
    """Set on the stem `way` at the height `z`: a stalk which rises, `reach` aside and `lift` up,
    and the leaf which hangs from its end."""
    foot, out = at_height(way, z), around(angle)
    end = foot + out * reach + UP * lift
    # The stalk goes on a little under the leaf.
    under = end + (out * math.cos(rise) + UP * math.sin(rise)) * length * 0.12 - UP * 0.014
    thick = 0.016 if length > 0.3 else 0.0135
    m.tube([foot, foot.lerp(end, 0.5) - UP * lift * 0.12, end - UP * 0.010, under],
           (thick, thick * 0.9, thick * 0.75, thick * 0.4), sides=5, tone=0.4)
    hanging_leaf(m, end, out, length, width, rise, **looks)


def leaves(m, way, turn, table, small=()):
    """Around a stem by the golden angle, those at the top less hanging. `table`: height, length,
    width, tone and paint of each. `small`: those in the dark, close to the stem: height, angle
    and length."""
    for i, (z, length, width, tone, paint) in enumerate(table):
        t = i / (len(table) - 1)
        leaf_on_stalk(m, way, z, turn + i * GOLDEN, length, width, reach=length * (0.33 - 0.07 * t),
                      lift=length * (0.35 + 0.02 * t), rise=-0.05 + 0.25 * t + m.between(-0.22, 0.22),
                      fall=-1.28 + 0.15 * t + m.between(-0.26, 0.26), drape=0.72 - 0.12 * t + m.between(-0.12, 0.12),
                      twist=m.between(0.15, 0.55) * m.dice.choice((-1, 1)), swing=m.between(-0.35, 0.35),
                      tone=tone, paint=paint, outline=broad_heart() if length > LARGE else slim_heart())
    for z, angle, length in small:
        leaf_on_stalk(m, way, z, turn + angle, length, length * 0.62, reach=0.04, lift=0.05, rise=0.3, fall=-1.4,
                      drape=0.3, tone=0.02, paint=DARK, outline=pointed())


# ---- The head, open or closed.

class Head:
    """Where things are around a head: `at` is its middle, `facing` where it looks."""

    def __init__(self, m, at, facing, size, seed):
        self.m, self.at, self.facing, self.size = m, Vector(at), Vector(facing).normalized(), size
        # It remains itself, whatever is drawn before it.
        m.dice.seed(seed)
        self.turn = m.between(0, math.tau)

    def ring(self, count, spread, turn=0.0):
        """Directions around it, not quite evenly."""
        u = UP.cross(self.facing).normalized()
        v = self.facing.cross(u)
        angles = [self.turn + turn + (i + self.m.between(-spread, spread)) * math.tau / count for i in range(count)]
        return [u * math.cos(a) + v * math.sin(a) for a in angles]

    def spot(self, out, far, high):
        return self.at + (out * far + self.facing * high) * self.size

    def solid(self, profile, sides, tone, material, turn=None):
        self.m.lathe(self.at, self.facing, [(high * self.size, far * self.size) for high, far in profile], sides=sides,
                     tone=tone, material=material, turn=turn)

    def still(self, first):
        """Leaves nod in the wind, the more so towards their tip. Not these, from the face `first`
        on: they would go through the petals."""
        for _, _, _, uvs, _ in self.m.faces[first:]:
            uvs[:] = [(u, 0.35) for u, _ in uvs]


def flat_petal(m, foot, way, length, width, bend, up, tone, material, normal, roll=0.0):
    """In a single tone, for what is behind: half the triangles of `Model.leaf`."""
    way = way.normalized()
    side = Matrix.Rotation(roll, 3, way) @ up.cross(way).normalized()
    rows = []
    for t, s in ray():
        p, half = foot + (way * t - up * bend * t * t) * length, width * 0.5 * s * m.between(0.94, 1.06)
        rows.append((t, [m.point(p - side * half), m.point(p + side * half)] if s else [m.point(p)]))
    for (t, low), (t2, high) in zip(rows, rows[1:]):
        m.face(material, low + high[::-1], tone, [(0.5, t)] * 2 + [(0.5, t2)] * len(high), normal)


def head(m, at, facing, size=1.0, seed=0):
    """Two rings of petals around a brown dome; behind, a cup and its pointed sepals."""
    h = Head(m, at, facing, size, seed)
    facing = h.facing

    # The petals behind, darker, fall back; those in front rise, then open, folded as a gutter.
    # Flat, they would all be threads from the side: each turns on itself, one to the left, the
    # next to the right.
    for i, o in enumerate(h.ring(15, 0.16)):
        flat_petal(m, h.spot(o, 0.090, -0.004), o + facing * m.between(-0.22, 0.06),
                   0.205 * size * m.between(0.86, 1.04), 0.080 * size * m.between(0.92, 1.1), m.between(0.02, 0.24),
                   facing, 0.40 + m.between(-0.05, 0.05), "petal_sunflower_dark", facing * 0.75 + o * 0.55,
                   roll=(-1) ** i * m.between(0.15, 0.45))
    for i, o in enumerate(h.ring(14, 0.16, turn=0.21)):
        m.leaf(h.spot(o, 0.100, 0.006), o + facing * m.between(0.42, 0.54), length=0.190 * size * m.between(0.84, 1.06),
               width=0.100 * size * m.between(0.92, 1.1), outline=ray(), lean=m.between(0.18, 0.56), fold=0.60,
               roll=(-1) ** i * m.between(0.10, 0.20), halves=0.15, tone=(0.24, 0.42, 0.33)[i % 3],
               material="petal_sunflower", normal=facing * 0.75 + o * 0.55, up=facing)

    # The disc, in two browns.
    h.solid([(-0.004, 0.106), (0.012, 0.118), (0.038, 0.072)], 16, 0.35, "seeds", h.turn)
    h.solid([(0.038, 0.072), (0.050, 0.0)], 16, 0.12, "seeds_dark", h.turn)

    first = len(m.faces)
    h.solid([(-0.096, 0.0), (-0.086, 0.024), (-0.062, 0.056), (-0.008, 0.126)], 10, 0.3, "leaf_dark")
    for i, o in enumerate(h.ring(9, 0.10)):
        m.leaf(h.spot(o, 0.010, -0.090), o + facing * 0.36, length=0.184 * size * m.between(0.88, 1.08),
               width=0.082 * size, outline=sepal(), lean=-0.10, fold=0.12, halves=0.3,
               tone=0.45 + m.between(-0.1, 0.1), material="leaf" if i % 2 else "leaf_dark",
               normal=o * 0.7 - facing * 0.4 + UP * 0.2, up=-facing)
    h.still(first)


def neck(at, facing, size=1.0):
    """Where a stem enters the head."""
    return Vector(at) - Vector(facing).normalized() * 0.062 * size


def bud(m, at, facing, size, opening, seed):
    """A closed head: a flame of petals which comes out of two rings of sepals. `at`: its foot."""
    h = Head(m, at, facing, size, seed)
    facing = h.facing

    # What is seen between the petals, then the petals.
    h.solid([(0.050, 0.040), (0.105, 0.0)], 8, 0.0, "petal_sunflower_dark")
    for i, o in enumerate(h.ring(8, 0.12)):
        flat_petal(m, h.spot(o, 0.036, 0.050), facing + o * (0.36 + opening), 0.120 * size * m.between(0.84, 1.08),
                   0.058 * size, m.between(0.54, 0.66), o, 0.42 + 0.14 * (i % 2),
                   "petal_sunflower" if i % 2 else "petal_sunflower_dark", facing * 0.55 + o * 0.7)

    first = len(m.faces)
    h.solid([(-0.006, 0.013), (0.016, 0.040), (0.050, 0.044)], 8, 0.2, "leaf_dark")
    # The sepals above hold it closed, those below open.
    for low, (count, far, high, length, way, lean) in enumerate(((6, 0.038, 0.014, 0.125, 0.42, 0.26),
                                                                 (5, 0.030, 0.004, 0.105, 0.95, 0.02))):
        for i, o in enumerate(h.ring(count, 0.12, turn=low * 0.4)):
            m.leaf(h.spot(o, far, high), facing + o * (way + opening * 0.5 + m.between(-0.06, 0.10)),
                   length=length * size * m.between(0.84, 1.10), width=0.072 * size, outline=sepal(),
                   lean=lean + m.between(-0.16, 0.06), fold=-0.30, halves=0.3, tone=0.36 + 0.14 * low,
                   material="leaf" if (i + low) % 2 else "leaf_dark", normal=o * 0.8 + facing * 0.25, up=o)
    h.still(first)


# ---- The plants.

def sprout(m, variant):
    """Two thick first leaves, and the true ones between them: open, just opening, and already
    growing."""
    turn = 0.5 + variant * 1.3
    top = Vector(((0.008, 0.004, 0.078), (0.022, -0.010, 0.088), (-0.010, 0.012, 0.070))[variant])
    slope, size = ((0.32, 0.082), (0.85, 0.074), (0.16, 0.088))[variant]
    steep, small = ((2.0, 0.080), (3.2, 0.062), (1.4, 0.098))[variant]
    m.tube([(0, 0, -0.06), (-top.x * 0.6, -top.y * 0.6, 0.030), top], (0.010, 0.008), sides=5, tone=0.4)
    foot = top - UP * 0.004
    for i in range(2):
        m.leaf(foot, around(turn + i * math.pi + m.between(-0.2, 0.2)) + UP * (slope + m.between(-0.10, 0.10)),
               length=size * m.between(0.92, 1.08), width=size * 0.70, outline=oval(), lean=0.34, fold=0.14, halves=0.3,
               tone=0.5)
        m.leaf(foot, around(turn + math.pi * (i + 0.5) + m.between(-0.2, 0.2)) + UP * (steep - 0.5 * i),
               length=small * (1.0 - 0.18 * i), width=0.040, outline=pointed(3), lean=0.3, fold=0.25, halves=0.3,
               tone=0.5, material="leaf_light" if i else "leaf")


def young(m, variant):
    turn = 0.4 + variant * 2.0
    top = Vector(((-0.012, 0.012, 0.37), (0.014, -0.016, 0.39), (-0.020, -0.010, 0.35))[variant])
    way = stem(m, [around(turn + 2, 0.020, 0.15), top], 0.0145, 0.0105, 6)
    leaves(m, way, turn, ((0.145, 0.20, 0.16, 0.30, DARK), (0.165, 0.23, 0.18, 0.42, PLAIN),
                          (0.21, 0.21, 0.17, 0.46, PLAIN), (0.28, 0.17, 0.13, 0.50, PLAIN)))
    # The last ones still rise.
    for i, (length, width, rise, fall, drape, paint) in enumerate(((0.20, 0.120, 1.05, -0.75, 0.15, PLAIN),
                                                                   (0.16, 0.095, 1.25, -0.20, 0.0, SUNNY),
                                                                   (0.11, 0.060, 1.50, 0.90, -0.15, PLAIN))):
        hanging_leaf(m, top - UP * 0.012, around(turn + 1 + i * 2.2), length, width, rise, fall, drape, paint=paint,
                     outline=pointed(5))


def grown(m, variant):
    bends = (((0.025, -0.035, 0.25), (0.035, 0.010, 0.55), (-0.030, 0.030, 0.88)),
             ((-0.025, 0.040, 0.25), (-0.055, 0.020, 0.55), (-0.050, 0.010, 0.84)),
             ((0.020, 0.040, 0.25), (-0.015, 0.055, 0.55), (-0.045, 0.010, 0.88)))[variant]
    top = ((-0.035, 0.010, 1.055), (-0.020, 0.030, 1.000), (-0.045, -0.020, 1.080))[variant]
    facing = ((0.45, 0.05, 1), (0.75, -0.15, 0.8), (0.35, 0.30, 1))[variant]
    way = stem(m, [*bends, top], 0.024, 0.014, 6)
    leaves(m, way, 1.1 + variant * 2.3, (
        (0.18, 0.34, 0.27, 0.28, DARK), (0.27, 0.36, 0.29, 0.40, PLAIN), (0.37, 0.35, 0.28, 0.34, DARK),
        (0.58, 0.31, 0.24, 0.46, PLAIN), (0.68, 0.28, 0.21, 0.48, SUNNY), (0.86, 0.22, 0.15, 0.50, SUNNY)),
        small=((0.22, 2.0, 0.21), (0.44, 4.2, 0.20)))
    bud(m, top, facing, (1.12, 1.05, 1.18)[variant], (0.0, -0.05, 0.14)[variant], seed=20 + variant)


def ripe(m, variant):
    if variant == 0:
        # Upright, the head high.
        at, facing = (0.05, 0.0, 1.71), (1, 0, 0.8)
        way = stem(m, [(0.030, -0.050, 0.30), (0.050, -0.010, 0.70), (-0.020, 0.065, 1.10), (-0.110, 0.045, 1.42),
                       (-0.105, 0.015, 1.60), neck(at, facing)], 0.030, 0.0175)
        leaves(m, way, 0.5, (
            (0.32, 0.42, 0.34, 0.28, DARK), (0.42, 0.43, 0.35, 0.40, PLAIN), (0.50, 0.42, 0.34, 0.30, DARK),
            (0.80, 0.41, 0.34, 0.44, PLAIN), (0.90, 0.39, 0.33, 0.46, PLAIN), (1.14, 0.35, 0.29, 0.48, SUNNY),
            (1.27, 0.30, 0.24, 0.50, SUNNY)),
            small=((0.30, 2.0, 0.26), (0.46, 4.1, 0.28), (0.72, 0.2, 0.26)))
        head(m, at, facing, seed=1)
    elif variant == 1:
        # Bent, the head nods.
        at, facing = (0.13, -0.03, 1.60), (1, -0.1, 0.22)
        way = stem(m, [(-0.030, 0.040, 0.32), (-0.075, 0.050, 0.75), (-0.090, -0.020, 1.15), (-0.115, -0.050, 1.50),
                       (-0.055, -0.040, 1.68), neck(at, facing)], 0.031, 0.018)
        leaves(m, way, 2.2, (
            (0.28, 0.40, 0.33, 0.28, DARK), (0.36, 0.42, 0.34, 0.42, PLAIN), (0.62, 0.43, 0.35, 0.36, PLAIN),
            (0.70, 0.40, 0.32, 0.30, DARK), (1.00, 0.37, 0.29, 0.48, PLAIN), (1.12, 0.33, 0.25, 0.48, SUNNY),
            (1.32, 0.28, 0.20, 0.50, SUNNY)),
            small=((0.34, 1.2, 0.27), (0.54, 3.4, 0.27)))
        head(m, at, facing, seed=2)
    else:
        # Shorter, with a second flower on a branch.
        at, facing = (0.04, 0.05, 1.53), (1, 0.18, 0.85)
        way = stem(m, [(0.025, 0.050, 0.28), (0.010, 0.075, 0.60), (-0.045, 0.045, 0.95), (-0.100, 0.055, 1.26),
                       (-0.095, 0.045, 1.42), neck(at, facing)], 0.031, 0.0175)
        second, looks, size = (0.11, -0.25, 1.12), (1, -0.60, 0.55), 0.62
        fork = at_height(way, 0.62)
        m.tube(curve([fork, fork + Vector((0.0, -0.10, 0.17)), (-0.010, -0.175, 0.99), neck(second, looks, size)]),
               (0.018, 0.013), sides=6, tone=0.1)
        leaves(m, way, 3.6, (
            (0.26, 0.41, 0.33, 0.30, DARK), (0.36, 0.42, 0.34, 0.42, PLAIN), (0.46, 0.41, 0.33, 0.32, DARK),
            (0.74, 0.38, 0.30, 0.46, PLAIN), (0.86, 0.35, 0.27, 0.48, PLAIN), (1.06, 0.30, 0.22, 0.50, SUNNY)),
            small=((0.28, 2.4, 0.26), (0.50, 0.4, 0.27)))
        head(m, at, facing, seed=3)
        head(m, second, looks, size, seed=4)


def build(stage, variant):
    m = Model(seed=SEEDS[stage][variant])
    {"sprout": sprout, "young": young, "grown": grown, "ripe": ripe}[stage](m, variant)
    return m


def produce():
    """The head and a piece of its neck, its middle at the origin."""
    m = Model(seed=9)
    facing = Vector((1, 0, 0.8)).normalized()
    end = neck((0, 0, 0), facing)
    m.tube([end - facing * 0.10 - UP * 0.05, end - facing * 0.055 - UP * 0.012, end], (0.0175, 0.018, 0.024), sides=7,
           tone=0.1)
    head(m, (0, 0, 0), facing, seed=1)
    low, high = bounds(m.points)
    m.points = [p - (low + high) / 2 for p in m.points]
    return m
