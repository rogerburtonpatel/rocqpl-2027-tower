LATEXMK = latexmk -pdf -synctex=1 -interaction=nonstopmode -halt-on-error
DEPS    = preamble.tex coqlisting.tex refs.bib \
          $(wildcard sections/*.tex) $(wildcard figures/*.tex) $(wildcard data/*.tex)

.PHONY: all abstract watch numbers check count clean distclean

.DELETE_ON_ERROR:

all: main.pdf

main.pdf: main.tex $(DEPS)
	$(LATEXMK) main.tex

abstract: abstract-only.tex $(DEPS)
	$(LATEXMK) abstract-only.tex || { rm -f abstract-only.pdf; exit 1; }

watch:
	$(LATEXMK) -pvc main.tex

numbers:
	@python3 check-placeholders.py || true

check:
	python3 check-placeholders.py

count: main.pdf
	@grep -o 'Output written on main.pdf ([0-9]* pages' main.log | tail -1 | sed 's|.*(||'

clean:
	latexmk -C main.tex abstract-only.tex
	rm -f main.pdf abstract-only.pdf

distclean: clean
