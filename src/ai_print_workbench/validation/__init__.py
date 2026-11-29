"""Fast objective geometry checks; fit tolerances and supports remain model-specific."""

from pathlib import Path

import numpy as np
import trimesh


def analyze_print_orientation(
    mesh: trimesh.Trimesh,
    *,
    plane_tol_mm: float = 0.05,
    horizontal_normal_z: float = 0.98,
) -> dict:
    """Measure bed contact and conspicuous elevated downward-facing surfaces.

    This is a fast orientation sanity check, not a printability certificate.
    It intentionally reports evidence/warnings instead of making model-specific
    bridge/support decisions.
    """
    if not len(mesh.faces):
        raise ValueError("Cannot analyze orientation of an empty mesh")
    zmin = float(mesh.bounds[0, 2])
    triangles = mesh.triangles
    normals = mesh.face_normals
    areas = mesh.area_faces
    centers = mesh.triangles_center

    bottom = (
        (triangles[:, :, 2].max(axis=1) <= zmin + plane_tol_mm)
        & (normals[:, 2] <= -horizontal_normal_z)
    )
    bed_contact_area = float(areas[bottom].sum())
    xy_bbox_area = float(mesh.extents[0] * mesh.extents[1])
    bed_contact_ratio = bed_contact_area / xy_bbox_area if xy_bbox_area > 0 else 0.0

    elevated = (
        (normals[:, 2] <= -horizontal_normal_z)
        & (centers[:, 2] > zmin + plane_tol_mm)
    )
    elevated_ids = np.flatnonzero(elevated)
    groups: dict[int, list[int]] = {}
    for face_id in elevated_ids.tolist():
        relative_z = float(centers[face_id, 2] - zmin)
        key = round(relative_z / plane_tol_mm)
        groups.setdefault(key, []).append(face_id)

    surfaces = []
    for face_ids in groups.values():
        ids = np.asarray(face_ids, dtype=int)
        verts = triangles[ids].reshape(-1, 3)
        surfaces.append(
            {
                "height_above_bed_mm": float(np.mean(centers[ids, 2]) - zmin),
                "area_mm2": float(areas[ids].sum()),
                "span_xy_mm": [
                    float(np.ptp(verts[:, 0])),
                    float(np.ptp(verts[:, 1])),
                ],
                "faces": len(ids),
            }
        )
    surfaces.sort(key=lambda item: item["area_mm2"], reverse=True)
    largest = surfaces[0] if surfaces else None

    findings = []
    if bed_contact_area < 1.0:
        findings.append({
            "id": "bed_contact",
            "message": "No meaningful planar model-to-bed contact detected; verify supports/raft or orientation.",
        })
    elif bed_contact_ratio < 0.05:
        findings.append({
            "id": "bed_contact",
            "message": f"Planar bed contact is only {bed_contact_ratio:.1%} of the oriented XY bounding box.",
        })
    if largest and largest["area_mm2"] >= 50.0 and max(largest["span_xy_mm"]) >= 20.0:
        findings.append({
            "id": "elevated_downward_surface",
            "message": (
                "Large elevated downward-facing horizontal surface detected: "
                f"{largest['area_mm2']:.1f} mm^2, span "
                f"{largest['span_xy_mm'][0]:.1f}x{largest['span_xy_mm'][1]:.1f} mm, "
                f"{largest['height_above_bed_mm']:.2f} mm above the bed; inspect bridge/support/orientation."
            ),
        })

    warnings = [finding["message"] for finding in findings]

    return {
        "scope": "orientation sanity evidence; does not certify bridges, supports, adhesion, or strength",
        "bed_plane_source_z_mm": zmin,
        "planar_bed_contact_area_mm2": bed_contact_area,
        "xy_bbox_area_mm2": xy_bbox_area,
        "planar_bed_contact_ratio": bed_contact_ratio,
        "elevated_downward_horizontal_area_mm2": float(areas[elevated].sum()),
        "largest_elevated_downward_surface": largest,
        "elevated_downward_surfaces": surfaces[:8],
        "elevated_downward_surface_count": len(surfaces),
        "findings": findings,
        "warnings": warnings,
        "review_required": bool(warnings),
    }


def validate_shape(shape, *, build_volume=(256, 256, 256), expected_solids=1) -> dict:
    if not shape.isValid():
        raise ValueError("CAD shape is invalid")
    solids = len(shape.Solids())
    if solids != expected_solids:
        raise ValueError(f"Expected {expected_solids} solid(s), got {solids}")
    volume = shape.Volume()
    bounds = shape.BoundingBox()
    size = [bounds.xlen, bounds.ylen, bounds.zlen]
    if not np.isfinite([*size, volume]).all() or volume <= 0:
        raise ValueError("CAD dimensions/volume must be finite and positive")
    if any(actual > allowed + 1e-5 for actual, allowed in zip(size, build_volume)):
        raise ValueError(f"Oriented model {size} exceeds build volume {build_volume}")
    return {
        "valid": True,
        "solids": solids,
        "size_mm": size,
        "volume_mm3": volume,
        "bounds_mm": [
            [bounds.xmin, bounds.ymin, bounds.zmin],
            [bounds.xmax, bounds.ymax, bounds.zmax],
        ],
        "scope": "solid validity and oriented dimensions; excludes fit/support/strength",
    }


def validate_mesh(
    path: str | Path,
    cad: dict | None = None,
    *,
    build_volume=(256, 256, 256),
) -> dict:
    mesh = trimesh.load_mesh(path, force="mesh")
    if not len(mesh.faces) or not mesh.is_watertight or not mesh.is_winding_consistent:
        raise ValueError("STL is empty, open, or has inconsistent winding")
    if not np.isfinite(mesh.vertices).all() or mesh.volume <= 0:
        raise ValueError("STL has invalid vertices or nonpositive volume")
    components = len(mesh.split(only_watertight=False))
    if components != 1:
        raise ValueError(f"Expected one connected STL component, got {components}")
    if cad is not None:
        if not np.allclose(mesh.extents, cad["size_mm"], atol=0.05, rtol=0.001):
            raise ValueError("STL dimensions differ from CAD: check units/export")
        if not np.isclose(mesh.volume, cad["volume_mm3"], rtol=0.01, atol=0.01):
            raise ValueError("STL volume differs from CAD by more than 1%")
    if any(actual > allowed + 1e-5 for actual, allowed in zip(mesh.extents, build_volume)):
        raise ValueError(f"Oriented STL {mesh.extents.tolist()} exceeds build volume {build_volume}")
    return {
        "watertight": True,
        "winding_consistent": True,
        "components": components,
        "triangles": len(mesh.faces),
        "bounds_mm": mesh.bounds.tolist(),
        "size_mm": mesh.extents.tolist(),
        "volume_mm3": float(mesh.volume),
        "orientation": analyze_print_orientation(mesh),
    }
