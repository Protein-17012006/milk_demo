"""Random display scenes of snack cans, rendered for detector training (Blender 5.x, background mode).

  blender -b --factory-startup -P synth/can_scenes.py -- LABELS TEXTURES OUT NAME [NAME ...] --count N --seed S

Builds the cans of each NAME (labels from synth/unwrap_label.py, geometry from can_blender.py) and renders
N random scenes. Classes are the NAMEs in the order given. A scene is one of
  tray    a display tray of packed upright cans with a front lip; rows behind the first show mostly lids,
  row     one or two rows on a shelf board, seen from lower down, sometimes under a shelf,
  loose   cans standing and lying about,
  decoys  no can of ours at all,
always with decoys around: boxes and cans of other brands wearing pictures from TEXTURES (jpg, png) and
made-up lids, some with the flavour ring colours, so the lid has to be read and not only its colour.

With --hard (added 2026-11-21 after scoring v2 on the store frames) the mix changes to what v2 missed:
  cabinet a glass display cabinet like the store stand, aluminium frame, one pane or two sliding doors,
          cans on the floor (and a glass shelf) inside, a tray on top; bright pictures in front of it are
          mirrored in the glass only. Glass is left out of STEM_ids.png, so a can behind it counts as in view;
and trays get mostly mixed flavours, other cans among ours (10%) and boxes standing in front (40%).
Later the same day (v4): lids get their own colour range (paler and brighter, caps clear to milky), as the
store lids measured; and most "other" cans are Slide cans of flavours without a model (our own label and
lid recoloured navy, blue, purple, magenta, grey or black), never labelled.
The camera looks down 15-70 degrees (mostly about 43, like the store camera) from anywhere in front, at
a distance that makes a can 40-110 pixels wide in a SIZE x SIZE picture.

For scene k (stem s{seed}_{k:05d}) it writes into OUT
  STEM.png      the render, transparent where only the ground shows; the ground is a shadow catcher, so
                shadows come along when the picture is pasted on a background,
  STEM_ids.png  flat colours telling which can covers each pixel (see ID_STEP); decoys, trays black,
  STEM.json     per can: class, whether its lid faces the camera, the rim of the lid and of the bottom
                projected into the picture. With these the composer works out how much of each can is
                still in view after everything is drawn, and boxes only the part that shows.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import random
import sys
import time

import bmesh
import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Quaternion, Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import can_blender as cb  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from training.store_view.synth_rules import STYLES, parse_weights, pick  # noqa: E402

ID_STEP = 3  # can k is drawn red = ID_STEP * (1 + k % ID_PER_RED), green = ID_STEP * (k // ID_PER_RED)
ID_PER_RED = 80
RIM_POINTS = 32
LAYOUTS = (("tray", 0.55), ("row", 0.17), ("loose", 0.2), ("decoys", 0.08))
# --hard: the situations the v2 detector failed on in the store (2026-11-21): cans on the lower shelf of a glass
# cabinet, cans behind a box standing in front, back rows seen only by their lids, flavours mixed in the tray,
# cans of other flavours standing among ours
HARD_LAYOUTS = (("cabinet", 0.4), ("tray", 0.32), ("row", 0.12), ("loose", 0.08), ("decoys", 0.08))
# ring colours for made-up lids: the four flavours' own and others
RINGS = [(0.95, 0.45, 0.05), (0.3, 0.65, 0.15), (0.95, 0.8, 0.1), (0.8, 0.08, 0.06), (0.08, 0.15, 0.4),
         (0.55, 0.2, 0.6), (0.1, 0.55, 0.75), (0.9, 0.9, 0.9), (0.15, 0.15, 0.15), (0.95, 0.6, 0.7)]


# ---------------------------------------------------------------- bookkeeping

class Built:
    """Everything one scene adds, so all of it can be removed before the next scene."""

    def __init__(self):
        self.objects, self.data, self.materials = [], [], []
        self.not_in_ids = []  # glass and reflected lights: left out of the id picture, so cans behind them count

    def add(self, name, data=None, own=True):
        obj = bpy.data.objects.new(name, data)
        bpy.context.scene.collection.objects.link(obj)
        self.objects.append(obj)
        if data is not None and own:
            self.data.append(data)
        return obj

    def clear(self):
        for obj in self.objects:
            bpy.data.objects.remove(obj, do_unlink=True)
        for d in self.data:
            for kind, coll in ((bpy.types.Mesh, bpy.data.meshes), (bpy.types.Light, bpy.data.lights),
                               (bpy.types.Camera, bpy.data.cameras)):
                if isinstance(d, kind):
                    coll.remove(d)
                    break
        for m in self.materials:
            bpy.data.materials.remove(m)
        self.__init__()


# ---------------------------------------------------------------- materials and meshes

def image_material(built, image, rng=None, roughness=0.5, metallic=0.0):
    """Principled material showing `image`; with `rng`, a random part of it, scaled and turned."""
    mat = bpy.data.materials.new("tex")
    nt = cb._nodes(mat)
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.extension = "REPEAT"
    if rng is not None:
        coord, mapping = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeMapping")
        s = rng.uniform(0.6, 1.8)
        mapping.inputs["Scale"].default_value = (s, s * rng.uniform(0.7, 1.4), 1)
        mapping.inputs["Location"].default_value = (rng.random(), rng.random(), 0)
        mapping.inputs["Rotation"].default_value = (0, 0, rng.choice([0, math.pi / 2, math.pi, -math.pi / 2]))
        nt.links.new(coord.outputs["UV"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    built.materials.append(mat)
    return mat


def plain_material(built, colour, roughness=0.6, metallic=0.0):
    mat = cb.material("plain", color=colour, roughness=roughness, metallic=metallic)
    built.materials.append(mat)
    return mat


def box_mesh(sx, sy, sz):
    """Box with its origin at the middle of the bottom face."""
    mesh = bpy.data.meshes.new("box")
    bm = bmesh.new()
    bm.loops.layers.uv.new("UVMap")
    bmesh.ops.create_cube(bm, size=1.0, calc_uvs=True)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0, 0, sz / 2), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def cylinder_mesh(radius, height, segs=40):
    """Side (material 0, u around, v up), lid (1) and bottom (2); origin at the bottom centre."""
    mesh = bpy.data.meshes.new("cyl")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    def ring(z, n):
        return [bm.verts.new((radius * math.cos(2 * math.pi * i / segs), radius * math.sin(2 * math.pi * i / segs), z))
                for i in range(n)]

    lo, hi = ring(0.0, segs + 1), ring(height, segs + 1)
    for i in range(segs):
        f = bm.faces.new((lo[i], lo[i + 1], hi[i + 1], hi[i]))
        f.material_index, f.smooth = 0, True
        for loop, co in zip(f.loops, ((i / segs, 0), ((i + 1) / segs, 0), ((i + 1) / segs, 1), (i / segs, 1))):
            loop[uv].uv = co
    for z, mat, up in ((height, 1, True), (0.0, 2, False)):
        centre, rim = bm.verts.new((0, 0, z)), ring(z, segs)
        for i in range(segs):
            a, b = rim[i], rim[(i + 1) % segs]
            f = bm.faces.new((centre, a, b) if up else (centre, b, a))
            f.material_index = mat
            for loop in f.loops:
                x, y, _ = loop.vert.co
                loop[uv].uv = (0.5 + x / (2 * radius), 0.5 + y / (2 * radius))
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def made_up_lids(rng, n, size=256):
    """Lids for decoy cans: a ring round a pale or coloured disc, with an oval 'logo' in the middle."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    c = (size - 1) / 2
    dx, dy = (xx - c) / c, (yy - c) / c
    rr = np.hypot(dx, dy)
    images = []
    for i in range(n):
        px = np.ones((size, size, 4), np.float32)
        base = rng.choice([(0.93, 0.93, 0.9), (0.85, 0.85, 0.8), tuple(rng.random() for _ in range(3))])
        px[..., :3] = base
        px[rr >= rng.uniform(0.6, 0.9), :3] = np.clip(np.array(rng.choice(RINGS)) * rng.uniform(0.85, 1.1), 0, 1)
        ax, ay, ang = rng.uniform(0.25, 0.55), rng.uniform(0.12, 0.32), rng.uniform(-0.6, 0.6)
        u = dx * math.cos(ang) + dy * math.sin(ang)
        v = -dx * math.sin(ang) + dy * math.cos(ang)
        inside = (u / ax) ** 2 + (v / ay) ** 2 <= 1
        px[inside, :3] = [rng.random() for _ in range(3)]
        px[inside & (np.abs(v) < ay * rng.uniform(0.2, 0.45)), :3] = [rng.random() for _ in range(3)]
        img = bpy.data.images.new(f"madeup_lid_{i}", size, size, alpha=True)
        img.pixels.foreach_set(px[::-1].ravel())
        img.pack()
        images.append(img)
    return images


# Slide cans of flavours without a model (the store has one with a navy ring): our own label and lid with the
# flavour colour turned to one of these, never labelled. (name, hue in degrees or None, saturation x, value x)
LOOKALIKE_COLOURS = [("navy", 225, 1.0, 0.55), ("blue", 210, 1.0, 0.9), ("purple", 275, 0.9, 0.8),
                     ("magenta", 320, 0.9, 0.9), ("grey", None, 0.12, 0.85), ("black", None, 0.3, 0.3)]


def _rgb_to_hsv(rgb: np.ndarray) -> np.ndarray:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(-1), rgb.min(-1)
    d = mx - mn
    h = np.zeros_like(mx)
    safe = np.where(d == 0, 1.0, d)
    h = np.where(mx == r, ((g - b) / safe) % 6, h)
    h = np.where(mx == g, (b - r) / safe + 2, h)
    h = np.where(mx == b, (r - g) / safe + 4, h)
    h = np.where(d == 0, 0.0, h) / 6.0
    s = np.where(mx == 0, 0.0, d / np.where(mx == 0, 1.0, mx))
    return np.stack([h % 1.0, s, mx], -1)


def _hsv_to_rgb(hsv: np.ndarray) -> np.ndarray:
    h, s, v = hsv[..., 0] * 6.0, hsv[..., 1], hsv[..., 2]
    i = np.floor(h).astype(int) % 6
    f = h - np.floor(h)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    choices = [np.stack(c, -1) for c in ((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))]
    out = np.zeros(hsv.shape, np.float32)
    for k in range(6):
        out = np.where((i == k)[..., None], choices[k], out)
    return out


def recoloured_image(path: str, name: str, hue_deg, sat_f: float, val_f: float):
    """The picture at path with its flavour colour (the most common strong hue) turned to hue_deg; white,
    the navy logo and the other colours stay as they are."""
    src = bpy.data.images.load(path, check_existing=True)
    w, h = src.size
    px = np.empty(w * h * 4, np.float32)
    src.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    hsv = _rgb_to_hsv(px[..., :3])
    strong = (hsv[..., 1] > 0.35) & (hsv[..., 2] > 0.25)
    hist, _ = np.histogram(hsv[..., 0][strong], bins=36, range=(0, 1), weights=hsv[..., 1][strong])
    base = (np.argmax(hist) + 0.5) / 36
    mask = (np.abs(((hsv[..., 0] - base + 0.5) % 1.0) - 0.5) < 0.07) & (hsv[..., 1] > 0.2)
    if hue_deg is not None:
        hsv[..., 0] = np.where(mask, (hue_deg / 360 + hsv[..., 0] - base) % 1.0, hsv[..., 0])
    hsv[..., 1] = np.where(mask, hsv[..., 1] * sat_f, hsv[..., 1])
    hsv[..., 2] = np.where(mask, hsv[..., 2] * val_f, hsv[..., 2])
    px[..., :3] = _hsv_to_rgb(np.clip(hsv, 0, 1))
    out = bpy.data.images.new(name, w, h, alpha=True)
    out.pixels.foreach_set(px.ravel())
    out.pack()
    return out


def add_colour_jitter(mat):
    """Hue/saturation/value node between a material's picture and its shader, changed per scene."""
    nt = mat.node_tree
    tex = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
    bsdf = nt.nodes["Principled BSDF"]
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    return hsv


# ---------------------------------------------------------------- the pieces of a scene

class Kit:
    """What every scene draws from: our cans, decoy pictures, made-up lids."""

    def __init__(self, args, rng):
        labels = pathlib.Path(args.labels)
        self.names = args.names
        self.weights = parse_weights(getattr(args, "weights", None), self.names)
        self.style = STYLES[getattr(args, "style", "v4")]
        self.protos = {}
        self.jitter = []
        self.caps = []
        self.cap_tint = getattr(args, "cap_tint", 0.0)
        for name in self.names:
            spec = cb.can_spec(labels, name, args.diameter_cm)
            obj = cb.build_can(spec)
            obj.hide_render = True
            self.protos[name] = (obj, spec)
            self._prepare(obj)
        files = sorted(p for p in pathlib.Path(args.textures).rglob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
        rng.shuffle(files)
        self.textures = [bpy.data.images.load(str(p), check_existing=True) for p in files[:args.max_textures]]
        self.lids = made_up_lids(rng, 40)
        self.d = max(spec["diameter"] for _, spec in self.protos.values())
        self.h = max(spec["height"] for _, spec in self.protos.values())
        self.lookalikes = []
        if getattr(args, "hard", False) and self.style["lookalikes"]:
            for colour, hue, sat_f, val_f in LOOKALIKE_COLOURS:
                for name in self.names:  # each flavour's own picture, recoloured
                    spec = self.protos[name][1]
                    obj = cb.build_can(spec)
                    obj.hide_render = True
                    for mat, key in ((obj.data.materials[0], "label"), (obj.data.materials[2], "lid")):
                        tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE")
                        tex.image = recoloured_image(spec[key], f"{name}_{key}_{colour}", hue, sat_f, val_f)
                    self._prepare(obj)
                    self.lookalikes.append(obj)

    def _prepare(self, obj):
        for mat in obj.data.materials:
            if any(n.type == "TEX_IMAGE" for n in mat.node_tree.nodes):
                self.jitter.append((mat, add_colour_jitter(mat)))
            elif "_cap" in mat.name:  # the clear cap: barely there except for highlights
                bsdf = mat.node_tree.nodes["Principled BSDF"]
                bsdf.inputs["Alpha"].default_value = 0.06
                bsdf.inputs["Roughness"].default_value = 0.05
                self.caps.append(mat)

    def jitter_colours(self, rng, hard=False):
        # printed colours stay rich: the store cans look darker and more saturated than a lit render,
        # and a shiny coat washes them out to pastel
        for mat, hsv in self.jitter:
            hsv.inputs["Hue"].default_value = 0.5 + rng.uniform(-0.02, 0.02)
            hsv.inputs["Saturation"].default_value = rng.uniform(0.95, 1.25)
            hsv.inputs["Value"].default_value = rng.uniform(0.7, 1.05)
            bsdf = mat.node_tree.nodes["Principled BSDF"]
            bsdf.inputs["Roughness"].default_value = rng.uniform(0.3, 0.55)
            bsdf.inputs["Coat Weight"].default_value = rng.uniform(0.0, 0.2)
        if hard and self.style["lid_range"]:
            # lids are not like the can sides: in the store frames of 2026-11-20 the flavour ring measured
            # saturation 43-81 and value 121-156 (OpenCV), against 77-113 and 78-105 in the v3 training
            # pictures. A lid faces the ceiling and the clear cap over it shines, so lids get their own,
            # wider range: from as rich as before to washed out and bright, and caps from clear to milky.
            for mat, hsv in self.jitter:
                if "_lid" not in mat.name:
                    continue
                hsv.inputs["Saturation"].default_value = rng.uniform(0.4, 1.05)
                hsv.inputs["Value"].default_value = rng.uniform(0.95, 1.4)
                bsdf = mat.node_tree.nodes["Principled BSDF"]
                bsdf.inputs["Metallic"].default_value = rng.uniform(0.0, 0.4)
                bsdf.inputs["Roughness"].default_value = rng.uniform(0.25, 0.55)
            for mat in self.caps:
                bsdf = mat.node_tree.nodes["Principled BSDF"]
                bsdf.inputs["Alpha"].default_value = rng.uniform(0.06, 0.35)
                bsdf.inputs["Roughness"].default_value = rng.uniform(0.03, 0.3)
                if self.cap_tint > 0:
                    t = self.cap_tint * rng.uniform(0.5, 1.0)
                    bsdf.inputs["Base Color"].default_value = (0.95 - 0.3 * t, 0.95 - 0.12 * t, 0.97, 1)


def our_can(built, kit, name, x, y, z, yaw_deg, lying=False):
    proto, spec = kit.protos[name]
    obj = built.add(name, proto.data, own=False)
    yaw = math.radians(yaw_deg)
    if lying:
        obj.rotation_euler = (math.pi / 2, 0, yaw)
        obj.location = (x, y, z + spec["diameter"] / 2)
    else:
        obj.rotation_euler = (0, 0, yaw)
        obj.location = (x, y, z)
    return obj


def other_flavour(built, kit, rng, x, y, z):
    """A can that is not one of ours: with --hard, most often a Slide of a flavour without a model."""
    if kit.lookalikes and rng.random() < 0.6:
        obj = built.add("lookalike", rng.choice(kit.lookalikes).data, own=False)
        obj.rotation_euler = (0, 0, rng.uniform(0, 2 * math.pi))
        obj.location = (x, y, z)
    else:
        decoy_can(built, kit, rng, x, y, z, like_ours=True)


def decoy_can(built, kit, rng, x, y, z, lying=False, like_ours=False):
    if like_ours:
        d, h = kit.d * rng.uniform(0.92, 1.08), kit.h * rng.uniform(0.85, 1.1)
    else:
        d, h = rng.uniform(0.05, 0.11), rng.uniform(0.06, 0.28)
    mesh = cylinder_mesh(d / 2, h)
    mesh.materials.append(image_material(built, rng.choice(kit.textures), rng, roughness=rng.uniform(0.25, 0.6)))
    mesh.materials.append(image_material(built, rng.choice(kit.lids), None, roughness=0.3, metallic=0.3))
    mesh.materials.append(plain_material(built, (0.7, 0.7, 0.72), 0.3, metallic=1.0))
    obj = built.add("decoy_can", mesh)
    yaw = rng.uniform(0, 2 * math.pi)
    obj.rotation_euler = (math.pi / 2, 0, yaw) if lying else (0, 0, yaw)
    obj.location = (x, y, z + (d / 2 if lying else 0))
    return d, h


def decoy_box(built, kit, rng, x, y, z, size=None):
    sx, sy, sz = size or (rng.uniform(0.05, 0.25), rng.uniform(0.03, 0.15), rng.uniform(0.03, 0.3))
    mesh = box_mesh(sx, sy, sz)
    mesh.materials.append(image_material(built, rng.choice(kit.textures), rng, roughness=rng.uniform(0.3, 0.7)))
    obj = built.add("decoy_box", mesh)
    obj.location = (x, y, z)
    obj.rotation_euler = (0, 0, rng.uniform(-0.6, 0.6) if size else rng.uniform(0, 2 * math.pi))
    return sx, sy


def board(built, rng, kit, sx, sy, sz, x, y, z):
    """Tray parts and shelves: plain light colours, sometimes a picture."""
    mesh = box_mesh(sx, sy, sz)
    if rng.random() < 0.25:
        mesh.materials.append(image_material(built, rng.choice(kit.textures), rng, roughness=0.6))
    else:
        base = rng.choice([(0.55, 0.72, 0.88), (0.9, 0.9, 0.88), (0.75, 0.75, 0.78), (0.6, 0.45, 0.3), (0.85, 0.2, 0.2)])
        mesh.materials.append(plain_material(built, tuple(min(1.0, c * rng.uniform(0.8, 1.15)) for c in base),
                                             rng.uniform(0.3, 0.8)))
    obj = built.add("board", mesh)
    obj.location = (x, y, z)
    return obj


def pick_flavours(rng, names, weights, rows, cols, mixed=False):
    # the store tray mixes flavours; with columns and blocks only, the flavour of a lid can be guessed from the
    # can in front of it, so --hard makes most trays random
    modes = ["random", "random", "random", "column", "row", "block"] if mixed else ["column", "column", "row", "block", "random"]
    mode = rng.choice(modes)
    col_f = [pick(rng, names, weights) for _ in range(cols)]
    row_f = [pick(rng, names, weights) for _ in range(rows)]
    split = rng.randint(1, max(1, cols - 1))
    left, right = pick(rng, names, weights), pick(rng, names, weights)

    def flavour(r, c):
        return {"column": col_f[c], "row": row_f[r], "block": left if c < split else right,
                "random": pick(rng, names, weights)}[mode]
    return flavour


def layout_tray(built, kit, rng, decoy_only=False, z0=0.0, hard=False):
    """Packed upright cans in a tray with a front lip, sometimes a box standing among them.

    z0 lifts the whole tray (on top of a cabinet). With hard: flavours mostly mixed, now and then a can of
    another brand or flavour stands in a slot, and boxes may stand in front of the tray hiding the front cans."""
    rows, cols = rng.randint(2, 7), rng.randint(3, 9)
    d = kit.d
    gap = rng.uniform(0.0005, 0.004)
    pitch = d + gap
    hexa = rng.random() < 0.5
    dy = pitch * (math.sqrt(3) / 2 if hexa else 1.0)
    floor_z = z0 + 0.012
    width, depth = cols * pitch + 0.016, (rows - 1) * dy + d + 0.016
    y0 = depth / 2 - d / 2 - 0.008
    board(built, rng, kit, width + 0.02, depth + 0.02, 0.012, 0, y0, z0)
    lip = rng.choice([0.0, rng.uniform(0.02, 0.06), rng.uniform(0.04, 0.12)])
    if lip:
        board(built, rng, kit, width + 0.02, 0.008, lip, 0, -d / 2 - 0.012, floor_z)
    if rng.random() < 0.5:
        side = rng.uniform(0.02, 0.1)
        for sx in (-1, 1):
            board(built, rng, kit, 0.008, depth + 0.02, side, sx * (width / 2 + 0.006), y0, floor_z)
    if rng.random() < 0.3:
        board(built, rng, kit, width + 0.02, 0.008, rng.uniform(0.1, 0.3), 0, y0 + depth / 2 + 0.006, floor_z)
    box_slots = set()
    if not decoy_only and rng.random() < (0.45 if hard else 0.3):  # a box standing in the tray, hiding the cans behind it
        r0, c0 = rng.randint(0, min(2, rows - 1)), rng.randint(0, cols - 1)
        bw, bd = rng.randint(1, 3), rng.randint(1, 2)
        box_slots = {(r, c) for r in range(r0, r0 + bd) for c in range(c0, c0 + bw)}
        cx = (c0 + (bw - 1) / 2 - (cols - 1) / 2) * pitch
        decoy_box(built, kit, rng, cx, (r0 + (bd - 1) / 2) * dy, floor_z,
                  size=(bw * pitch * 0.95, bd * dy * 0.9, rng.uniform(0.08, 0.3)))
    flavour = pick_flavours(rng, kit.names, kit.weights, rows, cols, mixed=hard)
    hole = rng.choice([0.0, 0.0, 0.05, 0.12])
    cans = []
    for r in range(rows):
        shift = 0.5 if hexa and r % 2 else 0.0
        for c in range(cols - (1 if shift else 0)):
            if (r, c) in box_slots or rng.random() < hole:
                continue
            x = (c - (cols - 1) / 2 + shift) * pitch + rng.uniform(-gap / 2, gap / 2)
            y = r * dy + rng.uniform(-gap / 2, gap / 2)
            if decoy_only:
                decoy_can(built, kit, rng, x, y, floor_z, like_ours=True)
                continue
            if hard and rng.random() < 0.1:  # a flavour without a model, or another brand: never labelled
                other_flavour(built, kit, rng, x, y, floor_z)
                continue
            yaw = rng.gauss(0, 35) if r == 0 and rng.random() < 0.8 else rng.uniform(0, 360)
            name = flavour(r, c)
            cans.append((our_can(built, kit, name, x, y, floor_z, yaw), name))
    if hard and not decoy_only and rng.random() < 0.4:  # boxes standing in front of the tray, hiding front cans
        for _ in range(rng.randint(1, 2)):
            # on a cabinet top the boxes stay within the ledge in front of the tray (see layout_cabinet)
            bw, bh = pitch * rng.uniform(0.8, 3.0), rng.uniform(0.06, 0.25)
            bd = rng.uniform(0.03, 0.12 if z0 == 0 else 0.08)
            front = -d / 2 - 0.02 - bd / 2 - (rng.uniform(0.0, 0.05) if z0 == 0 else 0.0)
            decoy_box(built, kit, rng, rng.uniform(-width / 2, width / 2), front, z0, size=(bw, bd, bh))
    return cans, (-width / 2, width / 2, y0 - depth / 2, y0 + depth / 2), floor_z + kit.h


def glass_material(built, rng):
    """Thin pane glass: see-through with a slight tint, reflecting by Fresnel, sometimes smudged.

    A mix of transparent and glossy rather than refracting glass, so light and shadows pass the pane
    (as they do through a 4 mm pane) and a few samples are enough."""
    mat = bpy.data.materials.new("glass")
    nt = cb._nodes(mat)
    out = nt.nodes["Material Output"]
    for n in [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"]:
        nt.nodes.remove(n)
    # kept clear on purpose: the glass is left out of the id picture, so every can behind it is labelled, and a
    # pane milky enough to hide the cans would teach the detector to see cans that cannot be seen (the first
    # test renders of 2026-11-21 were like that). The store pane leaves the lower cans readable, a bit dimmer.
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    g, t = rng.uniform(0.8, 0.97), rng.uniform(0.0, 0.08)
    clear.inputs["Color"].default_value = (g * (1 - t), g, g * (1 - t / 2), 1)  # float glass runs a little green
    gloss = nt.nodes.new("ShaderNodeBsdfGlossy")
    gloss.inputs["Roughness"].default_value = rng.uniform(0.0, 0.06)
    fres = nt.nodes.new("ShaderNodeLayerWeight")
    fres.inputs["Blend"].default_value = rng.uniform(0.02, 0.1)
    mix = nt.nodes.new("ShaderNodeMixShader")
    if rng.random() < 0.5:  # smudges and dust: patches that reflect and scatter a little more
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = rng.uniform(2, 14)
        rough = nt.nodes.new("ShaderNodeMapRange")
        rough.inputs["To Min"].default_value = 0.0
        rough.inputs["To Max"].default_value = rng.uniform(0.05, 0.25)
        nt.links.new(noise.outputs["Fac"], rough.inputs["Value"])
        nt.links.new(rough.outputs["Result"], gloss.inputs["Roughness"])
        more = nt.nodes.new("ShaderNodeMath")
        more.operation = "MULTIPLY_ADD"
        more.inputs[1].default_value = rng.uniform(0.03, 0.12)
        nt.links.new(noise.outputs["Fac"], more.inputs[0])  # noise x amount + Fresnel
        nt.links.new(fres.outputs["Fresnel"], more.inputs[2])
        nt.links.new(more.outputs["Value"], mix.inputs["Fac"])
    else:
        nt.links.new(fres.outputs["Fresnel"], mix.inputs["Fac"])
    nt.links.new(clear.outputs["BSDF"], mix.inputs[1])
    nt.links.new(gloss.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    built.materials.append(mat)
    return mat


def pane(built, rng, mat, sx, sy, sz, x, y, z):
    mesh = box_mesh(sx, sy, sz)
    mesh.materials.append(mat)
    obj = built.add("glass", mesh)
    obj.location = (x, y, z)
    built.not_in_ids.append(obj)
    return obj


def reflected_lights(built, kit, rng, x0, x1, front_y, top):
    """Bright pictures standing where the shop front and the street would be: never seen directly by the
    camera, only mirrored in the glass, like the open shop front in the store frames."""
    for _ in range(rng.randint(1, 3)):
        w, h = rng.uniform(0.4, 1.6), rng.uniform(0.3, 1.2)
        mesh = box_mesh(w, 0.01, h)
        mat = bpy.data.materials.new("window")
        nt = cb._nodes(mat)
        for n in [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"]:
            nt.nodes.remove(n)
        emit = nt.nodes.new("ShaderNodeEmission")
        emit.inputs["Strength"].default_value = rng.uniform(0.6, 4.0)
        if rng.random() < 0.6:
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = rng.choice(kit.textures)
            nt.links.new(tex.outputs["Color"], emit.inputs["Color"])
        else:
            c = rng.uniform(0.8, 1.0)
            emit.inputs["Color"].default_value = (c, c, rng.uniform(0.85, 1.0), 1)
        nt.links.new(emit.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
        built.materials.append(mat)
        mesh.materials.append(mat)
        obj = built.add("window", mesh)
        obj.location = (rng.uniform(x0 - 0.6, x1 + 0.6), front_y - rng.uniform(1.0, 3.0), rng.uniform(0.0, top + 0.8))
        obj.rotation_euler = (rng.uniform(-0.3, 0.3), 0, rng.uniform(-0.5, 0.5))
        obj.visible_camera = False
        obj.visible_shadow = False
        built.not_in_ids.append(obj)


def layout_cabinet(built, kit, rng):
    """A glass display cabinet like the stand in the store: an aluminium frame with a glass front (one pane or
    two sliding doors), cans standing on the floor and on a glass shelf inside, a tray of cans on top."""
    d = kit.d
    h_cab = rng.uniform(max(0.32, kit.h + 0.08), 0.75)
    top_z = h_cab + 0.006
    cans, bounds, top = layout_tray(built, kit, rng, z0=top_z, hard=True)
    tx0, tx1, ty0, ty1 = bounds
    width = max(tx1 - tx0 + rng.uniform(0.0, 0.25), 4 * d)
    front = min(ty0, -d / 2 - 0.11) - rng.uniform(0.0, 0.04)  # a ledge deep enough for boxes in front of the tray
    depth = max(ty1 - front + rng.uniform(0.0, 0.08), 2.5 * d)
    glass = glass_material(built, rng)
    metal = plain_material(built, tuple([rng.uniform(0.6, 0.85)] * 3), rng.uniform(0.2, 0.45), metallic=1.0)
    # body: floor board, back, sides (glass or board), top (glass or board)
    board(built, rng, kit, width, depth, 0.03, 0, front + depth / 2, 0)
    board(built, rng, kit, width, 0.01, h_cab, 0, front + depth - 0.005, 0)
    side_glass = rng.random() < 0.7
    for sx in (-1, 1):
        if side_glass:
            pane(built, rng, glass, 0.004, depth, h_cab - 0.03, sx * (width / 2 - 0.002), front + depth / 2, 0.03)
        else:
            board(built, rng, kit, 0.01, depth, h_cab, sx * (width / 2 - 0.005), front + depth / 2, 0)
    if rng.random() < 0.6:
        pane(built, rng, glass, width, depth, 0.006, 0, front + depth / 2, h_cab)
    else:
        board(built, rng, kit, width, depth, 0.006, 0, front + depth / 2, h_cab)
    # front: glass, two sliding doors a few mm apart, aluminium rails round it
    if rng.random() < 0.5:
        pane(built, rng, glass, width - 0.02, 0.004, h_cab - 0.04, 0, front, 0.03)
    else:
        for sx, dy in ((-1, 0.0), (1, 0.012)):
            pane(built, rng, glass, width / 2 + 0.03, 0.004, h_cab - 0.04, sx * width / 4, front + dy, 0.03)
        rail = box_mesh(0.018, 0.016, h_cab)
        rail.materials.append(metal)
        obj = built.add("rail", rail)
        obj.location = (rng.uniform(-0.03, 0.03), front + 0.006, 0)
    for x in (-width / 2 + 0.009, width / 2 - 0.009):
        rail = box_mesh(0.018, 0.018, h_cab)
        rail.materials.append(metal)
        built.add("rail", rail).location = (x, front, 0)
    for z in (0.0, h_cab - 0.018):
        rail = box_mesh(width, 0.018, 0.018)
        rail.materials.append(metal)
        built.add("rail", rail).location = (0, front, z)
    # inside: one or two tiers of cans behind the glass, flavours mixed, now and then lying or another brand
    tiers = [0.03]
    if h_cab - 0.03 > 2 * kit.h + 0.12 and rng.random() < 0.6:  # the upper cans must fit under the top
        mid = 0.03 + kit.h + rng.uniform(0.03, 0.08)
        pane(built, rng, glass, width - 0.02, depth - 0.02, 0.006, 0, front + depth / 2, mid)
        tiers.append(mid + 0.006)
    inner_cols = max(1, int((width - 0.04) / (d + 0.004)))
    names = kit.names
    for z in tiers:
        rows = rng.choice([1, 1, 2])
        for r in range(rows):
            y = front + 0.012 + d / 2 + r * (d + 0.004) + rng.uniform(0.0, 0.03)
            if y + d / 2 > front + depth - 0.01:
                break
            for c in range(inner_cols):
                if rng.random() < 0.25:
                    continue
                x = (c - (inner_cols - 1) / 2) * (d + 0.004) + rng.uniform(-0.002, 0.002)
                if rng.random() < 0.1:
                    other_flavour(built, kit, rng, x, y, z)
                    continue
                name = pick(rng, names, kit.weights)
                cans.append((our_can(built, kit, name, x, y, z, rng.gauss(0, 40)), name))
    reflected_lights(built, kit, rng, -width / 2, width / 2, front, top)
    return cans, (-width / 2, width / 2, front, front + depth), top


def layout_row(built, kit, rng):
    """One or two rows on a shelf board, sometimes with the next shelf just above the lids."""
    rows, cols = rng.choice([1, 1, 2]), rng.randint(3, 12)
    pitch = kit.d + rng.uniform(0.001, 0.02)
    z = 0.02
    width, depth = cols * pitch + 0.04, rows * pitch + 0.03
    board(built, rng, kit, width + 0.2, depth + 0.06, z, 0, (rows - 1) * pitch / 2, 0)
    if rng.random() < 0.4:
        board(built, rng, kit, width + 0.2, depth + 0.06, 0.02, 0, (rows - 1) * pitch / 2, z + kit.h + rng.uniform(0.02, 0.12))
    flavour = pick_flavours(rng, kit.names, kit.weights, rows, cols)
    cans = []
    for r in range(rows):
        for c in range(cols):
            if rng.random() < 0.06:
                continue
            x = (c - (cols - 1) / 2) * pitch
            name = flavour(r, c)
            yaw = rng.gauss(0, 45) if rng.random() < 0.75 else rng.uniform(0, 360)
            cans.append((our_can(built, kit, name, x, r * pitch, z, yaw), name))
    return cans, (-width / 2, width / 2, -pitch, rows * pitch), z + kit.h


def layout_loose(built, kit, rng):
    """Cans standing and lying about, kept apart from each other."""
    n = rng.randint(3, 12)
    spots, cans = [], []
    for _ in range(n):
        lying = rng.random() < 0.3
        reach = kit.h / 2 if lying else kit.d / 2
        for _ in range(30):
            x, y = rng.uniform(-0.35, 0.35), rng.uniform(-0.2, 0.3)
            if all(math.hypot(x - sx, y - sy) > reach + sr + 0.004 for sx, sy, sr in spots):
                break
        else:
            continue
        name = pick(rng, kit.names, kit.weights)
        yaw = rng.uniform(0, 360)
        if lying:  # lying, the axis points along (sin yaw, -cos yaw): put the middle of the can at (x, y)
            a = math.radians(yaw)
            obj = our_can(built, kit, name, x - math.sin(a) * kit.h / 2, y + math.cos(a) * kit.h / 2, 0.0, yaw, lying=True)
        else:
            obj = our_can(built, kit, name, x, y, 0.0, yaw)
        spots.append((x, y, reach))
        cans.append((obj, name))
    return cans, (-0.4, 0.4, -0.25, 0.35), kit.h


def scatter_decoys(built, kit, rng, bounds, top):
    """Boxes and other cans around the group, now and then a whole tray of other cans beside it."""
    x0, x1, y0, y1 = bounds
    taken = [(x0, x1, y0, y1)]

    def free(x, y, r):
        return all(not (bx0 - r < x < bx1 + r and by0 - r < y < by1 + r) for bx0, bx1, by0, by1 in taken)

    for kind in ["box"] * rng.randint(0, 5) + ["can"] * rng.randint(0, 8):
        for _ in range(25):
            x = rng.uniform(x0 - 0.35, x1 + 0.35)
            y = rng.uniform(y0 - 0.3, y1 + 0.3)
            if free(x, y, 0.07):
                break
        else:
            continue
        if kind == "box":
            sx, sy = decoy_box(built, kit, rng, x, y, 0.0)
            r = max(sx, sy) / 2
        else:
            lying = rng.random() < 0.25
            d, h = decoy_can(built, kit, rng, x, y, 0.0, lying=lying, like_ours=rng.random() < 0.3)
            r = h / 2 if lying else d / 2
        taken.append((x - r, x + r, y - r, y + r))
    if rng.random() < 0.25:  # another brand's tray beside ours
        side = rng.choice([-1, 1])
        cols, rows = rng.randint(2, 5), rng.randint(2, 4)
        d = rng.uniform(0.055, 0.1)
        base_x = (x1 + 0.03 if side > 0 else x0 - 0.03 - cols * (d + 0.002))
        like = rng.random() < 0.5
        for r in range(rows):
            for c in range(cols):
                decoy_can(built, kit, rng, base_x + (c + 0.5) * (d + 0.002), y0 + (r + 0.5) * (d + 0.002), 0.0, like_ours=like)


def sky_light(built, rng, strength):
    """A broad cool light straight overhead, as from the open shop front and the sky: lids and the clear caps
    face it, the can sides hardly do. In the store frames the lids come out cooler than the cans (red lids
    pink, green lids bluish green, navy lids grey-blue) while the can sides come out warm."""
    light = bpy.data.lights.new("sky", type="AREA")
    light.energy = strength
    light.size = rng.uniform(2.5, 4.0)
    light.color = (rng.uniform(0.62, 0.8), rng.uniform(0.8, 0.92), 1.0)
    obj = built.add("sky", light)
    obj.location = (rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), rng.uniform(2.0, 3.0))
    obj.rotation_euler = (0.0, 0.0, 0.0)  # an area light shines down -Z


def lights(built, rng):
    w = bpy.data.worlds.get("world") or bpy.data.worlds.new("world")
    nt = cb._nodes(w)
    bg = nt.nodes["Background"]
    tint = [rng.uniform(0.85, 1.0) for _ in range(3)]
    bg.inputs["Color"].default_value = (*tint, 1)
    bg.inputs["Strength"].default_value = rng.uniform(0.12, 0.4)
    bpy.context.scene.world = w
    sun = rng.random() < 0.25
    for energy, size in ((rng.uniform(8, 35) * (0.5 if sun else 1.0), rng.uniform(0.5, 2.5)),
                         (rng.uniform(0, 10), rng.uniform(0.5, 2.0))):
        if energy < 1:
            continue
        light = bpy.data.lights.new("light", type="AREA")
        light.energy, light.size = energy, size
        light.color = [rng.uniform(0.9, 1.0) for _ in range(3)]
        obj = built.add("light", light)
        a, e, dist = math.radians(rng.uniform(-80, 80)), math.radians(rng.uniform(25, 80)), rng.uniform(1.2, 2.4)
        obj.location = (dist * math.cos(e) * math.sin(a), -dist * math.cos(e) * math.cos(a), dist * math.sin(e))
        obj.rotation_euler = (Vector((0, 0.05, 0.1)) - obj.location).to_track_quat("-Z", "Y").to_euler()
    if sun:
        light = bpy.data.lights.new("sun", type="SUN")
        light.energy, light.angle = rng.uniform(0.5, 1.8), math.radians(rng.uniform(2, 25))
        obj = built.add("sun", light)
        obj.rotation_euler = (math.radians(rng.uniform(0, 55)), 0, math.radians(rng.uniform(0, 360)))


def place_camera(built, rng, kit, bounds, top, size, low=False):
    elev = rng.uniform(10, 40) if low else min(70.0, max(15.0, rng.gauss(43, 10)))
    azim = rng.uniform(-40, 40)
    lens = rng.uniform(30, 60)
    can_px = rng.uniform(40, 110)
    f_px = lens / 36 * size
    dist = f_px * kit.d / can_px
    x0, x1, y0, y1 = bounds
    target = Vector(((x0 + x1) / 2, (y0 + y1) / 2, top * rng.uniform(0.35, 0.8)))
    frame = 36 / lens * dist
    a, e = math.radians(azim), math.radians(elev)
    right, ahead = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
    target += right * rng.uniform(-0.3, 0.3) * frame + ahead * rng.uniform(-0.25, 0.25) * frame
    loc = target + Vector((dist * math.cos(e) * math.sin(a), -dist * math.cos(e) * math.cos(a), dist * math.sin(e)))
    data = bpy.data.cameras.new("camera")
    data.lens, data.sensor_width, data.sensor_fit = lens, 36, "AUTO"
    data.clip_start, data.clip_end = 0.05, 50
    cam = built.add("camera", data)
    cam.location = loc
    roll = rng.uniform(-8, 8)
    cam.rotation_euler = ((target - loc).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), math.radians(roll))).to_euler()
    bpy.context.scene.camera = cam
    return cam, dict(elevation=round(elev, 1), azimuth=round(azim, 1), lens=round(lens, 1), can_px=round(can_px, 1),
                     roll=round(roll, 1))


def outlines(scene, cam, obj, spec, size):
    """Lid rim and bottom rim in picture pixels, and whether the lid faces the camera."""
    r, h = spec["diameter"] / 2, spec["height"]
    rc = r + cb.CAP_GAP
    m = obj.matrix_world

    def proj(p):
        v = world_to_camera_view(scene, cam, m @ p)
        return [round(v.x * size, 2), round((1 - v.y) * size, 2)]

    angles = [2 * math.pi * i / RIM_POINTS for i in range(RIM_POINTS)]
    lid = [proj(Vector((rc * math.cos(t), rc * math.sin(t), h + 0.002))) for t in angles]
    bottom = [proj(Vector((r * math.cos(t), r * math.sin(t), 0.0))) for t in angles]
    axis = (m.to_3x3() @ Vector((0, 0, 1))).normalized()
    to_cam = (cam.matrix_world.translation - m @ Vector((0, 0, h))).normalized()
    return lid, bottom, axis.dot(to_cam) > 0.05


# ---------------------------------------------------------------- rendering

def render_ids(scene, cans, path, see_through=()):
    """Flat per-object colours, no smoothing, no dithering: the stored bytes are exactly the ids.

    Objects in see_through (glass, reflected lights) are left out, so a can behind a pane counts as in view."""
    hidden = [(obj, obj.hide_render) for obj in see_through]
    for obj, _ in hidden:
        obj.hide_render = True
    keep = (scene.render.engine, scene.view_settings.view_transform, scene.render.dither_intensity)
    scene.render.engine = "BLENDER_WORKBENCH"
    shading = scene.display.shading
    shading.light, shading.color_type = "FLAT", "OBJECT"
    shading.show_shadows = shading.show_cavity = shading.show_object_outline = False
    scene.display.render_aa = "OFF"
    scene.view_settings.view_transform = "Raw"
    scene.render.dither_intensity = 0.0
    for obj in scene.objects:
        obj.color = (0, 0, 0, 1)
    for k, (obj, _) in enumerate(cans):
        obj.color = (ID_STEP * (1 + k % ID_PER_RED) / 255, ID_STEP * (k // ID_PER_RED) / 255, 0, 1)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    scene.render.engine, scene.view_settings.view_transform, scene.render.dither_intensity = keep
    for obj, was in hidden:
        obj.hide_render = was


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="can_scenes")
    p.add_argument("labels")
    p.add_argument("textures")
    p.add_argument("out")
    p.add_argument("names", nargs="+")
    p.add_argument("--count", type=int, default=10)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--first", type=int, default=0, help="index of the first scene (to resume)")
    p.add_argument("--size", type=int, default=1280)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--diameter-cm", type=float, default=7.5)
    p.add_argument("--max-textures", type=int, default=160)
    p.add_argument("--style", choices=sorted(STYLES), default="v4",
                   help="v3: --hard without the v4 additions (look-alike cans, own lid/cap colour range); v4: as before")
    p.add_argument("--weights", default=None, help="flavour weights, e.g. bbq150=3,hot160=2 (others 1)")
    p.add_argument("--hard", action="store_true",
                   help="the situations v2 failed on: glass cabinets, boxes in front, mixed flavours, other cans among ours")
    p.add_argument("--sky", type=float, default=0.0,
                   help="with --hard: power (W) of a cool overhead light that tints lids and caps (v5); 0 = none")
    p.add_argument("--cap-tint", type=float, default=0.0,
                   help="with --hard: how blue the clear caps are, 0-1 (v5)")
    args = p.parse_args(argv)
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    cb.empty_scene()
    cb.use_gpu(args.samples, (args.size, args.size), transparent=True)
    scene = bpy.context.scene
    scene.render.use_persistent_data = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.max_bounces = 6
    scene.cycles.transparent_max_bounces = 16  # two cabinet panes and a glass shelf between camera and can
    scene.cycles.film_transparent_glass = True
    try:
        scene.cycles.denoising_use_gpu = True
    except AttributeError:
        pass
    kit = Kit(args, random.Random(args.seed))
    ground = bpy.data.objects.new("ground", box_mesh(6, 6, 0.001))
    ground.location = (0, 0, -0.001)
    ground.is_shadow_catcher = True
    scene.collection.objects.link(ground)

    built = Built()
    t_start = time.time()
    for k in range(args.first, args.first + args.count):
        rng = random.Random(args.seed * 1_000_003 + k)
        t0 = time.time()
        kit.jitter_colours(rng, hard=args.hard)
        layouts = HARD_LAYOUTS if args.hard else LAYOUTS
        layout = rng.choices([n for n, _ in layouts], weights=[w for _, w in layouts])[0]
        if layout == "cabinet":
            cans, bounds, top = layout_cabinet(built, kit, rng)
        elif layout == "tray":
            cans, bounds, top = layout_tray(built, kit, rng, hard=args.hard)
        elif layout == "row":
            cans, bounds, top = layout_row(built, kit, rng)
        elif layout == "loose":
            cans, bounds, top = layout_loose(built, kit, rng)
        else:
            cans, bounds, top = layout_tray(built, kit, rng, decoy_only=True)
        scatter_decoys(built, kit, rng, bounds, top)
        lights(built, rng)
        if args.hard and args.sky > 0:
            sky_light(built, rng, args.sky * rng.uniform(0.5, 1.5))
        cam, cam_info = place_camera(built, rng, kit, bounds, top, args.size, low=layout == "row")
        bpy.context.view_layer.update()

        stem = f"s{args.seed}_{k:05d}"
        scene.render.filepath = str(out / f"{stem}.png")
        bpy.ops.render.render(write_still=True)
        render_ids(scene, cans, out / f"{stem}_ids.png", built.not_in_ids)
        meta = dict(size=args.size, classes=kit.names, layout=layout, camera=cam_info, id_step=ID_STEP,
                    id_per_red=ID_PER_RED, cans=[])
        for obj, name in cans:
            lid, bottom, facing = outlines(scene, cam, obj, kit.protos[name][1], args.size)
            meta["cans"].append(dict(cls=kit.names.index(name), name=name, lid_facing=facing, lid=lid, bottom=bottom))
        (out / f"{stem}.json").write_text(json.dumps(meta), encoding="utf-8")
        built.clear()
        print(f"SCENE {stem} {layout} cans={len(cans)} {time.time() - t0:.1f}s", flush=True)
    print(f"DONE {args.count} scenes in {time.time() - t_start:.0f}s -> {out}", flush=True)


if __name__ == "__main__":
    main()
