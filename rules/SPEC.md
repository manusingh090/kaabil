# Rule evaluator spec

Owner: workstream D. Implemented twice, and the two implementations must agree on every test vector:

- Python: `server/app/services/rules.py`
- Dart: `packages/kaabil_core/lib/rules.dart`

Rules are JSON Logic objects stored in `data/schemes.json` (`rule`) and `listings.rule`.

## Operators

Only these are supported. Any other operator is a load-time error.

`var`, `and`, `or`, `!`, `==`, `!=`, `<`, `<=`, `>`, `>=`, `in`

## Values

Three-valued (Kleene) logic: `TRUE`, `FALSE`, `UNKNOWN`.

| Expression | Result |
|---|---|
| `var x` | `UNKNOWN` if `x` is missing or null in facts, else its value |
| comparison / `in` | `UNKNOWN` if any operand is `UNKNOWN`, else `TRUE`/`FALSE` |
| `and` | `FALSE` if any `FALSE`; else `UNKNOWN` if any `UNKNOWN`; else `TRUE` |
| `or` | `TRUE` if any `TRUE`; else `UNKNOWN` if any `UNKNOWN`; else `FALSE` |
| `!` | swaps `TRUE`/`FALSE`, keeps `UNKNOWN` |

Comparisons do no type coercion: `"10" == 10` is `FALSE`, and `true == 1` is `FALSE`.

- `<`, `<=`, `>`, `>=` compare two numbers or two strings. Any other pairing is `FALSE`.
- `in` checks list membership with strict equality, or substring when both sides are strings. Any other pairing is `FALSE`.
- If a literal list contains an `UNKNOWN` element and no known element matches, `in` returns `UNKNOWN`.
- `var` accepts a dotted path (`a.b`) and an optional default: `{"var": ["x", 0]}` gives `0` when `x` is missing.
- Truthiness for `and`, `or` and `!` on non-boolean values:
  - `false`, `0`, `""`, `null` and `[]` are false.
  - Everything else is true, including `"0"`.

## Result per scheme

| Rule value | Result | Extra |
|---|---|---|
| `TRUE` | `eligible` | |
| `FALSE` | `no` | |
| `UNKNOWN` | `maybe` | `ask_fact`: the one question the app asks (rules below). |

### Choosing `ask_fact`

Missing vars are ordered by `facts_needed` first, then by first appearance in the rule. For each missing var `v`, set `v` to each of its candidate values (all other missing vars stay `UNKNOWN`) and collect the rule results. Then pick:

1. The first `v` for which some candidate makes the rule `TRUE`.
2. Otherwise, the first `v` whose candidates give more than one distinct result (its answer changes the outcome).
3. Otherwise, the first missing var.

**Candidate values** for `v`:
- Every literal compared with `{"var": v}` in the rule.
- For `in` with a literal list, each list element.
- For numeric `<`, `<=`, `>`, `>=`, the literal plus and minus 1.
- Then `true` and `false`.

Duplicates are removed using strict equality, and order is preserved.

Example: NMMSS with only `nmms_exam_passed` missing asks `nmms_exam_passed` (rule 1). With both `family_income` and `nmms_exam_passed` missing, neither alone makes it `TRUE`. `family_income` can turn the result `FALSE`, so it is asked first (rule 2).

## Test vectors

- `data/gold_profiles.json`: 40 profiles with an expected result for every scheme.
- `data/maybe_cases.json`: 20 cases with the expected `ask_fact`.
- `rules/test_vectors/`: small operator-level cases (one file per operator).

CI runs `pytest server/tests/test_rules.py` and `dart test packages/kaabil_core`, and fails on any mismatch.
