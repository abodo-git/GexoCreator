import argparse, os, sys
from .core.project import Project
from .core.pipeline import run_all


def main():
    ap = argparse.ArgumentParser(prog="gexocreator")
    ap.add_argument("idea"); ap.add_argument("--lang", default="en", choices=["en", "ar"])
    ap.add_argument("--aspect", default="16:9"); ap.add_argument("--out", default="output")
    ap.add_argument("--scenes", type=int, default=5); ap.add_argument("--demo", action="store_true", help="offline mock Gemini")
    a = ap.parse_args()
    p = Project.load(a.idea) if a.idea.endswith('.json') else Project(idea=a.idea, lang=a.lang, aspect=a.aspect)
    p = run_all(p, a.out, a.demo, lambda s, f: print(f"{s} {f:.0%}", file=sys.stderr), a.scenes)
    print(p.video_path)


if __name__ == "__main__":
    main()
