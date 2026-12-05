# Encrypted Fuzzy Delphi

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23930314.svg)](https://doi.org/10.5281/zenodo.23930314)

Expert consensus with **triangular fuzzy numbers** using the **fuzzy Delphi method**, where **nobody can read an individual expert's ballot** — not the server, not the organiser. Only the aggregate result is decrypted, and only when **enough committee members** (2 of 3) agree. Anyone can **recompute and verify** the server's aggregation. Cheating ballots are detected and discarded without revealing their content.

> **Status:** proof of concept (v0.5: protocol v0.4 plus a working web app). Simulated data, not yet reviewed by cryptographers, not yet tested with a real panel. Feedback and vulnerability reports are very welcome.

🇻🇳 [Bản tiếng Việt](README.vi.md)

---

## The problem

When experts are consulted (planning, healthcare, competition judging, project evaluation), participants often **follow the majority or their superiors**, or hold back for fear of being identified. Conventional "anonymous" ballots can still be read by whoever compiles them.

The **fuzzy Delphi method** lets experts answer on a linguistic scale (very low → very high), each level mapped to a **triangular fuzzy number** (a, b, c). Its core computations — fuzzy mean, centroid defuzzification, consensus distance — use only **addition, multiplication by constants and squaring**. These are exactly the operations that **fully homomorphic encryption (FHE)** handles most cheaply.

## What the system does

| Role | Task |
|---|---|
| **Expert** | Marks one of 5 levels per criterion. The ballot is **encrypted on their own device** before it is sent. |
| **Server** | Receives ciphertexts only. Validates ballots, maps them to fuzzy numbers, adds them into a histogram (how many experts chose each level of each criterion) — **entirely on ciphertexts**. Fuzzy means, defuzzified scores and consensus shares follow exactly from the decrypted histogram. |
| **Committee (3 members)** | Each holds one key share. **Any 2 of 3** can decrypt the result (v0.2; v0.1 required all 3). A single member alone obtains meaningless data. |
| **Auditor (anyone)** | Recomputes the aggregation from the published ciphertexts and checks it matches the server's claimed result. |

**Ballot validation:** experts submit a one-hot "pick 1 of 5" ballot (0/1). On the ciphertext, the server checks (1) the levels sum to 1 and (2) each entry satisfies x(x−1) = 0. The check is multiplied by random values: a valid ballot decrypts to 0, an invalid one to random noise — the committee learns which ballot is invalid but not what it contains. Since the server maps levels to fuzzy numbers itself, a ≤ b ≤ c is guaranteed by construction.

Fuzzy Delphi rules follow Chen (2000) and Cheng & Lin (2002): consensus when distance d ≤ 0.2 for ≥ 75% of experts; a criterion is kept when its defuzzified score ≥ 0.5. These are the defaults: the organizer can set the three thresholds per survey (Decision rules on the Organize page, `rules` in the create request). They are fixed at creation and published in `results.json`, and `server/audit.py` recomputes with them. A D1 database created before this setting needs `worker/migrations/0001_survey_rules.sql` once.

> ⚠️ **Security notice (v0.1–v0.2):** the ballot-validity check in `03`, `04` and `05` is **flawed**. It summed x(x−1) over the 5 levels before masking, so a non-one-hot ballot such as (2, b, c, 0, 0) with b + c = −1 and bc = 2 (mod p) passes the check. In tests this distorted the fuzzy mean by over 1,000× on a 0–1 scale. **Fixed in v0.3 (`07_public_validity.py`). Do not use earlier versions.**

## Current version: v0.5 — web app

v0.5 keeps the v0.4 protocol unchanged and wraps it in an app that a real panel can use:

| Part | Where | What it does |
|---|---|---|
| Web pages (EN/VI) | `web/` | Organiser creates a survey; experts vote; key holders hold their key; anyone views results. Ballots are encrypted in the browser with OpenFHE compiled to WebAssembly. |
| Key ceremony | `web/assets/ceremony.js`, `keyvault.js` | Key holders generate the joint key in their own browser. Each key file is locked with a passphrase; a 2-of-3 Shamir backup lets two holders stand in for an absent one. |
| API | `worker/` | Cloudflare Worker (KV + D1): surveys, roles, write-once bulletin board, ballots. Holds no secret keys. |
| Round processing | `server/round.py`, `server/finish.js`, `.github/workflows/round.yml` | Checks ballots and adds them into a per-criterion histogram of levels, on ciphertexts. Only the histogram is decrypted, never a per-expert value. Runs in a public GitHub workflow, so anyone can rerun it. |
| Public audit | `server/audit.py`, results page | Anyone can recompute a published round from the public board; experts can look up their receipt. |
| Batched validity check | `fdfhe/batch.py` | Opens one combined check per repetition instead of one per ballot; falls back to per-ballot checks only if a ballot is invalid. |
| Library and tests | `fdfhe/`, `tests/` | Python reference implementation, unit tests, soundness simulation, full end-to-end round in CI. |

The app-level changes, including the batched check (Theorem 1′) and the new gaps G11–G13, are described in [SECURITY.md §9](SECURITY.md#9-app-layer-v05--what-changes). **They are not yet reviewed.**

## Version history

The protocol evolved in steps, each kept as a standalone script in `delphi/` so every figure below can be reproduced. Only the newest protocol (`09_hardened.py`, used by the app) should be deployed.

### v0.4 (`delphi/09_hardened.py`) — hardened protocol, used by v0.5

Hardening based on the [security analysis](SECURITY.md). The protocol and all tests are unchanged; three settings change:

1. **Noise flooding on by default (G2).** Threshold decryption uses OpenFHE's `NOISE_FLOODING_MULTIPARTY` instead of the default `FIXED_NOISE_MULTIPARTY`, so partial decryptions no longer leak key-dependent noise. This is required for the ballot-privacy argument.
2. **Cryptographic mask derivation (G4).** Masks are derived with SHAKE-256 (domain-separated) and rejection sampling, giving exactly uniform values in [1, p − 1], instead of NumPy PCG64.
3. **5 validity-check repetitions (G5).** Each grinding attempt now succeeds with probability ≤ (p − 1)⁻⁵ ≈ 2⁻⁹⁷·⁹.

| Experts × Criteria | N | Upload per expert | Validation (5×) | All tests |
|---|---|---|---|---|
| 20 × 30 | 16,384 | 1,281 KB | 23.3 s | ✓ |
| 50 × 100 | 16,384 | 1,281 KB | 60.1 s | ✓ |

All tests = 3 cheating ballots caught (including the v0.2 exploit), no false positives, auditor recomputation matches, false accusations caught, pre-crafted ballots caught, exact aggregate. Mask sanity check: 200,000 samples all in [1, p − 1], mean 393,079 vs. expected 393,216.

**Cost of hardening:** upload grows from 385 KB to 1,281 KB per expert and validation is several times slower. For a panel of 50 experts this remains about a minute of server time. v0.3 (`07`) is kept for comparison but should not be used in deployment.

### v0.3 (`delphi/07_public_validity.py`)

1. **Fixed the validity-check flaw.** Each slot's x(x−1) is now masked by its own random value *before* summing, so every entry must satisfy x ∈ {0, 1}.
2. **Publicly verifiable ballot validation (Fiat–Shamir).** The masks are no longer secret values chosen by the server. They are derived from the SHA-256 of the entire bulletin board, **only after all ballots are locked**. Anyone can recompute the validity check; a cheater cannot know the masks in advance.
3. **Protection against grinding.** With p ≈ 786,433 a single check has a ~1/786,433 chance of being fooled, and the last submitter could re-encrypt millions of times until lucky. The check is repeated with **3 independent mask sets**, reducing this to ~10⁻¹⁸.

| Test (20 × 30 and 50 × 100, 2-of-3 decryption) | Result |
|---|---|
| Old check (v0.2): non-one-hot ballot passes | **Yes — vulnerability confirmed** |
| v0.3 catches all 3 cheating ballots (incl. the exploit) | ✓ |
| No false positives | ✓ |
| Auditor recomputes validity checks, hashes match | ✓ |
| Server falsely flags a valid ballot (edits its claim) | caught ✓ |
| Server swaps in another ballot's check ciphertext | caught ✓ |
| Cheater who **knows masks in advance** can craft a passing ballot | yes — which is why masks must come from the locked board |
| Same crafted ballot with board-derived masks | caught ✓ |
| Aggregate matches plaintext | ✓ |

Validation time (3 repetitions): 4.2 s for 20 × 30, 10.5 s for 50 × 100.

**Trade-off:** with public masks, the committee can infer the content of an **invalid** ballot (values are small, so they can be brute-forced). Valid ballots reveal nothing — their check is always 0. A cheater loses ballot privacy.

### v0.2 (`delphi/05_verifiable_tofn.py`)

Changes made in response to external review:

1. **2-of-3 threshold decryption** instead of 3-of-3. At setup each member Shamir-shares its key share with the others (OpenFHE `ShareKeys` / `RecoverSharedKey`). If one member is absent, the other two reconstruct the missing part and decrypt.
2. **Public verifiability against a cheating server.** Each expert keeps a receipt (SHA-256 of their ciphertext). The server publishes all ballots on a bulletin board. Because the aggregation is deterministic and uses no secrets, **anyone can recompute it** and compare with the server's published result. This catches a server that **drops a ballot** (an expert's receipt is missing) or **computes incorrectly** (recomputation mismatch).
3. **Shuffled consensus distances.** The server randomly permutes per-expert distances before decryption, so the committee sees the distribution of distances but cannot link a distance to a particular expert (assuming the server does not collude with the committee). **Replaced in v0.5 by histogram decryption:** each distance row was effectively the whole ballot (it can be inverted back to the expert's answers), so the committee now decrypts only the per-criterion level counts and no per-expert value at all.

| Experts × Criteria | Absent member | Upload | Total time | Cheaters caught | Exact | Audit matches | Dropped ballot caught | Wrong computation caught |
|---|---|---|---|---|---|---|---|---|
| 20 × 30 | #3 | 385 KB | 3.6 s | ✓ | ✓ | ✓ | ✓ | ✓ |
| 20 × 30 | #1 | 385 KB | 3.1 s | ✓ | ✓ | ✓ | ✓ | ✓ |
| 50 × 100 | #2 | 385 KB | 7.5 s | ✓ | ✓ | ✓ | ✓ | ✓ |
| 50 × 100 | none | 385 KB | 6.9 s | ✓ | ✓ | ✓ | ✓ | ✓ |

Total time covers validation, aggregation and all threshold decryptions (including key recovery for the absent member).

**Not covered by public verification in v0.2:** the ballot-validity check used secret random masks. **Addressed in v0.3.**

### Comparison with secret sharing (`delphi/06_baseline_secret_sharing.py`)

The same fuzzy-mean computation using **additive secret sharing** across 3 servers (the approach used by Prio and MPC systems):

| Experts × Criteria | Secret sharing: upload | Secret sharing: aggregation | FHE (v0.2): upload | FHE: total time |
|---|---|---|---|---|
| 20 × 30 | 1.8 KB | 0.6 ms | 385 KB | 3.6 s |
| 50 × 100 | 5.9 KB | 0.6 ms | 385 KB | 7.5 s |
| 50 × 800 | 46.9 KB | 1.6 ms | 385 KB | — |

**Honest conclusion: for the fuzzy mean alone, secret sharing is ~8–200× lighter and orders of magnitude faster.** The baseline does *not* include ballot validation (needs a Prio-style proof) or consensus distances (squaring needs secure multiplication, e.g. Beaver triples), so the real gap is smaller, but secret sharing still wins on cost.

| | Secret sharing (Prio/MPC) | This FHE design |
|---|---|---|
| Servers needed | **≥ 2–3 non-colluding servers run by different organisations** | **1 server** |
| Trust assumption | Servers must not collude | Committee threshold must not collude; server only needs to be verifiable |
| Squaring / validation | Extra interactive protocols between servers | Done locally on one server, no interaction |
| Cost | **Much lower** | Higher (385 KB, seconds) |
| Public verifiability of aggregation | Not straightforward | Yes (deterministic recomputation) |

**When FHE makes sense:** when it is hard to find several independent organisations willing to run non-colluding servers — e.g. a single association, festival or council that runs its own panel. When independent operators are available, secret sharing is the better engineering choice.

### v0.1 — measured results (`delphi/04_packed_final.py`)

OpenFHE, BFV, multiplicative depth 2, N = 8192, 3-party threshold decryption. A standard cloud machine, no GPU.

| Experts × Criteria | Upload per expert | Encryption | Validation | Aggregation | Cheaters caught | Matches plaintext |
|---|---|---|---|---|---|---|
| 15 × 20 | 385 KB | 6.5 ms | 0.6 s | 0.9 s | 2/2 | 100% |
| 50 × 100 | 385 KB | 6.4 ms | 2.1 s | 3.3 s | 2/2 | 100% |
| 50 × 800 | 385 KB | 9.7 ms | 2.4 s | 3.1 s | 2/2 | 100% |

- Repeated with 3 different datasets: 3/3 passed. No false positives when there are no cheaters.
- Two cheating strategies tested: stuffing 50 votes into one level; selecting two levels at once.
- Results are **exact** (integer arithmetic), not approximate.

#### Optimisation path

| Version | Approach | Upload per expert | Evaluation keys | Notes |
|---|---|---|---|---|
| `01_ckks_baseline.py` | CKKS reals, rotation keys | 836 KB | ~117 MB | approximate, server ~10 s |
| `02_bfv_integer.py` | BFV integers, split a/b/c, no rotation keys | 259 KB | ~0.4 MB | exact; no threshold, no validation |
| `03_threshold_anticheat.py` | + threshold decryption + ballot validation | 1,925 KB | — | 5 ciphertexts per expert |
| `04_packed_final.py` | Pack all 5 levels into 1 ciphertext | **385 KB** | — | v0.1 |
| `05_verifiable_tofn.py` | + 2-of-3 threshold, public verification, shuffling | **385 KB** | — | v0.2 (flawed validity check) |
| `07_public_validity.py` | + fixed validity check, public masks, 3 repetitions | **385 KB** | — | v0.3 |
| `09_hardened.py` | + noise flooding, SHAKE-256 masks, 5 repetitions | **1,281 KB** | — | **v0.4 (used by v0.5 app)** |

Compressing ciphertexts (zlib, lzma) gave no reduction (385 → 382 KB), as expected for high-entropy data.

## Security analysis

See **[SECURITY.md](SECURITY.md)**: threat model, proofs of ballot-validation soundness (Theorem 1, with a grinding bound) and verifiability against a cheating server (Theorem 2), a conditional proof sketch for ballot privacy, and the list of open gaps. Noise flooding, cryptographic mask derivation and 5 repetitions are enabled from **v0.4**. Section 9 covers the v0.5 app layer.

## Known limitations

1. ~~Server dropping ballots or computing incorrectly is not detected.~~ **Addressed in v0.2** via receipts and public recomputation; the validity check became publicly verifiable in **v0.3**.
2. The committee learns **which submission was invalid**. ~~It also learns each expert's distance from consensus~~ — since v0.5 only the per-criterion histogram of levels is decrypted, so answers are no longer linked across criteria or rounds.
3. ~~Only 3-of-3.~~ **v0.2 supports 2-of-3.** Larger t-of-n configurations are untested. Any 2 colluding members can decrypt individual ballots — this is inherent to a 2-of-3 threshold.
4. No protection yet against experts submitting **maliciously crafted ciphertexts** (not honestly generated encryptions). This would require zero-knowledge proofs of correct encryption — open work.
5. Cost is much higher than secret sharing (see comparison).
6. Simulated data; no independent security review.
7. **Code delivery (G11):** experts and key holders trust the JavaScript and WebAssembly the site serves. Partly addressed: each release publishes SHA-256 hashes of `web/` (`scripts/release_manifest.py --verify`) and a strict CSP blocks third-party scripts. A self-hosting guide and an offline holder tool are still open.
8. **Link tokens (G12):** anyone holding a role link acts in that role.

## Prior work

A search (November 2026) found **no prior work** on fuzzy Delphi over homomorphically encrypted data. The individual building blocks are well known:

- **Validating client submissions without revealing them** for aggregate statistics: **Prio** (Corrigan-Gibbs & Boneh, NSDI 2017) — using secret sharing rather than FHE.
- **Secure multi-party summation**, electronic voting: long established.
- **Threshold decryption, SIMD packing**: standard OpenFHE features.

The contribution here is **assembling these into a complete, working fuzzy Delphi pipeline**, with measurements. It is an application and systems contribution, not a new cryptographic technique. **If you know of related work, please open an issue.**

## `exploration/` — earlier attempts (including negative results)

Before fuzzy Delphi, the project tried using fuzzy logic to make FHE lighter for **credit scoring** (German Credit dataset, UCI).

| Experiment | Finding |
|---|---|
| `credit_01`: 8-level fuzzy rules (BFV) vs exact model (CKKS) | ~90% smaller than CKKS with sigmoid, but only ~62% smaller than a minimal CKKS design. Most of the gain comes from dropping the sigmoid, not from "fuzziness". |
| `credit_02`: triangular soft membership vs hard binning | AUC 0.767 vs 0.766 — within noise. **No benefit.** |
| `credit_03`: packing many records into one ciphertext | 51× smaller, ~220× faster, 100% matching results. This is standard SIMD batching, **not new**. |

Lesson: combining "fuzzy logic + FHE" generically produces nothing new. A valuable result appeared only when choosing a problem that **already uses fuzzy numbers natively** (fuzzy Delphi).

To run, download the data into `exploration/german.data`:
```bash
curl -L -o exploration/german.data https://raw.githubusercontent.com/selva86/datasets/master/GermanCredit.csv
```

## Installation and usage

```bash
pip install -r requirements.txt          # app, fdfhe library and tests; OpenFHE wheels: Ubuntu 24.04 + Python 3.12 or 22.04 + 3.10
pip install -r requirements-exploration.txt   # also the TenSEAL/pandas/scikit-learn experiments
pip install -e .                          # optional: import fdfhe from anywhere
python delphi/09_hardened.py              # current protocol (v0.4, used by the v0.5 app)
python delphi/07_public_validity.py       # v0.3
python delphi/05_verifiable_tofn.py       # v0.2
python delphi/06_baseline_secret_sharing.py   # secret-sharing comparison
python delphi/04_packed_final.py          # v0.1
python delphi/02_bfv_integer.py           # simple BFV version (TenSEAL)
python -m pytest tests/test_fdfhe.py      # library tests
```

Run the web app locally (Node 22, Python 3.12):

```bash
cd worker && npm ci
npm run db:local                          # create the local D1 database
npm run dev                               # API and web pages on http://127.0.0.1:8787
bash tests/ci_e2e.sh                      # from the repo root: API tests and a full end-to-end round
```

## How this was made

The idea, direction and problem choices are by **Tuda** (ceo@dottheworld.com). The code was written and run with the help of an AI assistant (Claude, Anthropic). Every figure in this README is the actual output of the code in this repository.

## License

MIT — see `LICENSE`.
