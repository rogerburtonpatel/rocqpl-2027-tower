#!/usr/bin/env python3
"""
paco
  ↓ ⍺
old-verbose 		A->		new-verbose
↓B							↓B’

old-optimized 	     A’->		new-optimized

⍺ is the first attempt. it is all the original improvements.
⍺ x B is the theoretical best over paco we could have done without the new coinduction lib.
⍺ x A is how much better we did from the first attempt via the new lib
a x A x B' = ⍺ x B x A' is how much we improved originally from paco

usage
  collect-data.py                 every corner and arrow, validate, write csv
  collect-data.py A B'            those arrows and the corners they need
  collect-data.py PACO NEWO       those corners
  collect-data.py --buildtime     time the builds instead, best of 3 rounds
  collect-data.py --library       compare the coinduction libraries, off the diagram
"""

import csv, os, re, shutil, subprocess, sys, tempfile, time

HERE   = os.path.dirname(os.path.abspath(__file__))
ROOT   = os.path.dirname(os.path.dirname(HERE))
ITREES = os.path.join(ROOT, "InteractionTrees")
PACO   = os.path.join(ROOT, "itrees-old/InteractionTrees")
COIND  = os.path.join(ROOT, "companion-and-tower")
POUS   = os.path.join(ROOT, "pous-coinduction")
PACOLIB = os.path.expanduser("~/.opam/default/lib/coq/user-contrib/Paco")
PORT_ROOT = "d34881b"

NODES = [("PACO", "paco",          PACO,   "bd356ec"),
         ("OLDV", "old-verbose",   ITREES, "bench/oldlib-verbose"),
         ("NEWV", "new-verbose",   ITREES, "bench/newlib-verbose"),
         ("OLDO", "old-optimized", ITREES, "bench/oldlib-optimized"),
         ("NEWO", "new-optimized", ITREES, "bench/newlib-optimized")]
ARROWS = [("alpha", "PACO", "OLDV"), ("A",  "OLDV", "NEWV"),
          ("B",     "OLDV", "OLDO"), ("A'", "OLDO", "NEWO"),
          ("B'",    "NEWV", "NEWO")]
PATHS  = [("⍺ x B",      ["alpha", "B"],       "the best reachable without the new library"),
          ("⍺ x A",      ["alpha", "A"],       "the new library alone"),
          ("⍺ x A x B'", ["alpha", "A", "B'"], "paco to new-optimized")]

SCOPES   = [("main", ["theories"]), ("main+extra", ["theories", "extra"])]
MEASURES = ["proof chars", "def chars", "wrapper chars", "wrapper defs"]
COLUMNS  = [(m, s) for m in MEASURES for s, _ in SCOPES]
REPO = {slot: (repo, rev) for slot, _, repo, rev in NODES}
NAME = {slot: label for slot, label, _, _ in NODES}
ENDS = {a: (f, t) for a, f, t in ARROWS}


# ===========================================================================
# THE TACTIC LIST
#
# Tactics that exist only to drive the coinduction library, whichever library
# that is. Two tables, not five. paco keeps its own because eret, etau, evis
# and ebind are euttG combinators there and unrelated constructor shortcuts in
# every port. The four ITrees corners share one table, the union of the old
# and new lists, because new-verbose still defines iunfold, to_rmon, runstep
# and step_ and a new-only list would skip them. Renamed tactics keep both
# spellings in one family, icbn became down and under_forall' became
# under_forall. A listed name absent from a corner counts zero and is reported.
#
# Not counted anywhere, because a development would need them whatever it was
# built on: sinv, simpobs_subst, apply_foralls, solve_eqitF, taul, taur, taus,
# genret, gentau, genvis, auto_ctrans, by_coinduction, pi_solve.
# ===========================================================================

PACO_TACTICS = {
    "pcofix":         ["pcofix", "pcofix_", "pcofix_with", "apply_paco_acc"],
    "gpaco":          ["gpaco", "gpaco_"],
    "ecofix":         ["ecofix"],       "einit":  ["einit"],
    "efinal":         ["efinal"],       "ebase":  ["ebase"],
    "eret":           ["eret"],         "etau":   ["etau"],
    "evis":           ["evis"],         "estep":  ["estep"],
    "ebind":          ["ebind"],        "edrop":  ["edrop"],
    "gfinal_with":    ["gfinal_with"],
    "pmonauto_itree": ["pmonauto_itree"],
    "unfold_eqit":    ["unfold_eqit"],  "fold_eqitF": ["fold_eqitF"],
    "unfold_rutt":    ["unfold_rutt"],  "fold_ruttF": ["fold_ruttF"],
    "fold_eutt":      ["fold_eutt"],    "fold_secure": ["fold_secure"],
}

ITREES_TACTICS = {
    "step":            ["step", "step in", "step_", "step_in"],
    "unstep":          ["unstep", "unstep in", "unstep_in"],
    "rstep":           ["rstep", "rstep in"],
    "runstep":         ["runstep", "runstep in"],
    "simple_step":     ["simple_step"],
    "coinduction":     ["coinduction"],
    "icoinduction":    ["icoinduction"],
    "tower induction": ["tower induction", "tower_induction", "clear_old_chain"],
    "monauto":         ["monauto", "apply_leq", "induct_on_premise"],
    "inf_closed_auto": ["inf_closed_auto", "inf_closed_final_auto",
                        "inf_closed_forall_auto", "inf_closed_impl_auto"],
    "to_mon":          ["to_mon", "to_mon in", "to_mon_core", "to_mon_in"],
    "to_rmon":         ["to_rmon", "to_rmon in", "to_rmon_core", "to_rmon_in"],
    "to_mon_s":        ["to_mon_s"],
    "iunfold":         ["iunfold", "iunfold in", "iunfold in *", "iunfold_all",
                        "iunfold_in"],
    "iunfold_coind":   ["iunfold_coind"],
    "runfold":         ["runfold", "runfold_in"],
    "fold_rutt":       ["fold_rutt", "fold_rutt_in"],
    "refold":          ["refold", "refold in", "refold_in"],
    "down":            ["down", "down in", "down in *", "down_in",
                        "icbn", "icbn in", "icbn in *", "icbn_in"],
    "rcbn":            ["rcbn", "rcbn in", "rcbn in *", "rcbn_in"],
    "bcbn":            ["bcbn"],
    "euttsimpl":       ["euttsimpl"],
    "under_forall":    ["under_forall'", "under_forall"],
}

WANTED = {slot: {n for ns in (PACO_TACTICS if slot == "PACO" else
                              ITREES_TACTICS).values() for n in ns}
          for slot in NAME}


# ===========================================================================
# Reading a .v file
# ===========================================================================

# Blanks out (* ... *) and "...", keeping every character position.
def strip_comments(src):
    out, i, depth, n = list(src), 0, 0, len(src)
    while i < n:
        if depth == 0 and src.startswith('"', i):
            i += 1
            while i < n and not src.startswith('"', i):
                i += 1
            i += 1
        elif src.startswith("(*", i):
            depth, out[i], out[i + 1] = depth + 1, " ", " "
            i += 2
        elif src.startswith("*)", i) and depth:
            depth, out[i], out[i + 1] = depth - 1, " ", " "
            i += 2
        else:
            if depth and src[i] != "\n":
                out[i] = " "
            i += 1
    return "".join(out)


# Yields (start, end) for each top level command. A '.' ends one only at
# bracket depth zero, outside a string, and before whitespace, so neither
# ITree.Core nor "coq-coinduction.plugin" ends one.
def commands(clean):
    i = depth = 0
    start, n = 0, len(clean)
    while i < n:
        c = clean[i]
        if c == '"':
            i += 1
            while i < n and clean[i] != '"':
                i += 2 if clean[i] == "\\" else 1
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "." and depth <= 0 and (i + 1 >= n or clean[i + 1] in " \t\r\n"):
            yield start, i + 1
            depth, start = 0, i + 1
        i += 1


# Non blank lines and their characters, comments already gone.
def size(text):
    ls = [l.strip() for l in text.split("\n") if l.strip()]
    return len(ls), sum(len(l) for l in ls)


# The command with any #[...] attributes and Global style modifiers removed.
def head(cmd):
    return re.sub(r'^(?:#\[[^\]]*\]\s*|(?:Global|Local|Polymorphic|Monomorphic|'
                  r'Cumulative|NonCumulative|Private|Program|Existing)\s+)*',
                  '', cmd.lstrip())


# The name a user types for a tactic definition, or None. Tactic Notation
# "step" "in" ident(h) is called `step in`.
def tactic_name(cmd):
    s = head(cmd)
    m = re.match(r'Ltac\s+([A-Za-z_][A-Za-z0-9_\']*)', s)
    if m:
        return m.group(1)
    if re.match(r'Tactic\s+Notation\b', s):
        w = re.findall(r'"([^"]*)"', s.split(":=")[0])
        return " ".join(w) if w else None
    return None


# True if the command is a statement, or a Definition given by tactics rather
# than by a top level ':='.
def opens_proof(cmd):
    s = head(cmd)
    if re.match(r'(Theorem|Lemma|Fact|Remark|Goal|Corollary|Proposition|Property'
                r'|Example|Next Obligation|Obligation)\b', s):
        return True
    if not re.match(r'(Definition|Fixpoint|CoFixpoint|Instance)\b', s):
        return False
    depth = 0
    for i, c in enumerate(cmd):
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == 0 and cmd[i:i + 2] == ":=":
            return False
    return True


CLOSER = re.compile(r'\b(Qed|Defined|Save|Abort|Admitted)\b[^.]*\.')


# Counts one file. Returns the four measures plus code lines, and the names of
# every tactic it defines. A line holding both a statement and its proof has
# its characters split between def and proof.
def count_file(path, wanted):
    clean = strip_comments(open(path, encoding="utf-8", errors="replace").read())
    proof = bytearray(len(clean))
    names, tchars, tdefs = [], 0, 0
    for start, end in commands(clean):
        cmd = clean[start:end]
        name = tactic_name(cmd)
        if name:
            names.append(name)
            if name in wanted:
                tdefs += 1
                tchars += size(cmd)[1]
        elif opens_proof(cmd):
            m = CLOSER.search(clean, end)
            for j in range(end, m.end() if m else len(clean)):
                proof[j] = 1

    dc = pc = cl = pos = 0
    for line in clean.split("\n"):
        a, b = len(line) - len(line.lstrip()), len(line.rstrip())
        if b > a:
            d = sum(1 for k in range(a, b) if not proof[pos + k])
            dc, pc, cl = dc + d, pc + (b - a) - d, cl + 1
        pos += len(line) + 1
    return {"proof chars": pc, "def chars": dc, "wrapper chars": tchars,
            "wrapper defs": tdefs, "code lines": cl, "files": 1}, names


# Copies one revision of a repository into work, without touching the source.
def materialise(work, tag, repo, rev, subdirs):
    dest = os.path.join(work, tag)
    os.makedirs(dest, exist_ok=True)
    for sub in subdirs:
        tar = subprocess.run(["git", "-C", repo, "archive", rev, sub],
                             check=True, stdout=subprocess.PIPE)
        subprocess.run(["tar", "xf", "-", "-C", dest], input=tar.stdout, check=True)
    return dest


# Collects data for one corner of the diagram, for main and main+extra.
def measure_corner(slot, work):
    repo, rev = REPO[slot]
    base = materialise(work, slot, repo, rev, ["theories", "extra"])
    per, names = {}, []
    for tree in ("theories", "extra"):
        per[tree] = dict.fromkeys(
            ["proof chars", "def chars", "wrapper chars", "wrapper defs",
             "code lines", "files"], 0)
        for d, _, fs in os.walk(os.path.join(base, tree)):
            for f in sorted(fs):
                if f.endswith(".v"):
                    got, ns = count_file(os.path.join(d, f), WANTED[slot])
                    for k, v in got.items():
                        per[tree][k] += v
                    names += ns
    cell = {(m, s): sum(per[t][m] for t in trees)
            for m in MEASURES + ["code lines", "files"] for s, trees in SCOPES}
    return {"cell": cell, "names": names,
            "missing": sorted(WANTED[slot] - set(names))}


# ===========================================================================
# Tables
# ===========================================================================

W, C = 36, 14


def show(title, rows):
    print("\n" + title)
    print(" " * W + "".join(m.rjust(C) for m, _ in COLUMNS))
    print(" " * W + "".join(s.rjust(C) for _, s in COLUMNS))
    print("-" * (W + C * len(COLUMNS)))
    for label, cells in rows:
        print(label.ljust(W) + "".join(v.rjust(C) for v in cells))


def report(corners, arrows, paths):
    show("CORNERS, characters with comments stripped and blank lines dropped. "
         "def chars\ncounts everything outside proofs, so tactic chars is part of it.",
         [(NAME[s], [f"{corners[s]['cell'][c]:,}" for c in COLUMNS])
          for s in corners])

    delta = {a: {c: corners[t]["cell"][c] - corners[f]["cell"][c] for c in COLUMNS}
             for a, f, t in ARROWS if a in arrows}

    if delta:
        show("ARROWS, each cell is the corner the arrow points to minus the "
             "corner it leaves.",
             [(f"{a:5s} {NAME[ENDS[a][0]]} -> {NAME[ENDS[a][1]]}",
               [f"{delta[a][c]:+,}" for c in COLUMNS])
              for a, _, _ in ARROWS if a in delta])

    rows = [(f"{e:11s} {NAME[ENDS[es[0]][0]]} -> {NAME[ENDS[es[-1]][1]]}",
             [f"{sum(delta[x][c] for x in es):+,}" for c in COLUMNS])
            for e, es, _ in PATHS if e in paths and all(x in delta for x in es)]
    if rows:
        show("PATHS, the sum along the arrows, which is also the difference "
             "between the two ends.", rows)
        for e, _, note in PATHS:
            if e in paths:
                print(f"  {e:11s} {note}")
    return delta


# ===========================================================================
# Validation
# ===========================================================================

def validate(corners, delta, full):
    print("\nVALIDATION")
    hard, flag = [], []

    if {"A", "B", "A'", "B'"} <= set(delta):
        bad = [c for c in COLUMNS if delta["A"][c] + delta["B'"][c]
               != delta["B"][c] + delta["A'"][c]]
        if bad:
            hard.append("the square does not commute, A + B' is not B + A'")
        else:
            print("  ok    the square commutes, A + B' = B + A', on every column")

    if {"alpha", "A", "B'"} <= set(delta) and {"PACO", "NEWO"} <= set(corners):
        bad = [c for c in COLUMNS
               if delta["alpha"][c] + delta["A"][c] + delta["B'"][c]
               != corners["NEWO"]["cell"][c] - corners["PACO"]["cell"][c]]
        if bad:
            hard.append("a path is not the difference between its two ends")
        else:
            print("  ok    ⍺ + A + B' is new-optimized minus paco, on every column")

    for one, two in (("B", "B'"), ("A", "A'")):
        if one in delta and two in delta:
            bad = [c for c in COLUMNS if delta[one][c] != delta[two][c]]
            if not bad:
                print(f"  ok    {one} and {two} are equal on every column, "
                      f"so they are one arrow {one}")
            for c in bad:
                flag.append(f"{one} and {two} differ on {c[0]} {c[1]}, "
                            f"{one}={delta[one][c]:+,} {two}={delta[two][c]:+,}, "
                            f"gap {delta[two][c] - delta[one][c]:+,}")

    if {"OLDV", "OLDO", "NEWV", "NEWO"} <= set(corners):
        gone = lambda f, t: set(corners[f]["names"]) - set(corners[t]["names"])
        old, new = gone("OLDV", "OLDO"), gone("NEWV", "NEWO")
        if new - old:
            flag.append("dropped by B' and not by B: " + ", ".join(sorted(new - old)))
        if old - new:
            flag.append("dropped by B and not by B': " + ", ".join(sorted(old - new)))

    anc = lambda a, b: subprocess.run(
        ["git", "-C", ITREES, "merge-base", "--is-ancestor", a, b],
        capture_output=True).returncode == 0
    off = [NAME[s] for s in corners if s not in ("PACO", "OLDV")
           and not anc("bench/oldlib-verbose", REPO[s][1])]
    if off:
        hard.append("not descended from old-verbose: " + ", ".join(off))
    elif not anc(PORT_ROOT, "bench/oldlib-verbose"):
        hard.append(f"old-verbose is not descended from {PORT_ROOT}")
    else:
        print(f"  ok    every corner descends from old-verbose, and old-verbose "
              f"from {PORT_ROOT}")

    empty = [NAME[s] for s in corners if corners[s]["cell"][("files", "main+extra")] == 0]
    if empty:
        hard.append("no .v files at " + ", ".join(empty))
    else:
        print("  ok    every corner has files")
    for s in corners:
        if corners[s]["missing"]:
            print(f"        {NAME[s]} does not define "
                  f"{', '.join(corners[s]['missing'])}")

    for h in hard:
        print("  FAIL  " + h)
    for f in flag:
        print("  FLAG  " + f)
    if full and not hard:
        write_csv(corners, delta)
    return 1 if hard else 2 if flag else 0


def write_csv(corners, delta):
    cols = [f"{m} ({s})" for m, s in COLUMNS]
    with open(os.path.join(HERE, "corners.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["corner", "revision"] + cols + ["code lines", "files"])
        for slot, label, repo, rev in NODES:
            c = corners[slot]["cell"]
            w.writerow([label, revision(repo, rev)] + [c[k] for k in COLUMNS]
                       + [c[("code lines", "main+extra")], c[("files", "main+extra")]])
    with open(os.path.join(HERE, "deltas.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["arrow or path", "from", "to"] + cols)
        for a, fr, to in ARROWS:
            w.writerow([a, NAME[fr], NAME[to]] + [delta[a][k] for k in COLUMNS])
        for e, es, _ in PATHS:
            w.writerow([e, NAME[ENDS[es[0]][0]], NAME[ENDS[es[-1]][1]]]
                       + [sum(delta[x][k] for x in es) for k in COLUMNS])
    print(f"\nwrote corners.csv and deltas.csv in {HERE}")


def revision(repo, rev):
    return subprocess.run(["git", "-C", repo, "rev-parse", "--short", rev],
                          capture_output=True, text=True).stdout.strip()


# ===========================================================================
# Build time, on request
# ===========================================================================

# Removes any Coinduction load path and adds lib in its place.
def point_at(dest, lib):
    for f in ("_CoqProject", "Makefile.conf"):
        p = os.path.join(dest, f)
        if not os.path.exists(p):
            continue
        s = re.sub(r'-Q \S+ Coinduction ?', '', open(p).read())
        if lib:
            s = s.replace("-Q theories ITree",
                          f"-Q theories ITree -Q {lib} Coinduction", 1)
        open(p, "w").write(s)


def run_buildtime(slots, rounds, work):
    lib = None
    if {"NEWV", "NEWO"} & set(slots):
        lib = os.path.join(materialise(work, "lib", COIND, "HEAD", ["."]), "theories")
        if subprocess.run(["make", "-j8"], cwd=os.path.dirname(lib),
                          capture_output=True).returncode:
            sys.exit("the rewritten library does not build")
    best = {}
    for r in range(rounds):
        for slot in slots:
            dest = materialise(work, f"bt{r}{slot}", *REPO[slot], ["."])
            point_at(dest, lib if slot in ("NEWV", "NEWO") else None)
            t = time.time()
            ok = subprocess.run(["make", "-j1"], cwd=dest, capture_output=True)
            el = time.time() - t
            shutil.rmtree(dest, ignore_errors=True)
            if ok.returncode:
                print(f"  round {r+1}  {NAME[slot]:16s} build failed", flush=True)
                continue
            best[slot] = min(best.get(slot, el), el)
            print(f"  round {r+1}  {NAME[slot]:16s} {el:8.2f}s", flush=True)
    print("\nBUILD TIME, make -j1, best of every round")
    for s in slots:
        print(f"  {NAME[s]:18s}" + (f"{best[s]:8.2f}s" if s in best else "   failed"))
    if best:
        with open(os.path.join(HERE, "buildtime.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["corner", "seconds", "rounds"])
            for s in slots:
                if s in best:
                    w.writerow([NAME[s], f"{best[s]:.2f}", rounds])
        print(f"\nwrote buildtime.csv in {HERE}")


# ===========================================================================
# The coinduction libraries, off the diagram
# ===========================================================================

LIBRARIES = [("paco 4.2.3", PACOLIB, None, "."),
             ("rocq-coinduction", POUS, "ac51c83", "theories"),
             ("companion-and-tower", COIND, "HEAD", "theories")]


def run_library(work):
    rows = []
    for tag, repo, rev, sub in LIBRARIES:
        if rev is None:
            base = shutil.copytree(repo, os.path.join(work, tag.replace(" ", "-")))
            sub = "."
        else:
            base = materialise(work, tag.replace(" ", "-"), repo, rev, [sub, "src"]
                               if os.path.isdir(os.path.join(repo, "src")) else [sub])
        r = dict.fromkeys(["rocq lines", "rocq chars", "tactic defs",
                           "ltac lines", "ocaml lines"], 0)
        for d, _, fs in os.walk(os.path.join(base, sub)):
            for f in sorted(fs):
                if not f.endswith(".v"):
                    continue
                text = open(os.path.join(d, f), errors="replace").read()
                clean = strip_comments(text)
                l, c = size(clean)
                r["rocq lines"] += l
                r["rocq chars"] += c
                for start, end in commands(clean):
                    if tactic_name(clean[start:end]):
                        r["tactic defs"] += 1
                        r["ltac lines"] += size(clean[start:end])[0]
        src = os.path.join(base, "src")
        if os.path.isdir(src):
            for f in sorted(os.listdir(src)):
                if f.endswith((".ml", ".mli", ".mlg", ".mlpack")) \
                        and f != "reification_g.ml":
                    r["ocaml lines"] += size(strip_comments(
                        open(os.path.join(src, f), errors="replace").read()))[0]
        rows.append({"library": tag, **r})

    print("\nTHE COINDUCTION LIBRARIES, off the diagram, no corners and no arrows")
    print(" " * 20 + "".join(r["library"].rjust(22) for r in rows))
    for k in ["rocq lines", "rocq chars", "tactic defs", "ltac lines", "ocaml lines"]:
        print(k.ljust(20) + "".join(f"{r[k]:,}".rjust(22) for r in rows))
    with open(os.path.join(HERE, "libraries.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nwrote libraries.csv in {HERE}")


# ===========================================================================

def main():
    args = sys.argv[1:]
    if "--help" in args or "-h" in args:
        print(__doc__)
        return 0
    work = tempfile.mkdtemp()
    try:
        if "--library" in args:
            run_library(work)
            return 0

        want = [a for a in args if not a.startswith("-")]
        slots = [w.upper() for w in want if w.upper() in NAME]
        arrows = [w for w in want if w in ENDS]
        paths = [e for e, _, _ in PATHS if e in want]
        bad = [w for w in want if w.upper() not in NAME and w not in ENDS
               and w not in [e for e, _, _ in PATHS]]
        if bad:
            sys.exit("unknown: " + ", ".join(bad))
        full = not want
        if full:
            slots, arrows = list(NAME), list(ENDS)
            paths = [e for e, _, _ in PATHS]
        for a in arrows:
            slots += list(ENDS[a])
        for e, es, _ in PATHS:
            if e in paths:
                for a in es:
                    slots += list(ENDS[a])
        slots = [s for s, _, _, _ in NODES if s in set(slots)]

        print(__doc__.split("usage")[0])
        if "--buildtime" in args:
            run_buildtime(slots if want else ["PACO", "OLDV", "NEWO"], 3, work)
            return 0

        for s in slots:
            print(f"  {NAME[s]:15s} {revision(*REPO[s])}  {REPO[s][1]}")
        corners = {s: measure_corner(s, work) for s in slots}
        delta = report(corners, arrows, paths)
        return validate(corners, delta, full)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
