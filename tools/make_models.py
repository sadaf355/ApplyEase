#!/usr/bin/env python3
"""Builds the three ApplyEase 3D models (public/models/*.glb) with only the Python standard library.

    python3 tools/make_models.py

The shapes are simple on purpose: smooth primitives in the brand colours, a few KB each, so they load fast and
render the same everywhere. To use hand-modelled assets instead, export GLB from Blender over these files, keeping
the model roughly one unit wide (the scene scales it by 2.2).
"""
import json
import math
import struct
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "public" / "models"


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def color(hex_code: str) -> list[float]:
    h = hex_code.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return [srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b), 1.0]


def rotation(rx: float, ry: float, rz: float):
    """Rotation matrix R = Rz * Ry * Rx, angles in degrees."""
    rx, ry, rz = (math.radians(a) for a in (rx, ry, rz))
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    return (
        (cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
        (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
        (-sy, cy * sx, cy * cx),
    )


def apply(m, v):
    return (
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    )


class Group:
    """All triangles that share one material."""

    def __init__(self, name: str, hex_code: str, metallic: float = 0.1, roughness: float = 0.45):
        self.name, self.color, self.metallic, self.roughness = name, color(hex_code), metallic, roughness
        self.positions: list = []
        self.normals: list = []
        self.indices: list = []

    def add(self, shape, rot=(0, 0, 0), pos=(0, 0, 0)):
        verts, norms, tris = shape
        m = rotation(*rot)
        base = len(self.positions)
        for v, n in zip(verts, norms):
            p = apply(m, v)
            self.positions.append((p[0] + pos[0], p[1] + pos[1], p[2] + pos[2]))
            self.normals.append(apply(m, n))
        for a, b, c in tris:
            a, b, c = a + base, b + base, c + base
            # Make every triangle wind counter-clockwise as seen from outside, whatever order the shape listed it in.
            pa, pb, pc = self.positions[a], self.positions[b], self.positions[c]
            u = (pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2])
            w = (pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2])
            cross = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            avg = [sum(self.normals[i][k] for i in (a, b, c)) for k in range(3)]
            if cross[0] * avg[0] + cross[1] * avg[1] + cross[2] * avg[2] < 0:
                b, c = c, b
            self.indices.extend((a, b, c))


def grid_indices(rows: int, cols: int):
    """Triangles for a (rows+1) x (cols+1) grid of vertices."""
    tris = []
    for i in range(rows):
        for j in range(cols):
            a = i * (cols + 1) + j
            b = a + cols + 1
            tris.append((a, b, a + 1))
            tris.append((a + 1, b, b + 1))
    return tris


def sphere(radius: float, lat: int = 16, lon: int = 24):
    verts, norms = [], []
    for i in range(lat + 1):
        theta = math.pi * i / lat
        for j in range(lon + 1):
            phi = 2 * math.pi * j / lon
            n = (math.sin(theta) * math.cos(phi), math.cos(theta), math.sin(theta) * math.sin(phi))
            verts.append((radius * n[0], radius * n[1], radius * n[2]))
            norms.append(n)
    return verts, norms, grid_indices(lat, lon)


def torus(major: float, minor: float, segments: int = 44, sides: int = 14):
    """A ring lying in the XY plane (axis along Z)."""
    verts, norms = [], []
    for i in range(segments + 1):
        u = 2 * math.pi * i / segments
        for j in range(sides + 1):
            v = 2 * math.pi * j / sides
            n = (math.cos(v) * math.cos(u), math.cos(v) * math.sin(u), math.sin(v))
            verts.append(((major + minor * math.cos(v)) * math.cos(u), (major + minor * math.cos(v)) * math.sin(u), minor * math.sin(v)))
            norms.append(n)
    return verts, norms, grid_indices(segments, sides)


def box(sx: float, sy: float, sz: float):
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    faces = [
        ((1, 0, 0), [(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)]),
        ((-1, 0, 0), [(-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz), (-hx, -hy, -hz)]),
        ((0, 1, 0), [(-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz)]),
        ((0, -1, 0), [(-hx, -hy, hz), (-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz)]),
        ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
        ((0, 0, -1), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)]),
    ]
    verts, norms, tris = [], [], []
    for normal, corners in faces:
        k = len(verts)
        verts.extend(corners)
        norms.extend([normal] * 4)
        tris.extend([(k, k + 1, k + 2), (k, k + 2, k + 3)])
    return verts, norms, tris


def cylinder(radius: float, height: float, segments: int = 32):
    """Axis along Z, centred on the origin."""
    verts, norms, tris = [], [], []
    h = height / 2
    for i in range(segments + 1):
        a = 2 * math.pi * i / segments
        n = (math.cos(a), math.sin(a), 0.0)
        verts.append((radius * n[0], radius * n[1], -h))
        verts.append((radius * n[0], radius * n[1], h))
        norms.extend([n, n])
    for i in range(segments):
        a = 2 * i
        tris.extend([(a, a + 2, a + 1), (a + 1, a + 2, a + 3)])
    for z, nz in ((h, 1.0), (-h, -1.0)):
        center = len(verts)
        verts.append((0.0, 0.0, z))
        norms.append((0.0, 0.0, nz))
        for i in range(segments + 1):
            a = 2 * math.pi * i / segments
            verts.append((radius * math.cos(a), radius * math.sin(a), z))
            norms.append((0.0, 0.0, nz))
        for i in range(segments):
            tris.append((center, center + 1 + i, center + 2 + i))
    return verts, norms, tris


def build_glb(name: str, groups: list[Group]) -> bytes:
    chunks, views, accessors, primitives, materials = [], [], [], [], []
    offset = 0

    def view(data: bytes, target: int) -> int:
        nonlocal offset
        pad = (-len(data)) % 4
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data), "target": target})
        chunks.append(data + b"\0" * pad)
        offset += len(data) + pad
        return len(views) - 1

    for index, g in enumerate(groups):
        n = len(g.positions)
        wide = n > 65535
        pos = b"".join(struct.pack("<3f", *p) for p in g.positions)
        nor = b"".join(struct.pack("<3f", *v) for v in g.normals)
        idx = struct.pack(f"<{len(g.indices)}{'I' if wide else 'H'}", *g.indices)
        base = len(accessors)
        accessors.append({
            "bufferView": view(pos, 34962), "componentType": 5126, "count": n, "type": "VEC3",
            "min": [min(p[k] for p in g.positions) for k in range(3)],
            "max": [max(p[k] for p in g.positions) for k in range(3)],
        })
        accessors.append({"bufferView": view(nor, 34962), "componentType": 5126, "count": n, "type": "VEC3"})
        accessors.append({"bufferView": view(idx, 34963), "componentType": 5125 if wide else 5123, "count": len(g.indices), "type": "SCALAR"})
        primitives.append({"attributes": {"POSITION": base, "NORMAL": base + 1}, "indices": base + 2, "material": index, "mode": 4})
        materials.append({"name": g.name, "pbrMetallicRoughness": {"baseColorFactor": g.color, "metallicFactor": g.metallic, "roughnessFactor": g.roughness}})

    gltf = {
        "asset": {"version": "2.0", "generator": "ApplyEase tools/make_models.py"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "mesh": 0}],
        "meshes": [{"name": name, "primitives": primitives}], "materials": materials,
        "buffers": [{"byteLength": offset}], "bufferViews": views, "accessors": accessors,
    }
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode()
    json_bytes += b" " * ((-len(json_bytes)) % 4)
    bin_bytes = b"".join(chunks)
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    return (
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
        + struct.pack("<I4s", len(bin_bytes), b"BIN\0") + bin_bytes
    )


GREEN, GREEN2, ORANGE, PURPLE, CREAM, SUCCESS = "#244238", "#3b6657", "#ed9639", "#6559d6", "#fff0dd", "#218064"


def hero() -> bytes:
    """Person + AI + accessibility: a core held between two interlocking rings, with a small orbiting marker."""
    core = Group("core", PURPLE, 0.2, 0.35)
    core.add(sphere(0.20))
    ring_a = Group("ring-green", GREEN, 0.25, 0.4)
    ring_a.add(torus(0.40, 0.045), rot=(70, 0, 0))
    ring_b = Group("ring-orange", ORANGE, 0.2, 0.4)
    ring_b.add(torus(0.40, 0.045), rot=(-70, 0, 35))
    marker = Group("marker", CREAM, 0.0, 0.5)
    marker.add(sphere(0.065), pos=(0.40, 0.0, 0.0))
    return build_glb("applyease-hero", [core, ring_a, ring_b, marker])


def progress() -> bytes:
    """Five connected steps climbing to the finish, the last one highlighted."""
    nodes = Group("steps", GREEN, 0.2, 0.4)
    finish = Group("finish", ORANGE, 0.2, 0.35)
    links = Group("links", GREEN2, 0.1, 0.5)
    points = [(-0.40 + 0.20 * i, -0.24 + 0.12 * i, 0.0) for i in range(5)]
    for i, p in enumerate(points[:-1]):
        nodes.add(sphere(0.075), pos=p)
    finish.add(sphere(0.10), pos=points[-1])
    for a, b in zip(points, points[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        links.add(cylinder(0.022, length, 24), rot=(0, 90, math.degrees(math.atan2(dy, dx))), pos=((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.0))
    return build_glb("applyease-progress", [nodes, finish, links])


def success() -> bytes:
    """A round badge with a check mark standing proud of it."""
    disc = Group("badge", SUCCESS, 0.15, 0.4)
    disc.add(cylinder(0.42, 0.07, 56))
    mark = Group("check", "#ffffff", 0.0, 0.4)
    segments = [((-0.20, -0.02), (-0.06, -0.16)), ((-0.06, -0.16), (0.22, 0.14))]
    for a, b in segments:
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy) + 0.07
        mark.add(box(length, 0.07, 0.05), rot=(0, 0, math.degrees(math.atan2(dy, dx))), pos=((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.06))
    mark.add(sphere(0.035), pos=(-0.06, -0.16, 0.06))
    return build_glb("applyease-success", [disc, mark])


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for filename, make in (("applyease-hero.glb", hero), ("applyease-progress.glb", progress), ("applyease-success.glb", success)):
        data = make()
        (OUT / filename).write_bytes(data)
        print(f"{filename}: {len(data):,} bytes")
