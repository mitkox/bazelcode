# Bazel

Overview: Prefer small, targeted Bazel graph queries and tests; avoid `//...` unless explicitly requested.

## Workflow

- Use `bazel_query` to understand ownership and dependencies before editing shared code.
- Prefer running the smallest relevant `bazel_build` / `bazel_test` targets.
- In large repos, use `bazel_affected_targets` + `bazel_selective_test` when available.

## Safety

- Don’t apply broad refactors without impact analysis (`bazel_rdeps` / `bazel_impact_analysis`).
- Avoid changes that require large rebuilds unless the task explicitly calls for it.

