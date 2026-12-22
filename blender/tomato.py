"""The tomato: red fruit in clusters against deep green, on a plant held by a stake.

It is drawn as the pines of the terrain are: tiers of leaves which hang around the stem like
umbrellas, of uneven sizes, pushed to one side then to the other. Under each it is dark, and
there hangs the fruit, where the leaves part. A young plant is the lowest tier alone.
"""
import math

from style import COLORS, UP, Model, around, bend, pointed

# The sun of the meadow is warm: red and green are deeper here than they look there.
COLORS["tomato"] = "C8281C"
COLORS["tomato_turning"] = "E8862E"
COLORS["tomato_green"] = "8CBC4C"
COLORS["petal_tomato"] = "FBEA50"

DARK, PLAIN = "leaf_dark", "leaf"
RED, TURNING, GREEN = "tomato", "tomato_turning", "tomato_green"

# Half of a leaf, as (how far along, how far aside): its stalk, two pairs of lobes like blades of
# grass, and a large last one.
HAND = [(0.0, 0.10), (0.16, 0.10), (0.24, 0.52), (0.46, 1.0), (0.45, 0.40), (0.52, 0.60), (0.80, 0.80), (0.72, 0.36),
        (1.0, 0.0)]
# Its width, against its length.
WIDE = 0.62
# From one leaf to the next: how long, and how far it is rolled on itself, in degrees.
SIZES = (1.13, 0.87, 1.05, 0.78, 0.99)
ROLLS = (14, -38, 30, -16, 42)
# The greens of a large leaf, its light half first.
TWO = (PLAIN, DARK)
# Half of a tomato, from its foot up, as (how high, how wide), against its radius.
SHAPE = ((0.0, 0.0), (0.10, 0.50), (0.46, 0.91), (0.94, 1.0), (1.42, 0.76), (1.56, 0.0))

# Three plants, once ripe. Angles in degrees around the stem, the rest in metres.
#   lean: where its top goes, and how far
#   tiers: how high, pushed to which side, how far, number of leaves, their length, where it opens
#   clusters: from how high, towards where, how far, how much lower, the fruit, which way it turns
RIPE = (
    dict(stake=1.14, lean=(100, 0.03), tiers=(
        (0.30, 70, 0.06, 2, 0.27, 330), (0.56, 205, 0.07, 4, 0.39, 172), (0.84, 30, 0.07, 4, 0.34, 75),
        (1.03, 170, 0.04, 4, 0.28, None)), clusters=(
        (0.45, 172, 0.25, 0.01, (RED, RED, RED, RED), 1),
        (0.70, 75, 0.24, 0.06, (RED, RED, RED), -1),
        (0.42, 325, 0.22, 0.02, (RED, RED, TURNING), 1))),
    dict(stake=1.18, lean=(60, 0.13), tiers=(
        (0.38, 250, 0.07, 3, 0.30, 20), (0.68, 80, 0.07, 4, 0.38, 250), (0.90, 220, 0.06, 3, 0.32, 130),
        (1.07, 60, 0.03, 4, 0.26, None)), clusters=(
        (0.55, 250, 0.25, 0.05, (RED, RED, RED, RED), -1),
        (0.77, 130, 0.21, 0.06, (RED, RED, TURNING), 1),
        (0.45, 20, 0.23, 0.02, (RED, RED, RED), 1))),
    dict(stake=1.10, lean=(300, 0.03), tiers=(
        (0.37, 20, 0.08, 3, 0.33, 290), (0.59, 190, 0.07, 4, 0.355, 110), (0.82, 300, 0.06, 4, 0.34, 200),
        (0.99, 80, 0.04, 4, 0.28, None)), clusters=(
        (0.47, 110, 0.25, 0.02, (RED, RED, RED, RED), 1),
        (0.68, 200, 0.25, 0.05, (RED, RED, RED), -1),
        (0.40, 290, 0.22, 0.02, (RED, RED, TURNING), 1))),
)

# The same three, before: one cluster is green, the others are flowers.
#   flowers: from how high, towards where, how far
GROWN = (
    dict(stake=0.86, lean=(100, 0.02), tiers=(
        (0.27, 70, 0.05, 2, 0.25, 330), (0.50, 205, 0.06, 4, 0.36, 172), (0.74, 30, 0.04, 4, 0.27, None)),
        clusters=((0.40, 172, 0.20, 0.01, (GREEN, GREEN, GREEN), 1),),
        flowers=((0.29, 330, 0.09), (0.53, 75, 0.12), (0.75, 120, 0.04))),
    dict(stake=0.89, lean=(60, 0.10), tiers=(
        (0.34, 250, 0.06, 3, 0.29, 20), (0.57, 80, 0.05, 4, 0.34, 250), (0.77, 220, 0.03, 4, 0.25, None)),
        clusters=((0.46, 250, 0.20, 0.02, (GREEN, GREEN, GREEN), -1),),
        flowers=((0.36, 20, 0.09), (0.60, 130, 0.12), (0.78, 330, 0.04))),
    dict(stake=0.82, lean=(300, 0.02), tiers=(
        (0.33, 20, 0.06, 3, 0.29, 290), (0.52, 190, 0.06, 4, 0.33, 110), (0.70, 300, 0.04, 4, 0.27, None)),
        clusters=((0.40, 110, 0.21, 0.01, (GREEN, GREEN, GREEN), 1),),
        flowers=((0.35, 290, 0.09), (0.55, 200, 0.12), (0.71, 60, 0.04))),
)

# Where it leans, how tall and how broad against the first, from one leaf to the next.
YOUNG = ((100, 1.0, 1.0, 137), (60, 1.08, 0.94, -137), (300, 0.94, 1.06, 145))
# Which way the cut leaf goes, its length, those of the first two, and how far from face to face they are.
SPROUTS = ((100, 0.110, 0.090, 0.076, 10), (60, 0.098, 0.094, 0.088, -16), (300, 0.118, 0.078, 0.084, 24))


def spot(angle, out, z=0.0):
    return around(math.radians(angle), out, z)


# ---- The strokes.

def droop(m, foot, angle, length, rise, fall, width=None, outline=HAND, **more):
    """`m.leaf` by the length of its curve, and the slopes of its two ends, in degrees, less than 85
    apart: it comes out of the plant, then hangs."""
    lean = math.tan(math.radians(rise - fall)) / 2

    def run(t):
        a = 2 * lean * t
        return (t * math.sqrt(1 + a * a) + math.asinh(a) / (2 * lean)) / 2

    def place(part):
        low, high = 0.0, 1.0
        for _ in range(30):
            t = (low + high) / 2
            low, high = (t, high) if run(t) < part * run(1.0) else (low, t)
        return low

    way = spot(angle, math.cos(math.radians(rise)), math.sin(math.radians(rise)))
    m.leaf(foot, way, length / run(1.0), length * WIDE if width is None else width,
           [(place(t), s) for t, s in outline], lean, **more)


def stalk(m, way, thick=(0.0125, 0.011)):
    """A stem as dark as the leaves around it."""
    first = len(m.faces)
    m.tube(way, thick, sides=5, tone=0.1, material=DARK)
    for *_, uvs, _ in m.faces[first:]:
        # The wind swings the tip of what is a leaf: not this one, which holds something.
        uvs[:] = [(u, v * 0.3) for u, v in uvs]


# ---- The parts.

def tier(m, top, side, push, leaves, long, opening, room=84):
    """An umbrella of `leaves`, about `long` each, around `top`, pushed towards `side`. It opens
    where the fruit hangs, under one more leaf, a short one; the head of the plant does not."""
    middle = top - spot(side, push * 0.5, long * 0.38)
    # Behind the others, broad leaves in their shade. Under the head they look down: no light there.
    head = opening is None
    for i in range(4):
        droop(m, top - UP * 0.03, side + 45 + i * 90, long * (0.68 if head else 0.85), 10, -70, long * 0.55, pointed(3),
              material=DARK, tone=0.2 if head else 0.1, halves=0, normal=None if head else -UP, bump=middle)
    if head:
        opening, room, paint = side, 0, dict(material=PLAIN)
    else:
        paint = dict(material=TWO if long > 0.32 else DARK, tone=0.38, halves=0.3)
        hang(m, top, opening - 8, long * 0.64, 0.0, middle, dict(paint, material=DARK))
    for i in range(leaves):
        a = opening + room / 2 + (360 - room) * (i + 0.5) / leaves + m.between(-10, 10)
        # As far from the stem on the side it is pushed away from.
        back = push * (1 - math.cos(math.radians(a - side))) / 2
        hang(m, top, a, long * SIZES[i % len(SIZES)] + back, ROLLS[i % len(ROLLS)], middle, paint)


def hang(m, top, angle, size, roll, middle, paint):
    """A leaf of a tier. All those around `middle` are lit together."""
    droop(m, top + spot(angle, 0.02, m.between(-0.05, 0.03)), angle, size * m.between(0.95, 1.05), m.between(20, 34),
          m.between(-50, -42), roll=math.radians(roll), bump=middle, **paint)


def sepals(m, at, size):
    """Five dark points which lie on the shoulders of a fruit. What is a leaf swings in the wind by
    its tip: these say they are near a foot, not to leave the fruit."""
    turn = m.between(0, 360)
    top = m.point(at + UP * size * 0.90)
    for i in range(5):
        a = turn + i * 72
        tip = m.point(at + spot(a + m.between(-9, 9), size * m.between(0.94, 1.08), size * m.between(0.42, 0.56)))
        left, right = (m.point(at + spot(a + b, size * 0.47, size * 0.86)) for b in (-36, 36))
        # In two triangles, folded across: along its middle, the fruit would show through.
        for corners, along in (((top, left, right), (0.0, 0.2, 0.2)), ((left, tip, right), (0.2, 0.3, 0.2))):
            m.face(DARK, corners, 0.25, [(0.5, v) for v in along], UP * 0.75 + spot(a, 0.55))


def fruit(m, at, size, material=RED):
    """Round, wider at its shoulders, a little sunk under its star."""
    m.lathe(at - UP * size * 0.86, UP, [(z * size, r * size) for z, r in SHAPE], sides=10, material=material)
    sepals(m, at, size)


def cluster(m, foot, angle, out, drop, colors, turn, size):
    """Tomatoes which touch each other, hanging from `foot`."""
    top = foot + spot(angle, out, -drop)
    way, side = spot(angle, 1.0), spot(angle + 90 * turn, 1.0)
    stalk(m, bend(foot, foot + spot(angle, out * 0.9, 0.06), top + UP * size * 0.7, 3))
    for (x, y, z), color in zip(((0, 0, 0), (0.3, 1.5, -1.05), (0.35, -1.25, -1.45), (0.2, 0.35, -2.75)), colors):
        fruit(m, top + (way * x + side * y + UP * z) * size, size * m.between(0.92, 1.06), color)


def flower(m, foot, angle, out):
    """A yellow star which looks outwards, and up."""
    end = foot + spot(angle, out, 0.03)
    stalk(m, bend(foot, foot + spot(angle, out * 0.6, 0.04), end, 2))
    m.star(end, spot(angle, 1.0, 1.2), 0.042, material="petal_tomato", heart="petal_dark")


# ---- The plants.

def sprout(m, angle, cut, first, second, apart):
    """Two narrow leaves face to face, and the first which is cut."""
    m.tube([(0, 0, -0.06), spot(angle, 0.006, 0.03), spot(angle, 0.0, 0.082)], (0.008, 0.004), sides=5, closed=False)
    for a, long in ((angle + 90, first), (angle - 90 + apart, second)):
        droop(m, spot(a, 0.001, 0.068), a, long, 40, -30, 0.030, pointed(3), material=PLAIN)
    droop(m, spot(angle, 0.0, 0.076), angle + 12, cut, 70, 0, cut * 0.72, material=PLAIN)


def young(m, angle, tall, broad, turn):
    """The lowest tier alone, and its light tip, above two leaves in the shade."""
    tip = spot(angle + 170, 0.015, 0.36 * tall)
    stalk(m, bend((0, 0, -0.06), spot(angle, 0.04, 0.20), tip), (0.014, 0.0135, 0.0125, 0.0115, 0.010))
    for i in range(2):
        a = angle + i * turn
        droop(m, spot(a, 0.004, 0.14 * tall), a, 0.20 * broad, 36, -34, roll=math.radians(ROLLS[i]), material=DARK)
    tier(m, tip, angle, 0.03, 4, 0.25 * broad, None)
    droop(m, tip, angle + 60, 0.16 * broad, 62, 0, material=PLAIN)


def plant(m, size, stake, lean, tiers, clusters, flowers=()):
    """The stake, the stem beside it, and what hangs around them. `size`: that of the fruit."""
    away, out = lean

    def middle(z):
        return spot(away, out * z / stake, z)

    crooked = [(-0.06, 0), (stake * 0.36, 40), (stake * 0.7, -30), (stake, 20)]
    m.tube([middle(z) + spot(away + turn, 0.03) for z, turn in crooked], (0.017, 0.015), sides=6, material="wood")
    tops = [middle(z) + spot(side, push) for z, side, push, *_ in tiers]
    m.tube([spot(away + 180, 0.03, -0.06), *(middle(p.z).lerp(p, 0.6) - UP * 0.06 for p in tops)], (0.015, 0.011),
           sides=5, tone=0.2)
    for top, (_, *shape) in zip(tops, tiers):
        tier(m, top, *shape)
    for z, angle, *shape in clusters:
        cluster(m, middle(z) + spot(angle, 0.03), angle, *shape, size)
    for z, angle, far in flowers:
        flower(m, middle(z) + spot(angle, 0.03), angle, far)


def build(stage, variant):
    m = Model(seed=variant + 1)
    if stage == "sprout":
        sprout(m, *SPROUTS[variant])
    elif stage == "young":
        young(m, *YOUNG[variant])
    elif stage == "grown":
        plant(m, 0.039, **GROWN[variant])
    else:
        plant(m, 0.05, **RIPE[variant])
    return m


def produce():
    m = Model(seed=9)
    size = 0.055
    m.ball((0, 0, 0), size, flat=0.86, ribs=5, groove=0.13, dimple=0.15, rings=8, material=RED)
    sepals(m, UP * 0.0, size)
    m.tube([UP * size * 0.7, spot(40, size * 0.12, size * 1.25)], (0.0125, 0.010), material=DARK, tone=0.1)
    return m
