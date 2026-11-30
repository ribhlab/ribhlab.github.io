# RibhLab Google Play Publisher

**For all Android signing and publishing tasks, start with [RibhLab Android Release Hub](START-HERE.md) and its [central launcher](release_hub.py).** The original signer and Play credentials remain in their existing repository secret scopes.

An Android Google Play publisher for multiple apps. GitHub Actions takes an existing, signed Android App Bundle (.aab) from a GitHub Release in this repository, uploads it through the official Google Play Developer API, and creates a release on a chosen track.

**Safe defaults: internal testing + draft.** Draft releases are not sent to users. Production + completed requires explicitly typing PUBLISH and should additionally use required reviewers in a protected GitHub Environment.


## 1b. Confirm GitHub secret and Play Console permissions (no publishing)

Once the repository secret `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` has been created, go to
[Google Play Publisher — check connection only](https://github.com/ribhlab/ribhlab.github.io/actions/workflows/google-play-connection-check.yml),
choose **Run workflow**, branch **main**.

- Leave **package_name** empty to verify the service-account JSON and obtain an OAuth token. Success prints `TOKEN_OK` plus `APP_NOT_CHECKED`. This does **not** prove that Play Console permissions are correct.
- If an existing app already has a first bundle uploaded manually in Play Console, enter its package name (for example `com.ribhlab.rivoscan`) **and explicitly check `confirm_temporary_edit`**. Success prints `TOKEN_OK`, `APP_API_OK` and `CLEANUP_OK`. The script creates and deletes a temporary *uncommitted* Play API edit; it does not upload, commit or publish anything. **However, Google warns that creating a new edit can invalidate another existing uncommitted edit for the app**. Run this only when you have no ongoing Play Console edits you want to preserve.
- A `403` usually means that the service account has insufficient rights for that specific app. A `404` can mean that the package is not yet present or accessible.
- Google Play's service account permissions can take time to propagate; confirm invitation and app scope before retrying.
- Secrets are masked in Actions and are never displayed by the tool. Do not share the downloaded JSON key.
- If the check fails, read the specific GitHub Actions job log. **Do not paste any credentials** into chat.

## 1. Configure Google Play connection (once)

1. Create/select a project in [Google Cloud Console](https://console.cloud.google.com/).
2. Enable [Google Play Android Developer API](https://console.cloud.google.com/apis/library/androidpublisher.googleapis.com).
3. Under Google Cloud > IAM & Admin > [Service Accounts](https://console.cloud.google.com/iam-admin/serviceaccounts), create a service account. Do not grant it global Owner/Admin roles.
4. In [Google Play Console](https://play.google.com/console/) > **Users and permissions**, invite the service account's email address and grant only required app-level permissions to view the app and manage the selected testing/production releases.
5. Create a JSON key for that service account. In GitHub > repository **Settings > Secrets and variables > Actions**, add a repository secret named **GOOGLE_PLAY_SERVICE_ACCOUNT_JSON** containing the complete JSON. Do not send a key in chat, attach it to a GitHub Issue, or commit it into this public repository. Workload Identity Federation is a stronger long-term option but is not implemented here.
6. In GitHub repository **Settings > Environments**, create **play-production**, set **required reviewers** and restrict who can deploy. Also create **play-testing** if different approval/secrets are desired. An unprotected environment does not enforce approval on its own.

**Before API usage:** Every Android app must already exist in the Play Console and its first APK/AAB must be uploaded manually via the Console. The API cannot create the new app or accept the required legal/developer declarations.

## RivoScan: use a bundle already uploaded manually in Google Play Console

You do **not** need to upload the same AAB a second time to GitHub Releases. The workflow
[RivoScan - publish AAB already uploaded in Play Console](https://github.com/ribhlab/ribhlab.github.io/actions/workflows/rivoscan-publish-existing.yml)
uses the exact `versionCode` of the existing bundle, verifies it against `edits.bundles.list`, and assigns it to a track.

1. In Play Console, create `com.ribhlab.rivoscan`, upload the **first signed AAB**, complete the upload and **save** it so the bundle is available to subsequent API edits. Do not leave unsaved Console changes: a new API edit may invalidate them.
2. Copy the **versionCode** from the bundle details (not the display version name, e.g., `0.44.5`).
3. Choose `internal` + `draft` by default; set `confirm=COMMIT` to authorize the action. For completed production, also set `production_confirmation=PUBLISH` and configure required reviewers under the `play-production` GitHub Environment.
4. After the job, verify the result in Play Console. The API **does not** complete initial legal declarations, content-rating forms, privacy-policy acknowledgements, or the final first-publication step for an unpublished app; those must be done in Console, with production access approved where required.

**Safety:** The workflow does not reupload the AAB, refuses unknown versionCodes, refuses existing drafts or staged releases that could be overwritten, and leaves all live releases untouched when preparing a draft. It still creates a new Play edit; save any Console changes beforehand. Never share signing credentials or Google JSON keys.


## 2. Upload signed AAB and run the publisher

1. Build a production-signed Android App Bundle with an incremented versionCode.
2. Create a GitHub Release in this repository with a tag like novagrid-v12; attach the .aab file (e.g. novagrid-v12.aab).
3. Go to **GitHub > Actions > Google Play Publisher — manual, draft by default > Run workflow**.
4. Set package_name to the exact existing Android applicationId; release_tag to the GitHub Release tag; bundle_asset to the AAB filename. Choose the track and release_status.
5. Select **draft** to prepare a release without distributing it. Select **completed** only to distribute to eligible testers or (for production) actual users, subject to Google review.
6. For production + completed, set production_confirmation to PUBLISH and have an authorized reviewer approve the protected environment. Check the Actions run and then verify the status in Play Console. An API commit does not guarantee store approval or immediate availability.

**Important:** This publishing repository is PUBLIC. Assets attached to GitHub Releases here are downloadable by the public. For private AAB binaries, put this workflow in a **private** GitHub repository instead of attaching private assets to public releases.

### Assistant-triggered release without user running GitHub Actions

The optional workflow `rivoscan-request-deploy.yml` listens for changes to
`tools/play-publisher/release-requests/rivoscan.json` on `main`. This allows the
developer/assistant with GitHub write access to trigger a release using a reviewed
commit after the first Play Console upload. The file starts with `"enabled": false`;
**merging this feature cannot publish the app.**

After the developer explicitly approves the target version and rollout, set
`enabled=true`, the exact `versionCode`, the desired `track`, `status`,
and `commitConfirmation="COMMIT"`. For completed production, add
`productionConfirmation="PUBLISH"`. The workflow only acts on
`com.ribhlab.rivoscan`; input is validated before the job reads the Play credentials,
and the deployment still checks Play's bundle inventory and track state.

**Security:** The repo is public, but the GitHub secret remains private. Only grant
trusted accounts write access. The `play-production` environment should have
required reviewers configured before any Production request; do not enable
automatic production delivery without that gate. This automation cannot bypass
Google's first-publication decisions or required declarations.


## 3. Limitations and safety

- Does not build or sign bundles; Android release build configuration is per app.
- Does not create new Play Console app entries, perform first uploads, configure app content disclosures, data safety, privacy policy, screenshots, pricing, or policy declarations.
- Does not schedule unattended production deployments.
- Serializes API updates by package name to reduce simultaneous edits.
- The service account needs Play Console permissions for the target app; a Google Cloud project alone is insufficient.
- Google Play review, country availability, tester requirements, and production access rules still apply.

## 4. Local dry run

Run:

    python tools/play-publisher/publish.py --aab /path/to/signed.aab --package com.example.app --track internal --status draft --dry-run

Tests (no credentials needed):

    python -m unittest discover tools/play-publisher -p 'test_*.py' -v

To actually upload locally, install tools/play-publisher/requirements.txt, securely provide the GOOGLE_PLAY_SERVICE_ACCOUNT_JSON environment variable, and remove --dry-run. Prefer the Actions workflow to avoid handling keys on a personal machine.

Official documentation: [Google Play API setup](https://developers.google.com/android-publisher/getting_started), [Edits workflow](https://developers.google.com/android-publisher/edits), [Draft releases](https://developers.google.com/android-publisher/tracks).
