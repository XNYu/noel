"""Package full skin measurements. Reject incomplete or quick inspection runs."""
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/"build/skin"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    audit, inside, proof = (json.loads((BUILD/f"{name}.json").read_text())
                            for name in ("audit", "inside", "proof"))
    rows = audit["samples"]
    assert audit["ok"] and inside["ok"] and not audit["quick"]
    assert [s["frame"] for s in rows] == [1+i/4 for i in range(721)]
    assert inside["samples"] == len(rows) and inside["bones"] == 37
    assert audit["sha256"] == inside["sha256"] == proof["sha256"] == digest(BUILD/"Skin.blend")
    assert proof["unchangedEnvironmentGeometry"] == audit["environment"]["objects"]
    assert all(minimum[0] > 0 for minimum in inside["minDepthLocalBU_frame_fraction"].values())
    assert all(minimum > 0 for minimum, _ in inside["bandVolumeRatio"].values())
    summary = audit["summary"]
    summary["central98PctEdgeEnvelope"] = [min(s["edges"]["p01"] for s in rows),
                                          max(s["edges"]["p99"] for s in rows)]
    for key in ("belowHalf", "aboveDouble"):
        summary["maxEdges_"+key] = max(s["edges"][key] for s in rows)
    for key in ("min", "max"):
        sample = (min if key=="min" else max)(rows, key=lambda s:s["edges"][key]["ratio"])
        summary[key+"Edge"] = dict(frame=sample["frame"], **sample["edges"][key])
    for key in ("selfPairs", "headPawPairs", "environmentPairs"):
        summary[key] = sum(s[key] for s in rows)
    report = dict(ok=True, fps=120, frames=[1,181], summary=summary,
                  inputs={n:digest(ROOT/"Art"/n) for n in ("Noel.blend","Noel-Skeleton.blend")},
                  containment=inside, placementProof=proof,
                  scope=[
                      "Integer and quarter frames only. This is not continuous collision detection.",
                      "Non-neighbour body triangles; intentional facial attachments excluded. "
                      "Flat lid contact tolerance 0.001 world BU, bevel crossings below that band fail.",
                      "Skin depth: 3-ray majority at nine points per bone in the evaluated main mesh. "
                      "Each complete bone segment is also tested for a triangle hit.",
                      "Band volumes use fixed loop indices and planar-fan closures, not anatomical "
                      "volumes. Compression, stretch and section ratios are diagnostics, not pass criteria.",
                      "Distances to head and gift 26 use distal vertices to triangles at listed frames; "
                      "they are not exact global minima. Contacts use fixed material points plus clipped lid.",
                      "Correction keys follow this clip, not arbitrary IK edits or retimed actions.",
                  ])
    for name in ("body", "weights", "rest", "placement", "environment", "loopErrorBU", "contactToleranceBU"):
        report[name] = audit[name]
    path = ROOT/"Preview/SkinChecks.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(path, json.dumps(summary))


if __name__=="__main__":
    main()
