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

Comparisons do no type coercion: `"10" == 10` is `FALSE`.

## Result per scheme

| Rule value | Result | Extra |
|---|---|---|
| `TRUE` | `eligible` | |
| `FALSE` | `no` | |
| `UNKNOWN` | `maybe` | `ask_fact`: the first missing var, in `facts_needed` order, whose value could still make the rule `TRUE`. The app asks that one question. |

## Test vectors

- `data/gold_profiles.json`: 40 profiles with an expected result for every scheme.
- `data/maybe_cases.json`: 20 cases with the expected `ask_fact`.
- `rules/test_vectors/`: small operator-level cases (one file per operator).

CI runs `pytest server/tests/test_rules.py` and `dart test packages/kaabil_core`, and fails on any mismatch.
