# Contributing

Thanks for contributing to `bazelcode`.

## Development

- Python: 3.10+ (stdlib only)
- Keep changes small and focused.
- Avoid adding heavyweight dependencies unless clearly justified.

## Local checks

```bash
python3 -m py_compile run.py src/bazelcode/*.py
python3 run.py info
PYTHONPATH=src python3 -m unittest discover -s tests
```

## Reporting issues

Please include:
- `python3 run.py info` output
- The failing command you ran
- Relevant `./.bazelcode/runs/<run>/agent_trace.jsonl` excerpt (redact secrets)
