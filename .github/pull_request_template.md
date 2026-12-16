## What and why

<!-- One or two sentences. Link the Confluence page or issue if there is one. -->

## Definition of done

- [ ] The four checks are green: lint, test, cfn-lint, image
- [ ] New behaviour has a test; hub coverage stays at 80% or more
- [ ] Settings added? Added to the stack template or `worker/worker.env.example`, with a line on what they do
- [ ] Changes a template in `infra/`? Its change set was read first: no unexpected replacement
- [ ] Changes the stored capture format? Old result files still re-index (`python -m milk.reindex --dry-run`)
- [ ] No keys, passwords, IP addresses, store images or model weights in the diff
- [ ] Docs updated (`AGENTS.md`, `docs/architecture.md`, `docs/runbook.md`) if a module, a flow or a release step changed

## After merge

Nothing deploys by itself. Each part is released by hand, see `docs/runbook.md`.
