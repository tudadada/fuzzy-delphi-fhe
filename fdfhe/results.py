"""Plain arithmetic on the decrypted histogram. No secrets here."""
import numpy as np
from .params import LV, TFN, survey_rules


def summarize(H_dec, K: int, rules=None):
    """H_dec: decrypted tally, slot l*K + k = experts who chose level l for criterion k.

    Returns one dict per criterion with the fuzzy mean (0..1), defuzzified score,
    share of experts within the consensus distance, and the keep/consensus verdicts.
    rules: the survey's {keep, distance, share}; missing values use the defaults.
    """
    R = survey_rules(rules)
    C = np.asarray(H_dec, dtype=np.int64)[:LV * K].reshape(LV, K)   # counts per level and criterion
    G = int(C[:, 0].sum())
    if G <= 0 or np.any(C < 0) or np.any(C.sum(0) != G):
        raise ValueError("tally is not a histogram of whole ballots")
    S = TFN.T @ C                                           # (3, K): sums on the 0..4 grid
    mean = S / (4 * G)
    score = mean.mean(0)                                    # (l + m + u) / 3
    # squared distance of an expert at level l, times 16 G^2, exactly as integers
    D2 = ((G * TFN[:, :, None] - S[None]) ** 2).sum(1)      # (LV, K)
    near = np.sqrt(D2 / (3 * 16 * G * G)) <= R["distance"] + 1e-12
    share = (C * near).sum(0) / G
    out = []
    for k in range(K):
        out.append({
            "criterion": k,
            "fuzzy_mean": [round(float(x), 4) for x in mean[:, k]],
            "score": round(float(score[k]), 4),
            "agree_share": round(float(share[k]), 4),
            "consensus": bool(share[k] >= R["share"] - 1e-12),
            "keep": bool(score[k] >= R["keep"] - 1e-12),
        })
    return out


def summarize_distances(S_dec, D2_dec, G: int, rules=None):
    """Pre-tally format, kept only to publish rounds that were opened before the upgrade."""
    R = survey_rules(rules)
    S_dec = np.asarray(S_dec, dtype=np.float64)
    mean = S_dec / (4 * G)
    score = mean.mean(0)
    dist = np.sqrt(np.clip(np.asarray(D2_dec, dtype=np.float64), 0, None) / (3 * 16 * G * G))
    share = (dist <= R["distance"] + 1e-12).mean(0)
    return [{"criterion": k, "fuzzy_mean": [round(float(x), 4) for x in mean[:, k]], "score": round(float(score[k]), 4),
             "agree_share": round(float(share[k]), 4), "consensus": bool(share[k] >= R["share"] - 1e-12),
             "keep": bool(score[k] >= R["keep"] - 1e-12)} for k in range(S_dec.shape[1])]
