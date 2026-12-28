# Contributing

Bug reports and pull requests are welcome. For a wrong value, please attach a
saved screenshot (see the bug report template); OCR fixes need the exact pixels.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-test.txt -r requirements-lint.txt
ruff check .
pytest tests/test_ocr_offline.py tests/test_backoff.py
```

The mocked Home Assistant tests need a separate environment, because
`pytest-homeassistant-custom-component` pins its own versions of pytest and
Home Assistant:

```bash
pip install -r requirements-test-ha.txt
pytest tests/test_setup_mocked.py -o asyncio_mode=auto
```

New OCR regions need a regression case in `tests/test_ocr_offline.py`, based on
a screenshot committed under `docs/screens/`.

## Releasing (maintainers)

1. In the PR, bump `version` in `custom_components/brunner/manifest.json` and
   add `docs/releases/vX.Y.Z.md`. Start it with the German version in a
   collapsed `<details>` block, followed by the English notes (see
   [v1.2.0](docs/releases/v1.2.0.md) for the layout).
2. After it is merged, tag the merge commit on `main` and push the tag:
   `git tag vX.Y.Z <sha> && git push origin vX.Y.Z`
3. The *Release* workflow checks that the tag, the manifest version and the
   release notes agree, then publishes the GitHub release, which HACS picks up.
