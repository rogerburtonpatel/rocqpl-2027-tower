#!/usr/bin/env python3
# HUMAN: This file was originally created by a human and then heavily iterated upon by AI 
# according to prompted requests for additional features. Each functionality of the file 
# is tested in [../tests]
r"""Measure the ITrees ports and write the numbers into the paper.

This is the only data-collection script for the CPP paper. Nothing else
measures anything, and nothing else writes into paper/data/. If a number
appears in the paper, it came from here.


THE PIPELINE, END TO END

  SOURCE                    THIS SCRIPT              WORKING DATA
  five git revisions                                 paper-data/

  itrees-old/...@bd356ec -+
      = paco              |                          corners.csv    one row
                          |                                         per checkpoint
  InteractionTrees        +--> collect-data.py ----> deltas.csv     one row per
    bench/oldlib-verbose  |                                         arrow and path
    bench/newlib-verbose  |    each revision read    buildtime.csv  --buildtime
    bench/oldlib-optimized|    with `git archive`    libraries.csv  --library
    bench/newlib-optimized+    into a temp dir;
                               your checkouts are
                               never touched
                                     |
                                     |  --emit
                                     v
                               THE HANDOFF              THE PAPER
                               paper/data/              paper/   

                               numbers.tex ----------> preamble.tex does
                                 most macros written     \input{data/numbers},
                                 by --emit               so every macro in the
                                 a few hand-entered      prose resolves

                               split.csv -----------> figures/fig-change.tex
                                                      plots it (Figure 1)

numbers.tex is the only route from data into the prose. The one chart needs
numeric columns, which a macro cannot supply, so it gets the one CSV.

  collect-data.py --emit           measure, validate, write the paper
  paper/check-placeholders.py      what is still unfilled; fails on chart drift

Never hand-edit a macro --emit owns; the next run overwrites it. Fix the
measurement instead. --emit prints how many it owns and names the ones that
are still yours to type. Prefer moving a number here over typing it: every
hand-entered figure in this paper that could be checked had gone stale,
because the branches moved and the prose did not.


THE DIAGRAM

                          paco
                            | Port
                            v
    old-verbose --Refactor--> new-verbose
         |                            |
  Optimize|                            |Optimize
         v                            v
  old-optimized --Refactor--> new-optimized

  Port       the first port: paco to rocq-coinduction, verbatim style
  Refactor   put a development on the rewritten library
  Optimize   delete a development's dead tactics

  Refactor and Refactor' are measured to be one move, as are Optimize and
  Optimize'; the primed names are the second arm and exist only so that the
  equality can still be checked.

  Port + Refactor              what the rewritten library bought over the port
  Port + Refactor + Optimize   the whole improvement over paco


WHAT IS MEASURED

  proof chars      characters inside proofs, comments stripped, blanks dropped
  def chars        characters outside proofs. NOTE this includes tactic
                   definitions; the paper subtracts them so that its three
                   text measures partition the development (see --emit)
  wrapper chars    characters of tactic definitions written to drive the
                   coinduction library, per the table at the top of this file
  wrapper defs     how many such tactics there are
  coind proofs     proofs the coinductive-proof classifier accepts, with
                   their header (statement) and body (Proof..Qed) chars;
                   each proof is listed in coind-proofs.csv

Each is reported for two scopes: "main" is theories/ alone, "main+extra" adds
extra/. The paper reports main+extra throughout, because that is the whole
development.

Revisions are read with `git archive` into a temporary directory. Your working
trees are never checked out, modified, or stashed, so this is safe to run while
someone else is editing the same repositories.


USAGE

  collect-data.py                     every corner and arrow, then validate
  collect-data.py --emit              full run, then write the paper
  collect-data.py --emit-only         write the paper from the last run,
                                      without measuring again
  collect-data.py A B'                those arrows and the corners they need
  collect-data.py PACO NEWO           those corners only
  collect-data.py --buildtime         time the builds, best of 3 rounds
  collect-data.py --library           compare the two coinduction libraries

Corner names are PACO, OLDV, NEWV, OLDO, NEWO. Arrow names are Port,
Refactor, Optimize, and the primed Refactor' and Optimize'. A partial run prints its results but will not write the paper: mixing
two measurements in numbers.tex is how wrong numbers get in.


WHAT IT WRITES, AND WHERE

  paper-data/corners.csv       one row per corner, every measure, both scopes
  paper-data/coind-proofs.csv  one row per coinductive proof per corner
  paper-data/deltas.csv        one row per arrow and path
  paper-data/buildtime.csv     --buildtime only
  paper-data/libraries.csv     --library only

  paper/data/numbers.tex             --emit. Rewrites, in place and by name,
                                     the macros this script owns. Every
                                     other macro in that file is left exactly
                                     as it was; --emit prints which ones those
                                     are, so you can see what is still hand-
                                     entered and therefore unchecked.
  paper/data/split.csv
                                     --emit. paco against new-optimized:
                                     text and counts removed per subject,
                                     which figures/fig-change plots.

The paper reads numbers.tex and nothing else, so --emit is the whole handoff.
paper/check-placeholders.py then reports anything still unfilled and fails if
a chart CSV has drifted from the macros.


VALIDATION

A full run checks these and exits non-zero if a hard check fails:

  Refactor = Refactor'           a real check: it can fail
  Optimize = Optimize'           a real check, and the same statement as the
                                 one above, since the two differences are
                                 algebraically the same quantity

Two further lines are printed but are NOT checks. Deltas are computed as
corners[to] minus corners[from], so "the square commutes" and
"Port + Refactor + Optimize is new-optimized minus paco" both telescope to an
identity over
any four numbers and can never fail. They are printed because they are what the
diagram means, not because they test anything.

--emit refuses to run if validation failed.
"""

import collections, csv, os, re, shutil, subprocess, sys, tempfile, time

HERE   = os.path.dirname(os.path.abspath(__file__))
TOP    = os.path.dirname(HERE)
ROOT   = os.path.dirname(os.path.dirname(TOP))    # coinduction/, above papers/
ITREES = os.path.join(ROOT, "itrees-all/InteractionTrees")
PACO   = os.path.join(ROOT, "itrees-all/itrees-old/InteractionTrees")
COIND  = os.path.join(ROOT, "companion-and-tower")
# The revision of the rewritten library the paper measures, on new-version.
# Pinned so the numbers do not drift as the library moves on.
COIND_REV = "0e71c6e"
POUS   = os.path.expanduser("~/home/learning-sandbox/learning/rocq/coinduction/pous-coinduction")
PACOLIB = os.path.expanduser("~/.opam/default/lib/coq/user-contrib/Paco")
PORT_ROOT = "d34881b"

# Pinned to the commits the paper measures. The ITrees corners are the tips of
# bench/{old,new}lib-{verbose,optimized} at measurement time.
NODES = [("PACO", "paco",          PACO,   "bd356ec"),
         ("OLDV", "old-verbose",   ITREES, "7594fff"),   # bench/oldlib-verbose
         ("NEWV", "new-verbose",   ITREES, "ba74103"),   # bench/newlib-verbose
         ("OLDO", "old-optimized", ITREES, "9ef16fd"),   # bench/oldlib-optimized
         ("NEWO", "new-optimized", ITREES, "b6e309b")]   # bench/newlib-optimized
ARROWS = [("Port",      "PACO", "OLDV"), ("Refactor",  "OLDV", "NEWV"),
          ("Optimize",  "OLDV", "OLDO"), ("Refactor'", "OLDO", "NEWO"),
          ("Optimize'", "NEWV", "NEWO")]
PATHS  = [("Port + Optimize", ["Port", "Optimize"],
           "the best reachable without the new library"),
          ("Port + Refactor", ["Port", "Refactor"],
           "the new library alone"),
          ("Port + Refactor + Optimize", ["Port", "Refactor", "Optimize'"],
           "paco to new-optimized")]

SCOPES   = [("main", ["theories"]), ("main+extra", ["theories", "extra"])]
# Three disjoint kinds of text, each with its characters and its count, plus
# the wrapper subset the paper's tactic-surface argument turns on.
#
#   proof     the text between a statement and its Qed
#   wrapper   a tactic definition that exists to drive the coinduction
#             library, per the table at the top of this file
#   def       everything else, including any Ltac that is not a wrapper
#
# proof chars + def chars + wrapper chars is every non-blank comment-free
# character in the file.
#
# The counts answer a different question from the characters. "defs" counts
# commands that introduce a definition and "proofs" counts commands that open
# a proof, so the three counts do not add up to the number of commands: a
# Require or a Hint is a command and is neither.
MEASURES = ["proof chars", "proofs", "def chars", "defs",
            "wrapper chars", "wrapper defs", "coind defs", "lib tactics",
            "coind proofs", "coind header chars", "coind body chars",
            "lib calls", "lib call chars"]

# "coind proofs" counts the proofs the classifier in COINDUCTIVE PROOFS below
# calls coinductive. Their characters are split the way a proof is split
# everywhere else: the header is the statement, which is def text, and the
# body runs from after it to the Qed, which is proof text. So "coind header
# chars" is a subset of "def chars" and "coind body chars" of "proof chars".

# "lib calls" counts the places proof or wrapper text names a tactic of the
# coinduction library, and "lib call chars" the characters of those names:
# what a development spends invoking the library. A name in def text is a
# term, not a call, and a name being defined (after Ltac, or quoted in a
# Notation) is not a call either, so neither is counted.

# "coind defs" is the one measure that cannot be counted a file at a time,
# because a definition's dependencies cross files. measure_corner computes it
# over the whole corner and then splits the answer by tree.
PER_FILE = [m for m in MEASURES if m not in ("coind defs", "lib tactics")]

# Names the prose counts one by one, as in "monauto discharges 17 of them" or
# "we removed 24 change lines". Counted per corner over the same files as the
# measures, comments stripped. These are occurrences of a name, not
# definitions of it, so "monauto" is how many times the tactic is called.
#
# They live here because every one of them was hand-entered before, and every
# hand-entered number silently went stale the moment the branches moved.
TOKENS = {"change":          r"\bchange\b",
          "tower induction": r"tower[ _]induction",
          "icauto":          r"\bicauto\b",
          "monauto":         r"\bmonauto\b",
          "pmonauto":        r"\bpmonauto\w*"}
TOKEN_RX = {t: re.compile(p) for t, p in TOKENS.items()}

# Individual declarations the prose points at by name, so that a figure like
# "up-to bind costs four declarations here and one there" is measured rather
# than typed. Each entry names the macro stem, the corner, the file and the
# commands; a command that opens a proof carries its proof with it.
SNIPPETS = [
    ("UPTOBINDPACO", "PACO", "theories/Eq/Eqit.v",
     ["Inductive eqit_bind_clo", "Hint Constructors eqit_bind_clo",
      "Lemma eqit_clo_bind"]),
    ("UPTOBINDNEW", "NEWO", "theories/Eq/Eqit.v", ["Lemma eqit_bind_chain"]),
]
TOKEN_KEYS = [f"token {t}" for t in TOKENS]
COUNTED = ["code lines", "files"] + TOKEN_KEYS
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
# COINDUCTIVE PROOFS
#
# A proof is coinductive if its statement or its proof contains one of these
# tokens. paco has its own table and the four ITrees corners share one, as for
# the tactic list above. The first tier that matches names the proof's tier in
# coind-proofs.csv; every tier counts.
#
#   paco    entry   pcofix, ginit, einit, gcofix, ecofix
#           helper  the rest of paco's machinery without an entry point
#           mono    monotonicity lemmas, which paco's entry points require
#   ports   entry   coinduction, icoinduction, tower (induction), accumulate
#           step    the step family without an entry point
#           chain   tower helpers, such as a Proper instance for `elem c`,
#                   that use none of the words above
#           mono    monotonicity, by monauto or as a `mon` obligation
#
# mono and chain are counted because each is the other end's counterpart of
# something counted: paco's monotonicity lemmas become monauto obligations,
# and paco's gpaco/gclo helpers become lemmas about `elem c`. Leaving them out
# reads -17.8% on characters at the port; counting them reads -16.9%.
#
# `step` is also an ordinary identifier twice, a Definition in
# theories/Interp/Traces.v and a constructor in extra/Dijkstra/IterRel.v. A
# `step` after such a definition in its own file counts only as `step in`.
# `by_coinduction` is not a token: it is a local Ltac that applies CIH.
# ===========================================================================

_W, _E = r"(?<![A-Za-z0-9_'])", r"(?![A-Za-z0-9_'])"
COIND_TIERS = {
    "PACO": [("entry", r"pcofix|ginit|einit|gcofix|ecofix"),
             ("helper", r"gstep|gclo|gfinal|gbase|gu?paco\w*|pstep\w*"
                        r"|punfold\w*|pclearbot|pinversion|pdestruct"
                        r"|u?paco\d\w*|pacobot\w*|euttG\w*|estep|ebase"
                        r"|efinal|ebind|eret|etau|evis|edrop"),
             ("mono", r"pmonauto\w*|monotone\d")],
    "ITREES": [("entry", r"i?coinduction|tower(?:[ _]induction)?|accumulate"),
               ("step", r"(?:un|r|run|simple_)?step(?:_in)?"),
               ("chain", r"Chain|elem|sub_bChain|gfp"),
               ("mono", r"p?monauto|mon")],
}
COIND_RX = {k: [(t, re.compile(_W + "(" + p + ")" + _E)) for t, p in v]
            for k, v in COIND_TIERS.items()}
STEP_SHADOW = re.compile(r"(?:^|\n)\s*(?:Definition\s+step\b|\|\s*step\s*:)")


# The tier of the proof whose statement is clean[start:end] and whose proof is
# clean[end:stop], and the tokens that put it there. ("", "") if none.
def coind_tier(side, clean, start, stop, shadow_at):
    found = {}
    text = clean[start:stop]
    for tier, rx in COIND_RX[side]:
        for m in rx.finditer(text):
            if (tier == "step" and m.group(1) == "step" and shadow_at is not None
                    and start + m.start() > shadow_at
                    and not re.match(r"step\s+in\b", text[m.start():])):
                continue
            found.setdefault(tier, set()).add(m.group(1))
    tier = next((t for t, _ in COIND_RX[side] if t in found), "")
    return tier, " ".join(sorted(set().union(*found.values()))) if found else ""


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
# Existing is not one of them. Stripping it turns `Existing Instance f.` into
# `Instance f.`, which has no body and so reads as a proof, and the proof text
# then runs on to the next Qed. tests/fixture.v holds the case.
def head(cmd):
    return re.sub(r'^(?:#\[[^\]]*\]\s*|(?:Global|Local|Polymorphic|Monomorphic|'
                  r'Cumulative|NonCumulative|Private|Program)\s+)*',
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


# True if the command introduces a definition, counted for "defs". A statement
# proved by tactics is a proof, not a definition, and is counted by
# opens_proof instead; a tactic is neither.
# Section plumbing is deliberately absent. Context, Variable, Parameter and
# Hypothesis declare things, they do not define them, and counting them makes
# the def column track how a development is sectioned rather than what it
# contains: between paco and the first port, Parameter alone moved by 25.
DEFINERS = (r'(Definition|Let|Fixpoint|CoFixpoint|Instance|Inductive'
            r'|CoInductive|Variant|Record|Structure|Class|Canonical'
            r'|Notation|Axiom|Conjecture'
            r'|Existing\s+Instance)\b')


def defines(cmd):
    return bool(re.match(DEFINERS, head(cmd)))


# Counts one file. Returns the four measures plus code lines, and the names of
# every tactic it defines. A line holding both a statement and its proof has
# its characters split between def and proof.
# One pattern per set of library tactic names, longest first, each matched as
# a whole word.
LIB_RX = {}


def lib_rx(names):
    key = frozenset(names)
    if key not in LIB_RX:
        alt = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
        LIB_RX[key] = re.compile(r"(?<![A-Za-z0-9_'])(?:" + alt +
                                 r")(?![A-Za-z0-9_'])")
    return LIB_RX[key]


DEFINED_HERE = re.compile(r'(?:Ltac|Notation)\s+"?$')


def count_file(path, wanted, side="ITREES", listing=None, libnames=()):
    clean = strip_comments(open(path, encoding="utf-8", errors="replace").read())
    # Two masks over the file, so a character belongs to exactly one kind.
    proof = bytearray(len(clean))
    wrapper = bytearray(len(clean))
    # And one more, orthogonal to those: 1 over a coinductive proof's header,
    # 2 over its body.
    coind = bytearray(len(clean))
    sh = STEP_SHADOW.search(clean)
    shadow_at = sh.start() if sh else None
    names, wdefs, nproofs, ndefs, ncoind = [], 0, 0, 0, 0
    for start, end in commands(clean):
        cmd = clean[start:end]
        name = tactic_name(cmd)
        if name:
            names.append(name)
            # Only a wrapper is taken out of def text. A tactic the
            # development defines for its own reasons is ordinary def text.
            if name in wanted:
                wdefs += 1
                for j in range(start, end):
                    wrapper[j] = 1
        elif opens_proof(cmd):
            # The statement is def text; the proof that follows is proof text.
            nproofs += 1
            m = CLOSER.search(clean, end)
            stop = m.end() if m else len(clean)
            for j in range(end, stop):
                proof[j] = 1
            tier, toks = coind_tier(side, clean, start, stop, shadow_at)
            # A statement already inside a counted proof is not a second one:
            # a #[program] Instance and its first Next Obligation share a Qed.
            if tier and not coind[start]:
                ncoind += 1
                for j in range(start, stop):
                    coind[j] = 1 if j < end else 2
                if listing is not None:
                    listing.append({
                        "line": clean.count("\n", 0, end - len(cmd.lstrip())) + 1,
                        "statement": re.match(r"\S+(?:\s+[^\s:({\[]+)?",
                                              head(cmd)).group(0),
                        "tier": tier, "tokens": toks,
                        "header chars": size(clean[start:end])[1],
                        "body chars": size(clean[end:stop])[1]})
        elif defines(cmd):
            ndefs += 1

    dc = pc = wc = cl = pos = hc = bc = 0
    for line in clean.split("\n"):
        a, b = len(line) - len(line.lstrip()), len(line.rstrip())
        if b > a:
            for k in range(a, b):
                if coind[pos + k] == 1:
                    hc += 1
                elif coind[pos + k] == 2:
                    bc += 1
                if wrapper[pos + k]:
                    wc += 1
                elif proof[pos + k]:
                    pc += 1
                else:
                    dc += 1
            cl += 1
        pos += len(line) + 1
    out = {"proof chars": pc, "proofs": nproofs,
           "def chars": dc, "defs": ndefs,
           "wrapper chars": wc, "wrapper defs": wdefs,
           "coind proofs": ncoind, "coind header chars": hc,
           "coind body chars": bc,
           "code lines": cl, "files": 1}
    calls = call_chars = 0
    if libnames:
        for m in lib_rx(libnames).finditer(clean):
            if (proof[m.start()] or wrapper[m.start()]) and \
                    not DEFINED_HERE.search(clean[max(0, m.start() - 40):m.start()]):
                calls += 1
                call_chars += len(m.group(0))
    out["lib calls"], out["lib call chars"] = calls, call_chars
    for t, rx in TOKEN_RX.items():
        out[f"token {t}"] = len(rx.findall(clean))
    return out, names


# ===========================================================================
# COINDUCTIVE DEFINITIONS
#
# A definition is coinductive if it is built on the coinduction library's
# fixed point operator, either directly or through another definition that is.
# `eqit` is coinductive because its body says `paco2`; `eutt` is coinductive
# because its body says `eqit`; and so on to a fixed point. The measure is the
# size of that closure, so it answers "how much of this development is about
# coinduction" without anyone deciding case by case.
#
# The seeds are the library's own names, one table per library, the same split
# as PACO_TACTICS and ITREES_TACTICS. `body` is absent from the rc table for
# the reason it is absent from the tactic tables: it is a record field of
# rocq-coinduction and also an ordinary variable name.
#
# Two things this has to get right, both of which produced a wrong answer
# first:
#
#   Dependencies are FREE identifiers. `Definition iter ... := cofix iter_ i
#   := ...` mentions `iter_`, but that is its own cofix binder, and resolving
#   it to an unrelated `iter_` in a Dijkstra file dragged the whole category
#   library into the closure. bound_in strips binders before resolving.
#
#   A name resolves in its own file first. Local helper names repeat across
#   files, and a global lookup crosses developments that never import one
#   another.
#
# Generating functors are deliberately NOT counted. `eqitF` is what paco is
# applied to, so paco wraps it rather than it wrapping paco, and the rule as
# stated does not reach it. Counting them as well adds 32 to the paco corner.
# ===========================================================================

COIND_SEED = {
    "PACO": re.compile(r'^(paco\d+|upaco\d+|gpaco\d+|gupaco\d+|cpn\d+|gcpn\d+'
                       r'|rclo\d+|bot\d+|monotone\d+|wcompatible\d+'
                       r'|compatible\d+|wrespectful\d+|respectful\d+)$'),
    "ITREES": re.compile(r'^(gfp|Chain|elem|mon|to_mon\w*|to_rmon\w*'
                         r'|inf_closed\w*|chain_\w*|\w+_chain)$'),
}

DECL_HEAD = re.compile(r'(Definition|Let|Fixpoint|CoFixpoint|Instance|Inductive'
                       r'|CoInductive|Variant|Record|Structure|Class|Canonical'
                       r'|Axiom|Conjecture)\s+([A-Za-z_][A-Za-z0-9_\']*)')
DECL_NOTA = re.compile(r'Notation\s+([A-Za-z_][A-Za-z0-9_\']*)\s*:=')
DECL_EXIS = re.compile(r'Existing\s+Instance\s+([A-Za-z_][A-Za-z0-9_\']*)')
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_']*")
BIND_KW = re.compile(r'\b(?:cofix|fix|fun|forall|let|with|as|in)\s+'
                     r'([A-Za-z_][A-Za-z0-9_\']*)')
BIND_GRP = re.compile(r'[({]\s*([A-Za-z_][A-Za-z0-9_\'\s]*?)\s*:[^=]')


# The name a definitional command introduces, or None.
def declared(cmd):
    s = head(cmd)
    for rx in (DECL_EXIS, DECL_NOTA):
        m = rx.match(s)
        if m:
            return m.group(1)
    m = DECL_HEAD.match(s)
    return m.group(2) if m else None


# Names the command binds itself, which are therefore not dependencies.
def bound_in(s):
    out = set(BIND_KW.findall(s))
    for g in BIND_GRP.findall(s):
        out |= set(IDENT.findall(g))
    return out


# Every definition in a corner, with the names it mentions freely.
def read_defs(base, trees):
    defs = []
    for tree in trees:
        for d, _, fs in os.walk(os.path.join(base, tree)):
            for f in sorted(fs):
                if not f.endswith(".v"):
                    continue
                path = os.path.join(d, f)
                rel = os.path.relpath(path, base)
                clean = strip_comments(open(path, encoding="utf-8",
                                            errors="replace").read())
                for a, b in commands(clean):
                    cmd = clean[a:b]
                    if tactic_name(cmd) or opens_proof(cmd) or not defines(cmd):
                        continue
                    s = head(cmd)
                    seen = set(IDENT.findall(s))
                    name = declared(cmd)
                    defs.append({"tree": tree, "file": rel, "at": a,
                                 "name": name if name and len(name) > 1 else None,
                                 "seen": seen, "free": seen - bound_in(s)})
    return defs


# Indices of the definitions that are coinductive, as the closure above.
def coinductive(defs, seed):
    glob, local = {}, {}
    for i, d in enumerate(defs):
        if d["name"]:
            glob.setdefault(d["name"], []).append(i)
            local.setdefault((d["file"], d["name"]), []).append(i)
    dep = {}
    for i, d in enumerate(defs):
        out = set()
        for n in d["free"] - {d["name"]}:
            here = [j for j in local.get((d["file"], n), []) if defs[j]["at"] < d["at"]]
            out |= set(here) if here else set(glob.get(n, []))
        dep[i] = out - {i}
    # A definition is seeded by what it MENTIONS, not by what it is called, so
    # a development that defines its own `monotone2` is not coinductive for
    # that reason alone.
    coind = {i for i, d in enumerate(defs)
             if any(seed.match(t) for t in d["seen"] - {d["name"]})}
    while True:
        add = [i for i in range(len(defs)) if i not in coind and (dep[i] & coind)]
        if not add:
            break
        coind |= set(add)
    return coind


# Every tactic name a coinduction library defines, read from the library
# itself rather than listed here, so the count cannot go stale when either
# library changes. paco is the installed opam package; the rewritten library
# is this repository's own theories/.
def library_tactics(path):
    out = set()
    for d, _, fs in os.walk(path):
        for f in sorted(fs):
            if not f.endswith(".v"):
                continue
            clean = strip_comments(open(os.path.join(d, f), encoding="utf-8",
                                        errors="replace").read())
            for a, b in commands(clean):
                n = tactic_name(clean[a:b])
                if n:
                    # A Tactic Notation is typed by its first word.
                    out.add(n.split()[0])
    return out


LIBTACTICS = {}


def library_tactics_for(slot):
    """Cached. The paco checkpoint is measured against paco, the ports
    against the rewritten library."""
    key = "PACO" if slot == "PACO" else "ITREES"
    if key not in LIBTACTICS:
        if key == "PACO":
            LIBTACTICS[key] = library_tactics(PACOLIB)
        else:
            tmp = tempfile.mkdtemp()
            try:
                LIBTACTICS[key] = library_tactics(os.path.join(
                    materialise(tmp, "coind", COIND, COIND_REV, ["theories"]),
                    "theories"))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    return LIBTACTICS[key]


# How many of them appear in this text.
def lib_tactics_used(clean, names):
    return {n for n in names
            if re.search(r"(?<![A-Za-z0-9_'])" + re.escape(n) +
                         r"(?![A-Za-z0-9_'])", clean)}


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
    per, names, listing = {}, [], []
    side = "PACO" if slot == "PACO" else "ITREES"
    libnames = library_tactics_for(slot)
    for tree in ("theories", "extra"):
        # Driven off MEASURES so adding a measure needs no edit here.
        per[tree] = dict.fromkeys(MEASURES + COUNTED, 0)
        for d, _, fs in sorted(os.walk(os.path.join(base, tree))):
            for f in sorted(fs):
                if f.endswith(".v"):
                    p = os.path.join(d, f)
                    mine = []
                    got, ns = count_file(p, WANTED[slot], side, mine,
                                         libnames)
                    listing += [{"corner": NAME[slot],
                                 "file": os.path.relpath(p, base), **r}
                                for r in mine]
                    for k, v in got.items():
                        per[tree][k] += v
                    names += ns
    # Distinct library tactics this checkpoint calls. Counted per tree and
    # then unioned, because "how many different ones" is not a sum.
    seen_lib = {}
    for tree in ("theories", "extra"):
        got = set()
        for d, _, fs in os.walk(os.path.join(base, tree)):
            for f in sorted(fs):
                if f.endswith(".v"):
                    got |= lib_tactics_used(strip_comments(
                        open(os.path.join(d, f), encoding="utf-8",
                             errors="replace").read()), libnames)
        seen_lib[tree] = got

    # One closure for the whole corner, because a definition's dependencies
    # cross files, then counted back into the tree each definition sits in.
    alldefs = read_defs(base, ["theories", "extra"])
    seed = COIND_SEED["PACO" if slot == "PACO" else "ITREES"]
    for i in coinductive(alldefs, seed):
        per[alldefs[i]["tree"]]["coind defs"] += 1

    cell = {(m, s): sum(per[t][m] for t in trees)
            for m in MEASURES + COUNTED for s, trees in SCOPES}
    for s, trees in SCOPES:
        cell[("lib tactics", s)] = len(set().union(*[seen_lib[t] for t in trees]))
    return {"cell": cell, "names": names, "coind proofs": listing,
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
         "proof, def and\nwrapper chars partition the text; a tactic that is "
         "not a wrapper is def text.",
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

    if {"Refactor", "Optimize", "Refactor'", "Optimize'"} <= set(delta):
        bad = [c for c in COLUMNS if delta["Refactor"][c] + delta["Optimize'"][c]
               != delta["Optimize"][c] + delta["Refactor'"][c]]
        if bad:
            hard.append("the square does not commute, A + B' is not B + A'")
        else:
            print("  ok    the square commutes, Refactor + Optimize' equals "
                  "Optimize + Refactor', on every column")

    if ({"Port", "Refactor", "Optimize'"} <= set(delta)
            and {"PACO", "NEWO"} <= set(corners)):
        bad = [c for c in COLUMNS
               if delta["Port"][c] + delta["Refactor"][c] + delta["Optimize'"][c]
               != corners["NEWO"]["cell"][c] - corners["PACO"]["cell"][c]]
        if bad:
            hard.append("a path is not the difference between its two ends")
        else:
            print("  ok    Port + Refactor + Optimize is new-optimized "
                  "minus paco, on every column")

    for one, two in (("Optimize", "Optimize'"), ("Refactor", "Refactor'")):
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
    BASE = "bench/oldlib-verbose"
    git = lambda *a: subprocess.run(["git", "-C", ITREES, *a],
                                    capture_output=True, text=True).stdout.strip()
    off = [s for s in corners if s not in ("PACO", "OLDV")
           and not anc(BASE, REPO[s][1])]
    if off:
        # Naming the branches is not enough to act on. What the reader needs
        # is where they forked and which commits old-verbose has that they do
        # not, because that is the thing to move.
        tip = git("rev-parse", "--short", BASE)
        forks = {}
        for s in off:
            mb = git("merge-base", BASE, REPO[s][1])
            forks.setdefault(mb, []).append(NAME[s])
        lines = [f"{', '.join(sorted(n for v in forks.values() for n in v))} "
                 f"do not descend from old-verbose ({BASE}, {tip})."]
        for mb, who in forks.items():
            short = git("rev-parse", "--short", mb)
            subj = git("log", "-1", "--format=%s", mb)
            ahead = git("log", "--oneline", f"{mb}..{BASE}")
            lines.append(f"  {', '.join(who)} forked at {short} \"{subj}\", "
                         f"so old-verbose has "
                         f"{len(ahead.splitlines())} commit(s) they lack:")
            lines += [f"      {l}" for l in ahead.splitlines()]
        lines.append("  Every arrow is old-verbose plus one move, so a commit "
                     "that lands on")
        lines.append("  old-verbose alone makes the deltas measure two "
                     "different things. Rebase")
        lines.append("  the branches onto old-verbose, or move that commit "
                     "off it.")
        hard.append("\n".join(lines))
    elif not anc(PORT_ROOT, BASE):
        hard.append(f"old-verbose ({BASE}) is not descended from "
                    f"{PORT_ROOT}, the commit the port starts from")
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


def measure_snippets(work):
    """Size the individual declarations SNIPPETS names, at their own corner."""
    rows = []
    for stem, slot, path, heads in SNIPPETS:
        repo, rev = REPO[slot]
        base = materialise(work, slot + "-snip", repo, rev, [os.path.dirname(path)])
        clean = strip_comments(open(os.path.join(base, path),
                                    encoding="utf-8", errors="replace").read())
        chars = found = 0
        for a, b in commands(clean):
            cmd = clean[a:b]
            if not any(cmd.strip().startswith(h) for h in heads):
                continue
            end = b
            if not tactic_name(cmd) and opens_proof(cmd):
                m = CLOSER.search(clean, b)
                end = m.end() if m else b
            chars += size(clean[a:end])[1]
            found += 1
        rows.append({"snippet": stem, "corner": NAME[slot],
                     "declarations": found, "chars": chars,
                     "expected": len(heads)})
    print("\nDECLARATIONS THE PROSE NAMES")
    for r in rows:
        warn = "" if r["declarations"] == r["expected"] else \
               f"   <-- expected {r['expected']}"
        print(f"  {r['snippet']:16s} {r['corner']:15s} "
              f"{r['declarations']} declarations {r['chars']:6,d} chars{warn}")
    with open(os.path.join(HERE, "snippets.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return rows


def write_csv(corners, delta):
    cols = [f"{m} ({s})" for m, s in COLUMNS]
    with open(os.path.join(HERE, "corners.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["corner", "revision"] + cols + COUNTED)
        for slot, label, repo, rev in NODES:
            c = corners[slot]["cell"]
            w.writerow([label, revision(repo, rev)] + [c[k] for k in COLUMNS]
                       + [c[(k, "main+extra")] for k in COUNTED])
    with open(os.path.join(HERE, "deltas.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["arrow or path", "from", "to"] + cols)
        for a, fr, to in ARROWS:
            w.writerow([a, NAME[fr], NAME[to]] + [delta[a][k] for k in COLUMNS])
        for e, es, _ in PATHS:
            w.writerow([e, NAME[ENDS[es[0]][0]], NAME[ENDS[es[-1]][1]]]
                       + [sum(delta[x][k] for x in es) for k in COLUMNS])
    with open(os.path.join(HERE, "coind-proofs.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["corner", "file", "line", "statement",
                                          "tier", "tokens", "header chars",
                                          "body chars"])
        w.writeheader()
        for slot, _, _, _ in NODES:
            w.writerows(corners[slot]["coind proofs"])
    print(f"\nwrote corners.csv, deltas.csv and coind-proofs.csv in {HERE}")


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
        lib = os.path.join(materialise(work, "lib", COIND, COIND_REV, ["."]), "theories")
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
    # The two libraries themselves, on the same protocol. A client of ITrees
    # builds one of these as well as ITrees, so the library is part of what
    # the port costs its users, not a separate concern.
    libs = time_libraries(work, rounds)

    print("\nBUILD TIME, make -j1, best of every round")
    for s in slots:
        print(f"  {NAME[s]:18s}" + (f"{best[s]:8.2f}s" if s in best else "   failed"))
    for k, v in libs.items():
        print(f"  {k:18s}{v:8.2f}s")
    if best or libs:
        with open(os.path.join(HERE, "buildtime.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["corner", "seconds", "rounds"])
            for s in slots:
                if s in best:
                    w.writerow([NAME[s], f"{best[s]:.2f}", rounds])
            for k, v in libs.items():
                w.writerow([k, f"{v:.2f}", rounds])
        print(f"\nwrote buildtime.csv in {HERE}")


def time_libraries(work, rounds):
    """Time the paco library and the rewritten one, interleaved with each other.

    paco ships its sources in user-contrib, so they are copied out and given a
    Makefile; the rewritten library is taken from its own repository. The
    released rocq-coinduction is not timed: building it needs the OCaml plugin
    toolchain, which is the point the paper makes about it elsewhere.
    """
    best = {}
    for r in range(rounds):
        for label, src in (("paco library", PACOLIB),
                           ("new-rocq-coinduction library", COIND)):
            d = os.path.join(work, f"lib{r}{label.split()[0]}")
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d)
            if src is PACOLIB:
                for f in sorted(os.listdir(src)):
                    if f.endswith(".v"):
                        shutil.copy(os.path.join(src, f), d)
                if subprocess.run(["rocq", "makefile", "-Q", ".", "Paco",
                                   *sorted(f for f in os.listdir(d) if f.endswith(".v")),
                                   "-o", "Makefile"],
                                  cwd=d, capture_output=True).returncode:
                    print("  paco library: could not generate a Makefile", flush=True)
                    continue
            else:
                tar = subprocess.run(["git", "-C", src, "archive", COIND_REV],
                                     check=True, stdout=subprocess.PIPE)
                subprocess.run(["tar", "xf", "-", "-C", d], input=tar.stdout, check=True)
            t = time.time()
            ok = subprocess.run(["make", "-j1"], cwd=d, capture_output=True)
            el = time.time() - t
            shutil.rmtree(d, ignore_errors=True)
            if ok.returncode:
                print(f"  round {r+1}  {label:28s} build failed", flush=True)
                continue
            best[label] = min(best.get(label, el), el)
            print(f"  round {r+1}  {label:28s} {el:8.2f}s", flush=True)
    return best


# ===========================================================================
# The coinduction libraries, off the diagram
# ===========================================================================

LIBRARIES = [("paco 4.2.3", PACOLIB, None, "."),
             ("rocq-coinduction", POUS, "ac51c83", "theories"),
             ("companion-and-tower", COIND, COIND_REV, "theories")]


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
                           "ltac lines", "ocaml lines", "ocaml chars",
                           "tactics.v chars", "tactics.v lines"], 0)
        for d, _, fs in os.walk(os.path.join(base, sub)):
            for f in sorted(fs):
                if not f.endswith(".v"):
                    continue
                text = open(os.path.join(d, f), errors="replace").read()
                clean = strip_comments(text)
                l, c = size(clean)
                r["rocq lines"] += l
                r["rocq chars"] += c
                # The tactic implementation on its own. This is what the
                # coinduction figure compares, since the rest of the library
                # is the theory, which the rewrite did not touch.
                if f == "tactics.v":
                    r["tactics.v chars"] += c
                    r["tactics.v lines"] += l
                for start, end in commands(clean):
                    if tactic_name(clean[start:end]):
                        r["tactic defs"] += 1
                        r["ltac lines"] += size(clean[start:end])[0]
        src = os.path.join(base, "src")
        if os.path.isdir(src):
            for f in sorted(os.listdir(src)):
                if f.endswith((".ml", ".mli", ".mlg", ".mlpack")) \
                        and f != "reification_g.ml":
                    ol, oc = size(strip_comments(
                        open(os.path.join(src, f), errors="replace").read()))
                    r["ocaml lines"] += ol
                    r["ocaml chars"] += oc
        rows.append({"library": tag, **r})

    print("\nTHE COINDUCTION LIBRARIES, off the diagram, no corners and no arrows")
    print(" " * 20 + "".join(r["library"].rjust(22) for r in rows))
    for k in ["rocq lines", "rocq chars", "tactic defs", "ltac lines",
              "ocaml lines", "ocaml chars", "tactics.v chars",
              "tactics.v lines"]:
        print(k.ljust(20) + "".join(f"{r[k]:,}".rjust(22) for r in rows))
    with open(os.path.join(HERE, "libraries.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nwrote libraries.csv in {HERE}")




# ===========================================================================
# Emit: push the last measurement into the paper
#
# This is the step that used to be done by hand, and it is where wrong numbers
# used to enter. It reads the CSVs this script wrote and rewrites the bodies of
# the macros it owns in paper/data/numbers.tex, in place, by name. Macros it
# does not own are left byte-identical.
# ===========================================================================

PAPER    = os.path.join(TOP, "paper", "data")
NUMBERS  = os.path.join(PAPER, "numbers.tex")
# paco against the fixed rocq-coinduction only, split into text (characters)
# and counts, one row per subject. Library tactics are measured by their
# calls on both sides, characters and number, so the row is one quantity.
SPLITCSV = os.path.join(PAPER, "split.csv")
SPLIT = [("library tactic calls", "LIBCALLTEXT",  "LIBCALLCOUNT"),
         ("wrapper tactics",    "TACTICTEXT",     "TACTICCOUNT"),
         ("definitions",        "DEFTEXT",        "DEFCOUNT"),
         ("coinductive proofs", "COINDPROOFTEXT", "COINDPROOFCOUNT")]

# The paper reports the whole development, so every macro reads main+extra.
SCOPE = "main+extra"

# macro stem -> how to get that measure out of a corner row
STEM = {
    "PROOFTEXT":   lambda r: r["proof chars"],
    "PROOFCOUNT":  lambda r: r["proofs"],
    # def chars now excludes tactic definitions, so proof, def and tactic text
    # partition the development and nothing has to be subtracted here.
    "DEFTEXT":     lambda r: r["def chars"],
    "DEFCOUNT":    lambda r: r["defs"],
    # The paper's tactic measures are the wrapper subset throughout.
    "TACTICTEXT":  lambda r: r["wrapper chars"],
    "TACTICCOUNT": lambda r: r["wrapper defs"],
    # Definitions built on the coinduction library, directly or through
    # another such definition. See the closure at the top of this file.
    "COINDDEFCOUNT": lambda r: r["coind defs"],
    # Distinct tactics of the coinduction library itself that the checkpoint
    # calls. Not the wrappers ITrees defines, the library's own interface.
    "LIBTACTICS": lambda r: r["lib tactics"],
    # Calls to those library tactics in proof and wrapper text, and the
    # characters of the names called.
    "LIBCALLCOUNT": lambda r: r["lib calls"],
    "LIBCALLTEXT":  lambda r: r["lib call chars"],
    # Coinductive proofs, per the classifier at the top of this file, and
    # their statement, proof and combined characters.
    "COINDPROOFCOUNT": lambda r: r["coind proofs"],
    "COINDPROOFHEAD":  lambda r: r["coind header chars"],
    "COINDPROOFBODY":  lambda r: r["coind body chars"],
    "COINDPROOFTEXT":  lambda r: r["coind header chars"] + r["coind body chars"],
    # The three kinds of text partition the development, so their sum is
    # every non-blank comment-free character in it.
    "TOTALTEXT": lambda r: r["proof chars"] + r["def chars"] + r["wrapper chars"],
}
SLOT = {"paco": "PACO", "old-verbose": "OLDV", "new-verbose": "NEWV",
        "old-optimized": "OLDO", "new-optimized": "NEWO"}
# Arrow and path labels exactly as they appear in deltas.csv, so the path keys
# are taken from PATHS rather than retyped.
EDGE = {"Port": "PORT", "Refactor": "REFACTOR", "Optimize": "OPTIMIZE",
        "Refactor'": "REFACTORPRIME", "Optimize'": "OPTIMIZEPRIME"}
EDGE.update(dict(zip([e for e, _, _ in PATHS],
                     ["BESTOLD", "NEWLIBGAIN", "OVERALL"])))
MAG = ["PROOFTEXTPORT", "TACTICTEXTPORT", "TACTICTEXTOVERALL",
       "COINDPROOFTEXTBESTOLD", "COINDPROOFTEXTOVERALL", "TACTICTEXTBESTOLD",
       "TACTICTEXTREFACTORPRIME", "LIBCALLCOUNTOVERALL", "TACTICCOUNTOVERALL",
       "TOTALTEXTOVERALL"]


def read_csv(name):
    p = os.path.join(HERE, name)
    if not os.path.exists(p):
        sys.exit(f"{name} not found; run a full collection before --emit")
    rows = list(csv.DictReader(open(p)))
    # The set of measures has changed before and will again. A CSV written by
    # an older version is missing columns; reading it would crash with a
    # KeyError or, worse, quietly emit a subset.
    if rows and name in ("corners.csv", "deltas.csv"):
        want = {f"{m} ({SCOPE})" for m in MEASURES}
        if name == "corners.csv":
            want |= set(TOKEN_KEYS)
        missing = sorted(want - set(rows[0]))
        if missing:
            sys.exit(f"{name} predates the current measures, missing "
                     f"{', '.join(missing)}.\nRe-run a full collection.")
    return rows


def emit_numbers():
    corners = {SLOT[r["corner"]]: r for r in read_csv("corners.csv")
               if r["corner"] in SLOT}
    rows = {r["arrow or path"]: r for r in read_csv("deltas.csv")}

    def cell(row, measure):
        return int(row[f"{measure} ({SCOPE})"])

    vals = {}
    for slot, row in corners.items():
        for stem, pick in STEM.items():
            vals[stem + slot] = f"{pick({m: cell(row, m) for m in MEASURES}):,}"

    # Every edge and path is a percentage of where it started.
    for key, name in EDGE.items():
        row = rows.get(key)
        if not row:
            continue
        start = corners.get(SLOT.get(row["from"], ""))
        if not start:
            continue
        for stem, pick in STEM.items():
            base = pick({m: cell(start, m) for m in MEASURES})
            move = pick({m: cell(row, m) for m in MEASURES})
            if base:
                vals[stem + name] = f"{move / base * 100:+.1f}\\%"
    for m in MAG:
        if m in vals:
            vals[m + "MAG"] = vals[m].lstrip("+-")

    paco = corners.get("PACO")
    if paco:
        vals["ITREESLOC"] = f"{int(paco['code lines']):,}"
        vals["ITREESFILES"] = paco["files"]
        # The same count the table shows. It used to be a separate
        # hand-entered figure and disagreed with the table by 388.
        vals["ITREESDEFS"] = f"{cell(paco, 'defs'):,}"
        # The subset of those definitions that is about coinduction.
        vals["ITREESCOINDDEFS"] = f"{cell(paco, 'coind defs'):,}"
        # The same count as COINDPROOFCOUNTPACO, under the name the prose uses.
        vals["ITREESCOINDPROOFS"] = f"{cell(paco, 'coind proofs'):,}"
        # Proof text, definition text and tactic text together, which is the
        # whole development once comments and blank lines are gone.
        vals["ITREESCHARS"] = f"{sum(cell(paco, m) for m in
            ('proof chars', 'def chars', 'wrapper chars')):,}"

    # Coinductive proofs followed one by one from paco to new-optimized: a
    # proof is matched when its file and statement name are the same in both
    # and appear once in each. Of those, how many got shorter (header plus
    # body) and how many grew. Shows the drop is spread across proofs rather
    # than carried by a few.
    each = collections.defaultdict(lambda: collections.defaultdict(list))
    tier = {}
    for r in read_csv("coind-proofs.csv"):
        key = (r["file"], r["statement"])
        each[r["corner"]][key].append(
            int(r["header chars"]) + int(r["body chars"]))
        if r["corner"] == "paco":
            tier[key] = r["tier"]
    before, after = each["paco"], each["new-optimized"]
    pairs = [(before[k][0], after[k][0]) for k in before
             if len(before[k]) == 1 and len(after.get(k, ())) == 1]
    if pairs:
        vals["COINDMATCHED"] = f"{len(pairs):,}"
        vals["COINDMATCHEDSHRANK"] = f"{sum(b < a for a, b in pairs):,}"
        vals["COINDMATCHEDGREW"] = f"{sum(b > a for a, b in pairs):,}"
        # How much the matched proofs shrank together, unsigned.
        old, new = sum(a for a, _ in pairs), sum(b for _, b in pairs)
        vals["COINDMATCHEDDROP"] = f"{(old - new) / old * 100:.1f}\\%"
    # paco proofs with no counterpart that are paco's own helper or
    # monotonicity lemmas (tiers "helper" and "mono"), not entry points.
    vals["COINDPACOMACHINERY"] = f"{sum(1 for k in before if k not in after and tier.get(k) in ('helper', 'mono')):,}"
    # The rest of the unmatched paco proofs: entry points with no counterpart
    # under the same name (renamed, merged or removed), so that matched,
    # machinery and these add up to every paco coinductive proof.
    vals["COINDPACOOTHER"] = f"{sum(1 for k in before if k not in after and tier.get(k) == 'entry'):,}"

    # Counts the prose states one by one. Derived here rather than typed, so
    # that a sentence naming a number cannot drift from the branches.
    tok = lambda row, t: int(row[f"token {t}"])
    ov, nv, no = (corners.get(k) for k in ("OLDV", "NEWV", "NEWO"))
    if ov and nv:
        # The port removed these between old-verbose and new-verbose, which is
        # the arrow the surrounding sentence is about.
        vals["WRAPPERSREMOVED"] = f"{cell(ov, 'wrapper defs') - cell(nv, 'wrapper defs'):,}"
        vals["CHANGELINESREMOVED"] = f"{tok(ov, 'change') - tok(nv, 'change'):,}"
    if paco:
        # paco exposed monotonicity automation, but ITrees still had to wrap it
        # per development; new-rocq-coinduction exposes it directly.
        vals["PMONAUTOSITES"] = f"{tok(paco, 'pmonauto'):,}"
    if no:
        vals["TOWERINDUCTIONSITES"] = f"{tok(no, 'tower induction'):,}"
        vals["ICAUTOCALLSITES"] = f"{tok(no, 'icauto'):,}"
        vals["MONAUTODISCHARGED"] = f"{tok(no, 'monauto'):,}"

    # Up-to bind, the declaration the paper contrasts by name.
    snip = {r["snippet"]: r for r in read_csv("snippets.csv")} if os.path.exists(
        os.path.join(HERE, "snippets.csv")) else {}
    if {"UPTOBINDPACO", "UPTOBINDNEW"} <= set(snip):
        a, b = snip["UPTOBINDPACO"], snip["UPTOBINDNEW"]
        vals["UPTOBINDPACO"] = f"{int(a['chars']):,}"
        vals["UPTOBINDNEW"] = f"{int(b['chars']):,}"
        vals["UPTOBINDPACODECLS"] = a["declarations"]
        vals["UPTOBINDNEWDECLS"] = b["declarations"]
        vals["UPTOBINDDROP"] = \
            f"{(int(a['chars']) - int(b['chars'])) / int(a['chars']) * 100:.1f}\\%"

    # The coinduction figure compares the two tactic implementations. Both are
    # in characters, like every other size in the paper; this figure used to be
    # the one place that reported lines, and its two Rocq figures had been
    # typed as the same number by mistake.
    lib = {r["library"]: r for r in read_csv("libraries.csv")} if os.path.exists(
        os.path.join(HERE, "libraries.csv")) else {}
    pac = lib.get("paco 4.2.3")
    rel, rew = lib.get("rocq-coinduction"), lib.get("companion-and-tower")
    if pac:
        # The size of the interface, as opposed to how much of it gets used.
        vals["PACOTACTICDEFS"] = f"{int(pac['tactic defs']):,}"
    if rew:
        vals["NEWRCTACTICDEFS"] = f"{int(rew['tactic defs']):,}"
    if rel and rew and "tactics.v chars" in rel:
        old_ocaml = int(rel["ocaml chars"])
        old_rocq = int(rel["tactics.v chars"])
        new_rocq = int(rew["tactics.v chars"])
        vals["OLDIMPLOCAML"] = f"{old_ocaml:,} characters"
        # Section 4 describes the plugin by length rather than by size, which
        # is the one place lines are the better unit: the point there is how
        # much OCaml had to be read to debug it.
        vals["OLDIMPLOCAMLLINES"] = f"{int(rel['ocaml lines']):,} lines"
        vals["OLDIMPLROCQLINES"] = f"{int(rel['tactics.v lines']):,} lines"
        vals["OLDIMPLROCQ"] = f"{old_rocq:,} characters"
        vals["NEWIMPLROCQ"] = f"{new_rocq:,} characters"
        total = old_ocaml + old_rocq
        vals["TACTICIMPLDROP"] = f"{(total - new_rocq) / total * 100:.1f}\\%"

    bt = {r["corner"]: float(r["seconds"])
          for r in read_csv("buildtime.csv")} if os.path.exists(
              os.path.join(HERE, "buildtime.csv")) else {}
    for label, slot in (("paco", "PACO"), ("old-verbose", "OLDV"),
                        ("new-optimized", "NEWO")):
        if label in bt:
            vals["BUILDTIME" + slot] = f"{bt[label]:.1f}\\,s"
    # The libraries themselves. A client builds one of these as well as ITrees,
    # so the regression at the ITrees level is only half the story.
    if "paco library" in bt and "new-rocq-coinduction library" in bt:
        pl, nl = bt["paco library"], bt["new-rocq-coinduction library"]
        vals["BUILDTIMEPACOLIB"] = f"{pl:.1f} seconds"
        vals["BUILDTIMENEWRCLIB"] = f"{nl:.1f} seconds"
        vals["BUILDTIMELIBSAVING"] = f"{pl - nl:.1f} seconds"
        if "paco" in bt and "new-optimized" in bt:
            net = (nl + bt["new-optimized"]) - (pl + bt["paco"])
            vals["BUILDTIMENET"] = f"{abs(net):.1f} seconds"
            vals["BUILDTIMENETPCT"] = \
                f"{abs(net) / (pl + bt['paco']) * 100:.1f}\\%"
            # what a client actually builds: the library and then ITrees
            # Bare numbers for the table, which puts the unit in its caption.
            # LIB / DEV / STACK by PACO / NEWRC, all seconds.
            vals["BUILDTIMESTACKPACO"] = f"{pl + bt['paco']:.1f}"
            vals["BUILDTIMESTACKNEWRC"] = f"{nl + bt['new-optimized']:.1f}"
            vals["BUILDTIMELIBPACO"] = f"{pl:.1f}"
            vals["BUILDTIMELIBNEWRC"] = f"{nl:.1f}"
            vals["BUILDTIMEDEVPACO"] = f"{bt['paco']:.1f}"
            vals["BUILDTIMEDEVNEWRC"] = f"{bt['new-optimized']:.1f}"

    if "paco" in bt and "new-optimized" in bt:
        # The gap from paco to new-optimized, as measured. Both places the
        # paper uses it, the bound in section 6 and the figure in section 7,
        # get the measurement itself rather than a rounded one.
        vals["BUILDTIMEOVERALL"] = \
            f"{bt['new-optimized'] - bt['paco']:.1f} seconds"
        vals["BUILDTIMEOVERALLPCT"] = \
            f"{(bt['new-optimized'] - bt['paco']) / bt['paco'] * 100:.1f}\\%"

    src = open(NUMBERS).read()
    wrote, missing = [], []
    for name, body in sorted(vals.items()):
        pat = re.compile(r"(\\newcommand\{\\" + name + r"\}\{)(.*?)(\}\s*$)", re.M)
        if not pat.search(src):
            missing.append(name)
            continue
        if pat.search(src).group(2) != body:
            wrote.append(name)
        src = pat.sub(lambda m: m.group(1) + body + m.group(3), src, count=1)
    open(NUMBERS, "w").write(src)

    # Written from the macro values themselves, so the chart and the prose
    # cannot disagree by rounding.
    # Removed is paco minus fixed, so a reduction is positive. Characters are
    # written whole; the figure scales them.
    with open(SPLITCSV, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["idx", "subject", "text_removed", "text_pct", "text_from",
                    "text_to", "count_removed", "count_pct", "count_from",
                    "count_to"])
        num = lambda k: int(vals[k].replace(",", ""))
        pct = lambda k: vals[k].replace("\\%", "")
        k = lambda n: f"{n / 1000:.1f}k"
        for i, (subject, text, count) in enumerate(SPLIT):
            a, b = num(text + "PACO"), num(text + "NEWO")
            c, d = num(count + "PACO"), num(count + "NEWO")
            w.writerow([i, subject, a - b, pct(text + "OVERALL"), k(a), k(b),
                        c - d, pct(count + "OVERALL"), c, d])

    print(f"\nEMIT -> {os.path.relpath(NUMBERS, ROOT)}")
    print(f"  {len(vals) - len(missing):3d} macros owned by this script")
    print(f"  {len(wrote):3d} changed" + (": " + ", ".join(wrote) if wrote else ""))
    if missing:
        print(f"  {len(missing):3d} derived but absent from numbers.tex: "
              + ", ".join(missing))
    print(f"  wrote {os.path.relpath(SPLITCSV, ROOT)}")
    print("\n  Macros this script does NOT own, and which stay hand-entered:")
    owned = set(vals)
    hand = sorted(m for m in re.findall(r"\\newcommand\{\\([A-Z]+)\}", src)
                  if m not in owned)
    print("    " + ", ".join(hand))
    return 0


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

        # --emit-only pushes the last run into the paper without remeasuring.
        if "--emit-only" in args:
            return emit_numbers()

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
        if full:
            measure_snippets(work)
        bad = validate(corners, delta, full)
        # Only a clean full run may rewrite the paper: a partial run would
        # leave numbers.tex describing two different measurements at once.
        if "--emit" in args:
            if not full:
                print("\n--emit needs a full run; measure every corner")
            elif bad:
                print("\n--emit skipped: validation failed")
            else:
                emit_numbers()
        return bad
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
