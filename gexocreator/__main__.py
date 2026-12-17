import argparse, os, sys
from .core.project import Project
from .core.pipeline import run_all, MissingKey


def main():
    ap = argparse.ArgumentParser(prog="gexocreator")
    ap.add_argument("idea"); ap.add_argument("--lang", default="en", choices=["en", "ar"])
    ap.add_argument("--aspect", default="16:9"); ap.add_argument("--out", default="output")
    ap.add_argument("--scenes", type=int, default=5); ap.add_argument("--demo", action="store_true", help="offline mock Gemini")
    ap.add_argument("--host", help="render host URL (offload rendering)"); ap.add_argument("--token", default=os.environ.get("GEXO_HOST_TOKEN"))
    a = ap.parse_args()
    if a.host:
        from .server.client import render_remote
        os.makedirs(a.out, exist_ok=True); o = os.path.join(a.out, "remote.mp4")
        print(render_remote(a.host, a.idea, o, a.token, a.lang, a.aspect, a.scenes, a.demo, lambda s, f: print(s if f is None else f"{s} {f:.0%}", file=sys.stderr))); return
    p = Project.load(a.idea) if a.idea.endswith('.json') else Project(idea=a.idea, lang=a.lang, aspect=a.aspect)
    try:
        p = run_all(p, a.out, a.demo, lambda s, f: print(s if f is None else f"{s} {f:.0%}", file=sys.stderr), a.scenes)
    except MissingKey as e:
        # Measured 2026-12-17: an install with no key met a traceback whose last line was
        # "MissingKey: missing API key". The sentence for this already existed in core/errors.py and the UI
        # already used it; the command line was the one place that never did.
        from .core.errors import friendly
        print(friendly(e, a.lang), file=sys.stderr)
        sys.exit(2)
    print(p.video_path)
    # What it cost, from the numbers the API itself returned. The tokens are what was measured; the money is
    # arithmetic on a dated rate table, and it says so. A model with no published rate says "price unknown"
    # rather than a number that looks like a bill.
    if getattr(p, "usage", None):
        from .core.pricing import RATES_READ_ON, RATES_SOURCE
        tin = sum(c.get("tokens_in", 0) for c in p.usage)
        tout = sum(c.get("tokens_out", 0) for c in p.usage)
        print(f"spent: {tin} tokens in, {tout} out across {len(p.usage)} call(s)", file=sys.stderr)
        cost = getattr(p, "cost", {}) or {}
        if cost.get("unknown_models"):
            print("cost: price unknown for " + ", ".join(cost["unknown_models"])
                  + f" (rates read {RATES_READ_ON}, {RATES_SOURCE})", file=sys.stderr)
        if cost.get("total_usd") or not cost.get("unknown_models"):
            print(f"cost: ${cost.get('total_usd', 0):.4f} from rates read {RATES_READ_ON} ({RATES_SOURCE}); "
                  "computed, not a bill", file=sys.stderr)


if __name__ == "__main__":
    main()
