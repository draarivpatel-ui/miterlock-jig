import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const cadDir = path.join(root, "cad");

function readText(relativePath) {
  return fs.readFileSync(path.join(root, relativePath), "utf8");
}

function readBinaryStl(filename) {
  const buffer = fs.readFileSync(path.join(cadDir, filename));
  assert.ok(buffer.length >= 84, `${filename} is too short to be a binary STL`);
  const count = buffer.readUInt32LE(80);
  assert.equal(buffer.length, 84 + count * 50, `${filename} byte length does not match its triangle count`);
  const triangles = [];
  for (let index = 0; index < count; index += 1) {
    const base = 84 + index * 50;
    const normal = [0, 1, 2].map((axis) => buffer.readFloatLE(base + axis * 4));
    const vertices = [];
    for (let vertex = 0; vertex < 3; vertex += 1) {
      const vertexBase = base + 12 + vertex * 12;
      vertices.push([0, 1, 2].map((axis) => buffer.readFloatLE(vertexBase + axis * 4)));
    }
    const attribute = buffer.readUInt16LE(base + 48);
    assert.equal(attribute, 0, `${filename} triangle ${index} has a non-zero attribute byte count`);
    triangles.push({ normal, vertices });
  }
  return { count, triangles };
}

function subtract(a, b) {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}

function cross(a, b) {
  return [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ];
}

function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function norm(a) {
  return Math.sqrt(dot(a, a));
}

function vertexKey(vertex) {
  return vertex.map((value) => value.toFixed(5)).join(",");
}

function edgeKey(a, b) {
  return [vertexKey(a), vertexKey(b)].sort().join("|");
}

function meshVertices(mesh) {
  return mesh.triangles.flatMap((triangle) => triangle.vertices);
}

function uniqueVertices(mesh) {
  const unique = new Map();
  for (const vertex of meshVertices(mesh)) {
    const key = vertexKey(vertex);
    if (!unique.has(key)) {
      unique.set(key, vertex);
    }
  }
  return [...unique.values()];
}

function axisExtents(vertices) {
  return [0, 1, 2].map((axis) => [
    Math.min(...vertices.map((vertex) => vertex[axis])),
    Math.max(...vertices.map((vertex) => vertex[axis])),
  ]);
}

function assertNear(actual, expected, tolerance, message) {
  assert.ok(Math.abs(actual - expected) <= tolerance, `${message}: expected ${expected} +/- ${tolerance}, got ${actual}`);
}

function maxPairwiseDistance2d(points) {
  let maximum = 0;
  for (const a of points) {
    for (const b of points) {
      maximum = Math.max(maximum, Math.hypot(a[0] - b[0], a[1] - b[1]));
    }
  }
  return maximum;
}

function validateWatertightPositiveMesh(filename) {
  const mesh = readBinaryStl(filename);
  assert.ok(mesh.count > 0, `${filename} has zero triangles`);

  const undirected = new Map();
  const oriented = new Map();
  let signedVolumeTimesSix = 0;

  mesh.triangles.forEach(({ normal, vertices }, triangleIndex) => {
    const flat = [...normal, ...vertices.flat()];
    assert.ok(flat.every(Number.isFinite), `${filename} triangle ${triangleIndex} contains a non-finite number`);

    const [a, b, c] = vertices;
    const computed = cross(subtract(b, a), subtract(c, a));
    const area = norm(computed) / 2;
    assert.ok(area > 1e-10, `${filename} triangle ${triangleIndex} is degenerate`);

    const computedLength = norm(computed);
    const storedLength = norm(normal);
    assert.ok(storedLength > 0.999 && storedLength < 1.001, `${filename} triangle ${triangleIndex} normal is not unit length`);
    const alignment = dot(normal, computed) / (storedLength * computedLength);
    assert.ok(alignment > 0.999, `${filename} triangle ${triangleIndex} normal disagrees with winding`);

    signedVolumeTimesSix += dot(a, cross(b, c));
    for (let edge = 0; edge < 3; edge += 1) {
      const p = vertices[edge];
      const q = vertices[(edge + 1) % 3];
      const undirectedKey = edgeKey(p, q);
      undirected.set(undirectedKey, (undirected.get(undirectedKey) ?? 0) + 1);
      const orientedKey = `${vertexKey(p)}>${vertexKey(q)}`;
      oriented.set(orientedKey, (oriented.get(orientedKey) ?? 0) + 1);
    }
  });

  const badEdges = [...undirected.entries()].filter(([, count]) => count !== 2);
  assert.deepEqual(badEdges, [], `${filename} has ${badEdges.length} edges not shared by exactly two triangles`);

  const badWinding = [];
  for (const [key, count] of oriented.entries()) {
    const [a, b] = key.split(">");
    const reverseCount = oriented.get(`${b}>${a}`) ?? 0;
    if (reverseCount !== count) {
      badWinding.push({ key, count, reverseCount });
    }
  }
  assert.deepEqual(badWinding, [], `${filename} has inconsistent outward winding`);

  const signedVolume = signedVolumeTimesSix / 6;
  assert.ok(signedVolume > 0, `${filename} signed volume is not positive`);
  return { ...mesh, signedVolume };
}

function readZipEntries(relativePath) {
  const buffer = fs.readFileSync(path.join(root, relativePath));
  assert.ok(buffer.length > 22, `${relativePath} is too short to be a ZIP file`);

  let eocdOffset = -1;
  const scanStart = Math.max(0, buffer.length - 65557);
  for (let index = buffer.length - 22; index >= scanStart; index -= 1) {
    if (buffer.readUInt32LE(index) === 0x06054b50) {
      eocdOffset = index;
      break;
    }
  }
  assert.notEqual(eocdOffset, -1, `${relativePath} is missing the ZIP end of central directory`);

  const entryCount = buffer.readUInt16LE(eocdOffset + 10);
  const centralSize = buffer.readUInt32LE(eocdOffset + 12);
  const centralOffset = buffer.readUInt32LE(eocdOffset + 16);
  assert.ok(centralOffset + centralSize <= buffer.length, `${relativePath} central directory is out of range`);

  const entries = new Map();
  let offset = centralOffset;
  for (let index = 0; index < entryCount; index += 1) {
    assert.equal(buffer.readUInt32LE(offset), 0x02014b50, `${relativePath} central entry ${index} has a bad signature`);
    const method = buffer.readUInt16LE(offset + 10);
    const crcExpected = buffer.readUInt32LE(offset + 16);
    const compressedSize = buffer.readUInt32LE(offset + 20);
    const uncompressedSize = buffer.readUInt32LE(offset + 24);
    const fileNameLength = buffer.readUInt16LE(offset + 28);
    const extraLength = buffer.readUInt16LE(offset + 30);
    const commentLength = buffer.readUInt16LE(offset + 32);
    const localOffset = buffer.readUInt32LE(offset + 42);
    const name = buffer.toString("utf8", offset + 46, offset + 46 + fileNameLength);

    assert.equal(buffer.readUInt32LE(localOffset), 0x04034b50, `${relativePath} local entry ${name} has a bad signature`);
    const localNameLength = buffer.readUInt16LE(localOffset + 26);
    const localExtraLength = buffer.readUInt16LE(localOffset + 28);
    const dataStart = localOffset + 30 + localNameLength + localExtraLength;
    const compressed = buffer.subarray(dataStart, dataStart + compressedSize);
    let data;
    if (method === 0) {
      data = Buffer.from(compressed);
    } else if (method === 8) {
      data = zlib.inflateRawSync(compressed);
    } else {
      assert.fail(`${relativePath} entry ${name} uses unsupported ZIP compression method ${method}`);
    }
    assert.equal(data.length, uncompressedSize, `${relativePath} entry ${name} uncompressed size mismatch`);
    assert.equal(zlib.crc32(data) >>> 0, crcExpected, `${relativePath} entry ${name} CRC mismatch`);
    entries.set(name, data);
    offset += 46 + fileNameLength + extraLength + commentLength;
  }
  assert.equal(offset, centralOffset + centralSize, `${relativePath} central directory length mismatch`);
  return entries;
}

function assertXmlWellFormed(xml, label) {
  const withoutDeclaration = xml.replace(/<\?xml[\s\S]*?\?>/, "");
  const tagPattern = /<([^<>]+)>/g;
  const stack = [];
  let elements = 0;
  let match;
  while ((match = tagPattern.exec(withoutDeclaration)) !== null) {
    const raw = match[1].trim();
    assert.ok(!raw.startsWith("!"), `${label} contains an unexpected XML declaration or comment`);
    if (raw.startsWith("/")) {
      const name = raw.slice(1).split(/\s+/)[0];
      assert.equal(stack.pop(), name, `${label} closes ${name} out of order`);
    } else {
      const name = raw.split(/\s+/)[0];
      assert.match(name, /^[A-Za-z_][A-Za-z0-9:._-]*/, `${label} has an invalid XML element name`);
      elements += 1;
      if (!raw.endsWith("/")) {
        stack.push(name);
      }
    }
  }
  assert.deepEqual(stack, [], `${label} has unclosed XML elements`);
  assert.ok(elements > 0, `${label} has no XML elements`);
}

function parse3mfModel(xml) {
  assert.match(xml, /<model\b[^>]*unit="millimeter"/);
  assert.match(xml, /xmlns="http:\/\/schemas\.microsoft\.com\/3dmanufacturing\/core\/2015\/02"/);
  assert.match(xml, /CAD build plate arrangement only\. This file is not evidence of a physical print\./);

  const objects = new Map();
  const objectPattern = /<object id="(\d+)" type="model" name="([^"]+)">([\s\S]*?)<\/object>/g;
  let objectMatch;
  while ((objectMatch = objectPattern.exec(xml)) !== null) {
    const [, id, name, block] = objectMatch;
    const vertices = [...block.matchAll(/<vertex x="([^"\s]+)" y="([^"\s]+)" z="([^"\s]+)" \/>/g)]
      .map((vertexMatch) => vertexMatch.slice(1, 4).map(Number));
    const triangles = [...block.matchAll(/<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)" \/>/g)]
      .map((triangleMatch) => triangleMatch.slice(1, 4).map(Number));
    assert.ok(vertices.length > 0, `${name} has no 3MF vertices`);
    assert.ok(triangles.length > 0, `${name} has no 3MF triangles`);
    assert.ok(vertices.every((vertex) => vertex.every(Number.isFinite)), `${name} has a non-finite 3MF vertex`);
    for (const triangle of triangles) {
      for (const index of triangle) {
        assert.ok(index < vertices.length, `${name} triangle index ${index} is out of range`);
      }
    }
    objects.set(name, { id, vertices, triangles });
  }

  const buildIds = [...xml.matchAll(/<item objectid="(\d+)" \/>/g)].map((match) => match[1]);
  assert.deepEqual(buildIds, [...objects.values()].map((object) => object.id), "3MF build items do not match the object ids in order");
  return objects;
}

function validate3mfWatertightMesh(name, vertices, triangles) {
  const undirected = new Map();
  const oriented = new Map();
  let signedVolumeTimesSix = 0;

  for (const triangle of triangles) {
    const [a, b, c] = triangle.map((index) => vertices[index]);
    const computed = cross(subtract(b, a), subtract(c, a));
    assert.ok(norm(computed) / 2 > 1e-10, `${name} has a degenerate 3MF triangle`);
    signedVolumeTimesSix += dot(a, cross(b, c));
    for (let edge = 0; edge < 3; edge += 1) {
      const p = triangle[edge];
      const q = triangle[(edge + 1) % 3];
      const pa = vertices[p];
      const pb = vertices[q];
      const undirectedKey = edgeKey(pa, pb);
      undirected.set(undirectedKey, (undirected.get(undirectedKey) ?? 0) + 1);
      const orientedKey = `${vertexKey(pa)}>${vertexKey(pb)}`;
      oriented.set(orientedKey, (oriented.get(orientedKey) ?? 0) + 1);
    }
  }

  const badEdges = [...undirected.entries()].filter(([, count]) => count !== 2);
  assert.deepEqual(badEdges, [], `${name} has ${badEdges.length} non-manifold 3MF edges`);
  for (const [key, count] of oriented.entries()) {
    const [a, b] = key.split(">");
    assert.equal(oriented.get(`${b}>${a}`) ?? 0, count, `${name} has inconsistent 3MF winding`);
  }
  assert.ok(signedVolumeTimesSix / 6 > 0, `${name} 3MF signed volume is not positive`);
}


function componentCount(mesh) {
  const parent = new Map();
  function find(x) {
    if (!parent.has(x)) parent.set(x, x);
    if (parent.get(x) !== x) parent.set(x, find(parent.get(x)));
    return parent.get(x);
  }
  function union(a, b) {
    const ra = find(a);
    const rb = find(b);
    if (ra !== rb) parent.set(rb, ra);
  }
  mesh.triangles.forEach(({ vertices }, index) => {
    for (let edge = 0; edge < 3; edge += 1) {
      union(`${index}:${edge}`, `${index}:${(edge + 1) % 3}`);
    }
  });
  const vertexOwner = new Map();
  mesh.triangles.forEach(({ vertices }, triangleIndex) => {
    vertices.forEach((vertex, vertexIndex) => {
      const key = vertexKey(vertex);
      const id = `${triangleIndex}:${vertexIndex}`;
      if (vertexOwner.has(key)) {
        union(id, vertexOwner.get(key));
      } else {
        vertexOwner.set(key, id);
      }
    });
  });
  return new Set([...vertexOwner.values()].map((id) => find(id))).size;
}

function faceNormals(mesh) {
  return mesh.triangles.map(({ vertices }) => {
    const [a, b, c] = vertices;
    const computed = cross(subtract(b, a), subtract(c, a));
    const size = norm(computed);
    return { normal: computed.map((value) => value / size), center: [(a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3, (a[2] + b[2] + c[2]) / 3], area: size / 2 };
  });
}

test("both binary STL files are watertight, outward wound, and positive volume", () => {
  const files = ["miterlock_square_body.stl", "miterlock_wedge_x2.stl"];
  const stats = files.map(validateWatertightPositiveMesh);
  assert.ok(stats.every((mesh) => mesh.count > 0));
});

test("STL bounding boxes, z plane, and shell counts match the design envelopes", () => {
  const cases = [
    ["miterlock_square_body.stl", [0, 180], [0, 180], [0, 22], 1],
    ["miterlock_wedge_x2.stl", [0, 204], [0, 25.75], [0, 16], 2],
  ];
  for (const [filename, xRange, yRange, zRange, shells] of cases) {
    const mesh = readBinaryStl(filename);
    const vertices = meshVertices(mesh);
    const axes = axisExtents(vertices);
    const expected = [xRange, yRange, zRange];
    axes.forEach(([minimum, maximum], axis) => {
      assertNear(minimum, expected[axis][0], 0.002, `${filename} axis ${axis} minimum mismatch`);
      assertNear(maximum, expected[axis][1], 0.002, `${filename} axis ${axis} maximum mismatch`);
    });
    assert.ok(axes[2][0] >= -0.0001, `${filename} protrudes below z = 0`);
    assert.equal(componentCount(mesh), shells, `${filename} connected shell count mismatch`);
  }
});

test("body has no downward horizontal interior face and no overhang worse than 45 degrees", () => {
  const mesh = readBinaryStl("miterlock_square_body.stl");
  const faces = faceNormals(mesh);
  const horizontalInterior = faces.filter(({ normal, center }) => normal[2] < -0.99 && center[2] > 0.01);
  assert.equal(horizontalInterior.length, 0, "body has a downward horizontal interior print surface");
  const badOverhangs = faces.filter(({ normal, center }) => normal[2] < 0 && center[2] > 0.01 && Math.abs(normal[2]) > 0.70711);
  assert.equal(badOverhangs.length, 0, "body has an interior overhang worse than 45 degrees");

  const wedgeFaces = faceNormals(readBinaryStl("miterlock_wedge_x2.stl"));
  const wedgeDown = wedgeFaces.filter(({ normal, center }) => normal[2] < 0 && center[2] > 0.01);
  assert.equal(wedgeDown.length, 0, "wedge has a downward face above the bed");
});

test("3MF zero-support plate is valid OPC XML arranged on a 220 mm bed", () => {
  const entries = readZipEntries("cad/miterlock_zero_support_plate.3mf");
  assert.deepEqual([...entries.keys()].sort(), ["3D/3dmodel.model", "[Content_Types].xml", "_rels/.rels"].sort());

  for (const [name, data] of entries.entries()) {
    assertXmlWellFormed(data.toString("utf8"), name);
  }

  const contentTypes = entries.get("[Content_Types].xml").toString("utf8");
  assert.match(contentTypes, /Extension="rels" ContentType="application\/vnd\.openxmlformats-package\.relationships\+xml"/);
  assert.match(contentTypes, /Extension="model" ContentType="application\/vnd\.ms-package\.3dmanufacturing-3dmodel\+xml"/);

  const relationships = entries.get("_rels/.rels").toString("utf8");
  assert.match(relationships, /Target="\/3D\/3dmodel\.model"/);
  assert.match(relationships, /Type="http:\/\/schemas\.microsoft\.com\/3dmanufacturing\/2013\/01\/3dmodel"/);

  const objects = parse3mfModel(entries.get("3D/3dmodel.model").toString("utf8"));
  assert.equal(objects.size, 3);
  const dimensions = JSON.parse(readText("cad/dimensions.json"));
  const singleWedgeTriangles = dimensions.wedges.single_wedge_mesh_stats.triangles;
  const cases = [
    ["square body flat on bottom face", [8, 188], [8, 188], [0, 22], dimensions.mesh_stats["miterlock_square_body.stl"].triangles],
    ["wedge copy one flat on bottom face", [8, 108], [192, 217.75], [0, 16], singleWedgeTriangles],
    ["wedge copy two flat on bottom face", [112, 212], [192, 217.75], [0, 16], singleWedgeTriangles],
  ];
  for (const [name, xRange, yRange, zRange, triangleCount] of cases) {
    const object = objects.get(name);
    assert.ok(object, `missing 3MF object ${name}`);
    assert.equal(object.triangles.length, triangleCount, `${name} triangle count mismatch`);
    validate3mfWatertightMesh(name, object.vertices, object.triangles);
    const extents = axisExtents(object.vertices);
    const expected = [xRange, yRange, zRange];
    extents.forEach(([minimum, maximum], axis) => {
      assertNear(minimum, expected[axis][0], 0.002, `${name} axis ${axis} minimum mismatch`);
      assertNear(maximum, expected[axis][1], 0.002, `${name} axis ${axis} maximum mismatch`);
      assert.ok(minimum >= -0.002, `${name} axis ${axis} leaves the bed below zero`);
      if (axis < 2) assert.ok(maximum <= 220.002, `${name} axis ${axis} leaves the 220 mm bed`);
    });
  }
});

test("dimensions.json records engineering clearances, capacity, overlap, and mesh counts", () => {
  const dimensions = JSON.parse(readText("cad/dimensions.json"));
  assert.equal(dimensions.units, "mm");
  assert.deepEqual(dimensions.body.overall_plan_size, [180.0, 180.0]);
  assert.equal(dimensions.body.height, 20.0);
  assert.equal(dimensions.body.maximum_height_with_end_lintels, 22.0);
  assert.equal(dimensions.body.raised_end_lintels.clearance_soffit_minimum_z, 16.25);
  assert.match(dimensions.body.raised_end_lintels.printability, /no horizontal downward surface|without a horizontal downward surface/);
  assert.equal(dimensions.body.workpiece_channel.width, 30.0);
  assert.deepEqual(dimensions.body.workpiece_channel.stock_range, [12.0, 25.0]);
  assert.deepEqual(dimensions.body.workpiece_channel.open_gap_range_after_stock, [5.0, 18.0]);
  assert.match(dimensions.body.below_z0_rule, /zero material protrudes below z = 0/);
  assert.equal(dimensions.body.inner_reference_faces.horizontal_arm_fixed_face_y, 20.0);
  assert.equal(dimensions.body.inner_reference_faces.vertical_arm_fixed_face_x, 52.0);
  assert.match(dimensions.body.inner_reference_faces.captive_alignment_fence, /integral to the one-piece body/);
  assert.equal(dimensions.body.glue_squeezeout_relief.radius, 8.0);
  assert.equal(dimensions.body.outer_miter_shoulder.angle_to_outer_reference_edges, 45.0);

  assert.equal(dimensions.dovetail_tracks.count, 2);
  assert.equal(dimensions.dovetail_tracks.designed_normal_clearance, 0.25);
  assert.equal(dimensions.dovetail_tracks.maximum_internal_height, 13.0);
  assert.match(dimensions.dovetail_tracks.printability, /no internal horizontal roof/);
  assert.deepEqual(dimensions.wedges.nose_protrusion_range, [5.0, 18.0]);
  assert.deepEqual(dimensions.wedges.clamping_stock_range, [12.0, 25.0]);
  assert.equal(dimensions.wedges.count_in_stl, 2);

  const validation = dimensions.assembly_validation;
  assert.equal(validation.horizontal_body_intersection_mm3, 0.0);
  assert.equal(validation.vertical_body_intersection_mm3, 0.0);
  assert.equal(validation.wedge_to_wedge_intersection_mm3, 0.0);
  assert.match(validation.result, /0\.0 mm3 overlap/);

  assert.equal(dimensions.print_settings.supports, "none");
  assert.equal(dimensions.print_settings.layer_height, "0.2 mm");
  assert.equal(dimensions.print_settings.walls, 5);
  assert.equal(dimensions.zero_support_build_plate.file, "miterlock_zero_support_plate.3mf");
  assert.deepEqual(dimensions.zero_support_build_plate.bed_size, [220.0, 220.0]);
  assert.equal(dimensions.zero_support_build_plate.parts.length, 3);
  assert.match(dimensions.zero_support_build_plate.arrangement_note, /not physical print evidence/);

  for (const [filename, stat] of Object.entries(dimensions.mesh_stats)) {
    const mesh = readBinaryStl(filename);
    assert.equal(mesh.count, stat.triangles, `${filename} JSON triangle count mismatch`);
    assert.ok(stat.volume_mm3 > 0, `${filename} JSON volume is not positive`);
  }
});

test("female and male track profiles carry real 0.25 mm mating clearance", () => {
  const dimensions = JSON.parse(readText("cad/dimensions.json"));
  const female = dimensions.dovetail_tracks.female_profile_qz;
  const male = dimensions.dovetail_tracks.male_profile_qz;
  assert.deepEqual(female, [[0, 0], [8, 0], [8, 8], [3, 13], [0, 5]]);
  assert.equal(male.length, 5);
  assertNear(male[2][0], 3.097758, 0.00001, "male apex q coordinate mismatch");
  assertNear(male[2][1], 12.548688, 0.00001, "male apex z coordinate mismatch");
  assertNear(male[3][0], 7.75, 0.00001, "male back q coordinate mismatch");
  assert.equal(female[1][1], 0.0, "female track is not bed-open");
  assert.equal(male[0][1], 0.0, "male wedge does not reach the bed plane");

  function distancePointToSegment(point, a, b) {
    const px = point[0] - a[0];
    const py = point[1] - a[1];
    const vx = b[0] - a[0];
    const vy = b[1] - a[1];
    const t = Math.max(0, Math.min(1, (px * vx + py * vy) / (vx * vx + vy * vy)));
    return Math.hypot(px - t * vx, py - t * vy);
  }
  const rearRoof = [[8, 8], [3, 13]];
  const frontRoof = [[3, 13], [0, 5]];
  const backWall = [[8, 0], [8, 8]];
  const upperMale = [male[1], male[2], male[3]];
  const rearClearance = Math.min(...upperMale.flatMap((point) => [distancePointToSegment(point, ...rearRoof)]));
  const frontClearance = Math.min(...upperMale.flatMap((point) => [distancePointToSegment(point, ...frontRoof)]));
  const backClearance = Math.min(...upperMale.flatMap((point) => [distancePointToSegment(point, ...backWall)]));
  assertNear(rearClearance, 0.25, 0.0001, "rear roof clearance mismatch");
  assertNear(frontClearance, 0.25, 0.0001, "front roof clearance mismatch");
  assertNear(backClearance, 0.25, 0.0001, "back wall clearance mismatch");
});

test("swept rigid insertion boolean check reports 0.0 mm3 collision for both arms", () => {
  const probe = spawnSync("python3", [path.join("cad", "check_miterlock_motion.py")], {
    cwd: root,
    encoding: "utf8"
  });
  assert.equal(probe.status, 0, `insertion sweep probe failed: ${probe.stderr}`);
  const result = JSON.parse(probe.stdout.trim());
  assert.equal(result.step_mm, 0.25);
  assert.equal(result.positions_per_arm, 441);
  assert.equal(result.horizontal_max_intersection_mm3, 0.0);
  assert.equal(result.vertical_max_intersection_mm3, 0.0);
  assert.ok(result.minimum_wedge_edge_mm >= 1.2, `wedge still has a sub-1.2 mm union artifact edge: ${result.minimum_wedge_edge_mm}`);
  assert.deepEqual(result.workpiece_contact_probes.map((item) => [item.stock_thickness_mm, item.open_channel_gap_mm]), [
    [12, 18],
    [18, 12],
    [25, 5]
  ]);
  for (const item of result.workpiece_contact_probes) {
    assert.equal(item.wedge_contact_protrusion_mm, item.open_channel_gap_mm);
    assert.ok(item.taper_station_mm_from_thin_end >= 0 && item.taper_station_mm_from_thin_end <= 90);
  }

  const dimensions = JSON.parse(readText("cad/dimensions.json"));
  const sweep = dimensions.insertion_sweep_validation;
  assert.equal(sweep.horizontal_max_intersection_mm3, 0.0);
  assert.equal(sweep.vertical_max_intersection_mm3, 0.0);
  assert.match(sweep.result, /0\.0 mm3 body-to-wedge overlap at every swept insertion position/);
  assert.equal(dimensions.body.workpiece_channel.open_length, 160.0);
  assert.match(dimensions.body.workpiece_channel.open_end, /unobstructed/);
  assert.match(dimensions.wedges.construction, /single lofted manifold/);
  assert.equal(dimensions.wedges.throat_ledge_width, 1.2);
});

test("interactive companion has required offline structure and accessible judge demo", () => {
  const html = readText("index.html");
  const css = readText("styles.css");
  const js = readText("app.js");
  const socialTags = [
    '<meta property="og:title" content="MiterLock 45/90">',
    '<meta property="og:description" content="Zero-hardware printable corner clamping jig with CAD-checked clearances, zero-support orientation, and an offline companion.">',
    '<meta property="og:url" content="https://aariv.xyz/miterlock-jig/">',
    '<meta property="og:image" content="https://aariv.xyz/miterlock-jig/docs/og-preview.png">',
    '<meta property="og:image:width" content="1200">',
    '<meta property="og:image:height" content="630">',
    '<meta property="og:image:alt" content="CAD render social preview of the MiterLock 45/90 corner clamping jig with key design numbers.">',
    '<meta name="twitter:card" content="summary_large_image">',
    '<meta name="twitter:image" content="https://aariv.xyz/miterlock-jig/docs/og-preview.png">',
    '<meta name="twitter:image:alt" content="CAD render social preview of the MiterLock 45/90 corner clamping jig with key design numbers.">',
  ];
  for (const tag of socialTags) {
    assert.ok(html.includes(tag), `missing social metadata: ${tag}`);
  }
  assert.match(html, /<script src="app\.js" defer><\/script>/);
  assert.match(html, /<link rel="stylesheet" href="styles\.css">/);
  assert.match(html, /id="judgeDemo" class="judge-button">Run the 30 second judge demo<\/button>/);
  assert.match(html, /<button type="button" id="judgeDemo"/);
  assert.match(html, /id="proofLive" aria-live="polite"/);
  assert.match(html, /<svg id="jigSvg"/);
  assert.match(js, /30000/);
  assert.match(js, /10000/);
  assert.match(js, /createElementNS/);
  assert.match(js, /textContent/);
  assert.match(js, /Judge demo complete/);
  assert.match(js, /channelWidth: 30/);
  assert.match(js, /stockMin: 12/);
  assert.match(js, /stockMax: 25/);
  assert.match(css, /@media \(max-width: 640px\)/);
  assert.match(css, /prefers-reduced-motion/);
  assert.match(css, /focus-visible/);
  assert.doesNotMatch(js, /innerHTML\s*=/);
});

test("documentation is honest, ASCII-only, offline, and privacy clean", () => {
  const textFiles = [
    "index.html",
    "styles.css",
    "app.js",
    "README.md",
    "MAKERWORLD_UPLOAD_PACK.md",
    "cad/dimensions.json",
    "cad/generate_miterlock.py",
    "package.json",
    "tests/verify_miterlock.mjs",
  ];
  const nonAscii = /[^\x00-\x7F]/;
  const privatePath = /\/Users\/|\/home\/|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/;
  for (const file of textFiles) {
    const content = readText(file);
    assert.doesNotMatch(content, nonAscii, `${file} contains non-ASCII text`);
    assert.doesNotMatch(content, privatePath, `${file} contains a private path or email address`);
  }

  const htmlWithoutSocialMeta = readText("index.html")
    .split("\n")
    .filter((line) => !/^\s*<meta\s+(?:property="og:[^"]+"|name="twitter:[^"]+")[^>]*>\s*$/.test(line))
    .filter((line) => !/^\s*<link rel="canonical" href="https:\/\/aariv\.xyz\/miterlock-jig\/" \/>\s*$/.test(line))
    .join("\n");
  const offlineFiles = [htmlWithoutSocialMeta, readText("styles.css"), readText("app.js")].join("\n");
  assert.doesNotMatch(offlineFiles, /https:\/\//, "companion references an external secure network URL outside social metadata");
  assert.doesNotMatch(offlineFiles, /url\(\s*['\"]?https?/i, "CSS loads a network asset");

  const uploadPack = readText("MAKERWORLD_UPLOAD_PACK.md");
  for (const index of [1, 2, 3]) {
    assert.ok(uploadPack.includes(`[INSERT REAL PRINTED PHOTO ${index}]`), `missing real printed photo placeholder ${index}`);
  }
  assert.match(uploadPack, /at least 3 real printed photos/i);
  assert.match(uploadPack, /Do not use renders, screenshots, mockups, or generated images/);
  assert.match(uploadPack, /AI assistance note/);
  assert.match(readText("README.md"), /No physical print result is claimed/);
});

test("dollar amounts in Markdown are backticked and the render honesty contract is explicit", () => {
  for (const file of ["README.md", "MAKERWORLD_UPLOAD_PACK.md"]) {
    const content = readText(file);
    const withoutBackticked = content.replace(/`\$[0-9][0-9,]*`/g, "");
    assert.doesNotMatch(withoutBackticked, /\$[0-9]/, `${file} has an unbackticked dollar amount`);
    assert.match(content, /`\$1,990`/);
  }
  const uploadPack = readText("MAKERWORLD_UPLOAD_PACK.md");
  assert.match(uploadPack, /docs\/render_hero_cad\.png/);
  assert.match(readText("README.md"), /CAD renders? only|labeled CAD render/i);
});


test("CAD hero render exists and carries the visual honesty label", () => {
  const data = readFileSync(path.join(root, "docs/render_hero_cad.png"));
  assert.equal(data.subarray(1, 4).toString("ascii"), "PNG", "hero render is not a PNG");
  assert.ok(data.length > 100000, "hero render is unexpectedly small");
  assert.ok(data.includes(Buffer.from("CAD RENDER - NOT A PRINTED PART PHOTO", "ascii")), "hero render lacks the honesty label metadata");

  const social = readFileSync(path.join(root, "docs/og-preview.png"));
  assert.equal(social.subarray(1, 4).toString("ascii"), "PNG", "social preview is not a PNG");
  assert.equal(social.readUInt32BE(16), 1200, "social preview width is not 1200");
  assert.equal(social.readUInt32BE(20), 630, "social preview height is not 630");
  assert.ok(social.length > 100000, "social preview is unexpectedly small");
  assert.ok(social.includes(Buffer.from("CAD RENDER - NOT A PRINTED PART PHOTO", "ascii")), "social preview lacks the honesty label metadata");
});

test("package.json uses the required test command", () => {
  const packageJson = JSON.parse(readText("package.json"));
  assert.equal(packageJson.private, true);
  assert.equal(packageJson.scripts.test, "node --test tests/verify_miterlock.mjs");
  assert.deepEqual(packageJson.devDependencies, {});
});
