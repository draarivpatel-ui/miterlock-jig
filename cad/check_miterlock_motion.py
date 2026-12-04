#!/usr/bin/env python3
"""Independent swept-motion probe for the MiterLock wedge insertion path."""

import json

import numpy as np

import generate_miterlock as gen


def minimum_edge_length(solid):
    vertices, faces = gen.mesh_arrays(solid, "motion probe wedge")
    minimum = None
    for face in faces:
        for index in range(3):
            a = vertices[int(face[index])]
            b = vertices[int(face[(index + 1) % 3])]
            length = float(np.linalg.norm(a - b))
            if minimum is None or length < minimum:
                minimum = length
    return minimum


def main():
    body = gen.build_square_body()
    wedge = gen.build_single_wedge()
    audit = gen.insertion_sweep_audit(body, wedge, step_mm=0.25)
    result = {
        "step_mm": audit["step_mm"],
        "positions_per_arm": audit["positions_per_arm"],
        "horizontal_max_intersection_mm3": audit["horizontal_max_intersection_mm3"],
        "vertical_max_intersection_mm3": audit["vertical_max_intersection_mm3"],
        "minimum_wedge_edge_mm": round(minimum_edge_length(wedge), 6),
        "workpiece_contact_probes": gen.workpiece_contact_probe_metadata(),
    }
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
