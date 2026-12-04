# MakerWorld Upload Pack - MiterLock 45/90

Use this file as a paste-ready checklist. Replace every bracketed photo placeholder with a real photograph of your own printed parts before publishing. MakerWorld requires at least 3 real printed photos for a physical print design.

## Required real-photo checklist

Do not use renders, screenshots, mockups, or generated images as printed-part evidence.

- `[INSERT REAL PRINTED PHOTO 1]` - Main photo of the printed L body showing the 90 degree reference fences, open corner relief pocket, and 45 degree miter shoulder.
- `[INSERT REAL PRINTED PHOTO 2]` - Printed body with both wedges inserted, showing the two bed-open dovetail tracks and the workpiece channels.
- `[INSERT REAL PRINTED PHOTO 3]` - Printed jig clamping real 12 to 25 mm stock in a square corner or miter test joint.
- Optional photo 4 - Caliper check of stock width, channel gap, and wedge insertion depth.
- Optional photo 5 - Squareness check with the two test pieces against a trusted reference square.
- Optional photo 6 - Underside photo showing that no jig material protrudes below the workpiece-contact plane.

Publication gate. Do not publish until the three required placeholders above have been replaced by real printed photos.

## Paste-ready title

MiterLock 45/90 - Zero-Hardware Printable Corner Clamping and Miter Alignment Jig

## Paste-ready short summary

A zero-support L-shaped corner jig with integral 90 degree reference fences, a 45 degree miter check shoulder, open glue-squeezeout relief, and twin bed-open dovetail wedge tracks that clamp 12 to 25 mm stock with no screws, springs, or metal hardware.

## Paste-ready description

MiterLock 45/90 is a printable corner clamping and alignment jig for small frame, box, and cabinet glue-ups.

The one-piece L body carries integral 90 degree reference fences, so there is no loose alignment fence or fastener to lose. An 8 mm open relief pocket breaks the exact inside corner and gives glue squeeze-out somewhere to go while preserving long straight reference runs. A 45 degree shoulder at the outer corner gives a quick physical reference for mitered ends before clamping.

Each arm contains a side-opening single-sided dovetail wedge track. The matching printed wedge uses a 0.25 mm nominal sliding clearance on the mating roof and back surfaces. The lower track boundary is open at the bed plane, so the design avoids hidden horizontal cavity roofs and does not need printed supports.

The workpiece channel is 30 mm wide. The tapered wedge nose spans 5 to 18 mm of protrusion, matching the gap left by 25 mm down to 12 mm stock. Two identical wedges print flat together in `miterlock_wedge_x2.stl`. One slides in the horizontal arm and the other rotates 90 degrees in plan for the vertical arm.

### Why this jig is useful

- Clamps 12 to 25 mm stock across the channel without screws, springs, knobs, or metal inserts.
- Integral captive alignment fences cannot be misplaced during a glue-up.
- Open corner relief reduces glue contamination at the exact reference corner.
- Bed-open dovetail tracks avoid enclosed support cavities and hidden horizontal roofs.
- Raised corrugated end lintels keep the body one connected printable part while leaving the complete wedge insertion path open.
- 45 degree shoulder supports fast visual miter checks.
- Body and wedges print flat on z = 0 with zero supports.
- Generated assembly validation reports 0.0 mm3 boolean overlap for every mating pair, and the full thin-end-first insertion sweep reports 0.0 mm3 collision in CAD. Neither result is a measured printed-fit claim.

### Included files

- `miterlock_square_body.stl` - connected one-piece L body with workpiece channels, relief pocket, miter shoulder, and twin dovetail tracks.
- `miterlock_wedge_x2.stl` - two identical wedge copies arranged flat for one print.
- `miterlock_zero_support_plate.3mf` - pre-oriented build plate for a 220 x 220 mm bed.
- `index.html`, `styles.css`, and `app.js` - optional offline clamping-capacity and squareness companion.

Supplementary CAD imagery, clearly labeled and never printed-part evidence.

- `docs/render_hero_cad.png` - CAD render of the assembled jig and stock layout.

### Recommended print profile

| Setting | Value |
| --- | --- |
| Printer target | Bambu Lab H2S |
| Material | PETG or PLA+ |
| Layer height | 0.2 mm |
| Walls | 5 |
| Top and bottom layers | 7 |
| Infill | 30% gyroid |
| Supports | none |
| Brim | not required on a well tuned bed |
| Body orientation | flat on its bottom face |
| Wedge orientation | flat as exported |

### Critical use notes

1. Print one wedge first when printer calibration is unknown.
2. Test wedge insertion force and rock in both tracks before printing or using a full set.
3. Place the two stock pieces on edge in the 30 mm channels.
4. Seat the stock against the integral fixed reference faces.
5. Insert each wedge thin end first through the open outer end and drive it only until the nose seats firmly.
6. Do not hammer the wedges. Hand pressure is enough for alignment.
7. Check squareness with a trusted reference before glue cure.
8. Release the wedges straight back through the same open outer ends.

### Design dimensions

| Dimension | Value |
| --- | ---: |
| Body envelope | 180 x 180 mm in plan, 20 mm nominal body height, 22 mm at the raised end lintels |
| Arm width | 72 mm |
| Channel width | 30 mm |
| Open channel length | 160 mm |
| Stock capacity across channel | 12 to 25 mm |
| Open gap after seating stock | 18 to 5 mm |
| Wedge nose protrusion range | 5 to 18 mm |
| Wedge taper length | 90 mm |
| Track length | 120 mm |
| Female track depth | 8 mm |
| Maximum internal track height | 13 mm |
| Wedge nose height | 16 mm |
| Nominal track clearance | 0.25 mm |
| Glue relief radius | 8 mm |
| Miter shoulder length | 39.6 mm |

## Suggested tags

- jig
- corner clamp
- miter jig
- woodworking
- cabinetmaking
- picture frame
- zero support
- wedge clamp

## Suggested license

Creative Commons Attribution, or Creative Commons Attribution NonCommercial if you prefer a more restrictive release. Choose deliberately before upload.

## Contest and AI-use context

This entry targets the Jigs Design Challenge. The indexed contest context lists a Bambu Lab H2S as the Best Overall prize and `$1,990` as the gift-card prize total, with a Jan 11, 2027 closing date.

AI assistance note. This draft was produced with AI-assisted parametric scripting. Indexed contest guidance says direct text-or-image-to-3D AI output is ineligible, while narrower manual AI assistance is not defined. Confirm the live MakerWorld rule before publishing.

## Pre-upload checklist

- [ ] `python3 cad/generate_miterlock.py` completed and regenerated all STL files plus the 3MF build plate.
- [ ] `npm test` passed with zero failures.
- [ ] The 3MF plate was opened in the slicer and the body and wedge orientations were checked.
- [ ] The body and wedges were printed in the documented orientations.
- [ ] No printed material protruded below the workpiece-contact plane.
- [ ] Both wedges inserted thin end first through the open outer ends without forcing and slid through the full documented insertion stroke.
- [ ] Track rock and wedge retention were measured on the printed assembly.
- [ ] 12 mm, 18 mm, and 25 mm stock tests were physically clamped.
- [ ] A trusted square confirmed the clamped test corner.
- [ ] `[INSERT REAL PRINTED PHOTO 1]` replaced with a real printed-part photo.
- [ ] `[INSERT REAL PRINTED PHOTO 2]` replaced with a real printed-part photo.
- [ ] `[INSERT REAL PRINTED PHOTO 3]` replaced with a real printed-part photo.
- [ ] At least 3 real printed photos are attached in MakerWorld.
- [ ] No render or screenshot is presented as a physical print.
- [ ] The live MakerWorld AI-assistance rule was checked before publication.
