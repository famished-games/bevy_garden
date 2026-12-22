"""Builds the plants of the garden, checks them, and writes the files the game reads.

    blender --background --factory-startup --python blender/make_crops.py -- [crops...] [options]

    crops              carrot, tomato, pumpkin, sunflower; all of them by default. The plants of
                       `carrot` are in carrot.py; those of `carrot=trial` in trial.py, which may
                       be anywhere: `carrot=C:/tmp/trial.py`
    --out DIR          where to write carrot.glb and the others; by default, ../src/models
    --dry              writes no .glb
    --blend FILE       saves everything, to go on by hand in Blender: see export.py
    --render FILE.png  two pictures: FILE.png from the camera of the garden, and FILE_close.png,
                       closer: all the plants of a crop, or the ripe ones of several
    --close MODEL      the second one looks at this one only, such as carrot_ripe_1
    --alone MODEL      two more, of this one on a transparent background, from 4 and 8 metres:
                       FILE_4m.png and FILE_8m.png, for tones to be measured

A module of a crop has `build(stage, variant)` and `produce()`, which give a `Model`: see
tomato.py for an example, and style.py for the brushes.
"""
import argparse
import importlib
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# No __pycache__ next to the modules.
sys.dont_write_bytecode = True

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import contract  # noqa: E402
import look  # noqa: E402
import reference  # noqa: E402
from contract import CROPS, STAGES, VARIANTS  # noqa: E402

# Between two plants, in metres.
GAP = 0.12

READ_ME = """The plants of the garden, as in the game: its light is in the materials.

Each model is an object: <crop>_<stage>_<variant>, or <crop>_produce. Where it stands does not
matter, but its root must be at its origin. The collection `reference` is only to compare.

To change them by hand, keep the names of the objects and of the materials; then, for the game,
from the folder of bevy_garden:

    blender blender/{file} --background --python blender/export.py

make_crops.py builds them all again from their modules: what was changed here is then lost.
"""


def arguments():
    asked = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="make_crops.py", usage=__doc__, add_help=False)
    parser.add_argument("crops", nargs="*")
    parser.add_argument("--out", type=Path, default=HERE.parent / "src" / "models")
    parser.add_argument("--dry", action="store_true")
    parser.add_argument("--blend", type=Path)
    parser.add_argument("--render", type=Path)
    parser.add_argument("--close")
    parser.add_argument("--alone")
    args = parser.parse_args(asked)
    if (args.close or args.alone) and not args.render:
        parser.error("--close and --alone say what --render FILE.png shows")
    return args


def empty_scene():
    for kind in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras,
                 bpy.data.collections):
        for block in list(kind):
            kind.remove(block)


def collection(name):
    made = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(made)
    return made


# ---- The models.

def build(asked, thin):
    """The objects of a crop, by name. Adds to `thin` what was drawn too thin."""
    crop, _, name = asked.partition("=")
    if crop not in CROPS:
        raise SystemExit(f"[crops] '{crop}' is not one of the crops: {', '.join(CROPS)}")
    file = HERE / f"{(name or crop).removesuffix('.py')}.py"
    if not file.exists():
        raise SystemExit(f"[crops] there is no {file.name} in {file.parent}: see tomato.py for how to write it")
    sys.path.append(str(file.parent))
    # A colour which a module changes is changed for itself only: it is read again for each crop.
    colors = dict(look.COLORS)
    sys.modules.pop(file.stem, None)
    module = importlib.import_module(file.stem)
    models = {f"{crop}_{stage}_{variant}": module.build(stage, variant) for stage in STAGES for variant in
              range(VARIANTS)}
    models[f"{crop}_produce"] = module.produce()
    into, objects = collection(crop), {}
    for name, model in models.items():
        objects[name] = obj = model.finish(name)
        into.objects.link(obj)
        for what, width, least in model.too_thin("_sprout_" in name):
            thin.setdefault((what, least), []).append((width, name))
    look.COLORS.update(colors)
    return crop, objects


def remarks(thin):
    """One line for each kind of thing which is too thin."""
    for (what, least), found in thin.items():
        low, high = min(found)[0] * 1000, max(found)[0] * 1000
        found = ", ".join(name for _, name in found)
        yield f"[style] {what}: {low:.0f} to {high:.0f} mm, instead of {least * 1000:.0f} mm at least, in {found}"


def summary(crop, objects):
    """Its triangles, and how tall it is."""
    parts = []
    for stage in (*STAGES, "produce"):
        meshes = [obj.data for name, obj in objects.items() if name.startswith(f"{crop}_{stage}")]
        sizes = " ".join(str(contract.triangles(mesh)) for mesh in meshes)
        tops = [max(v.co.z for v in mesh.vertices) for mesh in meshes]
        tall = f", {min(tops):.2f}-{max(tops):.2f} m" if stage in STAGES else ""
        parts.append(f"{stage} {sizes} of {contract.BUDGETS[stage]}{tall}")
    return f"[crops] {crop}: triangles: " + "; ".join(parts)


# ---- The garden, to look at them.

def lay_out(plants):
    """Rows along X, what is picked first, then from the sprouts to the ripe ones. If there is
    one crop, a row for each variant, the stages in columns; else a row for each crop, the
    tallest behind. Gives two corners around it all, and where the rows start and end."""
    alone = len(plants) == 1
    if alone:
        (crop, models), = plants.items()
        rows = [[models[f"{crop}_produce"] if variant == 0 else None]
                + [models[f"{crop}_{stage}_{variant}"] for stage in STAGES] for variant in range(VARIANTS)]
    else:
        rows = [[models[name] for name in (f"{crop}_produce", *contract.names(crop)[:-1])]
                for crop, models in sorted(plants.items(), key=lambda p: contract.height(p[0], "ripe"))]

    def spread(cells, axis):
        """The middles of cells large enough for what is in them, and where they end."""
        half = [max([abs(v.co[axis]) for obj in cell if obj for v in obj.data.vertices]) for cell in cells]
        places = [0.0]
        for a, b in zip(half, half[1:]):
            places.append(places[-1] + a + b + GAP)
        shift = (places[-1] + half[-1] - half[0]) / 2
        return [p - shift for p in places], places[-1] - shift + half[-1]

    columns = [spread(list(zip(*rows)), 0)] * len(rows) if alone else [spread([[obj] for obj in row], 0) for row in rows]
    ys, deep = spread(rows, 1)
    furrows = []
    for y, row, (xs, _) in zip(ys, rows, columns):
        for x, obj in zip(xs, row):
            if obj:
                obj.location = (x, y, 0.0)
        # What is picked lies on the ground, before the furrow.
        picked = row[0]
        if picked:
            picked.location.x -= 0.4
            picked.location.z = reference.GROUND - min(v.co.z for v in picked.data.vertices)
        furrows.append(((xs[1] - 0.25, y), (xs[-1] + 0.25, y)))
    wide = max(end for _, end in columns)
    margin = 0.45
    return (-wide - margin - 0.3, -deep - margin), (wide + margin, deep + margin), furrows


def corners(objects):
    """Those of the boxes of these objects, in the scene."""
    bpy.context.view_layer.update()
    return [obj.matrix_world @ Vector(corner) for obj in objects for corner in obj.bound_box]


def garden(plants, close):
    """What is around the plants; the two cameras."""
    low, high, rows = lay_out(plants)
    reference.prepare(bpy.context.scene)
    # Of several crops, the closer camera shows the ripe plants.
    chosen = [obj for name, obj in models_of(plants).items()
              if (name == close if close else len(plants) == 1 or "_ripe_" in name)]
    target = ((low[0] + high[0]) / 2, (low[1] + high[1]) / 2, 0.2)
    eyes = reference.garden_camera(target), reference.close_camera(corners(chosen))
    reference.surroundings(collection("reference"), low, high, rows, eyes)
    return eyes


def models_of(plants):
    return {name: obj for models in plants.values() for name, obj in models.items()}


def take_pictures(args, plants, far, near):
    path = args.render.resolve()
    reference.take_picture(far, path)
    reference.take_picture(near, path.with_stem(path.stem + "_close"))
    if args.alone:
        alone = models_of(plants)[args.alone]
        points = corners([alone])
        target = Vector(contract.bounds(points)[0] + contract.bounds(points)[1]) / 2
        for distance in (4, 8):
            eye = reference.camera_at(distance, target, f"{distance} m")
            reference.take_picture(eye, path.with_stem(f"{path.stem}_{distance}m"), alone)


def forget(owner, name, path):
    """Another path in place of a folder of whoever made the file. The end of a longer one would
    stay in the file, behind it: a long one of nothing goes first."""
    for text in (path[:1] * 500, path):
        setattr(owner, name, text)


def save(path, eye):
    """For someone to open: the view is that of the game's light, from the closer camera."""
    scene = bpy.context.scene
    scene.camera = eye
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.shading.type = "MATERIAL"
                    space.shading.use_scene_lights = space.shading.use_scene_world = True
                    space.region_3d.view_perspective = "CAMERA"
                    # To move around is to move the camera: the leaves of the bush look at it.
                    space.lock_camera = True
                    space.clip_start = 0.02
                elif space.type == "FILE_BROWSER" and space.params:
                    forget(space.params, "directory", b"//")
    forget(scene.render, "filepath", "//")
    path = path.resolve()
    text = bpy.data.texts.new("read me")
    text.write(READ_ME.format(file=path.name))
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    print(f"[crops] {path}")


def main():
    args, start = arguments(), time.time()
    empty_scene()
    thin = {}
    plants = dict(build(asked, thin) for asked in args.crops or CROPS)
    for name in (args.close, args.alone):
        if name and name not in models_of(plants):
            raise SystemExit(f"[crops] there is no model named '{name}' to look at")
    wrong, written = [], []
    for crop, objects in plants.items():
        print(summary(crop, objects))
        path = None if args.dry else args.out.resolve() / f"{crop}.glb"
        found = contract.export(crop, objects.values(), path)
        wrong += found
        if path and not found:
            written.append(path)
    for reason in wrong:
        print(f"[wrong] {reason}")
    for remark in remarks(thin):
        print(remark)
    for path in written:
        print(f"[crops] {path}")
    if args.render or args.blend:
        # Even if something is wrong, to see it.
        far, near = garden(plants, args.close)
        if args.render:
            take_pictures(args, plants, far, near)
        if args.blend:
            save(args.blend, near)
    print(f"[crops] {time.time() - start:.1f} s" + (f", {len(wrong)} mistakes: see [wrong]" if wrong else ""))
    return 1 if wrong else 0


try:
    code = main()
except SystemExit as stop:
    print(stop.code if isinstance(stop.code, str) else "")
    code = 2
except Exception:
    traceback.print_exc()
    code = 2
sys.stdout.flush()
sys.exit(code)
