"""SHA-256 manifest of the site, so anyone can check that a deployment serves exactly a tagged release (G11).

  python scripts/release_manifest.py > SHA256SUMS            manifest of web/ in this checkout
  python scripts/release_manifest.py --verify https://site    compare a live deployment with this checkout
  python scripts/release_manifest.py --verify https://site --sums SHA256SUMS   ... or with a release's manifest
"""
import argparse, hashlib, os, sys, urllib.request

# Look like a browser: a host that recognised the checker could serve it the release and voters something else.
# It can still tell checks apart by network or timing, so also compare from a voter's own connection.
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
SKIP = {"_headers"}   # served as HTTP headers, not as a file


def manifest():
    out = {}
    for root, _, files in os.walk(WEB):
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), WEB).replace(os.sep, "/")
            if rel not in SKIP:
                with open(os.path.join(root, f), "rb") as fh:
                    out[rel] = hashlib.sha256(fh.read()).hexdigest()
    return dict(sorted(out.items()))


def read_sums(path):
    with open(path) as fh:
        return {name: h for h, name in (line.split(None, 1) for line in fh.read().split("\n") if line.strip())}


def verify(base, sums):
    if not any(rel.endswith(".html") for rel in sums):
        print("manifest lists no pages; nothing would be checked")
        return 1
    bad = 0
    for rel, want in sums.items():
        req = urllib.request.Request(f"{base.rstrip('/')}/{rel}", headers={"user-agent": BROWSER_UA})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                got = hashlib.sha256(r.read()).hexdigest()
        except Exception as e:
            got = f"error: {e}"
        if got != want:
            bad += 1
            print(f"DIFFERS {rel}: {got}")
    print(f"{len(sums) - bad}/{len(sums)} files match" + ("" if not bad else f"; {bad} differ"))
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--verify", metavar="URL")
    ap.add_argument("--sums", metavar="FILE")
    a = ap.parse_args()
    sums = read_sums(a.sums) if a.sums else manifest()
    if a.verify:
        sys.exit(1 if verify(a.verify, sums) else 0)
    sys.stdout.write("".join(f"{h}  {rel}\n" for rel, h in sums.items()))
