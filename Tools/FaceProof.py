"""Package only complete checks for the same groomed, refitted character."""
import json

from PIL import Image

from RefinedProof import PREVIEW, ROOT, digest, movie_info


BUILD = ROOT/"build/face"


def load(name):
    return json.loads((BUILD/f"{name}.json").read_text())


def main():
    checks,skin,inside = [load("audit-full/"+n) for n in ("checks","audit","inside")]
    profile,coat,noel = [load(n) for n in ("profile","fiber","noel")]
    groom = coat["metrics"]
    sha = digest(BUILD/"Face.blend")
    assert checks["sha256"]==noel["sha256"]==sha
    assert all(x["ok"] and x["sha256"]==sha for x in (skin,inside,checks,profile,groom))
    assert checks["incumbent"]["sha256"]==digest(ROOT/"build/refined/Velvet.blend")
    assert checks["excluded"]==["Tabby | Velvet"] and not checks["quick"]
    assert len(skin["samples"])==inside["samples"]==checks["proof"]["samples"]==721
    assert [r["frame"] for r in coat["rows"]]==list(range(1,182)) and profile["samples"]==181
    assert groom["inFrame"] and not groom["environmentPairs"]
    assert len(list((BUILD/"movie").glob("*.png")))==180
    report = dict(checks,profile=profile,velvet=groom,weights=skin["weights"],
                  skinLoopErrorBU=skin["loopErrorBU"],environment=skin["environment"],
                  boneCover=inside,sectionsLocalBU=load("../refined/sections"),noel=noel,
                  movie=movie_info(),boards={},scope=[
                      "Body and expression vs stage; non-neighbour skin triangles, 120 Hz. "
                      "Excludes shared vertices, facial attachments, and decorative fibers.",
                      "Body alone: segment rays and nine 3-direction parity samples per bone.",
                      "All actual brush roots, tip lengths and triangle vs stage checks at 30 Hz. "
                      "No ribbon vs ribbon or ribbon vs skin tests; no continuous collision test.",
                      "Profile and ink distances in head-local BU. Smile junction uses ring centres. "
                      "Forelimb material rings are not the reference comparison's ray chords.",
                      "The optional Vinish measurements are independent of the delivered scene."
                  ])
    if (BUILD/"vinish.json").exists():
        report["vinish"] = load("vinish")
    for name in ("Face","FaceReach","Refined","RefinedGray"):
        path = PREVIEW/f"{name}.png"
        with Image.open(path) as sheet:
            sheet.verify()
            assert sheet.size==((3200,3680) if name.startswith("Face") else (5408,4612))
            report["boards"][name] = dict(size=sheet.size,sha256=digest(path))
    path = PREVIEW/"RefinedChecks.json"
    path.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(path,sha,report["movie"])


if __name__=="__main__":
    main()
