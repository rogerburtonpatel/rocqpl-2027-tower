# CPP paper

Format is the CPP call for papers requirement: ACM SIGPLAN proceedings format,
`acmart` with the `sigplan` option, 10pt, lightweight double-blind review, 12
pages excluding bibliography.

```
latexmk -pdf main.tex
```

## This is a typeset outline, not a draft

The prose is the author's. Three markers appear, and all vanish when
`\draftfalse` is set in `preamble.tex`:

| marker | means |
|---|---|
| `PH` (pink, caps) | a number the paper states that is not yet measured |
| `gap` (blue) | a blank the outline leaves: a figure to draw, an example to pick |
| `note` (amber) | an editorial remark from the typesetting pass. Not prose. |

## Two passes, two directories, one handoff file

Typesetting and data collection run in parallel and must not clobber each
other. The split:

| pass | owns | never touches |
|---|---|---|
| typesetting | `sections/`, `main.tex`, `preamble.tex`, `figures/` | `data/` |
| data | `data/`, `paper-data/`, the generation scripts | `sections/` |

**Every number the paper states is a macro defined once in
`data/numbers.tex`.** That single file is the whole handoff. The prose says
`\PROOFTEXTDROP`, never `12\%`. To land a measurement, replace one macro body:

```latex
\newcommand{\PROOFTEXTDROP}{\PH{PROOF-TEXT-DROP}}   % unfilled
\newcommand{\PROOFTEXTDROP}{12\%}                   % filled
```

Nothing in `sections/` changes when a number does, so the two passes never
touch the same file.

```
./check-placeholders.py         which numbers are still owed, and who uses them
./check-placeholders.py --all   every number, filled or not
```

It exits non-zero while any number is unfilled, so it doubles as a
submission gate.

## Layout

```
main.tex              document, \input's everything
preamble.tex          packages, markers, macros
coqlisting.tex        the listings language for Rocq
sections/             one file per section
data/numbers.tex      EVERY number, one per line   <- the handoff
figures/              tables and charts
check-placeholders.py what is still owed
refs.bib
```
