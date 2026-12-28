"""G1 contact recovery, v1.0.1. Python 3.10+ standard library."""
from collections import Counter
from fractions import Fraction
from pathlib import Path
from statistics import mean
import argparse
import json

HERE = Path(__file__).resolve().parent
PARTS = ('LH', 'RH', 'LF', 'RF')
ROOT = HERE.parents[1]
ZERO = ('timeout','abstention','invalid','empty')
WINDOWS = (2,4)

def check_events(xs, nframes=300, reference=False):
    if not isinstance(xs,list):
        raise ValueError('Expected a JSON array of events')
    for i,x in enumerate(xs):
        if not isinstance(x,dict) or set(x)!={'part','frame'}:
            raise ValueError(f'Item {i} needs exactly part and frame')
        if x['part'] not in PARTS or type(x['frame'])!=int or not (0<=x['frame']<nframes):
            raise ValueError(f'Invalid frame or body part at item {i}')
    if reference and len(set((x['frame'],x['part']) for x in xs))!=len(xs):
        raise ValueError('Duplicate reference event')
    return sorted((x['frame'],x['part']) for x in xs)

def pair(ref, pred, window):
    """Sorted frames for one limb. Maximize cardinality, then minimize total |dt|.
    For an interval tolerance, uncrossing pairs keeps feasibility and cannot
    increase total error. Duplicate predictions stay in the denominator.
    """
    if not ref or not pred:
        return []
    # At fixed resolution there cannot be two identical same-limb GT events.
    # Keep enough equivalent predictions to cover all neighbors, even for a burst.
    counts=Counter(pred)
    pred=[f for f in sorted(counts) for _ in range(min(counts[f],2*window+1))]
    n=len(pred)
    last=[(0,0)]*(n+1)
    route=[]
    for t in ref:
        now=[(0,0)]
        steps=bytearray(n+1)
        for j,p in enumerate(pred,1):
            best=last[j]
            if now[-1]>=best:
                best=now[-1]
                steps[j]=1
            d=abs(t-p)
            if d<=window:
                prev=last[j-1]
                take=(prev[0]+1,prev[1]-d)
                if take>best:
                    best=take
                    steps[j]=2
            now.append(best)
        route.append(steps)
        last=now
    i,j=len(ref),n
    result=[]
    while i and j:
        action=route[i-1][j]
        if action==2:
            result.append((ref[i-1],pred[j-1]))
        if action!=1:
            i-=1
        if action!=0:
            j-=1
    return result[::-1]

def calc(tp, truth, pred):
    # A deliberate [] on a predeclared negative clip is a correct response.
    return Fraction(2*tp,truth+pred) if truth+pred else Fraction(1)

def pct(x):
    return float(100*x)

def evaluate(key, answer, nframes=300):
    ref=check_events(key,nframes,True)
    pred=check_events(answer,nframes)
    counts={}
    scores=[]
    for w in WINDOWS:
        matches=[]
        for part in PARTS:
            a=[f for f,b in ref if b==part]
            b=[f for f,c in pred if c==part]
            matches.extend((r,part,p) for r,p in pair(a,b,w))
        matches.sort()
        tp=len(matches)
        ratio=calc(tp,len(ref),len(pred))
        scores.append(ratio)
        delta=[abs(r-p) for r,b,p in matches]
        rest=Counter(pred)
        absent=Counter(ref)
        for r,b,p in matches:
            rest[p,b]-=1
            absent[r,b]-=1
        def leftovers(c):
            return [dict(frame=f,part=b) for f,b in sorted(c.elements())]
        info=dict(score=pct(ratio),tp=tp,fp=len(pred)-tp,fn=len(ref)-tp,
                  precision=tp/len(pred) if pred else None,recall=tp/len(ref) if ref else None,
                  mean_absolute_ms=20*mean(delta) if tp else None,
                  pairs=[dict(part=b,reference=r,prediction=p,delta=p-r) for r,b,p in matches],
                  missed=leftovers(absent),extra=leftovers(rest))
        counts[str(w)]=info
    metrics={}
    for group,end in [('hands','H'),('feet','F')]:
        nref=sum(b[1]==end for _,b in ref)
        npred=sum(b[1]==end for _,b in pred)
        values=[sum(x['part'][1]==end for x in d['pairs']) for d in counts.values()]
        metrics[group]=dict(reference=nref,predicted=npred,hits_2_4=values,
            points=pct(mean(calc(v,nref,npred) for v in values)) if nref+npred else None)
    value=mean(scores)
    detail=dict(points=pct(value),reference_count=len(ref),prediction_count=len(pred),
                full_credit=(value==1),exact_same_frames=(pred==ref),windows=counts,groups=metrics)
    return value,detail

def reject_constant(s):
    raise ValueError(f"Illegal JSON constant {s}")


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"Duplicate JSON key: {k}")
        obj[k] = v
    return obj


def decode(s):
    return json.loads(s, object_pairs_hook=unique, parse_constant=reject_constant)


def read(path):
    return decode(path.read_text(encoding="utf-8-sig"))


def cases():
    task = read(ROOT / "task.json")
    result = {}
    for row in task["cases"]:
        uid = task["task"] + "/" + row["case"]
        ref = read(ROOT / "ground_truth" / uid / "answer.json")
        if ref["id"] != uid or uid in result:
            raise ValueError("Reference ID mismatch: " + uid)
        result[uid] = (ref["answer"]["events"], row["weight"], row["condition"])
    return result


def grade(row, keys):
    if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] not in keys:
        raise ValueError("Expected a known case ID")
    status = row.get("status", "ok")
    if status in ZERO and set(row) == {"id", "status"}:
        return Fraction(0), {"points": 0, "status": status}
    if status != "ok" or set(row) - {"id", "status", "answer"}:
        raise ValueError("Use {id, answer} or a reviewed zero status without an answer")
    answer = row.get("answer")
    if not isinstance(answer, dict) or set(answer) != {"events"}:
        raise ValueError("Expected an answer object containing events")
    return evaluate(keys[row["id"]][0], answer["events"])


def weighted(pairs):
    return pct(sum(value * w for value, w in pairs) / sum(w for _, w in pairs))


def batch(path, keys, details=False):
    results, ratios = {}, {}
    for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = decode(line)
            value, report = grade(row, keys)
            uid = row["id"]
            if uid in ratios:
                raise ValueError("Duplicate case: " + uid)
        except ValueError as e:
            raise ValueError(f"Line {n}: {e}") from e
        ratios[uid] = value
        results[uid] = report if details else report["points"]
    missing = sorted(set(keys) - set(ratios))

    def summary(ids):
        if any(i not in ratios for i in ids):
            return None
        return weighted([(ratios[i], keys[i][1]) for i in ids])

    by_condition = {v: summary([i for i in keys if keys[i][2] == v])
                    for v in sorted({a[2] for a in keys.values()})}
    return {"coverage": [len(results), len(keys)], "missing": missing,
            "task_points": summary(list(keys)), "condition_points": by_condition,
            "cases": results}


def examples(keys):
    samples = read(HERE / "examples.json")
    expected = {0, 50, 100}
    tested = {i: set() for i in keys}
    for sample in samples:
        uid = sample["id"]
        value, _ = grade({"id": uid, "answer": sample["answer"]}, keys)
        if 100*value != sample["points"]:
            raise ValueError(f"Worked example failed for {uid}: {pct(value)}")
        tested[uid].add(sample["points"])
    if len(samples) != 3*len(keys) or any(v != expected for v in tested.values()):
        raise ValueError("Incomplete worked examples")
    return {"examples_passed": len(samples), "cases": len(tested),
            "points_per_case": [100, 50, 0]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("examples", help="Check the worked examples (default)")
    run = sub.add_parser("one", help="Score one raw JSON array")
    run.add_argument("id", help="Qualified ID, e.g. g1_contact_recovery/A")
    run.add_argument("file", type=Path)
    many = sub.add_parser("batch", help="Grade a JSONL file, one result per case")
    many.add_argument("file", type=Path)
    many.add_argument("--details", action="store_true")
    sub.add_parser("pilots", help="Replay both archived pilot configurations")
    args = parser.parse_args()
    keys = cases()
    if args.action == "one":
        _, report = grade({"id": args.id, "answer": {"events": read(args.file)}}, keys)
    elif args.action == "batch":
        report = batch(args.file, keys, args.details)
    elif args.action == "pilots":
        report = {name: batch(HERE / file, keys) for name, file in
                  [("GPT-6.2 Astra Ultra", "pilot_62.jsonl"),
                   ("GPT-6.3 Astra Ultra", "pilot_63.jsonl")]}
    else:
        report = examples(keys)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        raise SystemExit(f"Scoring failed: {exc}")
