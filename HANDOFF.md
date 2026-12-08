# Handoff: the CPP 2027 experience-report paper

**This repo, `rocqpl-2027-tower` (2026-12-08):** split out of the `rocqpl`
branch of `cpp`. The paper is the RocqPL 2027 extended abstract,
`paper/rocqpl.tex`, built by `make` in `paper/`. The CPP entry points and
sections live on `main` of `cpp`. The data pipeline, tests, macros and figures
below are unchanged. Every input revision is now pinned to a commit, so the
numbers no longer drift with the branches. The line-number freeze does not
apply.

AI: this file was written by the assistant. It records what is expensive to
re-derive, not what the code already says. Written 2026-09-09.

The paper is an experience report on porting Interaction Trees from `paco` to
`rocq-coinduction`, then rewriting that library's tactic layer.

---

## Where things are

| path | what it is |
|---|---|
| `coinduction/companion-and-tower` | the rewritten library, `\newrc{}`. Measured at `0e71c6e` on `new-version`. 13 tracked files |
| `coinduction/papers/rocqpl-2027-tower` | the paper, the measurement, the tests. 43 tracked files |
| `coinduction/itrees-all/InteractionTrees` | four benchmark branches, `bench/{old,new}lib-{verbose,optimized}`, measured at the commits below |
| `coinduction/itrees-all/itrees-old/InteractionTrees` | the paco baseline, revision `bd356ec` |
| `~/home/learning-sandbox/learning/rocq/coinduction/pous-coinduction` | the released library at `ac51c83`, with the OCaml plugin |

`companion-and-tower` still carries **123 MB of build residue on disk** in
`slides/` (122 MB of it a `.venv`) and 96 KB of stray aux in `paper/`. Both are
gitignored, so `git archive` is clean, but a `zip -r` or `cp -r` ships all of it.

---

## The experiment

Five checkpoints, three named moves, two file scopes. This shape is the spine of
the whole paper and every macro name derives from it.

```
        PACO --------- Port --------> OLDV
                                       | \
                              Refactor |  \ Optimize
                                       v   v
                                     NEWV  OLDO
                                       \   /
                          Optimize'     \ /     Refactor'
                                         v
                                        NEWO
```

- **PACO** `itrees-old@bd356ec`, **OLDV** `bench/oldlib-verbose@7594fff`,
  **NEWV** `bench/newlib-verbose@ba74103`, **OLDO** `bench/oldlib-optimized@9ef16fd`,
  **NEWO** `bench/newlib-optimized@b6e309b`. The script reads the commits, not
  the branch names.
- *Refactor* and *Refactor'* are one move, as are *Optimize* and *Optimize'*.
  The script measures all four and validates that the square commutes.
- Scopes are `main` = `theories/`, and `main+extra` = `theories/` + `extra/`.

Every corner must descend from OLDV. The script hard-fails
otherwise. That ancestry was repaired once by rebasing, and two of the branches
carry `-s ours` merges recording changes that were verified already present.

---

## The measurement

`paper-data/collect-data.py` is the only data script. It reads each
revision with `git archive` into a temp dir, so working trees are never touched.
A full run takes about three seconds. `--buildtime` and `--library` compile and
are slow.

**Three disjoint kinds of text**, and they partition every non-blank
comment-free character:

- **proof** — the text between a statement and its `Qed`
- **wrapper** — a tactic definition that exists to drive the coinduction
  library, per the two tables at the top of the script
- **def** — everything else, including any `Ltac` that is not a wrapper

Counts answer a different question from characters. `defs` counts commands that
introduce a definition, `proofs` counts commands that open a proof, and the two
do not add up to the number of commands, because a `Require` or a `Hint` is
neither.

### Decisions that took work to reach

**Coinductive-proof classifier: wide and symmetric.** A narrow classifier that
looks only for entry points missed 199 paco proofs, 105,722 characters, that use
`gclo` or `gfinal` or `pclearbot` without `pcofix`, while still counting their
`coinduction`-proved replacements. That reported +7.2% growth. The wide rule
reports **-17.1%**, and every variant of it lands between -16.8% and -19.6%, so
-17.1% is the most conservative of the family.

**`body` is deliberately not a classifier token.** It is a `rocq-coinduction`
record field and also an ordinary variable name, as in
`intros body1 body2 EQ_BODY` in `theories/Core/KTreeFacts.v`. Including it
wrongly classified 11 proofs and 3,606 characters.

**Arrow scope is the union of both ends, not the intersection.** A proof
classified at only one end still contributes its size at both. Under
intersection *Refactor* reads +0.6%, because 14 proofs gained library vocabulary
and entered scope carrying only their after-size. Under union it is -0.8%.

**The file-level restriction is the headline restriction.** A file is in scope
if any of its proofs mentions coinduction in the statement or the proof. 49 of
96 files, 343,292 to 297,503, **-13.3%**. Two facts defend it and both belong in
the paper: the 47 excluded files moved by **111 characters in total**, and **34
of the 47 are unchanged in substance**, 16 byte-identical and 18 differing only
by `From Coq` to `From Stdlib`.

**Section plumbing is excluded from `defs`.** `Context`, `Variable`,
`Parameter` and `Hypothesis` declare rather than define, and counting them makes
the def column track how a development is sectioned. `Parameter` alone moved by
25 between paco and the first port. Note the inconsistency, pinned in the test
fixture: `Axiom` **is** counted although Rocq treats `Axiom` and `Parameter` as
one command under two names. It appears twice in every corner, so it changes no
delta.

**Coinductive proofs are counted per proof, with helpers at both ends.**
Added 2026-09-22. `COIND_TIERS` in `collect-data.py` classifies each proof by
tokens in its statement or body. paco: entry points (`pcofix`, `ginit`,
`einit`, `gcofix`, `ecofix`), other paco machinery, and monotonicity lemmas.
Ports: `coinduction`, `tower`, `accumulate`, the `step` family, tower helpers
about `Chain`/`elem`, and `monauto`/`mon` monotonicity. The last two tiers on
each side are one another's counterparts, so both are counted, by Roger's
decision. Without them the port reads **-17.8%** in characters. With them it
reads **-16.9%**, 345,965 to 287,613, which is the owned number. Every proof is
listed in `paper-data/coind-proofs.csv` with its tier. `\ITREESCOINDPROOFS`
went from a hand-entered 212 to the measured 438.

**Library tactic calls are measured in characters.** Added 2026-10-30. `lib
calls` and `lib call chars` count each place proof or wrapper text names a
tactic of the coinduction library, and the characters of the names. A name in
def text is a term, and a name being defined (after `Ltac`, or quoted in a
`Notation`) is not a call, so neither counts. paco 18,359 to new-optimized
6,187 (-66.3%); 2,627 calls to 1,188. Owned as `LIBCALLTEXT*` and
`LIBCALLCOUNT*`. The size of each library's own tactic layer (paco 78.2k,
rocq-coinduction 22.8k) was considered and left out of the paper: it is not
ITrees text, and paco's is mostly per-arity duplication.

**Coinductive proofs are also followed one by one.** Added 2026-10-31.
`--emit` matches each coinductive proof in `coind-proofs.csv` by file and
statement name between paco and new-optimized (names appearing once in each).
`\COINDMATCHED` 298 match; `\COINDMATCHEDSHRANK` 254 got shorter and
`\COINDMATCHEDGREW` 44 longer. The matched proofs alone shrink about 9.5%, less
than the overall 18.0%, because the overall also counts proofs removed or
merged (438 to 385), which have no match.

**Seven convenience tactics were moved from *Port* into *Optimize*.** `taul`,
`taur`, `taus`, `genret`, `gentau`, `genvis` and `break_observe` call nothing
library-facing and any development could have written them. They were inlined on
the `-verbose` branches so that *Optimize* is what introduces them. Commit title
on those branches is `inlined tactics for measurement`, **with no co-author
trailer**, because the work is Roger's.

Two traps in that inlining, both hit once. `taul` and `taur` are **redefined
locally with different bodies** in `SecureEqEuttHalt.v` and
`SecureEqProgInsens.v`, so a global substitution silently rewrites Secure proofs
to the wrong constructor; the expander has to resolve each call site against the
latest definition above it in its own file. And inlining an `Ltac` **changes
name resolution**, because both `Rutt.v` and `Eqit.v` define `EqTauL`; ten sites
in `ITraceFacts.v` and `ITraceBind.v` needed `Eqit.` qualification.

### Output

`--emit` rewrites the **246 macros it owns** in `paper/data/numbers.tex`.
**Six stay hand-entered** and `--emit` prints them: `MONAUTOTOTAL`,
`NEWRCADDEDBUSINESSFORSTEPANDCOIND`, `PATTERNSITES`, `TESTGROWTH`,
`TESTSAFTER`, `TESTSBEFORE`.
**Never hand-edit a macro `--emit` owns.**

Seven CSVs survive the cleanup. Six in `paper-data/` are written by the script,
and nothing else touches them: `corners.csv`, `deltas.csv`, `snippets.csv` and
`coind-proofs.csv` on every full run, `libraries.csv` on
`--library`, `buildtime.csv` on `--buildtime`. One in `paper/data/`,
`split.csv`, is written by `--emit` for the one chart, Figure 1, which needs
numeric columns a macro cannot supply (paco against the fixed
library, text removed and counts removed per subject; library tactics are
measured by their calls on both sides).

After any remeasurement: `collect-data.py --emit`, then
`paper/check-placeholders.py`, which also fails if any chart CSV has
drifted from the macros.

---

## The tests

`tests/` has two files and no framework, so someone checking the numbers
installs nothing.

`fixture.v` is **real Rocq that compiles**. Ten regions marked
`(* ==== name ==== *)`, each one family of counting failure. **Every code line
carries its own character count in a trailing comment**, which is safe because
comments are blanked and then each line is stripped, so a blanked trailing
comment leaves only trailing spaces. A character total is checkable by adding
the column.

`test_counting.py` is a table of hand counts per region plus whole-file
invariants. **99 checks.** It sets `sys.dont_write_bytecode`, because a stale
`__pycache__` beside `collect-data.py` silently hid three mutations once.

**Fourteen deliberate breakages of the script were run against the suite and all
fourteen are caught.** Re-run that exercise if the suite changes.

### The bug the fixture found

`head()` stripped `Existing` as though it were a `Global`-style modifier, so
`Existing Instance f.` read as an `Instance` with no body, which is a proof, and
its proof text then ran forward to the next `Qed`, swallowing the definitions in
between. That happens **55 times in every one of the five corners**.

Fixing it moved **12,561 characters and 61 commands from proof to def,
identically at every corner**. Every arrow delta was therefore unchanged and
only the bases moved, which shifted the percentages slightly and all in the
paper's favour: `\PROOFTEXTPORT` -10.8% to **-11.2%**, `\PROOFTEXTOVERALL`
-11.8% to **-12.2%**, `\PROOFCOUNTPORT` -3.2% to **-3.4%**, `\DEFCOUNTPORT`
+1.9% to **+1.7%**, `\ITREESDEFS` 798 to **859**. 39 macros changed.

---

## Current headline numbers

| macro | value |
|---|---|
| `\PROOFTEXTPORTMAG` | 11.2% |
| `\PROOFTEXTOVERALL` | -12.2% |
| `\TACTICTEXTPORTMAG` | 129.2% above the paco baseline |
| `\TACTICTEXTOVERALLMAG` | 58.1% below it |
| `\UPTOBINDDROP` | 45.1%, 3 declarations and 1,367 chars to 1 and 750 |
| `\TACTICIMPLDROP` | 54.7% |
| `\BUILDTIMEOVERALL` | 6.2 seconds slower for ITrees |
| `\BUILDTIMENET` | 8.6 seconds faster for a client who builds both |

Build times were measured with `make -j1` over three interleaved trials on one
machine. Keep the recorded ones. A fresh run was abandoned because round one
read 118s against 81s from contention.

---

## Constraints in force

**The line-number freeze (CPP paper only; does not apply here).** Steve's review comments are keyed to line numbers in
`paper/main-line-numbers.pdf`, not to the `.tex` files.
`sections/01-intro.tex:15` holds a commented-out replacement paragraph with a
note saying the old one is kept to preserve those numbers. **Do not add or
remove body lines anywhere before that swap happens.** Bibliography entries are
safe. Body text is not. This was broken once by inserting an `\AI{}` sentence
into the live paragraph.

**Roger writes the paper.** "i am going to write the paper, never you." Typeset,
mark gaps, do not write prose unasked. All AI-written prose is wrapped in `\AI{}`
or the `aiblock` environment, and AI-written files carry a greppable `AI:` line
in a comment.

**Writing style.** Full sentences with explicit subjects. No dash or colon
joining clauses. Define every technical term on first use. Simplest example that
makes the point. And the four tells to avoid: writing toward cadence,
concede-then-rescue, narrating the sentence, and metaphor where a number exists.
The test is that every sentence carries a number or a fact.

**Verify Rocq by building**, with `make`, not with the rocq-piler MCP.

---

## Still open

1. **23 overfull hboxes**, worst about 31.7pt, against 2 underfull. Nearly all
   are prose lines ending in a `\code{}` that cannot hyphenate, mostly `\newrc{}`
   and `\rc{}`. Rules: do not break `\code`, fix by breaking earlier lines, go
   one by one. Already tried and rejected: `\sloppypar` costs 5 underfulls to fix
   1 overfull; paragraph-scoped `\emergencystretch` at 1 to 4em did not clear the
   worst case; a global one was tried and reverted.
2. **Library cruft audit**, across `\newrc{}` and all four ITrees branches, for
   anything embarrassing in a shared artifact. **Flag, do not fix.** Not started.
3. **Source TODO**, Roger's: whether to mention the upstreaming in progress,
   at `sections/04-results.tex:74`.
4. **Undecided.** `paper-data/probes.v`, `run-probes.sh` and `rocqwc-mwe/`
   (including `rocqwc-unsound.md`) are the evidence that `rocq wc` miscounts.
   Nothing cites them, though they support the choice §3 makes at
   `sections/03-port.tex:22` of characters over LOC. Six files.
5. PDFs are not gitignored, by request, so any stray PDF in the tree shows up
   as untracked.

---

## Gotchas that cost real time

- **zsh does not word-split an unquoted `$var`.** `set -- $spec` gives one
  argument, not two. This silently emptied the revision argument in a `git grep`
  and produced a confident wrong answer about the `Existing` bug being inert.
- **`git grep -E` is POSIX ERE and `\b` is not a word boundary there.** Use
  `-P`. Combined with the above, two independent faults gave the same zero.
- **zsh applies its `:e` history modifier to `$var:path`**, which breaks
  `git show "$rev:path"`. Use python or subprocess.
- **`\code{}` detokenizes**, so it takes raw underscores. `\code{eqit\_bind\_clo}`
  breaks the build.
- **A too-wide `tabular` or `tikzpicture` in a float overflows silently.**
  Measure with `\savebox` and `\the\wd`. Available width inside a grey
  `floatbox` is 228.3pt in one column and 493.1pt in a `figure*`.
- **TeX's paren nesting in the `.log` is unreliable** for locating an overfull
  box. Match on the offending text the log prints.
- **Deleting the `.aux` makes bibtex fail** with "I found no \citation commands".
  Just run latexmk again.
- **A `.gitignore` inside a subdirectory has paths relative to itself.**
  `paper/*.gitignore` containing `paper/*.pdf` meant `paper/paper/*.pdf` and
  matched nothing, which is how `main.pdf` came to be tracked.
- **Watch f-strings in throwaway Python.** `\\b` inside one searches for a
  literal backslash and returns zeros. That produced a confident wrong count
  twice; both were caught only because the answer was implausible.
