# Releasing

Releases go to PyPI from GitHub through
[trusted publishing](https://docs.pypi.org/trusted-publishers/): no password or token is
stored anywhere.

## One-time setup

1. Sign in at [pypi.org](https://pypi.org) (create an account and enable two-factor
   authentication if needed).
2. Account settings → **Publishing** → **Add a new pending publisher** → GitHub:
   - PyPI project name: `groundcase`
   - Owner: `udqu`, repository: `groundcase`
   - Workflow name: `release.yml`
   - Environment name: `pypi`
3. On GitHub: repository **Settings → Environments → New environment** named `pypi`.
   Optionally add yourself as a required reviewer, so each upload waits for your approval.

## Each release

1. Set `__version__` in `src/groundcase/__init__.py` to the new version (the package
   reads it from there), and commit.
2. On GitHub: **Releases → Draft a new release**, tag `v<version>` (for example `v0.1.0`),
   target `main`, write the notes, **Publish release**.
3. The [Release workflow](../.github/workflows/release.yml) checks that the tag matches the
   version, builds, checks and smoke-tests the package, and uploads it.

The tag also gives the GitHub Action a fixed version to pin: `uses: udqu/groundcase@v0.1.0`.
