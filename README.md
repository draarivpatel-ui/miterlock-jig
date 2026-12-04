# MiterLock 45/90

MiterLock 45/90 is a zero-hardware printable corner clamping and miter alignment jig for small frame, box, and cabinet glue-ups. The one-piece L body carries integral 90 degree reference fences, an open glue-squeezeout relief pocket, a 45 degree miter check shoulder, and two bed-open dovetail wedge tracks. Two identical printed wedges clamp 12 to 25 mm stock across the 30 mm workpiece channels without screws, springs, bushings, or metal inserts.

The project is a draft entry for the Jigs Design Challenge. The indexed contest context lists a Bambu Lab H2S as the Best Overall prize and `$1,990` as the gift-card prize total, with a Jan 11, 2027 closing date. Confirm the live contest rules before publication.

## What is included

- Parametric Python STL generator using manifold3d boolean geometry.
- Watertight binary STL files for the connected square body and two print-copy wedge set.
- Pre-oriented zero-support 3MF build plate for a conservative 220 x 220 mm bed.
- Dimensions, tolerances, assembly-interference results, mesh statistics, plate layout, and print settings in `cad/dimensions.json`.
- Offline HTML, CSS, and vanilla JavaScript clamping-capacity and squareness companion.
- Node `node:test` verification suite for STL integrity, OPC 3MF structure, mechanical clearances, companion behavior hooks, ASCII text, privacy, and photo honesty.
- Paste-ready MakerWorld copy in `MAKERWORLD_UPLOAD_PACK.md`.

## File map

| Path | Purpose |
| --- | --- |
| `cad/generate_miterlock.py` | Parametric mesh generator using manifold3d |
| `cad/miterlock_square_body.stl` | Connected one-piece L body with channels, relief pocket, miter shoulder, and two wedge tracks |
| `cad/miterlock_wedge_x2.stl` | Two identical wedge copies arranged flat for one print |
| `cad/miterlock_zero_support_plate.3mf` | Pre-oriented body plus two-wedge zero-support build plate |
| `cad/dimensions.json` | Generated dimensions, tolerances, overlap proof, triangle counts, and print profile |
| `cad/render_cad.py` | Blender script for the labeled CAD render |
| `cad/annotate_cad_renders.py` | Pillow script that applies the CAD-render honesty label |
| `docs/render_hero_cad.png` | Labeled CAD render, never physical print evidence |
| `index.html` | Offline interactive companion page |
| `styles.css` | Offline companion styling |
| `app.js` | SVG model, calculations, and 30 second judge demo |
| `tests/verify_miterlock.mjs` | Geometry, file-format, accessibility, privacy, and honesty verification |
| `MAKERWORLD_UPLOAD_PACK.md` | Paste-ready upload copy and real-photo checklist |

## Regenerate the STL files

Requires Python 3 with the `numpy` and `manifold3d` packages. The shipped STL files can be used without regenerating them.

```sh
python3 cad/generate_miterlock.py
```

The generator validates manifold edge pairing, winding consistency, positive signed volume, connected-body state, zero below-plane geometry, build-plate bounds, and exact boolean interference before writing the files. The nominal assembly reports 0.0 mm3 overlap for body-to-horizontal-wedge, body-to-vertical-wedge, and wedge-to-wedge intersections. A separate rigid-body sweep checks the documented thin-end-first insertion stroke in 0.25 mm steps for both arms and also reports 0.0 mm3 overlap. This is CAD collision evidence only, not a measured printed fit.

## Rebuild the CAD render

Use the exact local Blender invocation documented in `MAKERWORLD_UPLOAD_PACK.md`, then run the Pillow annotation script. The PNG is a labeled CAD render only. It is not a printed-part photograph.

## Jig geometry

| Feature | Value |
| --- | ---: |
| Body envelope | 180 x 180 mm in plan, 20 mm nominal body height, 22 mm at the raised end lintels |
| Arm width | 72 mm |
| Workpiece channel width | 30 mm |
| Open channel length | 160 mm |
| End connection | raised corrugated lintels above the wedge insertion path |
| Stock capacity across channel | 12 to 25 mm |
| Open gap after stock seats | 18 to 5 mm |
| Wedge nose protrusion range | 5 to 18 mm |
| Wedge taper length | 90 mm |
| Track length | 120 mm |
| Female track depth | 8 mm |
| Track roof clearance | 0.25 mm nominal normal clearance |
| Glue relief radius | 8 mm |
| Outer miter shoulder | 39.6 mm long at 45 degrees |

The 30 mm channel width and the 5 to 18 mm wedge nose range are matched directly. A 25 mm workpiece leaves a 5 mm gap, while a 12 mm workpiece leaves an 18 mm gap. The workpieces are clamped on edge across the channel thickness direction.

## Track and wedge mechanical fit

Each wedge track is a side-opening single-sided dovetail. The lower boundary is open at the bed plane, so neither the printed body nor the wedge needs a floating internal floor. The roof is built from steep or 45 degree faces instead of hidden horizontal roofs. This avoids the support and droop failure mode that close-clearance enclosed tracks often create.

The male wedge profile is offset from the mating female roof and back surfaces by 0.25 mm. That is a designed sliding clearance before printer variation, not a measured printed fit. The open bed plane is the lower bearing surface in use.

## Captive alignment fences

The fixed reference faces at `y = 20 mm` and `x = 52 mm` are integral parts of the one-piece body. There is no separate loose fence. Raised corrugated lintels reconnect the outer ends above the 16 mm tall wedge path. Their lowest soffit is 16.25 mm, so the complete thin-end-first insertion stroke is open while the body remains one connected printable part.

## Recommended print profile

| Setting | Recommendation |
| --- | --- |
| Material | PETG or PLA+ |
| Layer height | 0.2 mm |
| Walls | 5 |
| Top and bottom layers | 7 |
| Infill | 30% gyroid |
| Supports | none |
| Brim | not required on a well tuned bed |
| Body orientation | flat on its bottom face |
| Wedge orientation | flat as exported in `miterlock_wedge_x2.stl` |

Print one wedge and a short body section first when filament or printer calibration is unknown. Measure insertion force, rock, and clamping before trusting a glue-up.

## Use the offline companion

Open `index.html` in a browser. No server, network, library, install, or build step is required.

The companion includes a scaled SVG body and channel diagram, stock-capacity calculation, wedge taper station calculation, reference-deviation squareness estimate, stock-length margin, explicit `type="button"` preset controls, a 30 second judge demo, and an `aria-live="polite"` proof card.

## Verification

```sh
npm test
```

No npm install is needed because the suite uses only the Node standard library. It checks binary STL structure, watertight edge pairing, outward winding, positive signed volume, connected shell counts, z = 0 bounds, zero-support overhang metrics, OPC ZIP and XML structure, build-plate placement, documented clearances, exact overlap metadata, companion accessibility hooks, ASCII text, privacy, and real-photo honesty.

## Photo and AI-use honesty

No physical print result is claimed in this repository. MakerWorld requires real printed photos for a physical print design. Use the checklist in `MAKERWORLD_UPLOAD_PACK.md`, print the parts, photograph them, measure the fit, and replace every `[INSERT REAL PRINTED PHOTO n]` placeholder before publishing.

This draft was produced with AI-assisted parametric scripting. Indexed contest guidance says direct text-or-image-to-3D AI output is ineligible, while narrower manual AI assistance is not defined. Confirm the live MakerWorld rule before publishing.
