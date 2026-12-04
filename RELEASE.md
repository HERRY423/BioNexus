# Releasing BioNexus

The release benchmark exercises the installed `audit-de` wheel. The public profile fixes the cases, input digests, positive and negative labels, and thresholds before scoring. The other flagship programs run on their own schedules. [Benchmark and results](evals/audit_de/README.md)

1. Prepare the version with `python scripts/sync_version.py --set VERSION`. Build the candidate once with `python -m build --wheel --sdist` and check it with `python -m twine check dist/*`.
2. Install that wheel and `anndata==0.12.6` in a fresh Python 3.12 environment. Run its interpreter on `evals/audit_de/benchmark.py --wheel PATH_TO_WHEEL --out NEW_REPORT.json`. The emitted process exit code controls release eligibility. Every case, including abstentions and failures, remains in the report.
3. Configure PyPI Trusted Publishing for project `bionexus-reliability`, owner `HERRY423`, repository `BioNexus`, workflow `release.yml`, GitHub environment `pypi`. Restrict that environment to release tags and maintainers. The publish job uses GitHub OIDC. A maintainer can verify these remote settings in the PyPI project.
4. Tag the reviewed current `main` commit. Pushing a release tag builds the wheel, checks its compatibility and scores it. A successful run attaches the distributions, host plugin, SHA-256 inventory and measured report to GitHub Releases. Stable tags then publish those same wheel and sdist bytes to PyPI. Manual dispatch verifies an existing tag. RC tags produce GitHub prereleases.
5. For a failed upload, inspect the GitHub Release and PyPI files, preserve the tag and hashes, and rerun the failed job only when the version is still available. Verify the published hashes after the run.

The optional named-maintainer support agreement has its own activation record. Empirical lint accuracy and publication do not establish laboratory benefit or activate that agreement. [Support terms](MAINTENANCE.md)

Release order and OIDC permissions follow the pinned CellTypePilot implementation. [Upstream release procedure](https://github.com/HERRY423/CellTypePilot/blob/6d252ac22efb76661e254f2f10472b2042897fc0/RELEASE.md)
