"""Plain arithmetic on the decrypted histogram. No secrets here."""
import numpy as np
from .params import CONSENSUS_DISTANCE, CONSENSUS_SHARE, KEEP_THRESHOLD, LV, TFN


def summarize(H_dec, K: int):
    """H_dec: decrypted tally, slot l*K + k = experts who chose level l for criterion k.

    Returns one dict per criterion with the fuzzy mean (0..1), defuzzified score,
    share of experts within the consensus distance, and the keep/consensus verdicts.
    """
    C = np.asarray(H_dec, dtype=np.int64)[:LV * K].reshape(LV, K)   # counts per level and criterion
    G = int(C[:, 0].sum())
    if G <= 0 or np.any(C < 0) or np.any(C.sum(0) != G):
        raise ValueError("tally is not a histogram of whole ballots")
    S = TFN.T @ C                                           # (3, K): sums on the 0..4 grid
    mean = S / (4 * G)
    score = mean.mean(0)                                    # (l + m + u) / 3
    # squared distance of an expert at level l, times 16 G^2, exactly as integers
    D2 = ((G * TFN[:, :, None] - S[None]) ** 2).sum(1)      # (LV, K)
    near = np.sqrt(D2 / (3 * 16 * G * G)) <= CONSENSUS_DISTANCE + 1e-12
    share = (C * near).sum(0) / G
    out = []
    for k in range(K):
        out.append({
            "criterion": k,
            "fuzzy_mean": [round(float(x), 4) for x in mean[:, k]],
            "score": round(float(score[k]), 4),
            "agree_share": round(float(share[k]), 4),
            "consensus": bool(share[k] >= CONSENSUS_SHARE),
            "keep": bool(score[k] >= KEEP_THRESHOLD),
        })
    return out

