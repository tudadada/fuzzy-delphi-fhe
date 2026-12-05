"""Independent audit of a published round. Needs no key and no token: only the public board.

  python server/audit.py <survey> [--round R] [--receipt HEX]

Recomputes every ciphertext the server asked the key holders to open (validity checks and the
tally), compares them with the hashes on the board, fuses the published partial decryptions and
recomputes results.json. Exit code 0 = every check passed.

Not covered (open gap G3): whether each key holder's partial decryption is honest. The fused
values are checked against results.json, but a dishonest holder could still shift them.
"""
import argparse, hashlib, json, os, sys
import numpy as np
import openfhe
from openfhe import BINARY

sys.path.insert(0, os.path.dirname(__file__))
import round as R   # noqa: E402  (server/round.py: board client and batch layout)
import fdfhe   # noqa: E402
from fdfhe.batch import combined_checks, per_ballot_checks   # noqa: E402
from fdfhe.params import REPS   # noqa: E402


class Audit:
    def __init__(self):
        self.failed = 0

    def check(self, ok, what, detail=""):
        print(f"[{'ok' if ok else 'FAIL'}] {what}" + (f": {detail}" if detail and not ok else ""))
        self.failed += not ok
        return ok


def _listing(sid, r, b):
    path = f"rounds/{r}/server/batch{b}/list.json"
    return json.loads(R.get_file(sid, path)) if R.exists(sid, path) else None


def _same_batch(a, sid, r, b, listing, items):
    """Recomputed ciphertexts must hash to the listing, and the listing to the files on the board."""
    if not a.check(len(items) == len(listing["items"]), f"batch{b}: {len(items)} ciphertexts",
                   f"board lists {len(listing['items'])}"):
        return
    bad = []
    for n, ((ct, info), it) in enumerate(zip(items, listing["items"])):
        h = hashlib.sha256(openfhe.Serialize(ct, BINARY)).hexdigest()
        on_board = hashlib.sha256(R.get_file(sid, f"rounds/{r}/server/batch{b}/{it['name']}")).hexdigest()
        labels = {k: v for k, v in it.items() if k not in ("name", "sha256")}
        if h != it["sha256"] or on_board != it["sha256"] or labels != info:
            bad.append(n)
    a.check(not bad, f"batch{b}: recomputed ciphertexts and their labels match the board", f"items {bad}")


def audit(sid, r=None, receipt=None):
    a = Audit()
    s = R.get_json(f"/api/s/{sid}")
    if r is None:
        r = s["round"] if s["status"] == "published" else s["round"] - 1
    if r < 1 or not R.exists(sid, f"rounds/{r}/results.json"):
        raise SystemExit(f"round {r} has no published results")
    res = json.loads(R.get_file(sid, f"rounds/{r}/results.json"))
    l1 = _listing(sid, r, 1)
    K = l1["K"]
    if not any(it["kind"] == "tally" for it in l1["items"]):
        raise SystemExit("this round was processed in the pre-tally format (S + D2); audit.py checks tally rounds only")
    print(f"survey {sid}, round {r}, {K} criteria")

    # 1. ballot population: what batch1 used must be on the board, in board order
    board = [b["receipt"] for b in R.get_json(f"/api/s/{sid}/board?round={r}")["ballots"]]
    used = l1["receipts"]
    dropped = [d["receipt"] for d in l1["dropped"]]
    a.check(set(used + dropped) <= set(board), f"{len(used)} counted + {len(dropped)} dropped ballots are on the board",
            f"missing {sorted(set(used + dropped) - set(board))}")
    a.check([x for x in board if x in set(used)] == used, "batch1 keeps the board's order")
    # A ballot file can only be written by the ballot request itself, while voting is open, so every ballot on
    # the board must be in batch1. One that isn't was left out of the count.
    late = [x for x in board if x not in set(used + dropped)]
    a.check(not late, "every ballot on the board was counted or dropped", f"left out {late}")

    cc, _ = R.load_context(sid)
    ballots, receipts, redropped = R.load_ballots(sid, {"round": r}, cc, used + dropped)
    a.check(receipts == used, "every counted ballot downloads, matches its receipt and parses")
    a.check(sorted(d["receipt"] for d in redropped) == sorted(dropped), "dropped ballots are really unreadable")
    seed = fdfhe.board_seed(receipts)
    a.check(seed.hex() == l1["seed"], "validity masks come from the locked board (seed)")

    # 2. batch1: combined checks + tally of every ballot
    items = [(c, {"kind": "combined", "rep": rep}) for rep, c in enumerate(combined_checks(cc, K, ballots, seed))]
    items += R.aggregate_items(cc, K, ballots, list(range(len(ballots))))
    _same_batch(a, sid, r, 1, l1, items)
    vals = R._fuse_batch(sid, cc, r, 1, l1["items"], K)
    if not a.check(vals is not None, "batch1: partial decryptions from all 3 key positions are on the board"):
        return a
    final, invalid = (l1, vals), []
    if any(np.any(vals[i] != 0) for i, it in enumerate(l1["items"]) if it["kind"] == "combined"):
        # 3. a combined check fired: per-ballot checks, then a tally over the valid ballots
        l2, l3 = _listing(sid, r, 2), _listing(sid, r, 3)
        if not a.check(l2 is not None and l3 is not None, "a check fired, so batch2 and batch3 are on the board"):
            return a
        checks = per_ballot_checks(cc, K, ballots, seed)
        _same_batch(a, sid, r, 2, l2, [(checks[i][rep], {"kind": "check", "ballot": i, "rep": rep})
                                       for i in range(len(ballots)) for rep in range(REPS)])
        v2 = R._fuse_batch(sid, cc, r, 2, l2["items"], K)
        if not a.check(v2 is not None, "batch2: partial decryptions are on the board"):
            return a
        invalid = sorted({it["ballot"] for i, it in enumerate(l2["items"]) if np.any(v2[i] != 0)})
        good = [i for i in range(len(ballots)) if i not in invalid]
        a.check(l3["invalid"] == invalid and l3["included"] == good, f"batch3 excludes exactly the invalid ballots {invalid}")
        _same_batch(a, sid, r, 3, l3, R.aggregate_items(cc, K, ballots, good))
        v3 = R._fuse_batch(sid, cc, r, 3, l3["items"], K)
        if not a.check(v3 is not None, "batch3: partial decryptions are on the board"):
            return a
        final = (l3, v3)
    else:
        a.check(not R.exists(sid, f"rounds/{r}/server/batch2/list.json"), "no check fired and no fallback batch was run")

    # 4. results.json from the fused tally
    lst, v = final
    H = next(v[i] for i, it in enumerate(lst["items"]) if it["kind"] == "tally")
    rules = fdfhe.survey_rules(s.get("rules"))
    a.check(res.get("rules", rules) == rules, "results.json uses the survey's decision rules", f"{res.get('rules')} vs {rules}")
    a.check(res["criteria"] == fdfhe.summarize(H, K, rules), "results.json criteria = summary of the decrypted tally")
    a.check(res["voted"] == len(used) + len(dropped) and res["invalid"] == len(invalid) + len(dropped),
            f"results.json counts: voted {res['voted']}, invalid {res['invalid']}")

    if receipt:
        x = receipt.lower().replace("-", "").replace(" ", "")
        hit = [y for y in board if y.startswith(x)] if len(x) >= 16 else []
        if len(hit) != 1:
            a.check(False, f"receipt {receipt} is on the board", "not found" if not hit else "ambiguous")
        elif hit[0] in dropped:
            a.check(False, f"receipt {receipt} was counted", "dropped as unreadable")
        elif hit[0] in late:
            a.check(False, f"receipt {receipt} was counted", "left out of batch1")
        else:
            i = used.index(hit[0])
            a.check(i not in invalid, f"receipt {receipt} is ballot #{i} and was counted", "marked invalid")
    print("[note] not checked: honesty of each partial decryption (gap G3)")
    print("AUDIT OK" if not a.failed else f"AUDIT FAILED: {a.failed} check(s)")
    return a


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("survey")
    ap.add_argument("--round", type=int)
    ap.add_argument("--receipt")
    args = ap.parse_args()
    sys.exit(1 if audit(args.survey, args.round, args.receipt).failed else 0)
