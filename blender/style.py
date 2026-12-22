"""The brushes the plants of the garden are painted with: those of the terrain's grass
(generate_assets.py) and trees (trees.rs, art.rs), with the same formulas and numbers.

    m = Model(seed=3)                       # its own dice: m.dice
    m.tube([(0, 0, -0.06), (0.01, 0, 0.3)], 0.012)
    m.leaf((0, 0, 0.1), (1, 0, 0.8), 0.25, 0.12, outline=heart())
    return m

Metres, Z up, the root at the origin. A brush takes a place, a direction, sizes, then `tone`
and `material`. Left out, the tone and the normal are those of the whole plant, as in the
crown of a tree: light outside and at the top, dark inside and below. See `Mass`.

What makes the style, and that the brushes do for you:
  * a leaf is flat: one normal, two halves, one lighter than the other. No vein;
  * everything ends in a point;
  * the foot of a stroke is a little darker than its tip: that is the only gradient.
What is left to you:
  * a few large shapes, with holes between them, rather than many small ones. What is too
    thin for the garden is told when a plant is built: see `NARROWEST`;
  * few greens: the light alone cuts each of them in three to five tones, and a plant should
    show five at most. Most of it is `leaf`, or `leaf_dark`; `leaf_light`, yellow even in the
    shade, is for the few leaves on top;
  * a stem among leaves is in their shade: `tone=0.1`. Else it is a pale line in front of them;
  * nothing is straight, nor symmetrical.
"""
import math
import random

import bpy
from mathutils import Matrix, Vector

import look

UP = Vector((0, 0, 1))
# From one leaf to the next around a stem.
GOLDEN = 2.399963
# The width of the thinnest things of the meadow, in metres: a petal, the stem of a flower. A
# pixel is 7 mm in the garden, but the grass and the trees never draw that thin. A sprout may
# be 0.4 times as thin.
NARROWEST = {"leaf": 0.05, "petal": 0.025, "stem": 0.025, "cut": 0.03, "thing": 0.02}

# The colour of each material, in sRGB, as seen in full light. Those of leaves and stems come
# from the grass: see `look.GREENS`. Add yours: COLORS["radish"] = "D8486A".
COLORS = look.COLORS


def around(angle, radius=1.0, z=0.0):
    """A point on a circle; also a direction."""
    return Vector((math.cos(angle) * radius, math.sin(angle) * radius, z))


def bend(a, b, c, steps=4):
    """Points along a curve from `a` to `c`, pulled towards `b`: a way for `tube`."""
    a, b, c = Vector(a), Vector(b), Vector(c)
    return [a.lerp(b, t).lerp(b.lerp(c, t), t) for t in (i / steps for i in range(steps + 1))]


# ---- The light of the whole plant.

def mass_normal(p, out, middle, room):
    """The crown is lit as one large ball, each part being a bump on it: as in trees.rs."""
    whole = Vector([(a - b) / max(c, 1e-6) for a, b, c in zip(p, middle, room)])
    if whole.length > 1.0:
        whole.normalize()
    return (whole * 0.55 + Vector(out) * 0.75 + UP * 0.1).normalized()


class Mass:
    """The ball a plant would be, seen from afar: its middle, and its half sizes."""

    def __init__(self, middle, room):
        self.middle, self.room = Vector(middle), Vector(room)

    def normal(self, p, out):
        return mass_normal(p, out, self.middle, self.room)

    def out(self, p, face):
        """Away from the middle, and a little the way a flat leaf looks."""
        away = Vector(p) - self.middle
        away = away.normalized() if away.length > 1e-6 else UP
        return (away + face * math.copysign(0.5, face.dot(away))).normalized()

    def tone(self, p, out, luck=0.0):
        """Dark under the crown and in its hollows: as in trees.rs."""
        q = Vector([(a - b) / max(c, 1e-6) for a, b, c in zip(p, self.middle, self.room)])
        high = max(-1.0, min(1.0, q.z))
        return 0.3 + min(q.length, 1.0) * 0.2 + out.z * 0.1 + high * 0.1 + luck


# ---- Outlines of leaves: half of them, from the stalk to the tip, as (how far along, how far
# aside), both from 0 to 1. Before the stalk, the first is below 0.

def pointed(cuts=4):
    """The painted leaf of the trees: widest at a third, pointed at both ends."""
    along = [(i / cuts) ** 1.25 for i in range(1, cuts)]
    return [(0.0, 0.0), *((t, math.sin(math.pi * t ** 0.7)) for t in along), (1.0, 0.0)]


def broad():
    """A star with five blunt points, notched at the stalk: a leaf of a pumpkin."""
    return [(0.0, 0.0), (-0.30, 0.16), (-0.36, 0.44), (-0.22, 0.76), (0.02, 0.76), (0.32, 1.0), (0.50, 0.94),
            (0.62, 0.52), (0.90, 0.20), (1.0, 0.0)]


class Stroke:
    """The path of a brush, from `foot` towards `way`. Its tip falls by `lean`, both as parts
    of its length: `lean * t²`, as a blade of grass."""

    def __init__(self, foot, way, length, lean, roll=0.0, turn=0.0, up=UP):
        self.foot, self.way, self.length, self.lean = Vector(foot), Vector(way).normalized(), length, lean
        flat = self.way - up * self.way.dot(up)
        if flat.length < 0.02:
            # Straight up, it leans towards `turn`.
            across = up.orthogonal().normalized() if abs(up.z) < 0.999 else Vector((1, 0, 0))
            flat = Matrix.Rotation(turn, 3, up) @ across
        self.side = up.cross(flat).normalized()
        self.down = self.side.cross(self.way)
        self.side = Matrix.Rotation(roll, 3, self.way) @ self.side

    def at(self, t):
        return self.foot + (self.way * t + self.down * (self.lean * t * t)) * self.length

    def face(self, t):
        """Where its upper side looks."""
        return (self.way + self.down * (2 * self.lean * t)).cross(self.side).normalized()


class Model:
    """A plant in the making: parts sorted by material, then one mesh. `middle` and `room` are
    those of its `Mass`; by default, what its leaves fill."""

    def __init__(self, seed=0, middle=None, room=None):
        self.dice = random.Random(seed)
        self.middle, self.room = middle, room
        self.points = []
        # material, then for each corner: point, tone, uv, normal. A tone or a normal which
        # depends on the mass is a function of it.
        self.faces = []
        # What was drawn too thin: see `_drawn`.
        self.thin = {}

    # ---- What the brushes are made of.

    def point(self, p):
        self.points.append(Vector(p))
        return len(self.points) - 1

    def face(self, material, corners, tone, uvs, normals):
        """The most general brush. `tone` and `normals`: one for all, or one per corner."""
        count = len(corners)
        tones = tone if isinstance(tone, (list, tuple)) else [tone] * count
        normals = normals if isinstance(normals, (list, tuple)) else [normals] * count
        self.faces.append((material, list(corners), list(tones), list(uvs), list(normals)))

    def between(self, low, high):
        return self.dice.uniform(low, high)

    # ---- Strokes: grass and leaves.

    def blade(self, foot, way=UP, length=0.4, width=None, lean=0.3, quads=2, tone=None, material="leaf",
              turn=None, normal=None, bump=None):
        """The blade of grass: wide at its foot, a sharp point, leaning. `quads` quads and a tip.
        `bump`: see `leaf`."""
        width = length * 0.2 if width is None else width
        self._drawn("leaf", width, "the width of a blade")
        path = Stroke(foot, way, length, lean, 0.0, self.between(0, math.tau) if turn is None else turn)
        tone, normal = self._of_mass(path.at(0.5), path.face(0.5), tone, normal, bump=bump)
        rows = []
        for i in range(quads + 1):
            t = i / (quads + 0.9)
            half = width * 0.5 * (1.0 - t ** 1.6)
            rows.append((t, self.point(path.at(t) - path.side * half), self.point(path.at(t) + path.side * half)))
        tip = self.point(path.at(1.0))
        for (t, a, b), (t2, c, d) in zip(rows, rows[1:]):
            self.face(material, (a, b, d, c), tone, ((0, t), (1, t), (1, t2), (0, t2)), normal)
        t, a, b = rows[-1]
        self.face(material, (a, b, tip), tone, ((0, t), (1, t), (0.5, 1)), normal)

    def leaf(self, foot, way, length, width, outline=None, lean=0.3, fold=0.2, roll=0.0, halves=0.12,
             tone=None, material="leaf", turn=None, normal=None, bump=None, up=UP):
        """A flat leaf, folded a little along its middle, one half lighter than the other.
        `length` goes from its stalk to its tip, `width` across. `lean`: how far its tip falls;
        `fold`: how much its sides rise; `roll`: how far it turns on itself, in radians.
        `halves`: how far apart the tones of its halves are. As painted in the trees, it is seen
        on one leaf in three; 0.3 to be sure, on a few large ones.
        `material`: one, or two for a large leaf, that of its light half first: of two greens,
        they are told apart in the shade too.
        `bump`: the middle of the branch it belongs to, whose leaves are lit together, as a clump
        of a tree is. `up`: where its upper side looks, for a petal."""
        light, dark = (material, material) if isinstance(material, str) else material
        kind = "petal" if look.family(light) == "petal" else "leaf"
        self._drawn(kind, width, f"the width of a {kind}")
        path = Stroke(foot, way, length, lean, roll, self.between(0, math.tau) if turn is None else turn, up)
        outline = pointed() if outline is None else outline
        cuts = [t for (_, a), (t, b), (_, c) in zip(outline, outline[1:], outline[2:]) if a > b <= c]
        for a, b in zip(cuts, cuts[1:]):
            self._drawn("cut", (b - a) * length, "from one lobe of a leaf to the next (fewer pairs?)")
        tone, normal = self._of_mass(path.at(0.5), path.face(0.5), tone, normal, bump=bump)
        # Each point of the outline is tied to one of the middle, never before the last one.
        ties = [max(0.0, min(t for t, _ in outline[i:])) for i in range(len(outline))]
        spine = {t: self.point(path.at(t)) for t in sorted(set(ties))}
        for hand, shift in ((1, halves * 0.58), (-1, halves * -0.42)):
            rim = []
            for i, (t, s) in enumerate(outline):
                if s == 0.0:
                    rim.append(spine[ties[i]])
                    continue
                # Nothing is quite symmetrical.
                s *= self.between(0.93, 1.05)
                half = width * 0.5 * s
                rim.append(self.point(path.at(t) + path.side * half * hand + path.face(max(t, 0.0)) * half * fold))
            for i in range(len(outline) - 1):
                corners = []
                for index, t, s in ((spine[ties[i]], ties[i], 0.0), (rim[i], *outline[i]),
                                    (rim[i + 1], *outline[i + 1]), (spine[ties[i + 1]], ties[i + 1], 0.0)):
                    if index not in [c[0] for c in corners]:
                        corners.append((index, (0.5 + hand * s * 0.5, max(0.0, min(1.0, t)))))
                if len(corners) > 2:
                    corners = corners[::-hand]
                    self.face(light if hand > 0 else dark, [c[0] for c in corners], self._shifted(tone, shift),
                              [c[1] for c in corners], normal)

    def star(self, center, facing, radius, petals=5, tone=0.6, material="petal", heart="heart", turn=None):
        """The flower of the meadow: flat petals pointing up a little, and a heart."""
        self._drawn("thing", radius * 0.6, "the width of the petals of a star")
        center, facing = Vector(center), Vector(facing).normalized()
        turn = self.between(0, math.tau) if turn is None else turn
        u = facing.orthogonal().normalized()
        v = facing.cross(u)

        def put(a, far, high):
            return self.point(center + (u * math.cos(a) * far + v * math.sin(a) * far + facing * high) * radius)

        half = 0.5 * 5 / petals
        for i in range(petals):
            a = turn + i * math.tau / petals
            out = u * math.cos(a) + v * math.sin(a)
            corners = (put(a, 0.0, 0.0), put(a - half, 0.6, 0.21), put(a, self.between(0.92, 1.05), 0.38),
                       put(a + half, 0.6, 0.21))
            self.face(material, corners, tone + self.between(-0.05, 0.05), ((0.5, 0.4), (0, 1), (0.5, 1), (1, 1)),
                      (facing * 0.75 + out * 0.55).normalized())
        ring = [put(turn + i * math.tau / 5, 0.29, 0.25) for i in range(5)]
        self.face(heart, ring, tone, [(0.5, 1.0)] * 5, facing)

    # ---- Solid things: stems, wood, fruit.

    def tube(self, way, radii, sides=None, tone=0.5, material="stem", closed=True):
        """The trunk of the trees: a tube along points. `radii`: one, two (foot, tip) or one per
        point. 7 sides, or 5 for thin stems. What is green has a light side and a dark one: lit
        as a trunk is, so thin, it would be a hose with five stripes."""
        way = [Vector(p) for p in way]
        if isinstance(radii, (int, float)):
            radii = (radii, radii)
        if len(radii) == 2:
            radii = [radii[0] + (radii[1] - radii[0]) * i / (len(way) - 1) for i in range(len(way))]
        self._drawn("stem", radii[0] * 2, "the foot of a stem")
        self._drawn("thing", radii[len(radii) // 2] * 2, "the middle of a stem")
        sides = sides or (7 if max(radii) > 0.02 else 5)
        green = look.family(material) == "leaf"
        rings, u = [], None
        for n, (p, r) in enumerate(zip(way, radii)):
            axis = (way[min(n + 1, len(way) - 1)] - way[max(n - 1, 0)]).normalized()
            # Without twisting from one ring to the next.
            u = axis.orthogonal().normalized() if u is None else (u - axis * u.dot(axis)).normalized()
            v = axis.cross(u)
            ring = []
            for i in range(sides):
                out = u * math.cos(i * math.tau / sides) + v * math.sin(i * math.tau / sides)
                ring.append((self.point(p + out * r), out * 0.2 + UP * 0.5 if green else out))
            rings.append(ring)
        last = len(way) - 1
        for n in range(last):
            low, high = n / last, (n + 1) / last
            for i in range(sides):
                j = (i + 1) % sides
                corners = (rings[n][i], rings[n][j], rings[n + 1][j], rings[n + 1][i])
                self.face(material, [c[0] for c in corners], tone,
                          ((i / sides, low), ((i + 1) / sides, low), ((i + 1) / sides, high), (i / sides, high)),
                          [c[1] for c in corners])
        if closed and radii[-1] > 1e-4:
            axis = (way[-1] - way[-2]).normalized()
            self.face(material, [c[0] for c in rings[-1]], tone, [(0.5, 1.0)] * sides, axis)

    def lathe(self, foot, way, profile, ribs=0, groove=0.15, sides=None, tone=0.5, material="carrot", turn=None):
        """A solid turned around `way`: `profile` lists (how far along, radius) in metres, from
        `foot`. `ribs`: as a pumpkin, with hollows as deep as `groove`, and darker."""
        foot, way = Vector(foot), Vector(way).normalized()
        turn = self.between(0, math.tau) if turn is None else turn
        widest = max(r for _, r in profile)
        self._drawn("thing", widest * 2, "the width of a solid")
        if ribs:
            # The hollow, a shoulder, the back, the other shoulder.
            cuts = (0.0, 0.17, 0.5, 0.83) if (sides or ribs * 4) >= ribs * 4 else (0.0, 0.28, 0.72)
            angles = [(k + cut) / ribs for k in range(ribs) for cut in cuts]
        else:
            sides = sides or (8 if widest < 0.03 else 12)
            angles = [i / sides for i in range(sides)]
        u = way.orthogonal().normalized()
        v = way.cross(u)

        def hollow(angle):
            return (1.0 - abs(math.sin(math.pi * angle * ribs))) ** 2 if ribs else 0.0

        def place(angle, along, radius):
            a = turn + angle * math.tau
            radius *= 1.0 - groove * hollow(angle)
            return foot + way * along + (u * math.cos(a) + v * math.sin(a)) * radius

        rings = []
        for n, (along, radius) in enumerate(profile):
            before, after = profile[max(n - 1, 0)], profile[min(n + 1, len(profile) - 1)]
            if radius < 1e-5:
                end = way if n else -way
                pole = self.point(foot + way * along)
                rings.append([(pole, end, 1.0 if not ribs else 0.3)] * len(angles))
                continue
            ring = []
            for angle in angles:
                around_it = place(angle + 0.004, along, radius) - place(angle - 0.004, along, radius)
                along_it = place(angle, *after) - place(angle, *before)
                ring.append((self.point(place(angle, along, radius)), around_it.cross(along_it).normalized(),
                             1.0 - hollow(angle)))
            rings.append(ring)
        count = len(angles)
        for low, high in zip(rings, rings[1:]):
            for i in range(count):
                j = (i + 1) % count
                corners = []
                for c in (low[i], low[j], high[j], high[i]):
                    if c[0] not in [d[0] for d in corners]:
                        corners.append(c)
                if len(corners) > 2:
                    self.face(material, [c[0] for c in corners], tone, [(0.5, c[2]) for c in corners],
                              [c[1] for c in corners])

    def ball(self, center, radius, flat=1.0, up=UP, ribs=0, groove=0.15, dimple=0.0, sides=None, rings=6,
             tone=0.5, material="tomato", turn=None):
        """A round fruit, `flat` as tall as it is wide. `dimple`: how deep its two ends are
        sunk, for a tomato or a pumpkin. See `lathe` for its ribs."""
        up = Vector(up).normalized()
        profile = []
        for i in range(rings + 1):
            a = math.pi * i / rings
            sunk = dimple * max(0.0, 1.0 - math.sin(a) / 0.75) ** 1.5
            profile.append((radius * flat * (1.0 - math.cos(a) * (1.0 - sunk)), radius * math.sin(a)))
        self.lathe(Vector(center) - up * radius * flat, up, profile, ribs, groove, sides, tone, material, turn)

    # ---- The end.

    def finish(self, name):
        """One mesh object, as the game wants it: see contract.py."""
        if not self.faces:
            raise ValueError(f"{name} is empty")
        mass = self._mass()
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.points, [], [face[1] for face in self.faces])
        slots = {}
        for material, *_ in self.faces:
            if material not in slots:
                slots[material] = len(slots)
                mesh.materials.append(look.material(material))
        uv = mesh.uv_layers.new(name="UVMap")
        paint = mesh.color_attributes.new("tone", "FLOAT_COLOR", "CORNER")
        normals = []
        for polygon, (material, _, tones, uvs, outs) in zip(mesh.polygons, self.faces):
            polygon.material_index = slots[material]
            for loop, tone, place, normal in zip(polygon.loop_indices, tones, uvs, outs):
                tone = max(0.0, min(1.0, tone(mass) if callable(tone) else tone))
                paint.data[loop].color = (tone, tone, tone, 1.0)
                uv.data[loop].uv = place
                normals.append((normal(mass) if callable(normal) else Vector(normal)).normalized())
        mesh.normals_split_custom_set(normals)
        mesh.color_attributes.active_color = paint
        obj = bpy.data.objects.new(name, mesh)
        return obj

    def triangles(self):
        return sum(len(face[1]) - 2 for face in self.faces)

    def too_thin(self, sprout=False):
        """What was drawn too thin for the garden, as (what, how thin, the least it should be)."""
        ease = 0.4 if sprout else 1.0
        return [(what, width, least * ease) for what, (width, least) in self.thin.items() if width < least * ease - 1e-4]

    # ---- Inside.

    def _mass(self):
        leafy = [self.points[i] for material, corners, *_ in self.faces for i in corners
                 if material.startswith("leaf")]
        leafy = leafy or self.points
        low = Vector([min(p[k] for p in leafy) for k in range(3)])
        high = Vector([max(p[k] for p in leafy) for k in range(3)])
        middle = self.middle or ((low.x + high.x) / 2, (low.y + high.y) / 2, low.z + (high.z - low.z) * 0.4)
        room = self.room or ((high.x - low.x) / 2, (high.y - low.y) / 2, (high.z - low.z) * 0.55)
        return Mass(middle, room)

    def _of_mass(self, p, face, tone, normal, out=None, bump=None):
        """What was left out: from the place of a part in the whole plant."""
        if bump is not None:
            out = Mass(bump, (1, 1, 1)).out(p, face)
        if normal is None:
            normal = self._lit(p, out, face)
        if tone is None:
            tone = self._toned(p, out, self.between(-0.07, 0.07), face)
        return tone, normal

    @staticmethod
    def _lit(p, out, face=None):
        return lambda mass: mass.normal(p, mass.out(p, face) if out is None else out)

    @staticmethod
    def _toned(p, out, luck=0.0, face=None):
        return lambda mass: mass.tone(p, mass.out(p, face) if out is None else out, luck)

    @staticmethod
    def _shifted(tone, by):
        return (lambda mass: tone(mass) + by) if callable(tone) else tone + by

    def _drawn(self, kind, width, what):
        """Remembers the thinnest of each kind of thing: see `too_thin`."""
        if width < self.thin.get(what, (1e9,))[0]:
            self.thin[what] = (width, NARROWEST[kind])
