# 0007. Quality target Platinum

- Status: Accepted
- Date: 2026-12-06

## Context

Paul wants the integration to meet the
[Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/).

## Decision

The target is Platinum. `custom_components/nspanel_easy/quality_scale.yaml` tracks the status per rule, with a
reason for every `exempt`. CI enforces ruff, strict mypy, test coverage ≥ 95% and hassfest.

## Consequences

- Every new feature comes with tests, translations (English and Dutch) and types.
- Open: `brands` (logo) can be submitted now that the repository is public.
