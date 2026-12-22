"""Writes the files the game reads again, after changes made by hand in Blender:

    blender crops.blend --background --python export.py [-- [crops...] [--out DIR]]

    crops      carrot, tomato, pumpkin, sunflower; by default, those which are in the .blend
    --out DIR  where to write carrot.glb and the others; by default, ../src/models

The models are the objects named <crop>_<stage>_<variant> and <crop>_produce, wherever they
stand; all the rest is left out. They are checked as in make_crops.py: a crop with a mistake
is not written.
"""
import argparse
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import bpy  # noqa: E402

import contract  # noqa: E402


def main():
    asked = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="export.py", usage=__doc__, add_help=False)
    parser.add_argument("crops", nargs="*")
    parser.add_argument("--out", type=Path, default=HERE.parent / "src" / "models")
    args = parser.parse_args(asked)

    models = {crop: [] for crop in contract.CROPS}
    for obj in bpy.context.scene.objects:
        crop = obj.name.split("_")[0]
        if contract.NAME.fullmatch(obj.name):
            models[crop].append(obj)
        elif crop in contract.CROPS:
            # Such as a copy, carrot_ripe_0.001.
            print(f"[export] {obj.name} is left out: that is not the name of a model")
    unknown = [crop for crop in args.crops if not models.get(crop)]
    if unknown:
        raise SystemExit(f"[export] no models here for: {', '.join(unknown)}")
    crops = args.crops or [crop for crop, objects in models.items() if objects]
    if not crops:
        raise SystemExit("[export] there are no plants in this file")
    failed = False
    for crop in crops:
        path = args.out.resolve() / f"{crop}.glb"
        wrong = contract.export(crop, models[crop], path)
        for reason in wrong:
            print(f"[wrong] {reason}")
        print(f"[export] {crop}.glb is NOT written" if wrong else f"[export] {path}")
        failed |= bool(wrong)
    return 1 if failed else 0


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
