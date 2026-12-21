# SkillBridge 1.8.0 — original sdist

The installer uses the **original, unmodified** SkillBridge 1.8.0 sdist:
`skillbridge-1.8.0.tar.gz` in this directory.

- Upstream repository: https://github.com/unihd-cag/skillbridge
- PyPI project: https://pypi.org/project/skillbridge/
- PyPI release: https://pypi.org/project/skillbridge/1.8.0/
- sdist URL: https://files.pythonhosted.org/packages/64/41/73cbdb86bd3b779e81d5bcc70baed20b85010585e4a63ff077beb9fe9fbc/skillbridge-1.8.0.tar.gz
- sdist SHA-256: `d1c1972bc03725ffed32914cc33b7a9d715b76db9bdbbcff18ac1f15fc38dcca`
- License: GNU Lesser General Public License v3 (see `skillbridge-1.8.0/LICENSE`)

`scripts/install_skillbridge.sh` verifies that SHA-256, extracts the tarball to
a temporary directory, and deploys:

- `skillbridge/server/python_server.il`
- `skillbridge/server/python_server.py`
- the `skillbridge/` Python package

to `<project>/skillbridge/`. Nothing is fetched from the network and no source
files are modified.

A pristine extracted copy for inspection is kept in `skillbridge-1.8.0/`.
If you update the version, replace both the tarball and the extracted copy,
then update the expected SHA-256 in the installer and this file.
