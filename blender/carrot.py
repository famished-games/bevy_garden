"""The carrot: a fountain of feathers which springs from one point, and beneath it the orange
shoulder of the root, out of the earth.
"""
import math

from mathutils import Matrix, Vector

from style import COLORS, UP, Model, around

COLORS["carrot"] = "E8792B"

# A lobe is a blade of grass, swept forward: how wide it is along its length.
BLADE = ((0.0, 1.3), (0.3, 1.0), (0.68, 0.5))
# The one at the end of a feather is a leaf.
END_BLADE = ((0.0, 0.8), (0.3, 1.0), (0.66, 0.62))
# As a part of the length of the feather.
END_LONG = 0.26
# Three rows of lobes around the stalk, for a feather to be as full from all sides.
ROWS = (math.radians(-30), math.radians(210), math.radians(90))
# How far the lobes open from the stalk: the first ones, then how much less the last ones; and
# how much each bends back, in radians.
OPEN, CLOSER, CURL = math.radians(54), math.radians(22), 0.5
# How large the last lobes are, against the first ones.
SMALLER = 0.80


class Arch:
    """The path of a feather, by its true length: stiff at its foot, then it falls outwards.
    `rise` and `fall`: how steep it starts and ends, `sway`: how far it turns aside, in degrees."""

    STEPS = 24

    def __init__(self, foot, turn, rise, fall, length, sway, roll):
        self.length = length
        self.rows = []
        p, step = Vector(foot), length / self.STEPS
        for i in range(self.STEPS + 1):
            t = i / self.STEPS
            steep = math.radians(rise + (fall - rise) * t ** 1.6)
            a = turn + math.radians(sway) * t ** 1.5
            along = around(a, math.cos(steep), math.sin(steep))
            side = Matrix.Rotation(math.radians(roll) * min(1.0, t / 0.45), 3, along) @ around(a + math.pi / 2)
            self.rows.append((p.copy(), side, along.cross(side)))
            p += along * step

    def at(self, y):
        """The point `y` metres from the foot, its side, and where the upper face looks. Past
        its end it goes on straight."""
        k = max(0.0, min(1.0, y / self.length)) * self.STEPS
        i = min(int(k), self.STEPS - 1)
        p, side, face = [a.lerp(b, k - i) for a, b in zip(self.rows[i], self.rows[i + 1])]
        return p + side.cross(face) * max(0.0, y - self.length), side, face


def dab(y, angle, length, width, curl, cuts=BLADE):
    """One lobe, flat: a short curved stroke from `y` metres along the stalk. `angle`: away from
    the stalk; it bends back by `curl`. Gives its pairs of points, (along, aside), then its tip."""
    x, rows, before = 0.0, [], 0.0
    for t, wide in (*cuts, (1.0, 0.0)):
        middle = angle - curl * (before + t) / 2
        y += math.cos(middle) * length * (t - before)
        x += math.sin(middle) * length * (t - before)
        before = t
        a = angle - curl * t
        half = width * wide / 2
        rows.append(((y + math.sin(a) * half, x - math.cos(a) * half), (y - math.sin(a) * half, x + math.cos(a) * half)))
    return rows[:-1] + [((y, x),)]


def feather(m, foot, turn, rise, fall, length, width, pairs, sway, roll, tone, sunny=1.0, bare=0.38, thick=0.021,
            full=1.15):
    """A bare stalk, then a few pairs of big pointed lobes, smaller and smaller, and one at the
    end. Each is flat, as a blade of grass, but they are lit together. `sunny`: from which part of
    its length on it is pale, 1 for nowhere. `bare`: the part without lobes. `full`: how wide the
    lobes are, against the room between them."""
    path = Arch(foot, turn, rise, fall, length, sway, roll)
    start, end = length * bare, length * (1.0 - END_LONG)
    heart = path.at(length * 0.62)[0]

    def light(y):
        """Darker towards the foot, where the others are."""
        p, _, face = path.at(y)
        p = p.lerp(heart, 0.8)
        t = y / length
        own = tone - 0.16 * (1.0 - min(1.0, max(0.0, (t - bare) / (0.62 - bare))))
        if t < bare:
            own += (0.12 - own) * (1.0 - t / bare)
        return own, lambda mass: (mass.normal(p, mass.out(p, face)) + UP * 0.48).normalized()

    def green(y):
        return "leaf_light" if y > length * sunny else "leaf"

    def paint(rows, y, way):
        """From the flat drawing to the bent feather. `way`: around the stalk, 0 for its right, 90
        degrees for its top."""
        points = []
        for row in rows:
            points.append([])
            for along, aside in row:
                p, side, face = path.at(along)
                points[-1].append(m.point(p + (side * math.cos(way) + face * math.sin(way)) * aside))
        own, normal = light(y)
        steps = len(rows) - 1
        for i, (low, high) in enumerate(zip(points, points[1:])):
            m.face(green(y), (*low, *high[::-1]), own, [(0.5, i / steps)] * 2 + [(0.5, (i + 1) / steps)] * len(high), normal)

    # The stalk: three sides, not to vanish when seen from its edge. It is wider under the
    # lobes, to close what they leave between their feet.
    stalk = [(0.0, 1.0), (start * 0.5, 0.86), (start, 0.80), ((start + end) / 2, 1.3), (end, 0.7)]
    if pairs < 3:
        del stalk[1]
    rings = []
    for y, wide in stalk:
        p, side, face = path.at(y)
        half = thick * wide / 2
        rings.append([m.point(q) for q in (p - side * half, p + side * half, p - face * half * 1.5)])
    for (y, _), (y2, _), low, high in zip(stalk, stalk[1:], rings, rings[1:]):
        (a, na), (b, nb) = light(y), light(y2)
        # The wind swings what is far along a stroke: this must stay with the feet of the lobes.
        v, v2 = 0.3 * y / length, 0.3 * y2 / length
        for i in range(3):
            j = (i + 1) % 3
            m.face(green(y), (low[i], low[j], high[j], high[i]), [a, a, b, b], [(0.5, v)] * 2 + [(0.5, v2)] * 2,
                   [na, na, nb, nb])

    # The lobes, one row a little ahead of the other.
    sizes = [1.0 + (SMALLER - 1.0) * k / (pairs - 1) for k in range(pairs)]
    ahead = m.between(0.12, 0.26) * m.dice.choice((-1, 1))
    first = OPEN + math.radians(m.between(-4, 4))
    reach = width / 2 / math.sin(first - CURL * 0.45)
    y = start
    for k, size in enumerate(sizes):
        step = (end - start) * size / sum(sizes)
        for way, shift in zip(ROWS, (ahead, -ahead, 0.05)):
            angle = first - CLOSER * k / (pairs - 1) + m.between(-0.09, 0.09)
            curl = CURL + m.between(-0.15, 0.15)
            lobe = dab(y + step * (0.3 + shift), angle, reach * size * m.between(0.82, 1.18), step * full, curl)
            paint(lobe, y + step * 0.5, way + m.between(-0.12, 0.12))
        y += step
    for way in (ROWS[0], math.pi / 2):
        paint(dab(end - 0.02, 0.0, length - end + 0.02, width * 0.27, 0.0, END_BLADE), end, way)


def hollow(m, count, top, tall, wide):
    """The dark between the stalks: a few broad blades, always in the shade."""
    for i in range(count):
        a = math.tau * i / count + m.between(-0.3, 0.3)
        m.blade(around(a, 0.004, top - 0.02), around(a, 0.24, 1.0), tall * m.between(0.85, 1.1), wide, 0.05,
                tone=0.26, material="leaf_dark", normal=-UP)


def skin(m, way, radii, tone, sides=10):
    """A root: round, in two or three flat tones. One radius at each point of `way`. `tone`: from
    the place along it, 0 to 1, and the angle around it."""
    way = [Vector(p) for p in way]
    last = len(way) - 1
    rings, u = [], None
    for i, (p, r) in enumerate(zip(way, radii)):
        low, high = max(i - 1, 0), min(i + 1, last)
        axis = way[high] - way[low]
        slope = (radii[high] - radii[low]) / max(axis.length, 1e-6)
        axis.normalize()
        u = axis.orthogonal().normalized() if u is None else (u - axis * u.dot(axis)).normalized()
        v = axis.cross(u)
        along = (p - way[0]).length / (way[last] - way[0]).length
        ring = []
        for k in range(sides):
            a = math.tau * k / sides
            out = u * math.cos(a) + v * math.sin(a)
            # The light hardly turns around it: not a stripe for each tone.
            soft = ((out - axis * slope).normalized() * 0.4 + UP * 0.7).normalized()
            ring.append((m.point(p + out * r), soft, tone(along, a), (0.5, 0.4 + 0.6 * along)))
        rings.append(ring)
    for low, high in zip(rings, rings[1:]):
        for k in range(sides):
            j = (k + 1) % sides
            points, normals, tones, uvs = zip(low[k], low[j], high[j], high[k])
            m.face("carrot", points, tones, uvs, normals)
    for ring in (rings[0][::-1], rings[-1]):
        points, normals, tones, uvs = zip(*ring)
        m.face("carrot", points, tones, uvs, normals)


# ---- The plants.

# The feathers of three ripe plants, in the order they come out: turn, rise, fall, length, width,
# pairs of lobes, sway, roll, tone, sunny. Angles in degrees, the rest in metres.
FEATHERS = (
    # Dense and upright. One side is left open, on the stalks.
    ((0, 70, -30, 0.37, 0.165, 3, 16, 26, 0.50, 1),
     (168, 73, -30, 0.38, 0.170, 3, 20, 26, 0.52, 1),
     (250, 65, -30, 0.33, 0.155, 2, -16, -24, 0.44, 1),
     (48, 82, -14, 0.38, 0.165, 3, -20, 26, 0.57, 1),
     (104, 85, 22, 0.31, 0.145, 2, -20, -24, 0.50, 1),
     (214, 88, 28, 0.42, 0.180, 3, 22, -24, 0.56, 0.52),
     (312, 79, -24, 0.35, 0.160, 3, 18, 24, 0.54, 1)),
    # Wide open: a skirt all around, and two in the middle.
    ((8, 64, -30, 0.38, 0.170, 3, 18, 26, 0.50, 1),
     (98, 68, -30, 0.34, 0.155, 2, 22, -24, 0.45, 1),
     (150, 66, -30, 0.38, 0.170, 3, 16, 24, 0.52, 1),
     (222, 64, -30, 0.34, 0.155, 2, -20, -26, 0.44, 1),
     (290, 67, -30, 0.37, 0.165, 3, 18, 24, 0.49, 1),
     (52, 84, 18, 0.35, 0.160, 3, -24, -24, 0.55, 1),
     (246, 87, 26, 0.40, 0.175, 3, 20, 24, 0.56, 0.52)),
    # Leaning to one side, and a long one which escapes on the other.
    ((24, 66, -30, 0.35, 0.160, 3, 16, 24, 0.48, 1),
     (76, 72, -30, 0.34, 0.155, 2, -16, -24, 0.47, 1),
     (330, 70, -30, 0.34, 0.155, 2, -18, -26, 0.46, 1),
     (205, 64, -26, 0.46, 0.165, 4, 26, 24, 0.52, 1),
     (128, 85, 22, 0.32, 0.150, 2, 20, 24, 0.50, 1),
     (282, 82, -10, 0.36, 0.160, 3, -16, -24, 0.55, 1),
     (40, 85, 14, 0.43, 0.180, 3, -22, 24, 0.56, 0.52)),
)
# How wide the root is, once ripe.
ROOTS = (0.098, 0.104, 0.092)
# How many feathers, the last ones; how long and wide they are and how large the root, against
# those of a ripe plant; how much of their stalk is bare; how much steeper they are; how high they
# part.
STAGES = {"young": (4, 0.40, 0.56, 0.0, 0.32, 0.30, 0.066), "grown": (5, 0.78, 0.90, 0.60, 0.36, 0.05, 0.048),
          "ripe": (7, 1.0, 1.0, 1.0, 0.38, 0.0, 0.125)}
# Three moments of the first days: which way it turns, how long the two first leaves are and how
# far they open, then the feather.
SPROUTS = ((0.3, 0.074, 0.064, 0.42, 0.044), (1.7, 0.080, 0.068, 0.55, 0.052), (2.6, 0.076, 0.070, 0.85, 0.060))


def sprout(m, turn, first, second, apart, long):
    """Two blades of grass which part, and the first feather between them."""
    m.tube([(0, 0, -0.06), (0, 0, 0.05)], 0.007, sides=4, tone=0.25, closed=False)
    for a, length, lean, roll in ((turn, first, 0.20, 0.7), (turn + 2.3, second, 0.24, -0.7)):
        m.leaf((0, 0, 0.042), around(a, apart, 1), length, 0.040, ((0.0, 0.7), (0.4, 1.0), (1.0, 0.0)), lean, roll=roll,
               tone=0.5)
    feather(m, (0, 0, 0.042), turn + 4.2, 84, 30, long, long * 0.9, 2, 12, 20, 0.6, bare=0.24, thick=0.012, full=0.62)


def build(stage, variant):
    m = Model(seed=variant + 1)
    if stage == "sprout":
        sprout(m, *SPROUTS[variant])
        return m
    count, long, wide, plump, bare, steeper, top = STAGES[stage]
    for turn, rise, fall, length, width, pairs, *look in FEATHERS[variant][-count:]:
        a = math.radians(turn)
        feather(m, around(a, 0.010 * long, top - 0.02), a, rise + (90 - rise) * steeper, fall * (1 - steeper), length * long,
                width * wide, pairs if stage == "ripe" else 2, *look, bare=bare, thick=0.021 * max(wide, 0.7))
    if plump:
        hollow(m, 4 if stage == "ripe" else 3, top, 0.18 * long, max(0.05, 0.055 * plump))
        # Its shoulder, round, half out of the water.
        wide = ROOTS[variant] * plump
        heights = (-0.06, 0.0, *(top - wide * k for k in (0.55, 0.28, 0.08, 0.0)))
        radii = [wide / 2 * k for k in (0.80, 0.93, 1.0, 0.90, 0.60, 0.2)]
        skin(m, [(0, 0, z) for z in heights], radii, lambda t, _: 0.48 + 0.12 * t)
    else:
        m.tube([(0, 0, -0.06), (0, 0, top - 0.018)], 0.0125, tone=0.1, material="leaf_dark")
    return m


# ---- What is picked.

# How far along the root, from its tip, and how wide it is there, in metres.
SHAPE = ((0.000, 0.010), (0.023, 0.018), (0.068, 0.024), (0.101, 0.029), (0.135, 0.033), (0.169, 0.037), (0.205, 0.041),
         (0.242, 0.044), (0.268, 0.043), (0.286, 0.031), (0.294, 0.010))
# Its creases, each on one side: how far along, 0 to 1, and where around.
CREASES = ((0.345, 0.6), (0.58, 3.4), (0.80, 1.7))


def creased(t, a):
    """Broad dabs, darker, thin at their two ends."""
    deep = max(max(0.0, 1.0 - abs(t - at) / 0.115) * max(0.0, math.cos((a - side) / 1.7)) for at, side in CREASES)
    return 0.60 - 0.42 * deep


def produce():
    """A fat root, a little bent, blunt; and a short tuft."""
    m = Model(seed=9)
    low, long = -0.168, SHAPE[-1][0]
    way = [(0.034 * (1 - y / long) ** 1.8 - 0.010, 0, low + y) for y, _ in SHAPE]
    skin(m, way, [r for _, r in SHAPE], creased, 8)
    for turn, rise, fall, length, tone, sunny in ((20, 74, 0, 0.120, 0.50, 1), (140, 70, -14, 0.110, 0.50, 1),
                                                  (250, 76, 10, 0.112, 0.46, 1), (320, 88, 50, 0.135, 0.56, 0.5)):
        a = math.radians(turn)
        feather(m, Vector(way[-1]) + around(a, 0.006, -0.012), a, rise, fall, length, 0.080, 2, 16, 24, tone, sunny,
                bare=0.26, thick=0.015)
    return m
