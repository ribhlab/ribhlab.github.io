# RibhLab Android Release Hub — START HERE

Single entry point for every authorized RibhLab Android release conversation. Use this directory and the existing GitHub Actions; do not create a competing publisher or signing key.

## Start here
- Launcher: [release_hub.py](release_hub.py). Requires Python 3 and authenticated GitHub CLI (`gh auth status`).
- Publisher source: [publish.py](publish.py), [publish_existing.py](publish_existing.py), [check_connection.py](check_connection.py), [audit_releases.py](audit_releases.py), [README](README.md).
- Original signing repository: https://github.com/univcours/ribhlab/actions
- Original signing releases: https://github.com/univcours/ribhlab/releases
- Publisher Actions: https://github.com/ribhlab/ribhlab.github.io/actions
- Generic publisher: https://github.com/ribhlab/ribhlab.github.io/actions/workflows/google-play-publisher.yml
- Connection check: https://github.com/ribhlab/ribhlab.github.io/actions/workflows/google-play-connection-check.yml
- The two repos remain the execution backends because their existing secret scopes differ. This hub centralizes discovery and dispatch, not secret material. Both repos are public; never commit keys, tokens, JSON credentials, private source, or non-approved binaries.

## Commands
From the publisher repository root:
```sh
python tools/play-publisher/release_hub.py --help
python tools/play-publisher/release_hub.py list
python tools/play-publisher/release_hub.py releases
python tools/play-publisher/release_hub.py status caption-publish
python tools/play-publisher/release_hub.py logs caption-publish 46253670561
```
For future releases, after reviewing the exact signing workflow source and inputs and independently verifying the newest candidate:
```sh
python tools/play-publisher/release_hub.py sign --workflow VERIFIED_SIGNER.yml --verified-latest --confirm SIGN
python tools/play-publisher/release_hub.py publish --package APP_ID --tag VERIFIED_TAG --asset SIGNED_FILE.aab --track internal --status draft --verified-latest --public-asset-approved --confirm COMMIT
```
Placeholders are not real app IDs or tags. The generic publisher downloads an existing signed AAB from a release in the publisher repository, not the signer repository. If using a private artifact, keep it private and use an approved private execution path; do not copy it into a public release. The original per-app verified publisher can be used directly when it already downloads from the signing repo. For an explicitly authorized completed Production release, change the track/status and use `--confirm PUBLISH`. Preserve any configured environment approvals.

## Mandatory release protocol for assistants
1. Identify the exact intended app and package. Search repositories, all relevant branches, tags, local projects and artifacts; compare actual Gradle versionCode/versionName, commits, and feature completeness. Never assume main or a branch name is latest.
2. Inspect latest Google Play inventory and tracks; coordinate with the owner to preserve uncommitted edits (creating even a temporary Play edit can invalidate another). Use the read-only audit where supported. Never reuse an already registered code, overwrite a draft/staged release, or downgrade. If already completed, do not republish.
3. Build the actual latest source, run tests/lint and app-specific checks. Use a checksum-pinned handoff and source identity manifest; verify package, version, manifest, original release features and AdMob configuration.
4. Choose the existing original-key signer appropriate for that app. Existing RivoScan-derived signing uses the original key in repository Actions secrets in univcours/ribhlab, alias key0; confirm the target app really uses that certificate, never assume it applies to all apps. No new keys, debug signing, secret values in arguments, or credential copying. Check upload certificate against Google Play. The historical signer contains the exact secret references.
5. Sign only the verified artifact, verify signature with jarsigner/keytool for AAB or apksigner for APK, validate checksum and certificate. Use the exact candidate (do not substitute a similarly named file). Record run ID and digest. Existing pinned workflows are templates, not reusable for a different version without review and correct pin updates.
6. Use the existing publisher. Validate package, versionCode, track and authorization before dispatch. For already uploaded AAB use publish_existing.py and the appropriate existing workflow after review; do not upload twice. Never bypass Play Console required disclosures, review or approvals.
7. Check Actions run through completion and verify Google Play API track/version/status after commit. Report actual result, links and blockers; API completed is not proof of immediate storefront availability. Do not claim a dispatch is a publication. Avoid changes to unrelated apps.

## Proven RivoCaption reference (historical, not a future release)
- Package: com.rivocaption.editor
- Version: 0.4.13 / 27 (branch name contains 053, not version 0.5.3).
- [Source build commit](https://github.com/univcours/RivoCaption/commit/92f42add8690eeecdf9ebc55e97b176c934b383a)
- [Original exact signer](https://github.com/univcours/ribhlab/blob/main/.github/workflows/rivocaption-053-original-key-signed-aab.yml)
- [Signed AAB release](https://github.com/univcours/ribhlab/releases/tag/rivocaption-v0.4.13-code27-original-key-signed)
- [Original verified publisher](https://github.com/ribhlab/ribhlab.github.io/blob/main/.github/workflows/rivocaption-053-verified-production.yml)
- [Successful publication evidence](https://github.com/ribhlab/ribhlab.github.io/actions/runs/46253670561): Play API committed and confirmed code27 completed on production at 2026-11-29 10:44 UTC. Do not repeat code27. Verify live state for any new task.

## Handoff prompt
Use RibhLab Android Release Hub at https://github.com/ribhlab/ribhlab.github.io/blob/main/tools/play-publisher/START-HERE.md. Read the protocol, discover and independently verify the latest actual version, use original signing and publisher tools, respect secret scopes and authorized release gates, and report exact signed artifact and verified Play status. Do not use old versions or unrelated apps.
