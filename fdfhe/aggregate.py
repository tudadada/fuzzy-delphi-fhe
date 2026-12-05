"""Deterministic public aggregation. Anyone can rerun it on the published ciphertexts.

tally() adds the one-hot ballots: slot l*K + k of the result = how many experts chose level l
for criterion k. The committee decrypts only this histogram. Fuzzy means and consensus shares
follow from it exactly (results.summarize), and no per-expert value is ever decrypted.
"""


def tally(cc, ballots):
    if not ballots:
        raise ValueError("no valid ballots to aggregate")
    acc = ballots[0]
    for ct in ballots[1:]:
        acc = cc.EvalAdd(acc, ct)
    return acc
