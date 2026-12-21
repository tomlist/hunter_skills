# virtuoso-bridge-lite — vendored source

- Upstream repository: https://github.com/Arcadia-1/virtuoso-bridge-lite
- Commit: `f489927d6f19b2269f2db74cc4e51518e98802e6` (2026-12-08)
- Package version: `virtuoso-bridge` 1.0.0
- Tarball: `virtuoso-bridge-lite.tar.gz`, produced with `git archive HEAD`
  (no `.git`, no build artifacts)
- SHA-256: `a94a1fd6e635374dc396d6ec7565d89d6ff41a99c50ea7f9c440e52051b4bce0`

The tarball is used both for the `vb.py install` subcommand and as the offline
redistribution source on machines without internet access. This skill stores
no server address, username or host-specific path; all connection details are
supplied at runtime via `host=` / `--host` and `root=` / `--root`.
