# Data for the RocqPL writeup

HUMAN: This file was written by AI to document infrastructure that was either
created or vetted by a human. 

Everything here is reproducible from the checkouts alone. Nothing modifies a
working tree: every revision is read with `git archive` into a temporary
directory.

```
./collect-data.py           # measure every corner and arrow, then validate
./collect-data.py --emit    # the same, then write paper/data/numbers.tex and split.csv
./collect-data.py --library # compare the coinduction libraries -> libraries.csv
./run-probes.sh             # compiles probes.v; exit 0 means every claim holds
```

`collect-data.py` is the only measuring script, and its docstring is the full
reference: the diagram, every measure, every output file and the validation
checks. This file records where the inputs live and what a reader should know
before quoting a number.

## Inputs

Every input is pinned to a commit, so the numbers do not drift as the
repositories move on. Paths are relative to `coinduction/`.

| corner | what | where |
|---|---|---|
| `paco` | InteractionTrees on paco | `itrees-all/itrees-old/InteractionTrees` at `bd356ec` |
| `old-verbose` | ported to `rocq-coinduction 1.21`, verbatim style | `itrees-all/InteractionTrees` at `7594fff` (`bench/oldlib-verbose`) |
| `new-verbose` | the same, on the rewritten library | `itrees-all/InteractionTrees` at `ba74103` (`bench/newlib-verbose`) |
| `old-optimized` | `old-verbose` with dead tactics deleted | `itrees-all/InteractionTrees` at `9ef16fd` (`bench/oldlib-optimized`) |
| `new-optimized` | `new-verbose` with dead tactics deleted | `itrees-all/InteractionTrees` at `b6e309b` (`bench/newlib-optimized`) |

| library | where |
|---|---|
| paco 4.2.3 | the installed copy in `~/.opam/default/lib/coq/user-contrib/Paco` |
| `rocq-coinduction 1.21`, with its OCaml plugin | `~/home/learning-sandbox/learning/rocq/coinduction/pous-coinduction` at `ac51c83` |
| the rewritten library | `companion-and-tower` at `0e71c6e` (`COIND_REV`; on `new-version`) |

The rewritten library at `0e71c6e` supplies the library tactic names the ITrees
corners are counted against, the `companion-and-tower` row of
`libraries.csv`, the library build in `--buildtime`, and the library
`run-probes.sh` compiles against.

## Outputs

| file | written by | contents |
|---|---|---|
| `corners.csv` | every full run | one row per corner, every measure, both scopes |
| `deltas.csv` | every full run | one row per arrow and path |
| `coind-proofs.csv` | every full run | one row per coinductive proof per corner |
| `snippets.csv` | every full run | the individual declarations the prose names |
| `buildtime.csv` | `--buildtime` | best of three build times per corner |
| `libraries.csv` | `--library` | size of each coinduction library and its tactic layer |

`--emit` then writes `paper/data/numbers.tex` and `paper/data/split.csv`, which
are the paper's only inputs from here.

Each measure is reported for two scopes, `main` (`theories/` alone) and
`main+extra` (`theories/` and `extra/`). `extra/` holds the downstream
developments built on the library: `IForest`, `ITrace`, `Secure` and
`Dijkstra`. The paper reports `main+extra`, because that is the whole
development. ITrees' `tests/` is a separate extraction harness and is out of
scope at every corner.

## `rocq wc` is not sound enough to use here

`rocq wc` is the obvious tool for the specification/proof split and it gets
these files badly wrong. Its lexer, `rocq-core/tools/rocqwc.mll`, matches the
keywords `Definition`, `Fixpoint` and `Instance` at **any** position in the
token stream rather than at the head of a command. So the import line

```coq
Require Export ITree.Core.ITreeDefinition.
```

fires the `def_start` rule on the `Definition` inside `ITreeDefinition`, enters
the lexer's `definition` state, finds no `:=` before the next dot, and concludes
that a proof has begun. Everything to the next `Qed` is then counted as proof.
`theories/Interp/Recursion.v` and `theories/Interp/Handler.v` contain no proof
at all, no `Proof.` and no `Qed.`; `rocq wc` reports 62 proof lines in each.

The same lexer errs in the other direction. Its `definition` state accepts a
`:=` anywhere, including inside parentheses, so a statement with a named
argument such as

```coq
#[global] Instance eqit_secure_proper_chain
  ... (c : Chain (secure_eqit_mon (E := E) Label priv RR b1 b2 l)) : ...
```

returns the lexer to specification, and the 88-line proof that follows is
counted as specification. `theories/Eq/Eqit.v` has 29 statements of that shape.

Across the whole development the two errors do not cancel: `rocq wc`
overcounts proof by about 1 500 lines at each checkpoint.

`collect-data.py` classifies with `opens_proof`, which requires the command
keyword at the head of a command and the `:=` at top level. The `rocq wc` bug
itself is written up in `rocqwc-mwe/rocqwc-unsound.md`, with minimal
reproducers alongside it.

## Behavioural claims

`probes.v` states nine claims as Rocq goals and `run-probes.sh` compiles it
against the rewritten library at `0e71c6e`. Compilation succeeding is the
evidence. The claims cover the fixpoint-in-a-premise case that the plugin
rejected, the arity at which `apply sub_bChain` does not type, stepping through
a definition that stands for a fixpoint, the candidate name clashing with a
binder of the goal, automatic inf-closedness for the relation classes at that
arity, and functor monotonicity by `monauto`.

`old-library-errors/` holds the other side: goals the released library rejects,
and the messages it gives.

## Caveats a reader should know

- The corners do not have identical file sets. `paco` has 96 files across
  `theories/` and `extra/`, the four ported corners 93. Files were deleted
  during the port, including `Eq/Paco2.v`, whose `pcofix` reimplementation
  counts against `paco` and vanishes afterwards.
- `extra/` changes little along Refactor, because the move to the new library
  touched it only where the old one broke. It is included because leaving it
  out would flatter the result.
- A tactic-surface count from grep needs a compile behind it. Three times in
  this work a name-based scan misled us: `intros !` is declared with a space and
  invoked without one 51 times, so grep found only its two definitions and
  called it dead; `eret`, `etau` and `evis` are the same names doing different
  jobs before and after the port; and a shell counter reported `bcbn` as unused
  when it has 50 uses. Every deletion here was confirmed by building.
- Build times in `buildtime.csv` are best of three `make -j1` rounds on one
  machine; they are comparable with each other, not with other machines.
