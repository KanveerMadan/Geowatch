"""Write the one-shot test result (results/test_r3.json) into STATUS.md in plain words. Idempotent."""
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = os.path.join(HERE, "results", "test_r3.json")
S = os.path.join(HERE, "STATUS.md")
BEGIN, END = "<!-- TEST-R3:BEGIN -->", "<!-- TEST-R3:END -->"
NAMES = {"waterlogging": "Waterlogging", "pluvial": "Rain", "flash_flood": "Flash", "fluvial": "River",
         "coastal": "Coastal", "compound": "Compound"}


def line(b, method_name):
    if not b:
        return "no usable unit"
    m = b["candidates"][b["method"]]
    return (f"{b['units']} usable units in {b['clusters']} events; {method_name} mean AUC {m['mean_auc']:.3f}, "
            f"gain over the stronger baseline ({m['vs']}) {m['gain']:+.3f}, 95 % CI [{m['ci'][0]:+.3f}, {m['ci'][1]:+.3f}]")


def main():
    if not os.path.exists(R):
        return 0
    r = json.load(open(R))
    out = [BEGIN, "## Held-out test (round 3, run once on the sealed reserve; frozen at tag r3-freeze)", "",
           "A type passes only if its method beats the stronger of elevation and HAND with the whole 95 % interval above 0, "
           "reaches mean AUC 0.70, on at least 5 usable units.", ""]
    fn = r.get("floodnet", {})
    a = fn.get("all")
    usable = sum(1 for v in fn.get("units", {}).values() if v.get("usable"))
    verdict = ("PASS" if a and a.get("passes_bar") else "FAIL") if fn.get("testable") else "NOT TESTABLE (fewer than 5 usable storms)"
    out += [f"### Rain (FloodNet street sensors, NYC): **{verdict}**",
            f"- {usable} of {len(fn.get('units', {}))} storms had ≥ 50 wet and ≥ 50 dry sensor cells.",
            f"- {line(a, 'the rain learner')}." if a else "- No usable storm.", ""]
    for ty in ("waterlogging", "flash_flood", "fluvial", "coastal", "compound"):
        b = r["by_type"].get(ty, {})
        role = b.get("role", "")
        allb = b.get("all")
        if ty == "waterlogging":
            v = "PASS" if allb and allb.get("passes_bar") else "FAIL"
            out += [f"### Waterlogging: **{v}**", f"- {line(allb, 'the ponding/soil/canal learner')}."]
            nb = b.get("new_places")
            if nb:
                out.append(f"- Away from DEV places only: {line(nb, 'learner')} (reported, decides nothing).")
            for lab in ("flat", "hilly"):
                if b.get(lab):
                    out.append(f"- {lab.capitalize()} units only: {line(b[lab], 'learner')} (reported, decides nothing).")
            out.append("")
        elif ty == "flash_flood":
            out += ["### Flash: **NOT TESTABLE in round 3**",
                    "- No login-free reserve unit with an accepted label (criteria §12). Its DEV result stays DEV-only.", ""]
        else:
            out += [f"### {NAMES[ty]}: **FAIL (no method beats the baseline on DEV)**",
                    f"- {role}." + (f" Elevation on the reserve: {line(allb, 'elevation')}." if allb else ""), ""]
    out.append(END)
    s = open(S).read()
    block = "\n".join(out)
    s = s[:s.index(BEGIN)] + block + s[s.index(END) + len(END):] if BEGIN in s else block + "\n\n" + s
    open(S, "w").write(s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
