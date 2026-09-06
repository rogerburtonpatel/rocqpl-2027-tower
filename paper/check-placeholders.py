#!/usr/bin/env python3
"""List the numbers the paper still has as placeholders.

Every figure the paper states is a macro defined once in data/numbers.tex. An
unfilled one has a \\PH{...} body and renders in the PDF as its own name in
caps. This script reports which are unfilled and which sections use them, so
the data pass knows what is still owed and the typesetting pass knows what is
still blank.

    ./check-placeholders.py          list unfilled, exit 1 if any remain
    ./check-placeholders.py --all    list every number, filled or not
"""
import os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
NUMBERS = os.path.join(HERE, "data", "numbers.tex")
SCANNED = [os.path.join(HERE, d) for d in ("sections", "figures")]

defs = {}
for line in open(NUMBERS):
    m = re.match(r'\s*\\newcommand\{\\([A-Z]+)\}\{(.*)\}\s*$', line)
    if m:
        name, body = m.group(1), m.group(2)
        ph = re.match(r'\\PH\{([A-Z-]+)\}$', body)
        defs[name] = ph.group(1) if ph else None      # None == filled

uses = collections.defaultdict(list)
for d in SCANNED:
    for f in sorted(os.listdir(d)):
        if not f.endswith(".tex"):
            continue
        text = open(os.path.join(d, f)).read()
        for name in defs:
            if re.search(r'\\' + name + r'(\{\}|\b)', text):
                uses[name].append(f)

show_all = "--all" in sys.argv
unfilled = [n for n, ph in defs.items() if ph is not None]
unused = [n for n in defs if not uses[n]]

for name in defs:
    ph = defs[name]
    if ph is None and not show_all:
        continue
    where = ", ".join(u.split("-", 1)[-1][:-4] for u in uses[name]) or "UNUSED"
    mark = "     " if ph is None else "TODO "
    print(f"  {mark}{(ph or name):26s} {where}")

print(f"\n{len(defs)-len(unfilled)}/{len(defs)} numbers filled")
if unused:
    print(f"defined but never used: {', '.join(sorted(unused))}")
sys.exit(1 if unfilled else 0)
