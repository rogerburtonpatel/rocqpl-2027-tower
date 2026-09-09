#!/usr/bin/env python3
"""Tests for the counting functions in paper-data/collect-data.py.

Every expected number here was counted by hand from the fixture text printed
in the docstring of the test that uses it, before the code was run. If a test
fails, the disagreement is between a human count and the script, and one of
them is wrong; the failure message prints both.

    ./test_counting.py          run them all, exit non-zero on any failure
    ./test_counting.py -v       also print each test that passes

No test framework, on purpose: this file should be readable by someone who
wants to check the paper's numbers and does not want to install anything.
"""
import importlib.util, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "paper-data", "collect-data.py")

spec = importlib.util.spec_from_file_location("collect_data", SCRIPT)
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)


# ---------------------------------------------------------------- harness
FAILS, RUN = [], 0


def check(what, got, want):
    global RUN
    RUN += 1
    if got != want:
        FAILS.append(f"{what}\n      hand count: {want!r}\n      script:     {got!r}")
    elif "-v" in sys.argv:
        print(f"  ok  {what}")


def count_text(src, wanted=()):
    """Run count_file over a string by writing it to a temporary file."""
    with tempfile.NamedTemporaryFile("w", suffix=".v", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        return cd.count_file(path, set(wanted))
    finally:
        os.unlink(path)


# ------------------------------------------------------- strip_comments
# A comment becomes spaces, so the line it occupied stops being a code line
# but the file's line numbering does not shift.
check("comment becomes spaces, newline kept",
      cd.strip_comments("a (* x *) b"), "a         b")
# 'a', space, then "(* x" is 4 chars -> 5 spaces before the newline; after it
# "y *)" is 4 chars plus the space before 'b' -> 5 spaces. Line numbering is
# preserved, which is what lets a failure be reported at the right line.
check("comment spanning a newline keeps the newline",
      cd.strip_comments("a (* x\ny *) b"), "a     \n     b")
check("nested comments close at the outer one",
      cd.strip_comments("a (* (* x *) *) b"), "a               b")
# A string is not a comment. This matters: the plugin's dune file mentions
# "coq-coinduction.plugin" and Coq sources quote (* in error messages.
check("a string literal is left alone",
      cd.strip_comments('Ltac f := fail "(*".'), 'Ltac f := fail "(*".')


# -------------------------------------------------------------- commands
def cmds(s):
    return [s[a:b].strip() for a, b in cd.commands(s)]


check("a period followed by space ends a command",
      cmds("One. Two."), ["One.", "Two."])
# ITree.Core.ITreeDefinition must not split: this is the bug that made
# `rocq wc` overcount proofs by about 1500 lines across the development.
check("a qualified name does not end a command",
      cmds("Require Import ITree.Core.Defs. Next."),
      ["Require Import ITree.Core.Defs.", "Next."])
check("a period inside brackets does not end a command",
      cmds("Definition f := (a.b). Next."), ["Definition f := (a.b).", "Next."])
check("a period inside a string does not end a command",
      cmds('Ltac f := idtac "a. b". Next.'), ['Ltac f := idtac "a. b".', "Next."])


# ------------------------------------------------------------------ size
# size strips each line, so indentation never counts, and blank lines are
# dropped. Both are what makes the measure independent of formatting.
check("size ignores indentation and blank lines",
      cd.size("  ab\n\n    cde\n"), (2, 5))


# ----------------------------------------------------------- tactic_name
check("Ltac name", cd.tactic_name("Ltac boom := auto."), "boom")
check("attributes are stripped before the keyword",
      cd.tactic_name("#[local] Ltac boom := auto."), "boom")
check("Global is stripped before the keyword",
      cd.tactic_name("Global Ltac boom := auto."), "boom")
check("Tactic Notation is named by its literal words",
      cd.tactic_name('Tactic Notation "step" "in" ident(h) := idtac.'),
      "step in")
check("a Definition is not a tactic",
      cd.tactic_name("Definition two := 2."), None)


# ----------------------------------------------------------- opens_proof
check("a Lemma opens a proof", cd.opens_proof("Lemma l : True."), True)
check("Next Obligation opens a proof",
      cd.opens_proof("Next Obligation."), True)
check("a Definition with a top level := does not",
      cd.opens_proof("Definition two : nat := 2."), False)
check("a Definition without one is given by tactics, so it does",
      cd.opens_proof("Definition two : nat."), True)
# The := here is inside parentheses, so it is a default argument and not the
# body; the definition is still given by tactics.
check("a := inside brackets does not count as the body",
      cd.opens_proof("Definition f (n := 0) : nat."), True)
check("a Require does not open a proof",
      cd.opens_proof("Require Import ITree.Core."), False)


# ------------------------------------------------------------ count_file
# fixture.v, counted by hand. Lines, stripped of indentation:
#
#   1  (* a comment *)              comment, becomes blank
#   2  Definition two : nat := 2.   26   def
#   3                               blank
#   4  Lemma easy : 1 = 1.          19   def    (the statement)
#   5  Proof.                        6   proof
#   6  reflexivity.                 12   proof
#   7  Qed.                          4   proof
#   8                               blank
#   9  Ltac boom := auto.           18   wrapper (it is in the wanted set)
#
#   code lines    6
#   def chars     26 + 19 = 45      1 def   (the Definition)
#   proof chars    6 + 12 + 4 = 22  1 proof (the Lemma)
#   wrapper chars 18                1 wrapper
FIXTURE = open(os.path.join(HERE, "fixture.v")).read()
got, names = count_text(FIXTURE, wanted={"boom"})
check("fixture code lines", got["code lines"], 6)
check("fixture def chars", got["def chars"], 45)
check("fixture proof chars", got["proof chars"], 22)
check("fixture defs", got["defs"], 1)
check("fixture proofs", got["proofs"], 1)
check("fixture tactic names found", names, ["boom"])
check("fixture wrapper defs", got["wrapper defs"], 1)
check("fixture wrapper chars", got["wrapper chars"], 18)

# The three kinds partition the file: every non-blank comment-free character
# is in exactly one of them. If this stops holding the measures overlap and
# the paper's totals stop adding up.
stripped = cd.strip_comments(FIXTURE)
allchars = sum(len(l.strip()) for l in stripped.split("\n") if l.strip())
check("proof + def + wrapper is every character",
      got["proof chars"] + got["def chars"] + got["wrapper chars"], allchars)

# def chars no longer contains wrapper text. This is the change that made the
# three kinds disjoint; numbers.tex used to subtract by hand.
check("def chars excludes wrapper text", got["def chars"], 45)

# Only a wrapper leaves def text. A tactic the development defines for its own
# reasons is ordinary def text, so with an empty wanted set the same file has
# no wrapper characters at all and the Ltac's 18 chars go back to def.
plain, _ = count_text(FIXTURE, wanted=set())
check("a non-wrapper tactic is not a wrapper", plain["wrapper defs"], 0)
check("and its characters count as def text",
      plain["def chars"], got["def chars"] + 18)
check("so the partition still holds",
      plain["proof chars"] + plain["def chars"] + plain["wrapper chars"],
      allchars)

# A qualified name inside a tactic body. The '.' in Module.foo is followed by
# a letter, not whitespace, so it does not end the command; the definition
# must be read through to the final period.
#
#   Ltac boom := apply Module.foo.     29 chars, all tactic
QUALIFIED = "Ltac boom := apply Module.foo.\n"
q, qnames = count_text(QUALIFIED, wanted={"boom"})
check("a qualified name in a tactic body is one command",
      qnames, ["boom"])
check("the tactic is read to its last period",
      q["wrapper chars"], len("Ltac boom := apply Module.foo."))
check("nothing leaks into def chars", q["def chars"], 0)
check("it is one wrapper, not two", q["wrapper defs"], 1)

# The same, spread over lines and with several qualified names, so a partial
# read would show up as a short count rather than as a wrong name.
MULTI = ("Ltac deep :=\n"
         "  apply A.B.c;\n"
         "  rewrite X.Y.z.\n")
m, mnames = count_text(MULTI, wanted={"deep"})
check("a multi-line tactic with qualified names is one command",
      mnames, ["deep"])
check("its characters are all three lines",
      m["wrapper chars"],
      len("Ltac deep :=") + len("apply A.B.c;") + len("rewrite X.Y.z."))
check("and it does not run past its period",
      count_text(MULTI + "Definition after := 0.\n",
                 wanted={"deep"})[0]["def chars"],
      len("Definition after := 0."))

# A statement and its proof on one line: the characters split between the two
# columns rather than being counted twice.
one_line, _ = count_text("Lemma l : True. Proof. exact I. Qed.\n")
check("one line holding both counts once as a line",
      one_line["code lines"], 1)
check("its def half", one_line["def chars"], 15)
check("its proof half", one_line["proof chars"], 21)
check("the halves sum to the stripped line",
      one_line["def chars"] + one_line["proof chars"],
      len("Lemma l : True. Proof. exact I. Qed."))

# An unfinished proof runs to the end of the file rather than swallowing
# nothing, so an Admitted or a missing Qed cannot silently zero the column.
admitted, _ = count_text("Lemma l : True.\nProof.\nAdmitted.\n")
check("Admitted closes a proof", admitted["proof chars"],
      len("Proof.") + len("Admitted."))

# Counts, on a file with several of each kind.
MIXED = ("Definition a := 0.\n"
         "Definition b := 1.\n"
         "Lemma l : True.\nProof. exact I. Qed.\n"
         "Ltac t1 := auto.\n"
         'Tactic Notation "t2" := idtac.\n')
mx, _ = count_text(MIXED, wanted={"t1", "t2"})
check("counts: two definitions", mx["defs"], 2)
check("counts: one proof", mx["proofs"], 1)
check("counts: two wrappers", mx["wrapper defs"], 2)


# ------------------------------------------------------------ token counts
# The paper states some numbers one by one, as in "monauto discharges 17 of
# them". Those used to be typed by hand and went stale whenever a branch
# moved, so count_file counts them too. Every expectation below was counted by
# hand from the source printed above it.

# Comments must not count. This is the whole point: the word "change" appears
# in prose far more often than the tactic does.
#
#   Ltac t := change (a = b).          one change
#   (* we change nothing here *)       none, it is a comment
#   Lemma l : True. Proof. exact I. Qed.
TOK = ('Ltac t := change (a = b).\n'
       '(* we change nothing here *)\n'
       'Lemma l : True. Proof. exact I. Qed.\n')
tk, _ = count_text(TOK)
check("change counts once, and not in a comment", tk["token change"], 1)

# A prefix or suffix must not match: `changed` and `exchange` are not the
# tactic, and Eqit.v contains both spellings of tower induction.
#
#   change x.  changed y.  exchange z.        -> one
#   tower induction.  tower_induction.        -> two
WORDS = ('Ltac a := change x.\n'
         'Ltac b := idtac changed exchange.\n'
         'Ltac c := tower induction.\n'
         'Ltac d := tower_induction.\n')
wk, _ = count_text(WORDS)
check("change does not match changed or exchange", wk["token change"], 1)
check("tower induction counts both spellings", wk["token tower induction"], 2)

# A call is counted wherever it appears, including inside another tactic's
# body, because that is a site where the tactic does work.
#
#   Ltac solve_it := monauto; monauto.     two
#   Lemma l : True. Proof. monauto. Qed.   one
CALLS = ('Ltac solve_it := monauto; monauto.\n'
         'Lemma l : True. Proof. monauto. Qed.\n')
ck, _ = count_text(CALLS)
check("monauto counted at every call site", ck["token monauto"], 3)
check("icauto absent counts zero", ck["token icauto"], 0)

# Token counts are independent of the wrapper list: they count occurrences of
# a name, not definitions of it, so passing a wanted set changes nothing.
ck2, _ = count_text(CALLS, wanted={"solve_it"})
check("token counts do not depend on the wrapper list",
      ck2["token monauto"], ck["token monauto"])


# ------------------------------------------------------------------ done
print(f"\n{RUN - len(FAILS)}/{RUN} passed")
for f in FAILS:
    print(f"\nFAIL  {f}")
sys.exit(1 if FAILS else 0)
