# FreeHand Local

Microsoft FreeHand is pinned as the `upstream/` Git submodule. Fork-specific behavior lives in
`fork-replay/fork-patches.json` and is applied only to the submodule working tree, keeping upstream history intact.

Initialize and apply the overlay:

```sh
git clone --recurse-submodules https://github.com/sphr2k/freehand-local.git
cd freehand-local
mise run update
```

Start the CLI with `mise run run`, or the web interface with `mise run run -- web`.

Check whether the overlay still applies to the pinned upstream commit:

```sh
python3 fork-replay/update-local.py check
```

Upgrade checks upstream `main` in an isolated worktree first. If every AST anchor and guarded file matches, it
checks out that upstream commit and applies the overlay. If validation fails, the checked-out submodule is left
untouched. After applying the overlay, the updater starts the FreeHand CLI as a smoke test. If it succeeds,
the updater commits a changed submodule pin. The tasks require `mise` and `uv`:

```sh
mise run update
```

The AST replay checks direct Python module statements and class members and requires every anchor to match exactly
once. Other files use exact baseline content. This is intentionally fail-closed; an upstream conflict requires a
reviewed overlay update. See [`fork-replay/README.md`](fork-replay/README.md) for the recorded baseline and limits.

The initial submodule pin is the upstream commit recorded as the base of the migrated fork overlay. The currently
checked-out FreeHand fork is not altered by this repository.
