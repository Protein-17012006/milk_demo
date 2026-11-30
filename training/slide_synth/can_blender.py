"""Cylindrical snack cans in Blender: build them from unwrapped labels, export .glb, render.

A can is one mesh: the printed label around the body, a metal bottom, the printed foil lid
and a clear plastic cap over it. Sizes come from the photo proportions in NAME_label.json
and one real measurement, the diameter (--diameter-cm, 7.5 by default: NOT MEASURED YET).

Run with Blender 5.x in the background (paths after "--"):
  blender -b --factory-startup -P synth/can_blender.py -- build LABELS OUT NAME [NAME ...]
  blender -b --factory-startup -P synth/can_blender.py -- views LABELS OUT NAME [NAME ...]
  blender -b --factory-startup -P synth/can_blender.py -- shelf LABELS OUT NAME [NAME ...]

build  writes OUT/NAME.glb.
views  writes OUT/views/NAME_e{elevation}_a{azimuth}.png on a transparent background.
shelf  renders a tray scene seen from about the store camera's angle: OUT/shelf.png plus
       OUT/shelf.txt with one YOLO box per can (class = position of NAME in the list),
       boxes taken from what is actually visible, using a flat per-object colour render.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import random
import sys
import warnings

import bmesh
import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view  # noqa: F401  (kept for quick debugging)
from mathutils import Euler, Vector

SEGMENTS = 96
CAP_HEIGHT = 0.016  # m, clear cap sitting over the top of the can
CAP_GAP = 0.0012  # m, cap is this much wider than the can


# ---------------------------------------------------------------- materials

def _nodes(datablock):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            datablock.use_nodes = True  # always on (and deprecated) in Blender 5
        except AttributeError:
            pass
    return datablock.node_tree


def material(name: str, color=(0.8, 0.8, 0.8), image: str | None = None, roughness=0.4,
             metallic=0.0, alpha=1.0, coat=0.0):
    mat = bpy.data.materials.new(name)
    nt = _nodes(mat)
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Alpha"].default_value = alpha
    if coat:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.06
    if image:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(image, check_existing=True)
        tex.extension = "REPEAT"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


# ---------------------------------------------------------------- geometry

def can_spec(labels: pathlib.Path, name: str, diameter_cm: float) -> dict:
    info = json.loads((labels / f"{name}_label.json").read_text(encoding="utf-8"))
    d = diameter_cm / 100
    return {
        "name": name,
        "diameter": d,
        "height": d * info["can_height_over_diameter"],
        "label_top_frac": max(0.0, info["label_top_frac"]),
        "label_bottom_frac": max(0.0, info["label_bottom_frac"]),
        "label": str(labels / f"{name}_label.png"),
        "lid": str(labels / f"{name}_lid.png"),
    }


def build_can(spec: dict) -> bpy.types.Object:
    """One object standing on z=0, axis +Z, label middle (first photo) facing -Y."""
    r, h = spec["diameter"] / 2, spec["height"]
    z_lb = spec["label_bottom_frac"] * h
    z_lt = (1 - spec["label_top_frac"]) * h
    r_cap = r + CAP_GAP

    mesh = bpy.data.meshes.new(spec["name"])
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    def phi(i: int) -> float:  # u = 0.5 faces -Y; u grows to the viewer's right
        return 2 * math.pi * (i / SEGMENTS - 0.5) - math.pi / 2

    def band(z0: float, z1: float, radius: float, mat: int, v0=0.0, v1=1.0) -> None:
        lo = [bm.verts.new((radius * math.cos(phi(i)), radius * math.sin(phi(i)), z0)) for i in range(SEGMENTS + 1)]
        hi = [bm.verts.new((radius * math.cos(phi(i)), radius * math.sin(phi(i)), z1)) for i in range(SEGMENTS + 1)]
        for i in range(SEGMENTS):
            f = bm.faces.new((lo[i], lo[i + 1], hi[i + 1], hi[i]))
            f.material_index, f.smooth = mat, True
            for loop, co in zip(f.loops, ((i / SEGMENTS, v0), ((i + 1) / SEGMENTS, v0),
                                          ((i + 1) / SEGMENTS, v1), (i / SEGMENTS, v1))):
                loop[uv].uv = co

    def disc(z: float, radius: float, mat: int, up: bool) -> None:
        centre = bm.verts.new((0, 0, z))
        ring = [bm.verts.new((radius * math.cos(phi(i)), radius * math.sin(phi(i)), z)) for i in range(SEGMENTS)]
        for i in range(SEGMENTS):
            a, b = ring[i], ring[(i + 1) % SEGMENTS]
            f = bm.faces.new((centre, a, b) if up else (centre, b, a))
            f.material_index = mat
            for loop in f.loops:
                x, y, _ = loop.vert.co
                loop[uv].uv = (0.5 + x / (2 * radius), 0.5 + y / (2 * radius))

    band(z_lb, z_lt, r, 0)  # printed label
    if z_lb > 0.0005:
        band(0.0, z_lb, r, 1)  # metal bottom ring
    disc(0.0, r, 1, up=False)  # metal bottom
    if h - z_lt > 0.0005:
        band(z_lt, h - 0.001, r, 1)  # metal rim at the top of the can
    disc(h - 0.001, r, 2, up=True)  # printed foil lid
    band(h - CAP_HEIGHT, h + 0.002, r_cap, 3)  # clear cap: side
    disc(h + 0.002, r_cap, 3, up=True)  # clear cap: top
    bm.to_mesh(mesh)
    bm.free()

    for mat in (
        material(f"{spec['name']}_label", image=spec["label"], roughness=0.32, coat=0.35),
        material(f"{spec['name']}_metal", color=(0.72, 0.72, 0.74), roughness=0.3, metallic=1.0),
        material(f"{spec['name']}_lid", image=spec["lid"], roughness=0.25, metallic=0.4),
        material(f"{spec['name']}_cap", color=(0.95, 0.95, 0.95), roughness=0.08, alpha=0.18),
    ):
        mesh.materials.append(mat)
    obj = bpy.data.objects.new(spec["name"], mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


# ---------------------------------------------------------------- scene helpers

def empty_scene() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def use_gpu(samples: int, size: tuple[int, int], transparent: bool) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    scene.cycles.device = "CPU"
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == backend for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == backend
            scene.cycles.device = "GPU"
            break
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.view_settings.view_transform = "Standard"  # keep printed colours as photographed
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"


def world(color=(0.85, 0.87, 0.9), strength=0.9) -> None:
    w = bpy.data.worlds.new("world")
    nt = _nodes(w)
    nt.nodes["Background"].inputs["Color"].default_value = (*color, 1)
    nt.nodes["Background"].inputs["Strength"].default_value = strength
    bpy.context.scene.world = w


def area_light(location, target, energy: float, size: float) -> None:
    light = bpy.data.lights.new("light", type="AREA")
    light.energy, light.size = energy, size
    obj = bpy.data.objects.new("light", light)
    obj.location = location
    obj.rotation_euler = (Vector(target) - Vector(location)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(obj)


def camera(location, target, lens_mm: float) -> bpy.types.Object:
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    cam.data.lens = lens_mm
    cam.location = location
    cam.rotation_euler = (Vector(target) - Vector(location)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    return cam


def box(name: str, size, location, color) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.scale = size
    obj.location = location
    mesh.materials.append(material(f"{name}_mat", color=color, roughness=0.6))
    bpy.context.scene.collection.objects.link(obj)
    return obj


# ---------------------------------------------------------------- commands

def cmd_build(args) -> None:
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name in args.names:
        empty_scene()
        spec = can_spec(pathlib.Path(args.labels), name, args.diameter_cm)
        obj = build_can(spec)
        for o in bpy.context.scene.objects:
            o.select_set(o == obj)
        bpy.context.view_layer.objects.active = obj
        path = out / f"{name}.glb"
        bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True)
        print(f"{name}: {spec['diameter'] * 100:.1f} x {spec['height'] * 100:.1f} cm -> {path}")


def cmd_views(args) -> None:
    out = pathlib.Path(args.out) / "views"
    out.mkdir(parents=True, exist_ok=True)
    use_gpu(args.samples, (512, 512), transparent=True)
    for name in args.names:
        empty_scene()
        world(strength=0.35)
        spec = can_spec(pathlib.Path(args.labels), name, args.diameter_cm)
        obj = build_can(spec)
        h = spec["height"]
        area_light((0.45, -0.65, 0.65), (0, 0, h / 2), 14, 0.8)
        area_light((-0.6, 0.3, 0.4), (0, 0, h / 2), 5, 1.0)
        for elev in args.elevations:
            for az in range(0, 360, args.step):
                obj.rotation_euler = (0, 0, math.radians(az))
                e = math.radians(elev)
                dist = 0.8
                cam = camera((0, -dist * math.cos(e), h / 2 + dist * math.sin(e)), (0, 0, h / 2), 85)
                bpy.context.scene.render.filepath = str(out / f"{name}_e{elev:02d}_a{az:03d}.png")
                bpy.ops.render.render(write_still=True)
                bpy.data.objects.remove(cam, do_unlink=True)
        print(f"{name}: {len(args.elevations) * len(range(0, 360, args.step))} views -> {out}")


def cmd_shelf(args) -> None:
    """Tray like the one in the store: a row of upright cans, cans lying behind with lids out."""
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    empty_scene()
    use_gpu(args.samples, (1000, 900), transparent=False)
    world((0.9, 0.92, 0.95), 0.45)
    labels = pathlib.Path(args.labels)
    specs = {n: can_spec(labels, n, args.diameter_cm) for n in args.names}
    d = specs[args.names[0]]["diameter"]

    # display tray: floor and a low front wall printed light blue, on a table
    box("tray_floor", (0.62, 0.42, 0.01), (0, 0.08, -0.005), (0.55, 0.72, 0.88))
    box("tray_front", (0.62, 0.012, 0.085), (0, -0.115, 0.0425), (0.62, 0.78, 0.92))
    box("table", (2.0, 2.0, 0.02), (0, 0.3, -0.02), (0.55, 0.45, 0.35))

    # cans stand packed in rows, as in the store: the front row shows its labels, the rows
    # behind mostly show lids; first row cycles through the flavours, the rest are random
    cans = []
    pitch = d + 0.003
    for row in range(4):
        for i in range(6 - row % 2):
            name = args.names[i % len(args.names)] if row == 0 else rng.choice(args.names)
            obj = build_can(specs[name])
            x = (i - 2.5 + 0.5 * (row % 2)) * pitch + rng.uniform(-0.003, 0.003)
            obj.location = (x, -0.06 + row * pitch * 0.87, 0.0)
            obj.rotation_euler = (0, 0, math.radians(rng.choice([0, 0, -128, 126]) + rng.uniform(-30, 30)))
            cans.append((obj, args.names.index(name)))

    # camera: about 43 degrees down, as measured from the lid ellipses in the store frame
    e = math.radians(args.elevation)
    target = Vector((0, 0.05, 0.12))
    dist = 1.6
    camera(target + Vector((0, -dist * math.cos(e), dist * math.sin(e))), target, 50)
    area_light((0.0, -1.6, 1.4), (0, 0.05, 0.1), 45, 2.5)  # open shop front
    area_light((1.2, 0.5, 1.5), (0, 0.05, 0.1), 12, 1.5)

    scene = bpy.context.scene
    scene.render.filepath = str(out / "shelf.png")
    bpy.ops.render.render(write_still=True)

    # flat per-object colours to find what each can actually shows (occlusion included)
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "FLAT"
    scene.display.shading.color_type = "OBJECT"
    scene.display.shading.show_shadows = False
    scene.display.shading.show_cavity = False
    scene.display.shading.show_object_outline = False
    scene.display.render_aa = "OFF"
    try:
        scene.view_settings.view_transform = "Raw"
        encode = lambda v: v  # noqa: E731
    except TypeError:
        scene.view_settings.view_transform = "Standard"
        encode = lambda v: 1.055 * v ** (1 / 2.4) - 0.055 if v > 0.0031308 else 12.92 * v  # noqa: E731
    scene.world.color = (0, 0, 0)
    for obj in scene.objects:
        obj.color = (0, 0, 0, 1)
    for k, (obj, _) in enumerate(cans):
        obj.color = ((k + 1) * 8 / 255, 0, 0, 1)
    ids_path = out / "shelf_ids.png"
    scene.render.filepath = str(ids_path)
    bpy.ops.render.render(write_still=True)

    img = bpy.data.images.load(str(ids_path))
    img.colorspace_settings.name = "Non-Color"  # read the stored bytes as they are
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, 0] * 255  # top row first
    codes = np.array([0.0] + [255 * encode((k + 1) * 8 / 255) for k in range(len(cans))])
    ids = np.abs(px[..., None] - codes[None, None, :]).argmin(axis=2)
    ids[np.abs(px - codes[ids]) > 2.5] = 0
    lines = []
    for k, (obj, cls) in enumerate(cans):
        mask = ids == k + 1
        widths = mask.sum(axis=1)
        if widths.max() < 6 or mask.sum() < 30:  # hidden or nearly hidden
            continue
        # drop thin slivers seen between other cans: keep rows at least 30% as wide as the widest
        rows = widths >= 0.3 * widths.max()
        ys, xs = np.nonzero(mask & rows[:, None])
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        lines.append(f"{cls} {(x0 + x1) / 2 / w:.6f} {(y0 + y1) / 2 / h:.6f} {(x1 - x0) / w:.6f} {(y1 - y0) / h:.6f}")
    (out / "shelf.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "classes.txt").write_text("\n".join(args.names) + "\n", encoding="utf-8")
    print(f"shelf: {len(lines)} visible cans of {len(cans)} -> {out / 'shelf.png'}")


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="can_blender")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("build", "views", "shelf"):
        s = sub.add_parser(name)
        s.add_argument("labels")
        s.add_argument("out")
        s.add_argument("names", nargs="+")
        s.add_argument("--diameter-cm", type=float, default=7.5)
        s.add_argument("--samples", type=int, default=96)
    sub.choices["views"].add_argument("--elevations", type=int, nargs="+", default=[10, 40])
    sub.choices["views"].add_argument("--step", type=int, default=30)
    sub.choices["shelf"].add_argument("--elevation", type=float, default=43)
    sub.choices["shelf"].add_argument("--seed", type=int, default=1)
    args = p.parse_args(argv)
    {"build": cmd_build, "views": cmd_views, "shelf": cmd_shelf}[args.cmd](args)


if __name__ == "__main__":
    main()
