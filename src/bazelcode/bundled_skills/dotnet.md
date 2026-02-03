# .NET (rules_dotnet)

Overview: When working in Bazel-managed .NET repos, prefer existing `rules_dotnet` patterns and keep changes incremental.

## Workflow

- Identify the owning targets for changed `.cs`/`.fs` files and test those.
- Prefer updating `csharp_library` / `csharp_test` targets rather than introducing new build patterns.

