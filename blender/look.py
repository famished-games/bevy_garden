"""What the game does with the plants, for Blender to show the same: its light, as the nodes of
the materials. A port of crop.wesl, thus of `leaf_color` and `shaded` of the terrain
(common.wesl), and of its sun (light.rs). Nothing here goes into the .glb files, but the colour
of each material.

Each material is one box with a colour. To change the sun, see the group `sun`.
"""
import math

import bpy

# The grass of the meadow and its shade, in sRGB: as in examples/common/mod.rs.
GRASS = ("5DAE3C", "9ED043")
GRASS_SHADE = "2A7A4C"
GRASS_LIGHT = "C8E85A"

# What is not green, as seen in full light. Flowers and fruit are the only bright spots of
# the meadow: few, and flat. Each crop adds its own.
COLORS = {"petal": "F4C832", "petal_dark": "E0982A", "heart": "F2B22E", "wood": "6A4C3A"}

# The sun of the examples, 14 degrees up, in degrees: around from +X, height.
SUN = (22.0, 14.0)
# Of the style of the terrain: light of the sky in the shade, sun through the leaves, how much
# darker the foot of a blade is.
SHADE_LIGHT, BACKLIGHT, ROOT_DARKENING = 0.5, 0.6, 0.22

GREEN = ("leaf", "leaf_light", "leaf_dark", "stem")


# ---- Colours.

def linear(code):
    """An sRGB colour as RRGGBB, in linear."""
    values = [int(code[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values)


def blend(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def greens(g0, g1, shade):
    """Those of the leaves, from the grass, in linear: the game mixes its own in the same way."""
    return {"light": blend(g0, g1, 0.60), "plain": blend(g0, shade, 0.15), "dark": blend(g0, shade, 0.65),
            "stem": blend(g0, g1, 0.30)}


GREENS = greens(*map(linear, (*GRASS, GRASS_SHADE)))


def base(name):
    """`Leaf.001` is a `leaf`."""
    return name.split(".")[0].lower()


def family(name):
    """What the game makes of a material, from its name."""
    name = base(name)
    if name in GREEN:
        return "leaf"
    return "petal" if name.startswith("petal") else "solid"


def mistaken(name):
    """Such as `leaves`, or `leaf_yellow`."""
    name = base(name)
    return name not in GREEN and name.startswith(("leaf", "leav", "stem"))


def color_of(name):
    """The colour of a material, in linear."""
    name = base(name)
    if name in GREEN:
        return GREENS["stem" if name == "stem" else name.partition("_")[2] or "plain"]
    if mistaken(name):
        raise KeyError(f"'{name}' is not one of the greens of the game: {', '.join(GREEN)}")
    if name not in COLORS:
        raise KeyError(f"no colour for the material '{name}'. Give it one: COLORS['{name}'] = 'RRGGBB'")
    return linear(COLORS[name])


# ---- The sun: `lowness`, `day_color` of light.rs, and the tint of `sun` in common.wesl.

def sunlight(height):
    """How low the sun is, from 0 to 1, and its colour, for its height in degrees."""
    t = max(0.0, min(1.0, (42.0 - height) / 34.0))
    low = t * t * (3.0 - 2.0 * t)
    color = blend((1.0, 0.96, 0.86), (1.0, 0.80, 0.50), min(low * 1.6, 1.0))
    color = blend(color, (1.0, 0.62, 0.36), max(low * 2.0 - 1.0, 0.0))
    grey = sum(a * b for a, b in zip(color, (0.3, 0.59, 0.11)))
    return low, tuple(v * (1.0 + 0.55 * (1.0 - grey)) for v in color)


def direction(around, height):
    a, h = math.radians(around), math.radians(height)
    return (math.cos(a) * math.cos(h), math.sin(a) * math.cos(h), math.sin(h))


def set_sun(around=SUN[0], height=SUN[1]):
    """Moves the sun of all the materials."""
    group = bpy.data.node_groups.get("sun")
    if group is None:
        group = bpy.data.node_groups.new("sun", "ShaderNodeTree")
        out = group.nodes.new("NodeGroupOutput")
        for name in ("Direction", "Tint", "Low"):
            group.interface.new_socket(name, in_out="OUTPUT", socket_type="NodeSocketVector")
            node = group.nodes.new("ShaderNodeCombineXYZ")
            node.name = node.label = name
            node.location = (-200, -140 * len(group.nodes))
            group.links.new(node.outputs[0], out.inputs[name])
    low, tint = sunlight(height)
    for name, value in (("Direction", direction(around, height)), ("Tint", tint), ("Low", (low,) * 3)):
        for socket, v in zip(group.nodes[name].inputs, value):
            socket.default_value = v
    return group


# ---- Arithmetic on nodes, so that what follows reads as the shaders it comes from.

class Value:
    """A number, or a vector or colour if `wide`, on its way through the nodes of a tree."""

    def __init__(self, tree, socket, wide):
        self.tree, self.socket, self.wide = tree, socket, wide

    def node(self, kind, wide, *inputs, out=0, **settings):
        made = self.tree.nodes.new(kind)
        for name, value in settings.items():
            setattr(made, name, value)
        for socket, value in zip([s for s in made.inputs if s.enabled], inputs):
            plug(socket, value)
        before = [v.socket.node.location for v in inputs if isinstance(v, Value)]
        made.location = (max([p.x for p in before], default=0) + 170, min([p.y for p in before], default=0) - 40)
        outputs = [s for s in made.outputs if s.enabled]
        return Value(self.tree, outputs[out], wide)

    def _with(self, other, what, swap=False):
        wide = self.wide or (other.wide if isinstance(other, Value) else isinstance(other, (tuple, list)))
        pair = (other, self) if swap else (self, other)
        return self.node("ShaderNodeVectorMath" if wide else "ShaderNodeMath", wide, *pair, operation=what)

    def __add__(self, other):
        return self._with(other, "ADD")

    def __mul__(self, other):
        return self._with(other, "MULTIPLY")

    def __sub__(self, other):
        return self._with(other, "SUBTRACT")

    def __rsub__(self, other):
        return self._with(other, "SUBTRACT", True)

    __radd__, __rmul__ = __add__, __mul__

    def part(self, i):
        return self.node("ShaderNodeSeparateXYZ", False, self, out=i)


def plug(socket, value):
    if isinstance(value, Value):
        value.tree.links.new(value.socket, socket)
    elif hasattr(socket.default_value, "__len__"):
        value = (value,) * 3 if isinstance(value, (int, float)) else tuple(value)
        socket.default_value = (value + (1.0,))[:len(socket.default_value)]
    else:
        socket.default_value = value


def mix(a, b, t):
    """`t` must be a node."""
    wide = any(v.wide if isinstance(v, Value) else isinstance(v, tuple) for v in (a, b))
    return t.node("ShaderNodeMix", wide, t, a, b, data_type="VECTOR" if wide else "FLOAT", clamp_factor=False)


def smoothstep(low, high, v):
    return v.node("ShaderNodeMapRange", False, v, low, high, 0.0, 1.0, interpolation_type="SMOOTHSTEP")


def clamp(v):
    return v.node("ShaderNodeClamp", False, v, 0.0, 1.0)


def dot(a, b):
    return a.node("ShaderNodeVectorMath", False, a, b, operation="DOT_PRODUCT")


def normalize(a):
    return a.node("ShaderNodeVectorMath", True, a, operation="NORMALIZE")


# ---- The light of the game.

class Light:
    """What the shaders know of the point they paint."""

    def __init__(self, tree):
        def read(kind, name, wide, **settings):
            node = tree.nodes.new(kind)
            for key, value in settings.items():
                setattr(node, key, value)
            node.location = (-900, -170 * len(tree.nodes))
            return Value(tree, node.outputs[name], wide)

        place = tree.nodes.new("ShaderNodeNewGeometry")
        place.location = (-900, 200)
        self.to_eye = Value(tree, place.outputs["Incoming"], True)
        # Blender turns the normals of what is seen from behind. The game does not: they are
        # those of the mass.
        behind = Value(tree, place.outputs["Backfacing"], False)
        self.normal = normalize(Value(tree, place.outputs["Normal"], True) * (1.0 - behind * 2.0))
        self.tone = read("ShaderNodeAttribute", "Factor", False, attribute_name="tone")
        self.uv = read("ShaderNodeUVMap", "UV", True)
        sun = tree.nodes.new("ShaderNodeGroup")
        sun.node_tree = bpy.data.node_groups.get("sun") or set_sun()
        sun.location = (-900, 400)
        self.direction = Value(tree, sun.outputs["Direction"], True)
        self.tint = Value(tree, sun.outputs["Tint"], True)
        self.low = Value(tree, sun.outputs["Low"], True)

    def value(self, tone, normal):
        """The painted tone of each leaf moves the border between light and shade."""
        return dot(normal, self.direction) * 0.5 + 0.5 + (tone - 0.5) * 0.6

    def shaded(self, own, shadow):
        """In the shade: the colour itself, under the blue of the sky, shows through."""
        sky = mix((0.40, 0.50, 0.62), (0.46, 0.42, 0.56), self.low)
        return mix(shadow * mix((1.0, 1.0, 1.0), (1.06, 0.90, 1.04), self.low), own * sky, self.number(SHADE_LIGHT * 0.7))

    def grazing_light(self, lit):
        """Along the border of the light, colours are the richest."""
        return mix((1.0, 1.0, 1.0), (1.22, 1.0, 0.72), lit * (1.0 - lit) * (4.0 * 0.6))

    def through_leaf(self, own):
        """What comes through a leaf, seen against the sun."""
        against = clamp(dot(self.to_eye, self.direction) * -0.6 + 0.4)
        return own * (1.25, 1.10, 0.35) * self.tint * (against * against * against * (BACKLIGHT * 1.5))

    def foliage(self, own, tone, normal):
        """Painted leaves: teal in the shade, warm in the light, with crisp borders. See
        `leaf_color` in common.wesl."""
        v = self.value(tone, normal)
        sky = mix(0.82, 1.12, smoothstep(-0.5, 0.7, normal.part(2)))
        dark = own * (0.27, 0.47, 0.56) * sky * mix(0.72, 1.0, smoothstep(0.16, 0.20, v)) \
            * mix(1.0, 1.28, smoothstep(0.56, 0.60, v))
        middle = own * mix((0.58, 0.76, 0.74), (0.96, 0.98, 0.90), smoothstep(0.54, 0.58, v))
        bright = own * (1.16, 1.12, 0.96) + (0.035, 0.035, 0.0)
        sunny = smoothstep(0.37, 0.41, v)
        color = mix(self.shaded(own, dark) * sky, middle * self.tint * self.grazing_light(sunny), sunny)
        color = mix(color, bright * self.tint, smoothstep(0.77, 0.81, v))
        return color + self.through_leaf(own) * (tone * 0.65 + 0.35)

    def solid(self, own, tone, normal):
        """Fruit, petals and wood: the softer shade of the flowers, cut at the same places. See
        `solid_color` in crop.wesl."""
        v = self.value(tone, normal)
        dark = own * (0.55, 0.60, 0.75) * mix(0.78, 1.0, smoothstep(0.16, 0.20, v)) \
            * mix(1.0, 1.18, smoothstep(0.56, 0.60, v))
        middle = own * mix((0.74, 0.72, 0.78), (1.0, 1.0, 1.0), smoothstep(0.54, 0.58, v))
        bright = own * (1.10, 1.10, 1.04) + (0.05, 0.045, 0.02)
        sunny = smoothstep(0.37, 0.41, v)
        color = mix(self.shaded(own, dark), middle * self.tint * self.grazing_light(sunny), sunny)
        return mix(color, bright * self.tint, smoothstep(0.77, 0.81, v))

    def number(self, v):
        node = self.tone.tree.nodes.new("ShaderNodeValue")
        node.outputs[0].default_value = v
        node.location = (-700, -700)
        return Value(self.tone.tree, node.outputs[0], False)


def painter(kind):
    """The box of a family of materials: a colour comes in, what to show comes out."""
    group = bpy.data.node_groups.get(kind)
    if group:
        return group
    tree = group = bpy.data.node_groups.new(kind, "ShaderNodeTree")
    group.interface.new_socket("Colour", in_out="INPUT", socket_type="NodeSocketColor")
    group.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    given, out = tree.nodes.new("NodeGroupInput"), tree.nodes.new("NodeGroupOutput")
    given.location = (-900, 0)
    own = Value(tree, given.outputs["Colour"], True)
    light = Light(tree)
    # Darker at the foot of each stroke, as the grass.
    own = own * (light.uv.part(1) * ROOT_DARKENING + (1.0 - ROOT_DARKENING))
    if kind == "leaf":
        color = light.foliage(own, light.tone, light.normal)
    else:
        color = light.solid(own, light.tone, light.normal)
        if kind == "petal":
            color = color + light.through_leaf(own) * 0.6
    shown = tree.nodes.new("ShaderNodeEmission")
    plug(shown.inputs["Color"], color)
    shown.location = (color.socket.node.location.x + 200, 0)
    out.location = (shown.location.x + 400, 0)
    tree.links.new(shown.outputs[0], out.inputs[0])
    return group


def material(name, color=None, kind=None):
    """The material of this name, made the first time it is asked for."""
    known = bpy.data.materials.get(name)
    if known and (base(name) in COLORS or family(name) == "leaf"):
        if max(abs(a - b) for a, b in zip(color_of(name), color_in(known))) > 1e-3:
            raise ValueError(f"the material '{name}' has another colour in another crop: give yours another name")
    if known:
        return known
    color = color_of(name) if color is None else color
    made = bpy.data.materials.new(name)
    tree = made.node_tree
    tree.nodes.clear()
    box, out = tree.nodes.new("ShaderNodeGroup"), tree.nodes.new("ShaderNodeOutputMaterial")
    box.node_tree = painter(kind or family(name))
    box.name = "paint"
    box.inputs["Colour"].default_value = (*color, 1.0)
    out.location = (250, 0)
    tree.links.new(box.outputs[0], out.inputs["Surface"])
    # For the plain views.
    made.diffuse_color = (*color, 1.0)
    return made


def color_in(made):
    """The colour of a material as it is now, in linear: it may have been changed by hand."""
    for node in made.node_tree.nodes if made.node_tree else ():
        for name in ("Colour", "Base Color"):
            if name in node.inputs and not node.inputs[name].is_linked:
                return tuple(node.inputs[name].default_value)[:3]
    return tuple(made.diffuse_color)[:3]
