# Tests for the measurement

Given `paper-data/collect-data.py` was greatly enhanced by AI to collect many
specific metrics such as character counts in proofs of a specific shape, we
write and provide a sanity-based testing suite to ensure its correctness.
`test_counting.py` checks the counting functions in `paper-data/collect-data.py`
against counts done by hand. Every expected number is written out in the test,
with the fixture text beside it, so the test is auditable without running
anything.

```
./test_counting.py        run them, exit non-zero on failure
./test_counting.py -v     print each passing test too
```

`fixture.v` is the small Rocq file the integration tests count; its hand tally
is in the comment above them.

Each case tests a way the scrip-based counting could go wrong:

| case | why it matters |
|---|---|
| a qualified name does not end a command | `ITree.Core.Defs` splitting is what makes `rocq wc` overcount proofs by roughly 1500 lines across this development |
| a period in a string or in brackets | same failure, other spellings |
| a string literal is not a comment | Coq sources quote `(*` in error messages |
| indentation is not counted | keeps the measure independent of formatting |
| a `:=` inside brackets is a default argument | otherwise a tactic-built definition is misread as having a body |
| a statement and its proof on one line | the characters split between the columns instead of being counted twice |
| `def chars` contains `wrapper chars` | the paper subtracts them to get its "def text"; if that stopped being true the subtraction would be wrong |
