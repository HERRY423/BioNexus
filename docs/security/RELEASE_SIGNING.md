# Verifying release files

The release workflow builds the wheel and source distribution once. It checks the installed wheel against the DE benchmark and uploads its measured report alongside the distributions, repository plugin and SHA-256 inventory. Both publishing jobs verify that inventory. The GitHub Release job requests a build provenance attestation for the measured assets. Stable releases use GitHub OIDC with a PyPI Trusted Publisher scoped to the `pypi` environment. [Release workflow](../../.github/workflows/release.yml) · [Publisher settings and release order](../../RELEASE.md)

Download the release assets into one directory, then verify them there.

```bash
sha256sum -c SHA256SUMS.txt
```

The benchmark report identifies the exact wheel it scored. Compare the published wheel digest on PyPI to the same entry in the GitHub inventory. PyPI displays provenance when the publisher supplies an attestation. To verify a hosted GitHub attestation, run `gh attestation verify PATH_TO_WHEEL --repo HERRY423/BioNexus`. Signer and transparency-log claims require the hosted evidence for the particular file.

Laboratory evidence has its own provenance. Historical development fixtures named `ATTESTATION_BUNDLE.json`, `VERIFICATION_RECEIPT.json`, `rekor_transparency_proof.json` and `tsa_timestamp_token.json` are local integrity examples. Record-specific trust and expiry checks belong to the evidence verifier. [Correction record](../trust-restoration.md)
