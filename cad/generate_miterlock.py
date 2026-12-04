#!/usr/bin/env python3
"""MiterLock 45/90 parametric STL generator.

Units are millimeters. The generator uses manifold3d for robust boolean
geometry and writes binary STL files, a 3MF zero-support build plate,
and dimensions.json.
"""

import json
import math
import struct
import zipfile
from collections import Counter
from pathlib import Path

try:
    import numpy as np
    from manifold3d import CrossSection, FillRule, Manifold, Mesh, OpType, triangulate
except ImportError as exc:
    raise SystemExit("MiterLock generation requires the numpy and manifold3d Python packages") from exc

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CAD_DIR = PROJECT_ROOT / "cad"

# Body plan dimensions. The body is an L-shaped corner square in plan and
# prints flat on z = 0.
BODY_LENGTH = 180.0
ARM_WIDTH = 72.0
BODY_HEIGHT = 20.0
OUTER_MITER_FLAT = 28.0
ANGLE_COUNT = 96
CUTTER_EXTENSION = 0.05

# Workpiece channels. The fixed reference faces are y = 20 on the horizontal
# arm and x = 52 on the vertical arm. The channel is 30 mm wide, so the open
# gap after seating 12 to 25 mm stock is 18 to 5 mm.
CHANNEL_WIDTH = 30.0
H_CHANNEL_X0 = 20.0
H_CHANNEL_Y0 = 20.0
H_CHANNEL_Y1 = H_CHANNEL_Y0 + CHANNEL_WIDTH
V_CHANNEL_X0 = 22.0
V_CHANNEL_X1 = V_CHANNEL_X0 + CHANNEL_WIDTH
V_CHANNEL_Y0 = 20.0
FIXED_CORNER_X = V_CHANNEL_X1
FIXED_CORNER_Y = H_CHANNEL_Y0
RELIEF_RADIUS = 8.0
STOCK_MIN_MM = 12.0
STOCK_MAX_MM = 25.0

# Side-opening single-sided dovetail track. The cavity is open through the
# bed plane, so neither the body nor the wedge needs a floating internal floor.
# The upper roof is made only from steep or 45 degree faces for zero-support
# printing.
TRACK_START = 60.0
TRACK_FUNCTIONAL_END = 180.0
# The workpiece channels are open through the same outer end planes as the
# dovetail tracks. A solid full-height end bridge makes the documented
# thin-end-first wedge insertion impossible, so raised lintels reconnect the
# channel sides above the wedge path instead.
CHANNEL_OPEN_END = TRACK_FUNCTIONAL_END
TRACK_END_CUT = TRACK_FUNCTIONAL_END + CUTTER_EXTENSION

# Raised corrugated end lintels reconnect the two sides of each open channel
# without blocking the 16 mm tall wedge nose. Their zigzag soffits are made of
# exact 45 degree faces, so they add no horizontal downward print surface.
END_LINTEL_START = 173.0
END_LINTEL_CLEAR_Z = 16.25
END_LINTEL_PEAK_Z = 18.25
END_LINTEL_TOP_Z = 22.0
END_LINTEL_HALF_WAVE = 2.0
END_LINTEL_SIDE_OVERLAP = 1.0

TRACK_DEPTH = 8.0
TRACK_BACK_HEIGHT = 8.0
TRACK_APEX_DEPTH = 3.0
TRACK_APEX_HEIGHT = 13.0
TRACK_MOUTH_HEIGHT = 5.0
TRACK_CLEARANCE = 0.25

# The male track polygon is the female roof and back wall offset inward by
# 0.25 mm. Its bottom remains on z = 0 because the track is bed-open and the
# workbench is the lower bearing plane.
FEMALE_TRACK_PROFILE = [
    (0.0, 0.0),
    (TRACK_DEPTH, 0.0),
    (TRACK_DEPTH, TRACK_BACK_HEIGHT),
    (TRACK_APEX_DEPTH, TRACK_APEX_HEIGHT),
    (0.0, TRACK_MOUTH_HEIGHT),
]
MALE_TRACK_PROFILE = [
    (0.0, 0.0),
    (0.25, 4.954666),
    (3.097758, 12.548688),
    (7.75, 7.896447),
    (7.75, 0.0),
]

# Wedge nose. The protrusion range exactly matches the empty channel gap for
# 12 to 25 mm stock: 30 - 25 = 5 mm and 30 - 12 = 18 mm.
WEDGE_LENGTH = 100.0
WEDGE_TAPER_LENGTH = 90.0
WEDGE_NOSE_MIN_PROTRUSION = 5.0
WEDGE_NOSE_MAX_PROTRUSION = 18.0
WEDGE_NOSE_HEIGHT = 16.0
# Unified throat through the open track mouth. The 1.2 mm top ledge avoids the
# sub-millimeter union step produced by the earlier separate connector prism.
WEDGE_THROAT_TOP_Z = 4.5
WEDGE_THROAT_LEDGE = 1.2
WEDGE_PRINT_GAP = 4.0

# Nominal assembly positions used only for CAD interference validation.
ASSEMBLY_HORIZ_X0 = 70.0
ASSEMBLY_VERT_Y0 = 70.0

# Zero-support build plate layout on a conservative 220 x 220 mm bed.
PLATE_FILE_NAME = "miterlock_zero_support_plate.3mf"
PLATE_BED_SIZE = 220.0
IDENTITY_ROTATION = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
)
PLATE_LAYOUT = (
    {
        "mesh": "body",
        "stl": "miterlock_square_body.stl",
        "object_name": "square body flat on bottom face",
        "rotation": IDENTITY_ROTATION,
        "target_min": (8.0, 8.0, 0.0),
    },
    {
        "mesh": "wedge",
        "stl": "miterlock_wedge_x2.stl",
        "object_name": "wedge copy one flat on bottom face",
        "rotation": IDENTITY_ROTATION,
        "target_min": (8.0, 192.0, 0.0),
    },
    {
        "mesh": "wedge",
        "stl": "miterlock_wedge_x2.stl",
        "object_name": "wedge copy two flat on bottom face",
        "rotation": IDENTITY_ROTATION,
        "target_min": (112.0, 192.0, 0.0),
    },
)


def close_loop(points):
    out = [tuple(float(v) for v in point) for point in points]
    if out[0] != out[-1]:
        out.append(out[0])
    return out


def signed_area(points):
    loop = close_loop(points)
    total = 0.0
    for index in range(len(loop) - 1):
        x0, y0 = loop[index]
        x1, y1 = loop[index + 1]
        total += x0 * y1 - x1 * y0
    return total / 2.0


def positive_loop(points):
    loop = close_loop(points)
    if signed_area(loop) < 0.0:
        loop = list(reversed(loop))
        loop = close_loop(loop)
    return loop


def cross_section(points, label):
    section = CrossSection([positive_loop(points)], FillRule.Positive)
    if section.is_empty() or section.area() <= 0.0:
        raise RuntimeError(label + " cross-section is empty")
    return section


def check_solid(solid, label):
    if solid.is_empty():
        raise RuntimeError(label + " is empty")
    if str(solid.status()) != "Error.NoError":
        raise RuntimeError(label + " failed with " + str(solid.status()))
    if solid.volume() <= 0.0:
        raise RuntimeError(label + " has non-positive volume")
    return solid


def add_all(parts, label):
    solids = [part for part in parts if part is not None and not part.is_empty()]
    if not solids:
        raise RuntimeError(label + " has no input solids")
    return check_solid(Manifold.batch_boolean(solids, OpType.Add), label)


def subtract_all(base, cutters, label):
    solids = [base] + [part for part in cutters if part is not None and not part.is_empty()]
    return check_solid(Manifold.batch_boolean(solids, OpType.Subtract), label)


def box_at(size, lower):
    return Manifold.cube(tuple(float(v) for v in size), False).translate(tuple(float(v) for v in lower))


def extrude_yz(points, x0, x1, label):
    """Extrude a positive (y,z) section along +x."""
    section = cross_section(points, label)
    matrix = np.array(
        (
            (0.0, 0.0, 1.0, x0),
            (1.0, 0.0, 0.0, 0.0),
            (0.0, 1.0, 0.0, 0.0),
        ),
        dtype=float,
    )
    solid = Manifold.extrude(section, x1 - x0).transform(matrix)
    return check_solid(solid, label)


def extrude_xz(points, y0, y1, label):
    """Extrude a positive (x,z) section along +y without mirroring winding."""
    section = cross_section(points, label)
    height = y1 - y0
    matrix = np.array(
        (
            (1.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, -1.0, y1),
            (0.0, 1.0, 0.0, 0.0),
        ),
        dtype=float,
    )
    solid = Manifold.extrude(section, height).transform(matrix)
    return check_solid(solid, label)


def extrude_xy(points, z0, z1, label):
    section = cross_section(points, label)
    solid = Manifold.extrude(section, z1 - z0).translate((0.0, 0.0, z0))
    return check_solid(solid, label)


def transform_solid(solid, matrix):
    return check_solid(solid.transform(np.asarray(matrix, dtype=float)), "transformed solid")


def footprint_points():
    return [
        (OUTER_MITER_FLAT, 0.0),
        (BODY_LENGTH, 0.0),
        (BODY_LENGTH, ARM_WIDTH),
        (ARM_WIDTH, ARM_WIDTH),
        (ARM_WIDTH, BODY_LENGTH),
        (0.0, BODY_LENGTH),
        (0.0, OUTER_MITER_FLAT),
    ]


def build_base_body():
    return extrude_xy(footprint_points(), 0.0, BODY_HEIGHT, "L-shaped corner square body")


def channel_cutters():
    height = BODY_HEIGHT + 2.0 * CUTTER_EXTENSION
    z0 = -CUTTER_EXTENSION
    horizontal = box_at(
        (CHANNEL_OPEN_END - H_CHANNEL_X0, CHANNEL_WIDTH, height),
        (H_CHANNEL_X0, H_CHANNEL_Y0, z0),
    )
    vertical = box_at(
        (CHANNEL_WIDTH, CHANNEL_OPEN_END - V_CHANNEL_Y0, height),
        (V_CHANNEL_X0, V_CHANNEL_Y0, z0),
    )
    return add_all([horizontal, vertical], "L-shaped workpiece channel cutter")


def relief_cutter():
    height = BODY_HEIGHT + 2.0 * CUTTER_EXTENSION
    cutter = Manifold.cylinder(height, RELIEF_RADIUS, RELIEF_RADIUS, ANGLE_COUNT, False)
    return cutter.translate((FIXED_CORNER_X, FIXED_CORNER_Y, -CUTTER_EXTENSION))


def female_track_points_horizontal():
    return [(H_CHANNEL_Y1 + q, z) for q, z in FEMALE_TRACK_PROFILE]


def female_track_points_vertical():
    return [(V_CHANNEL_X0 - q, z) for q, z in FEMALE_TRACK_PROFILE]


def horizontal_track_cutter():
    main = extrude_yz(
        female_track_points_horizontal(),
        TRACK_START,
        TRACK_END_CUT,
        "horizontal dovetail wedge track cutter",
    )
    connector = box_at(
        (CHANNEL_OPEN_END - TRACK_START, CUTTER_EXTENSION, TRACK_MOUTH_HEIGHT),
        (TRACK_START, H_CHANNEL_Y1 - CUTTER_EXTENSION, 0.0),
    )
    return add_all([main, connector], "horizontal dovetail track cutter with mouth connector")


def vertical_track_cutter():
    main = extrude_xz(
        female_track_points_vertical(),
        TRACK_START,
        TRACK_END_CUT,
        "vertical dovetail wedge track cutter",
    )
    connector = box_at(
        (CUTTER_EXTENSION, CHANNEL_OPEN_END - TRACK_START, TRACK_MOUTH_HEIGHT),
        (V_CHANNEL_X0, TRACK_START, 0.0),
    )
    return add_all([main, connector], "vertical dovetail track cutter with mouth connector")


def corrugated_lintel_profile(across0, across1):
    """Positive across/z profile with a 45 degree zigzag lower soffit."""
    bottom = []
    position = float(across0)
    z = END_LINTEL_CLEAR_Z
    direction = 1.0
    bottom.append((position, z))
    while position < across1 - 1.0e-9:
        step = min(END_LINTEL_HALF_WAVE, across1 - position)
        position += step
        z += direction * step
        bottom.append((position, z))
        direction *= -1.0
    profile = bottom + [(float(across1), END_LINTEL_TOP_Z), (float(across0), END_LINTEL_TOP_Z)]
    if abs(END_LINTEL_PEAK_Z - max(point[1] for point in bottom)) > 1.0e-6:
        raise RuntimeError("corrugated lintel peak height mismatch")
    return profile


def horizontal_end_lintel():
    across0 = H_CHANNEL_Y0 - END_LINTEL_SIDE_OVERLAP
    across1 = H_CHANNEL_Y1 + END_LINTEL_SIDE_OVERLAP
    return extrude_yz(
        corrugated_lintel_profile(across0, across1),
        END_LINTEL_START,
        TRACK_FUNCTIONAL_END,
        "horizontal raised corrugated end lintel",
    )


def vertical_end_lintel():
    across0 = V_CHANNEL_X0 - END_LINTEL_SIDE_OVERLAP
    across1 = V_CHANNEL_X1 + END_LINTEL_SIDE_OVERLAP
    return extrude_xz(
        corrugated_lintel_profile(across0, across1),
        END_LINTEL_START,
        TRACK_FUNCTIONAL_END,
        "vertical raised corrugated end lintel",
    )


def build_square_body():
    cutters = [
        channel_cutters(),
        relief_cutter(),
        horizontal_track_cutter(),
        vertical_track_cutter(),
    ]
    open_body = subtract_all(build_base_body(), cutters, "MiterLock open-channel body")
    return add_all(
        [open_body, horizontal_end_lintel(), vertical_end_lintel()],
        "MiterLock square body with raised open-end lintels",
    )


def wedge_base_profile():
    return [(float(q), float(z)) for q, z in MALE_TRACK_PROFILE]


def wedge_nose_points(max_q):
    return [
        (0.0, max_q),
        (WEDGE_LENGTH, max_q),
        (WEDGE_LENGTH, -WEDGE_NOSE_MAX_PROTRUSION),
        (WEDGE_TAPER_LENGTH, -WEDGE_NOSE_MAX_PROTRUSION),
        (0.0, -WEDGE_NOSE_MIN_PROTRUSION),
    ]


def wedge_nose_protrusion_at_x(x):
    if x <= 0.0:
        return WEDGE_NOSE_MIN_PROTRUSION
    if x >= WEDGE_TAPER_LENGTH:
        return WEDGE_NOSE_MAX_PROTRUSION
    return WEDGE_NOSE_MIN_PROTRUSION + (WEDGE_NOSE_MAX_PROTRUSION - WEDGE_NOSE_MIN_PROTRUSION) * (
        x / WEDGE_TAPER_LENGTH
    )


def unified_wedge_section(protrusion):
    """Return the simple (q,z) cross-section of the one-piece wedge.

    The section deliberately fills the open mouth below the throat so the nose
    and dovetail are one continuous solid. Above the throat the positive-q
    boundary follows the retained dovetail envelope while the negative-q nose
    continues upward in the open workpiece channel.
    """
    nose_q = -float(protrusion)
    apex_q, apex_z = MALE_TRACK_PROFILE[2]
    back_top_q, back_top_z = MALE_TRACK_PROFILE[3]
    return [
        (nose_q, 0.0),
        (back_top_q, 0.0),
        (back_top_q, back_top_z),
        (apex_q, apex_z),
        (WEDGE_THROAT_LEDGE, WEDGE_THROAT_TOP_Z),
        (0.0, WEDGE_THROAT_TOP_Z),
        (0.0, WEDGE_NOSE_HEIGHT),
        (nose_q, WEDGE_NOSE_HEIGHT),
    ]


def build_single_wedge():
    """Build the wedge as one lofted manifold instead of a union of blocks.

    Boolean union of the old rectangular connector and the sloped dovetail left
    0.05 to 0.25 mm artifact edges. Lofting the complete cross-section removes
    those artifacts by construction while preserving the same printed envelope.
    """
    x_stations = (0.0, WEDGE_TAPER_LENGTH, WEDGE_LENGTH)
    rings = []
    vertices = []
    for x in x_stations:
        section = unified_wedge_section(wedge_nose_protrusion_at_x(x))
        ring = []
        for q, z in section:
            ring.append(len(vertices))
            vertices.append((float(x), float(q), float(z)))
        rings.append(ring)

    vertex_count = len(rings[0])
    triangles = []
    for ring_index in range(len(rings) - 1):
        for index in range(vertex_count):
            a = rings[ring_index][index]
            b = rings[ring_index][(index + 1) % vertex_count]
            c = rings[ring_index + 1][(index + 1) % vertex_count]
            d = rings[ring_index + 1][index]
            triangles.extend(((a, b, c), (a, c, d)))

    first_section = unified_wedge_section(wedge_nose_protrusion_at_x(x_stations[0]))
    for tri in triangulate([first_section], allow_convex=False):
        triangles.append(tuple(rings[0][int(index)] for index in reversed(tri)))
    last_section = unified_wedge_section(wedge_nose_protrusion_at_x(x_stations[-1]))
    for tri in triangulate([last_section], allow_convex=False):
        triangles.append(tuple(rings[-1][int(index)] for index in tri))

    vertex_array = np.asarray(vertices, dtype=np.float32)
    triangle_array = np.asarray(triangles, dtype=np.uint32)
    signed_volume_times_six = 0.0
    for face in triangle_array:
        a, b, c = (vertex_array[int(index)] for index in face)
        signed_volume_times_six += float(np.dot(a, np.cross(b, c)))
    if signed_volume_times_six < 0.0:
        triangle_array = triangle_array[:, ::-1]

    solid = Manifold(Mesh(vert_properties=vertex_array, tri_verts=triangle_array))
    return check_solid(solid, "single unified wedge clamp")


def wedge_print_offsets():
    y0 = WEDGE_NOSE_MAX_PROTRUSION
    second_x = WEDGE_LENGTH + WEDGE_PRINT_GAP
    return [
        (0.0, y0, 0.0),
        (second_x, y0, 0.0),
    ]


def build_wedge_x2():
    wedge = build_single_wedge()
    copies = [transform_solid(wedge, translation_matrix(offset)) for offset in wedge_print_offsets()]
    return add_all(copies, "two-print-copy wedge file")


def translation_matrix(offset):
    ox, oy, oz = offset
    return (
        (1.0, 0.0, 0.0, ox),
        (0.0, 1.0, 0.0, oy),
        (0.0, 0.0, 1.0, oz),
    )


def horizontal_wedge_assembly_matrix():
    return translation_matrix((ASSEMBLY_HORIZ_X0, H_CHANNEL_Y1, 0.0))


def vertical_wedge_assembly_matrix():
    return (
        (0.0, -1.0, 0.0, V_CHANNEL_X0),
        (1.0, 0.0, 0.0, ASSEMBLY_VERT_Y0),
        (0.0, 0.0, 1.0, 0.0),
    )


def mesh_arrays(solid, label):
    solid = check_solid(solid, label)
    mesh = solid.to_mesh()
    vertices = np.asarray(mesh.vert_properties, dtype=np.float32)[:, :3]
    faces = np.asarray(mesh.tri_verts, dtype=np.uint32)
    if vertices.ndim != 2 or vertices.shape[1] != 3 or len(vertices) == 0:
        raise RuntimeError(label + " produced invalid vertices")
    if faces.ndim != 2 or faces.shape[1] != 3 or len(faces) == 0:
        raise RuntimeError(label + " produced invalid triangles")
    return vertices, faces


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def length(v):
    return math.sqrt(dot(v, v))


def tri_normal(a, b, c):
    n = cross(sub(b, a), sub(c, a))
    size = length(n)
    if size == 0.0:
        raise ValueError("degenerate triangle has no normal")
    return (n[0] / size, n[1] / size, n[2] / size)


def vertex_key(vertex):
    return tuple(round(float(value), 6) for value in vertex)


def validate_indexed_mesh(name, vertices, faces):
    triangles = []
    for face in faces:
        tri = tuple(tuple(float(v) for v in vertices[int(index)]) for index in face)
        n = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0]))
        if dot(n, n) < 1.0e-12:
            raise ValueError("degenerate triangle in " + name)
        triangles.append(tri)

    undirected = Counter()
    oriented = Counter()
    signed_volume_times_six = 0.0
    surface_area = 0.0
    for a, b, c in triangles:
        signed_volume_times_six += dot(a, cross(b, c))
        surface_area += 0.5 * length(cross(sub(b, a), sub(c, a)))
        for index in range(3):
            p = (a, b, c)[index]
            q = (a, b, c)[(index + 1) % 3]
            ka = vertex_key(p)
            kb = vertex_key(q)
            undirected[tuple(sorted((ka, kb)))] += 1
            oriented[(ka, kb)] += 1

    bad_edges = [edge for edge, count in undirected.items() if count != 2]
    bad_winding = []
    for (a, b), count in oriented.items():
        if oriented.get((b, a), 0) != count:
            bad_winding.append((a, b, count, oriented.get((b, a), 0)))
    if bad_edges or bad_winding:
        raise ValueError(
            name
            + " is not watertight: "
            + str(len(bad_edges))
            + " bad edge counts, "
            + str(len(bad_winding))
            + " winding mismatches"
        )
    signed_volume = signed_volume_times_six / 6.0
    if signed_volume <= 0.0:
        raise ValueError(name + " has non-positive signed volume " + str(signed_volume))
    return {
        "triangles": len(triangles),
        "volume_mm3": round(signed_volume, 3),
        "surface_area_mm2": round(surface_area, 3),
    }


def connected_shell_count(faces):
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        if parent[x] != x:
            parent[x] = find(parent[x])
        return parent[x]

    def union(a, b):
        ra = find(a)
        rb = find(b)
        if ra != rb:
            parent[rb] = ra

    for face in faces:
        for index in range(3):
            union(int(face[index]), int(face[(index + 1) % 3]))
    roots = {find(int(index)) for face in faces for index in face}
    return len(roots)


def write_binary_stl(name, vertices, faces, path):
    header_text = ("MiterLock45-90 " + name + " - parametric millimeter CAD").encode("ascii")
    header = header_text[:80].ljust(80, b" ")
    with open(path, "wb") as fh:
        fh.write(struct.pack("<80sI", header, int(len(faces))))
        for face in faces:
            tri = [tuple(float(v) for v in vertices[int(index)]) for index in face]
            normal = tri_normal(tri[0], tri[1], tri[2])
            values = normal + tri[0] + tri[1] + tri[2]
            fh.write(struct.pack("<12fH", *values, 0))


def exported_mesh(solid, label):
    vertices, faces = mesh_arrays(solid, label)
    stats = validate_indexed_mesh(label, vertices, faces)
    stats["connected_shells"] = connected_shell_count(faces)
    return vertices, faces, stats


def xml_escape(value):
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def format_3mf_number(value):
    text = ("%.6f" % float(value)).rstrip("0").rstrip(".")
    if text in ("", "-0"):
        return "0"
    return text


def bounds_for_vertices(vertices):
    minimum = np.min(vertices, axis=0)
    maximum = np.max(vertices, axis=0)
    return [tuple(float(v) for v in minimum), tuple(float(v) for v in maximum)]


def transform_for_plate(vertices, rotation, target_min):
    matrix = np.asarray(rotation, dtype=float)
    source = np.asarray(vertices, dtype=float)
    rotated = np.empty_like(source, dtype=float)
    for axis in range(3):
        rotated[:, axis] = (
            source[:, 0] * matrix[axis, 0]
            + source[:, 1] * matrix[axis, 1]
            + source[:, 2] * matrix[axis, 2]
        )
    minimum = np.min(rotated, axis=0)
    offset = np.asarray(target_min, dtype=float) - minimum
    return rotated + offset


def build_plate_objects(meshes):
    objects = []
    for object_id, spec in enumerate(PLATE_LAYOUT, 1):
        source_vertices, faces = meshes[spec["mesh"]]
        placed = transform_for_plate(source_vertices, spec["rotation"], spec["target_min"])
        validate_indexed_mesh("zero-support plate " + spec["object_name"], placed, faces)
        objects.append(
            {
                "id": object_id,
                "stl": spec["stl"],
                "name": spec["object_name"],
                "vertices": placed,
                "faces": faces,
                "target_min": tuple(float(v) for v in spec["target_min"]),
                "bounds": bounds_for_vertices(placed),
            }
        )

    for item in objects:
        lower, upper = item["bounds"]
        for axis in (0, 1):
            if lower[axis] < -1.0e-6 or upper[axis] > PLATE_BED_SIZE + 1.0e-6:
                raise ValueError(item["name"] + " leaves the 220 mm build plate on axis " + str(axis))
        if abs(lower[2]) > 1.0e-5:
            raise ValueError(item["name"] + " does not sit on z = 0")

    body = objects[0]
    wedge_one = objects[1]
    wedge_two = objects[2]
    if body["bounds"][1][1] >= wedge_one["bounds"][0][1]:
        raise ValueError("body and first wedge copy overlap in plate Y bounds")
    if wedge_one["bounds"][1][0] >= wedge_two["bounds"][0][0]:
        raise ValueError("wedge copies overlap in plate X bounds")
    return objects


def plate_model_xml(objects):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
        '  <metadata name="Title">MiterLock 45/90 zero-support build plate</metadata>',
        '  <metadata name="Description">CAD build plate arrangement only. This file is not evidence of a physical print.</metadata>',
        '  <metadata name="miterlock-bed">220 x 220 mm nominal bed</metadata>',
        '  <metadata name="miterlock-layout">body flat at x 8 y 8; wedge copies flat in the top strip</metadata>',
        '  <resources>',
    ]
    for item in objects:
        lines.append(
            '    <object id="'
            + str(item["id"])
            + '" type="model" name="'
            + xml_escape(item["name"])
            + '">'
        )
        lines.append("      <mesh>")
        lines.append("        <vertices>")
        for vertex in item["vertices"]:
            lines.append(
                '          <vertex x="'
                + format_3mf_number(vertex[0])
                + '" y="'
                + format_3mf_number(vertex[1])
                + '" z="'
                + format_3mf_number(vertex[2])
                + '" />'
            )
        lines.append("        </vertices>")
        lines.append("        <triangles>")
        for face in item["faces"]:
            lines.append(
                '          <triangle v1="'
                + str(int(face[0]))
                + '" v2="'
                + str(int(face[1]))
                + '" v3="'
                + str(int(face[2]))
                + '" />'
            )
        lines.append("        </triangles>")
        lines.append("      </mesh>")
        lines.append("    </object>")
    lines.append("  </resources>")
    lines.append("  <build>")
    for item in objects:
        lines.append('    <item objectid="' + str(item["id"]) + '" />')
    lines.append("  </build>")
    lines.append("</model>")
    return "\n".join(lines) + "\n"


def write_zero_support_plate(objects, path):
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />
  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml" />
</Types>
"""
    relationships = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" />
</Relationships>
"""
    payloads = (
        ("[Content_Types].xml", content_types),
        ("_rels/.rels", relationships),
        ("3D/3dmodel.model", plate_model_xml(objects)),
    )
    with zipfile.ZipFile(path, "w") as archive:
        for name, payload in payloads:
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 4, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            archive.writestr(info, payload.encode("utf-8"))


def plate_dimensions_metadata(objects):
    parts = []
    for item in objects:
        lower, upper = item["bounds"]
        parts.append(
            {
                "object_name": item["name"],
                "source_stl": item["stl"],
                "target_minimum_corner": [round(v, 6) for v in item["target_min"]],
                "bbox_min": [round(v, 6) for v in lower],
                "bbox_max": [round(v, 6) for v in upper],
                "triangles": int(len(item["faces"])),
            }
        )
    return {
        "file": PLATE_FILE_NAME,
        "bed_size": [PLATE_BED_SIZE, PLATE_BED_SIZE],
        "arrangement_note": "body and both wedge copies are pre-oriented for flat zero-support printing; CAD arrangement only, not physical print evidence",
        "parts": parts,
    }


def intersection_volume(first, second):
    result = Manifold.batch_boolean([first, second], OpType.Intersect)
    if result.is_empty():
        return 0.0
    return max(0.0, float(result.volume()))


def horizontal_insertion_matrix(position):
    return translation_matrix((position, H_CHANNEL_Y1, 0.0))


def vertical_insertion_matrix(position):
    return (
        (0.0, -1.0, 0.0, V_CHANNEL_X0),
        (1.0, 0.0, 0.0, position),
        (0.0, 0.0, 1.0, 0.0),
    )


def insertion_sweep_audit(body_solid, single_wedge_solid, step_mm=0.25):
    """Boolean-sweep both wedges along the documented rigid insertion stroke."""
    start = TRACK_FUNCTIONAL_END
    finish = ASSEMBLY_HORIZ_X0
    steps = int(round((start - finish) / step_mm))
    horizontal = []
    vertical = []
    max_h = 0.0
    max_v = 0.0
    for index in range(steps + 1):
        position = start - step_mm * index
        if index == steps:
            position = finish
        h_wedge = transform_solid(single_wedge_solid, horizontal_insertion_matrix(position))
        v_wedge = transform_solid(single_wedge_solid, vertical_insertion_matrix(position))
        h_overlap = round(intersection_volume(body_solid, h_wedge), 9)
        v_overlap = round(intersection_volume(body_solid, v_wedge), 9)
        horizontal.append({"position_mm": round(position, 6), "body_intersection_mm3": h_overlap})
        vertical.append({"position_mm": round(position, 6), "body_intersection_mm3": v_overlap})
        max_h = max(max_h, h_overlap)
        max_v = max(max_v, v_overlap)
    if max_h > 0.0 or max_v > 0.0:
        raise RuntimeError(
            "wedge insertion sweep collision: horizontal max "
            + str(max_h)
            + " mm3, vertical max "
            + str(max_v)
            + " mm3"
        )
    return {
        "path": "thin end first from the open outer end at 180 mm to the nominal assembled position at 70 mm",
        "step_mm": step_mm,
        "positions_per_arm": steps + 1,
        "start_mm": start,
        "finish_mm": finish,
        "horizontal_max_intersection_mm3": max_h,
        "vertical_max_intersection_mm3": max_v,
        "result": "0.0 mm3 body-to-wedge overlap at every swept insertion position for both arms",
        "endpoint_samples": {
            "horizontal": [horizontal[0], horizontal[-1]],
            "vertical": [vertical[0], vertical[-1]],
        },
    }


def workpiece_contact_probe_metadata():
    probes = []
    for thickness in (STOCK_MIN_MM, 18.0, STOCK_MAX_MM):
        required_protrusion = CHANNEL_WIDTH - thickness
        if required_protrusion < WEDGE_NOSE_MIN_PROTRUSION or required_protrusion > WEDGE_NOSE_MAX_PROTRUSION:
            raise RuntimeError("stock thickness outside wedge nose contact range")
        station = WEDGE_TAPER_LENGTH * (required_protrusion - WEDGE_NOSE_MIN_PROTRUSION) / (
            WEDGE_NOSE_MAX_PROTRUSION - WEDGE_NOSE_MIN_PROTRUSION
        )
        probes.append(
            {
                "stock_thickness_mm": thickness,
                "open_channel_gap_mm": required_protrusion,
                "wedge_contact_protrusion_mm": required_protrusion,
                "taper_station_mm_from_thin_end": round(station, 6),
                "result": "the tapered nose has a real contact plane exactly matching the open channel gap",
            }
        )
    return probes


def solid_bounds(solid):
    vertices, _faces = mesh_arrays(solid, "temporary bounds mesh")
    return bounds_for_vertices(vertices)


def main():
    CAD_DIR.mkdir(parents=True, exist_ok=True)

    body_solid = build_square_body()
    single_wedge_solid = build_single_wedge()
    wedge_x2_solid = build_wedge_x2()

    horizontal_wedge = transform_solid(single_wedge_solid, horizontal_wedge_assembly_matrix())
    vertical_wedge = transform_solid(single_wedge_solid, vertical_wedge_assembly_matrix())
    overlap_h = intersection_volume(body_solid, horizontal_wedge)
    overlap_v = intersection_volume(body_solid, vertical_wedge)
    overlap_ww = intersection_volume(horizontal_wedge, vertical_wedge)
    if max(overlap_h, overlap_v, overlap_ww) > 0.0:
        raise RuntimeError(
            "assembled parts interfere: horizontal "
            + str(overlap_h)
            + " mm3, vertical "
            + str(overlap_v)
            + " mm3, wedge-to-wedge "
            + str(overlap_ww)
            + " mm3"
        )
    insertion_audit = insertion_sweep_audit(body_solid, single_wedge_solid)

    solids = {
        "miterlock_square_body.stl": body_solid,
        "miterlock_wedge_x2.stl": wedge_x2_solid,
    }

    stats = {}
    meshes = {}
    for filename, solid in solids.items():
        vertices, faces, mesh_stats = exported_mesh(solid, filename[:-4])
        meshes[filename] = (vertices, faces)
        stats[filename] = mesh_stats

    single_vertices, single_faces, single_stats = exported_mesh(build_single_wedge(), "single wedge reference")
    plate_meshes = {
        "body": meshes["miterlock_square_body.stl"],
        "wedge": (single_vertices, single_faces),
    }

    for filename, (vertices, faces) in meshes.items():
        write_binary_stl(filename[:-4], vertices, faces, CAD_DIR / filename)

    plate_objects = build_plate_objects(plate_meshes)
    write_zero_support_plate(plate_objects, CAD_DIR / PLATE_FILE_NAME)

    dimensions = {
        "units": "mm",
        "coordinate_system": "origin at the outer body corner before the 45 degree shoulder; x along the horizontal arm, y along the vertical arm, z up",
        "generator": {
            "geometry_kernel": "manifold3d",
            "array_dependency": "numpy",
            "circular_segments": ANGLE_COUNT,
        },
        "body": {
            "overall_plan_size": [BODY_LENGTH, BODY_LENGTH],
            "arm_width": ARM_WIDTH,
            "height": BODY_HEIGHT,
            "maximum_height_with_end_lintels": END_LINTEL_TOP_Z,
            "raised_end_lintels": {
                "count": 2,
                "start_x_or_y": END_LINTEL_START,
                "clearance_soffit_minimum_z": END_LINTEL_CLEAR_Z,
                "soffit_peak_z": END_LINTEL_PEAK_Z,
                "top_z": END_LINTEL_TOP_Z,
                "side_overlap_per_side": END_LINTEL_SIDE_OVERLAP,
                "printability": "the corrugated lower soffit uses only vertical and exact 45 degree faces, so it reconnects each open channel without a horizontal downward surface",
            },
            "outer_miter_shoulder": {
                "flat_length_each_edge": OUTER_MITER_FLAT,
                "shoulder_length": round(OUTER_MITER_FLAT * math.sqrt(2.0), 3),
                "angle_to_outer_reference_edges": 45.0,
                "note": "integral vertical shoulder for checking a mitered end before clamping",
            },
            "inner_reference_faces": {
                "horizontal_arm_fixed_face_y": H_CHANNEL_Y0,
                "vertical_arm_fixed_face_x": FIXED_CORNER_X,
                "captive_alignment_fence": "both alignment fences are integral to the one-piece body, so no loose fence or fastener can detach in use",
            },
            "glue_squeezeout_relief": {
                "type": "open corner circular relief pocket",
                "center": [FIXED_CORNER_X, FIXED_CORNER_Y],
                "radius": RELIEF_RADIUS,
                "note": "relieves the first few millimeters of both fixed reference faces while leaving long straight reference runs",
            },
            "workpiece_channel": {
                "width": CHANNEL_WIDTH,
                "open_length": CHANNEL_OPEN_END - H_CHANNEL_X0,
                "open_end": "each channel and dovetail track opens through the outer end plane at 180 mm, so the documented rigid wedge insertion path is unobstructed",
                "horizontal_bounds_y": [H_CHANNEL_Y0, H_CHANNEL_Y1],
                "vertical_bounds_x": [V_CHANNEL_X0, V_CHANNEL_X1],
                "stock_range": [STOCK_MIN_MM, STOCK_MAX_MM],
                "open_gap_range_after_stock": [
                    round(CHANNEL_WIDTH - STOCK_MAX_MM, 6),
                    round(CHANNEL_WIDTH - STOCK_MIN_MM, 6),
                ],
            },
            "below_z0_rule": "all body vertices are at z = 0 or above; zero material protrudes below z = 0 anywhere, including the workpiece-contact footprint",
        },
        "dovetail_tracks": {
            "count": 2,
            "type": "side-opening single-sided dovetail wedge-clamp track",
            "printability": "bed-open lower boundary plus steep or 45 degree roof faces; no internal horizontal roof and no support cavity floor",
            "functional_length": TRACK_FUNCTIONAL_END - TRACK_START,
            "insertion_end": "outer open end of each arm at x or y 180 mm",
            "female_profile_qz": FEMALE_TRACK_PROFILE,
            "male_profile_qz": MALE_TRACK_PROFILE,
            "mouth_height": TRACK_MOUTH_HEIGHT,
            "maximum_internal_height": TRACK_APEX_HEIGHT,
            "back_height": TRACK_BACK_HEIGHT,
            "depth": TRACK_DEPTH,
            "designed_normal_clearance": TRACK_CLEARANCE,
            "clearance_note": "0.25 mm nominal clearance on the mating roof and back surfaces; the open mouth throat is not a mating roof surface and the bed-open bottom is a bearing plane rather than an enclosed clearance surface",
        },
        "wedges": {
            "count_in_stl": 2,
            "single_wedge_length": WEDGE_LENGTH,
            "taper_length": WEDGE_TAPER_LENGTH,
            "nose_protrusion_range": [WEDGE_NOSE_MIN_PROTRUSION, WEDGE_NOSE_MAX_PROTRUSION],
            "nose_height": WEDGE_NOSE_HEIGHT,
            "clamping_stock_range": [STOCK_MIN_MM, STOCK_MAX_MM],
            "capacity_equation": "channel gap = 30 - stock thickness; wedge nose protrusion spans exactly 5 to 18 mm for 25 to 12 mm stock",
            "construction": "single lofted manifold with a unified mouth throat; no separately unioned rectangular connector and no sub-millimeter union-step artifact",
            "throat_top_z": WEDGE_THROAT_TOP_Z,
            "throat_ledge_width": WEDGE_THROAT_LEDGE,
            "workpiece_contact_probes": workpiece_contact_probe_metadata(),
            "single_wedge_mesh_stats": single_stats,
            "orientation_note": "both printed wedges are identical; one is used flat in the horizontal arm and the second is rotated 90 degrees in plan for the vertical arm",
        },
        "assembly_validation": {
            "horizontal_wedge_start_xy": [ASSEMBLY_HORIZ_X0, H_CHANNEL_Y1],
            "vertical_wedge_start_xy": [V_CHANNEL_X0, ASSEMBLY_VERT_Y0],
            "horizontal_body_intersection_mm3": round(overlap_h, 6),
            "vertical_body_intersection_mm3": round(overlap_v, 6),
            "wedge_to_wedge_intersection_mm3": round(overlap_ww, 6),
            "intersection_method": "manifold3d exact boolean intersection of the generated solids before export",
            "result": "0.0 mm3 overlap for every mating pair in the nominal CAD assembly",
        },
        "insertion_sweep_validation": insertion_audit,
        "tolerances": {
            "wedge_track_clearance": "0.25 mm nominal normal clearance on mating track roof and back surfaces",
            "fdm_fit_note": "the 0.25 mm allowance is a designed sliding clearance before printer variation, not a measured printed fit",
            "recommended_calibration": "print one wedge and track segment first, then measure insertion force, rock, and stock clamping before a full glue-up",
        },
        "print_settings": {
            "materials": ["PETG", "PLA+"],
            "layer_height": "0.2 mm",
            "walls": 5,
            "top_bottom_layers": 7,
            "infill": "30% gyroid",
            "supports": "none",
            "brim": "not required on a well tuned bed",
            "orientation": "body flat on its bottom face; both wedges flat as exported in miterlock_wedge_x2.stl",
        },
        "zero_support_build_plate": plate_dimensions_metadata(plate_objects),
        "mesh_stats": stats,
    }
    (CAD_DIR / "dimensions.json").write_text(json.dumps(dimensions, indent=2) + "\n", encoding="ascii")

    for filename in sorted(stats):
        print(filename + ": " + str(stats[filename]["triangles"]) + " triangles")
    print(PLATE_FILE_NAME + ": written")
    print("dimensions.json: written")


if __name__ == "__main__":
    main()
