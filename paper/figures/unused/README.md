# Figures the paper does not use

Moved here so that a grep for `\AI` over `figures/` and `sections/` covers only
what is actually in the paper. Nothing here is `\input` by `main.tex`.

Every label is renamed to `unused-fig:...`, so if one of these is brought back
without being reviewed, the `\Cref` will fail loudly rather than resolve to a
figure number that is not there.

Filenames carry the same `unused-fig-` prefix as the labels, so one `grep` over
`figures/` and `sections/` finds everything that is actually in the paper and
nothing that is parked here.

To bring one back: move the file up to `figures/`, drop the `unused-` prefix
from both the filename and the `\label` (restoring `fig:` or `tab:`), fix the
`../../data/` paths to `data/`, and `\input` it. `fig-loc` and `tbl-headline` read CSVs in `paper/data/` that exist only for
them.

`tbl-library` and `tbl-timing` also carry `\PH{}` placeholders for numbers no
current script measures.
