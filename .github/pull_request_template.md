Closes #

## What changed

## How it was tested

## Left out

## Checklist

- [ ] `docker build --target test -t herald:test .` and `docker run --rm --network none herald:test` pass
- [ ] Tests use recorded fixtures or fakes, with no live network
- [ ] No secrets or real-looking tokens in code, fixtures or docs
- [ ] The guide in `docs/` is updated, and every README (`README.md`, `README.*.md`) if the front page mentions the change (or it is internal only)
- [ ] Conventional commits, one logical change each
