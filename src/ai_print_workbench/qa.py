"""Printability findings and review state shared by CLI and MCP jobs."""

from __future__ import annotations


def add_printability_findings(job: dict) -> None:
    """Promote conspicuous mesh facts to review prompts, not a verdict."""
    candidate = job["printability"]["facts"].get("screen_patch")
    if candidate is None:
        return
    orientation = job["mesh"]["orientation"]
    largest_flat = orientation["largest_elevated_downward_surface"]
    matching_flat = (
        largest_flat
        and abs(candidate["z_min"] - largest_flat["height_above_bed_mm"]) <= 0.5
        and candidate["area_mm2"] >= largest_flat["area_mm2"] * 0.5
    )
    if matching_flat:
        finding = next(
            (item for item in orientation["findings"] if item["id"] == "elevated_downward_surface"),
            None,
        )
        if finding is not None:
            finding["estimated_reach_mm"] = candidate["max_unsupported_reach_mm"]
            finding["message"] += (
                f" Estimated unsupported reach {candidate['max_unsupported_reach_mm']:.1f} mm "
                "is a mesh screen, not a bridge span."
            )
            orientation["warnings"] = [item["message"] for item in orientation["findings"]]
            return
    finding = {
        "id": "overhang_reach",
        "message": (
            f"Overhang patch {candidate['area_mm2']:.1f} mm² at Z≥{candidate['z_min']:.2f} mm "
            f"has estimated reach {candidate['max_unsupported_reach_mm']:.1f} mm; "
            "inspect actual bridge anchors or support in the slice. Reach is not bridge span."
        ),
    }
    orientation["findings"].append(finding)
    orientation["warnings"] = [item["message"] for item in orientation["findings"]]
    orientation["review_required"] = True


def add_toolpath_findings(job: dict) -> None:
    first = job["slice"]["inspection"]["first_layer"]
    if not first["complete"]:
        job.setdefault("qa_findings", []).append({
            "id": "first_layer_audit",
            "message": "First-layer footprint analysis is incomplete: " + "; ".join(first["problems"]),
        })
    audit = job["slice"]["inspection"]["layer_audit"]
    if not audit["complete"]:
        job.setdefault("qa_findings", []).append({
            "id": "layer_audit_incomplete",
            "message": "Layer transition analysis is incomplete: " + "; ".join(audit["problems"]),
        })
    if audit["detached_island_count"]:
        first_island = audit["detached_islands"][0]
        job.setdefault("qa_findings", []).append({
            "id": "detached_islands",
            "message": (
                f"{audit['detached_island_count']} detached deposited model island(s); "
                f"first at layer {first_island['layer']} / Z={first_island['z_mm']:.2f} mm. "
                "Inspect the layer and correct unsupported starts before printing."
            ),
        })
    exposed = [
        item for item in audit["critical_surfaces"]
        if item["uncovered_lines_mm2"] >= 20 and item["support_overlap_mm2"] < 1
    ]
    if exposed:
        orientation = job["mesh"]["orientation"]
        largest = orientation.get("largest_elevated_downward_surface")
        patch = job["printability"]["facts"].get("screen_patch")
        patch_z = (
            patch["z_min"] - orientation["bed_plane_source_z_mm"]
            if patch else None
        )
        unmatched = []
        for item in exposed:
            detail = (
                f"At layer {item['layer']} / Z={item['z_mm']:.2f} mm, "
                f"{item['uncovered_lines_mm2']:.1f} mm² of model lines have no "
                "preceding model/support footprint nearby; inspect bridge anchors in Orca."
            )
            target = next(
                (
                    finding for finding in orientation["findings"]
                    if (
                        finding["id"] == "elevated_downward_surface"
                        and largest
                        and abs(largest["height_above_bed_mm"] - item["mesh_height_mm"]) <= 0.5
                    ) or (
                        finding["id"] == "overhang_reach"
                        and patch_z is not None
                        and abs(patch_z - item["mesh_height_mm"]) <= 0.5
                    )
                ),
                None,
            )
            if target is not None:
                target.setdefault("toolpath_layers", []).append(item["layer"])
                target["message"] += " " + detail
            else:
                unmatched.append(item)
        orientation["warnings"] = [item["message"] for item in orientation["findings"]]
        if unmatched:
            worst = max(unmatched, key=lambda item: item["uncovered_lines_mm2"])
            job.setdefault("qa_findings", []).append({
                "id": "layer_support_gap",
                "layers": [item["layer"] for item in unmatched],
                "message": (
                    f"{len(unmatched)} other flagged layer(s) lack nearby model/support lines; "
                    f"worst at layer {worst['layer']} / Z={worst['z_mm']:.2f} mm, "
                    f"{worst['uncovered_lines_mm2']:.1f} mm² uncovered. "
                    "Inspect each listed layer and bridge anchors in Orca."
                ),
            })


def findings(job: dict) -> list[dict]:
    orientation = job.get("mesh", {}).get("orientation", {})
    if "findings" in orientation:
        return [*orientation["findings"], *job.get("qa_findings", [])]
    legacy = [
        {"id": f"legacy_orientation_{index}", "message": warning}
        for index, warning in enumerate(orientation.get("warnings", []), start=1)
    ]
    return [*legacy, *job.get("qa_findings", [])]


def review_ready(job: dict) -> bool:
    review = job.get("review")
    if not isinstance(review, dict) or not review.get("note"):
        return False
    current_findings = findings(job)
    resolutions = review.get("finding_resolutions", {})
    if current_findings and (
        not isinstance(resolutions, dict)
        or set(resolutions) != {finding["id"] for finding in current_findings}
    ):
        return False
    if current_findings:
        try:
            validate_resolutions(job, resolutions)
        except (TypeError, ValueError):
            return False
    if job.get("qa_schema_version", 1) >= 2:
        expected_stl = job["artifacts"].get("stl", {}).get("sha256")
        expected_gcode = job["artifacts"].get("gcode", {}).get("sha256")
        if review.get("stl_sha256") != expected_stl:
            return False
        if review.get("gcode_sha256") != expected_gcode:
            return False
    return True


_RESOLUTION_METHODS = {
    "imported_stl_scale": {"dimensions_verified"},
    "imported_gcode_source": {"manual_layer_verified"},
    "bed_contact": {"adhesion_verified", "support_verified", "false_positive_verified"},
    "elevated_downward_surface": {"bridge_verified", "support_verified", "false_positive_verified"},
    "overhang_reach": {"bridge_verified", "support_verified", "false_positive_verified"},
    "first_layer_audit": {"manual_layer_verified"},
    "layer_audit_incomplete": {"manual_layer_verified"},
    "detached_islands": {"false_positive_verified"},
    "layer_support_gap": {"bridge_verified", "false_positive_verified"},
}


def validate_resolutions(job: dict, resolutions: dict | None) -> dict:
    resolutions = {} if resolutions is None else resolutions
    if not isinstance(resolutions, dict):
        raise TypeError("Finding resolutions must be a JSON object")
    expected = {finding["id"] for finding in findings(job)}
    if set(resolutions) != expected:
        raise ValueError(f"Resolve each finding exactly once; expected IDs: {sorted(expected)}")
    for finding_id, resolution in resolutions.items():
        if not isinstance(resolution, dict):
            raise TypeError(f"Resolution for {finding_id} must be an object")
        method = resolution.get("method")
        evidence = resolution.get("evidence")
        allowed = _RESOLUTION_METHODS.get(
            finding_id, {"support_verified", "bridge_verified", "false_positive_verified"}
        )
        if method not in allowed or not isinstance(evidence, str) or not evidence.strip():
            raise ValueError(
                f"{finding_id} needs method {sorted(allowed)} and actual inspection evidence"
            )
        if method in {
            "support_verified", "bridge_verified", "adhesion_verified", "manual_layer_verified"
        } and "slice" not in job:
            raise ValueError(f"{finding_id} requires a slice before {method} can be recorded")
        if method == "support_verified":
            process = job["slice"].get("settings", {}).get("process", {})
            enabled = str(process.get("enable_support", "0")).lower() in {"1", "true", "yes"}
            if not enabled:
                raise ValueError(
                    f"{finding_id} cannot be resolved as support_verified: support is disabled"
                )
            if finding_id in {"elevated_downward_surface", "overhang_reach"}:
                samples = (
                    job["slice"].get("inspection", {}).get("layer_audit", {})
                    .get("critical_surfaces", [])
                )
                if finding_id == "elevated_downward_surface":
                    flat = job.get("mesh", {}).get("orientation", {}).get(
                        "largest_elevated_downward_surface"
                    )
                    target_z = flat["height_above_bed_mm"] if flat else None
                else:
                    patch = job.get("printability", {}).get("facts", {}).get("screen_patch")
                    bed_z = job.get("mesh", {}).get("orientation", {}).get(
                        "bed_plane_source_z_mm", 0
                    )
                    target_z = patch["z_min"] - bed_z if patch else None
                matched = [
                    item for item in samples
                    if target_z is not None and abs(item["mesh_height_mm"] - target_z) <= 0.5
                ]
                if matched and all(item["support_overlap_mm2"] < 1 for item in matched):
                    raise ValueError(
                        f"{finding_id} cannot be resolved as support_verified: "
                        "no support footprint reaches the flagged layer screen"
                    )
    return resolutions
