# SonarSource Release Action

GitHub Action implementing the common release steps for SonarSource projects. It's recommended to use when publishing a GitHub release.

## Usage

Add `.github/workflows/release.yml` to the repository.

All the `with` parameters are optional and have default values which are shown below.

```yaml
name: Release

# Trigger when publishing a new GitHub release
on:
  release:
    types:
      - published

jobs:
  release:
    permissions:
      id-token: write
      contents: write
    uses: SonarSource/gh-action_release/.github/workflows/main.yaml@v6
    with:
      publishToBinaries: false # enable the publication to binaries
      binariesS3Bucket: downloads-cdn-eu-central-1-prod # S3 bucket to use for the binaries
      publishJavadoc: false # enable the publication of the Javadoc to https://javadocs.sonarsource.org/
      publicRelease: false # for a mixed-privacy release, also publish com.sonarsource.* (private) javadoc alongside org.sonarsource.* (public); ignored for a single-privacy build
      javadocDestinationDirectory: <repository name> # define the subdir to use in https://javadocs.sonarsource.org/
      mavenCentralSync: false # for OSS projects only, enable synchronization to Maven Central
      mavenCentralSyncRequired: false # true: a Maven Central failure aborts and revokes the release
      mavenCentralSyncExclusions: '' # deprecated, use mavenCentralSyncExclude
      mavenCentralSyncExclude: '' # comma-separated patterns of files left out of the Central bundle, e.g. ':my-artifact@zip'
      mavenCentralSyncPlaceholderJavadoc: '' # comma-separated groupId:artifactId patterns whose Javadoc jar is replaced by a placeholder in the Central bundle, e.g. 'org.sonarsource.java:*'
      publishToPyPI: false # for OSS projects only, publish PyPI artifacts to https://pypi.org/
      publishToTestPyPI: false # for OSS projects only, publish PyPI artifacts to https://test.pypi.org/
      publishToNpmJS: false # for OSS projects only, publish npm artifacts to https://www.npmjs.com/
      useNpmTrustedPublisher: false # use npm Trusted Publishers (OIDC) instead of Vault token for npm publish
      publishToCratesIo: false # for OSS projects only, publish Rust crates to https://crates.io/
      skipPythonReleasabilityChecks: false # skip releasability checks for Python projects
      skipJavascriptReleasabilityChecks: false # skip releasability checks for Javascript projects
      slackChannel: build # define the Slack channel (ID recommended, for example C0123456789, or name) to use for notifications
      artifactoryRoleSuffix: promoter # define the Artifactory promoter role suffix
      dryRun: false # perform a dry run execution
      createDraftRelease: true # create the draft release if it does not already exist
      pushToDatadog: true # push results to Datadog for monitoring
      isDummyProject: false # set to true if this is a dummy project (e.g. sonar-dummy)
```

Notes:

- `publishToBinaries`: Only if the binaries are delivered to customers - "binaries" is an AWS S3 bucket. The `ARTIFACTORY_DEPLOY_REPO` environment variable is required in the release Build Info. The CycloneDX
  SBOM is also uploaded next to the artifacts. Products that do not publish an SBOM to Repox are
  silently skipped.

  A plugin ZIP (a `zip` artifact that contains `plugin/<zip name without .zip>.jar`) is also exploded
  next to it, keeping its layout, so that SonarQube for IDE can download the JAR and each resource on
  their own. No configuration is needed besides listing the ZIP in `artifactsToPublish`:

  ```text
  Distribution/sonar-text-plugin/
    sonar-text-plugin-2.56.0.14025.zip                 (+ .md5, .sha1, .sha256, .asc)
    sonar-text-plugin-2.56.0.14025/
      plugin/sonar-text-plugin-2.56.0.14025.jar
      resources/<any layout chosen by the plugin>
  ```

  The release fails without publishing any entry if an entry name starts with `/`, has an empty,
  `.` or `..` segment, or contains a `\` or a `:` anywhere (e.g. `resources/foo:bar.txt`):
  SonarQube for IDE could not fetch such a resource. Revoking the release deletes the exploded folder with the ZIP.

- `publishToCratesIo`: See [Publishing to crates.io](#publishing-to-cratesio). This **re-packages from source** instead of promoting a built artifact.

## Migrating from v6 to v7 (draft-first, `workflow_dispatch`)

v7 introduces a **draft-first** release flow that fully complies with GitHub's Release Immutability feature. The release is kept as a draft
until every downstream publication step succeeds, at which point it is atomically published (and becomes immutable). Failures leave the
draft intact so you can fix the root cause and retry with the same version — no rebuild.

### What changed

| Area             | v6                                                                           | v7                                                                                 |
|------------------|------------------------------------------------------------------------------|------------------------------------------------------------------------------------|
| Trigger          | `release: types: [published]`<br/>User publishes a release in the GitHub UI. | `workflow_dispatch` with `version` input<br/>User or CI runs the release workflow. |
| Release creation | Before workflow execution.                                                   | Workflow creates or reuses the draft release.                                      |
| Failure handling | Release and tag deleted (or kept since `v6.8.1`)                             | Draft saved; re-run the failed workflow to retry.                                  |

### Migration Steps

1. Update `.github/workflows/release.yml`:

It was already possible to trigger v6 with `workflow_dispatch` and a `version` input, but the `release: published` trigger was the default
and the `version` input was optional. For v7, the trigger is switched to `workflow_dispatch` and `version` is required.

```yaml
# Before (v6)
on:
  release:
    types: [ published ]

jobs:
  release:
    uses: SonarSource/gh-action_release/.github/workflows/main.yaml@v6
```

```yaml
# After (v7)
on:
  workflow_dispatch:
    inputs:
      version:
        description: 'Full version including build number, e.g. 1.2.3.456. Optional letter prefix, e.g. sq-8.3.0.2843'
        required: true

jobs:
  release:
    uses: SonarSource/gh-action_release/.github/workflows/main.yaml@v7
    with:
      version: ${{ inputs.version }}
```

Three changes: the `on:` block (drop `release: types: [published]`, make `version` required), the `with:` block (add `version` pass-through), and the `@v6` → `@v7` pin.

2. How to trigger a release:

- **UI**: Go to **Actions → Release → Run workflow**, enter the `version` (e.g. `1.2.3.456`).
- **CLI**: `gh workflow run release.yml -f version=1.2.3.456`
- **Retry**: Re-run the failed workflow from the GitHub Actions UI ("Re-run jobs").

The accepted shape is `[ProjectName-]Major.Minor.Patch[-Mx][-.+]BuildNumber`. `ProjectName-` is an optional prefix of letters and a dash (for example `sq-8.3.0.2843`).

The prefix is part of the GitHub release tag. Releasability uses it to select the Repox project: `sq-8.3.0.2843` in `sonar-scanner-azdo` checks `sonar-scanner-azdo-sq`, and the Jira version is the prefixed one (`sq-8.3`). An unprefixed version checks the repository name and the unprefixed Jira version, and it does not reuse a draft whose tag carries a prefix.

A repository that publishes more than one product from the same build runs the workflow once per prefixed tag:

```bash
gh workflow run release.yml -f version=sq-8.3.0.2843
gh workflow run release.yml -f version=sc-4.3.0.2843
```

The draft is tagged on the commit that produced `version`, read from that build's Repox build info
(`vcsRevision`, then `vcs[0].revision`, then `buildInfo.env.GITHUB_SHA`). The build name is the repository
name, plus the optional `ProjectName-` version prefix, which is the same name promotion uses. Pass `commitSha`
to override the lookup (for example when the build info has no commit). `cargo publish` and the npm checkout
use that same commit. A draft that already exists is reused only when it already targets that commit; otherwise
the run stops and the draft has to be deleted before a retry.

**7.10.0 to 7.11.0:** before upgrading, check that the build you release carries a commit in its Repox build
info. If none of the three fields above is set, the release fails with
`Repox build <build name>/<build number> has no commit`, and that build can only be released with `commitSha`.

```bash
jf rt curl -XGET /api/build/<build name>/<build number>
```

**As of 7.12.0:** when none of the three fields is set, the release uses the commit it was dispatched on only
when a successful `repox-*` commit status on that commit reports `version` as the promoted build
(`Latest promoted build of '<version>'`). Otherwise it fails as above. The status is read with the job's
`GITHUB_TOKEN`, which has no `statuses` permission: the lookup works for public repositories and fails closed for
the others.

A dry run (`dryRun: true`) does not read Repox, so it does not run this lookup: run the check above before
dispatching the release.

If none of the three fields is present, make the build-info publisher write at least one of `vcs[0].revision` (the
first `vcs` entry) or `buildInfo.env.GITHUB_SHA`. This applies to builds published after the change; builds already
published without a commit still need `commitSha`, unless the commit status fallback above applies.

3. Attaching assets to the draft release:

If your repo has workflows that attach assets (e.g. SBOMs, installers) to the GitHub release, those must run **before** v7 publishes the draft. Create the draft first, attach assets using the draft's `release-id`, then call v7 (which reuses the draft and publishes it atomically). See [`gh-action_sbom`](https://github.com/SonarSource/gh-action_sbom) for an example with SBOMs.

- `createDraftRelease`: To require a pre-created draft release set `createDraftRelease: false`. If the draft release for `version` does not already exist, the workflow fails.

- `mavenCentralSync`: Only effective for repositories that [`maven-central-policy.yml`](maven-central-policy.yml) allows. The file
  is read from the default branch of this repository at release time, so a pull request changing it applies as soon as it is
  merged, without a release or a v-branch update (the copy shipped with the action ref is the fallback if the fetch fails).
  `mode: allow-all` lets every repository publish, `allowlist` only the listed ones, `denylist` all but the listed ones;
  repositories are written `<owner>/<name>`. For a repository that is not allowed, the release logs a warning, does not
  fetch the Central token nor call Maven Central, and completes on Repox. The standalone `maven-central-sync` action applies
  the same policy and skips its work with a warning.

- `mavenCentralSyncRequired`: By default the Maven Central sync is best-effort. If Central rejects the bundle during validation (for
  example when the organization is over its limits), the release still completes on Repox and binaries, `maven_central_sync_pending` is set
  to `true`, a Slack message gives the `scripts/manual-maven-central-sync.sh` command to run later, and the job ends in failure
  (Datadog `maven_central_published=failure`); the downstream publications (Javadoc, PyPI, npm, crates.io, draft release) still run. Do not re-run the release. The Slack message gives the re-sync command with the configured `mavenCentralSyncExclusions`, `mavenCentralSyncExclude` and `mavenCentralSyncPlaceholderJavadoc` as `CENTRAL_EXCLUSIONS`, `CENTRAL_EXCLUDE` and `CENTRAL_PLACEHOLDER_JAVADOC`. A failure to build the bundle from the Repox artifacts always
  aborts the release. With `true`, any Central validation failure aborts and revokes the release.
- `mavenCentralSyncExclude`: Leaves individual files out of the Maven Central bundle (with their `.asc`, `.md5` and `.sha1`); the files are
  still promoted to Repox. Comma-separated patterns, each matched against the group, artifact id, classifier and extension of every file
  (`pom`, `sources` and `javadoc` files included). `*` wildcards are accepted and a blank or missing field matches anything. Two notations:
  - positional `[group][:artifact[:classifier]][@extension]`: `org.sonarsource.x` (a whole group), `:my-artifact` (a whole artifact),
    `:my-artifact:linux-*` (the classified files of an artifact), `:my-artifact@zip` (its zip), `::@zip` (every zip), `x.y:art:win-x64@jar`;
  - Artifactory search style, colon-separated conditions combined with AND: `artifactId=my-artifact:extension=tar.gz`
    (keys `groupId`, `artifactId`, `classifier`, `extension`).

  Central requires a pom, a sources jar and a Javadoc jar for every jar, and rejects a bundle without them: leave these files out only with
  their artifact (`:my-artifact`), never alone.

  A pattern that would match every file is rejected, so is an unknown key. Prefer the most specific pattern: `mavenCentralSyncExclude: ':sonarlint-backend-cli@zip,:sonarlint-backend-cli@tar.gz'`.
  `mavenCentralSyncExclude` replaces `mavenCentralSyncExclusions` (deprecated, `;`-separated globs matched against the artifact id and the Maven path of an artifact, which
  drops the whole artifact, pom included, and logs a warning). Equivalent: `my-artifact` becomes `:my-artifact`. An extension pattern such as `::@nupkg` drops only
  the files with that extension and keeps the artifact's pom, so name the artifact ids to leave out a whole artifact.

- `isDummyProject`: The _dummy_ projects are treated differently regarding alerts and metrics. E.g.: in Datadog, the stats from dummy
  projects are excluded from some dashboards. With `mavenCentralSync: true`, dummy releases still upload and validate against Maven Central,
  then drop the `VALIDATED` deployment instead of publishing it (so Sonatype usage limits are not consumed).

- `mavenCentralSyncPlaceholderJavadoc`: For multi-module projects whose modules each ship the same standard Javadoc assets (about 4 MB per
  module), replaces the Javadoc jar of the selected artifacts by one small placeholder jar in the Maven Central bundle. The real Javadoc is
  still published to https://javadocs.sonarsource.org/. Comma-separated `[groupId]:artifactId` patterns, `*` wildcards accepted and a blank
  field matching anything, with the same notation as `mavenCentralSyncExclude` without classifier and extension:
  `org.sonarsource.java:java-checks` (one artifact), `org.sonarsource.java:*` (a group), `:*` (every artifact).

- `runnerLabel`: Optional runner-label override for every job. When omitted, existing callers keep their current runners (`github-ubuntu-latest-s`, or `sonar-xs` for publishing). Callers in organizations without those labels can pass one their runners register, such as `warp-custom-ubuntu-24-04`.

## Custom .npmrc File for NpmJS

When releasing a npm project using this action, you can specify a custom .npmrc file. To do this, place your .npmrc file in the
.github/workflows/ directory of the repository you wish to release. The action will automatically use this configuration.

## npm Trusted Publishers (OIDC)

Setting `useNpmTrustedPublisher: true` switches npm publishing from the Vault-stored static token to [npm Trusted Publishers](https://docs.npmjs.com/trusted-publishers) (GitHub Actions OIDC). The package is published with `--provenance`, linking it to the source commit and workflow.

**Requirements before enabling:**
1. Configure a Trusted Publisher on [npmjs.org](https://www.npmjs.com/) for each package, referencing the exact product repo, workflow filename, and environment `release`.
2. Create a `release` environment in the product repo on GitHub (Settings → Environments) and configure branch rules.
3. The calling workflow must have `id-token: write` permission (already standard for Vault-based workflows).
4. The Vault permission `development/kv/data/npmjs` is no longer needed when using Trusted Publishers.

## Publishing to crates.io

`publishToCratesIo: true` publishes the project's crate to [crates.io](https://crates.io/) with a Vault-sourced
`CARGO_REGISTRY_TOKEN` (`development/kv/data/crates-io`, key `token`).

**This is not a promotion.** `cargo publish` has no "upload this pre-built `.crate`" mode. It re-packages from source at the released commit. The bytes on crates.io are therefore equivalent to, but not identical with, the `.crate` promoted in Repox. A published crate version is **public and immutable**.

**Version.** The `version` input carries a build number; crates.io requires SemVer. The job strips the build number and publishes the `Major.Minor.Patch[-Mx]` prefix. A repository without a committed lock file is published without `--locked`, with a warning.

**Dry run first.** The job runs `cargo publish --dry-run` immediately before the real publish, same tree and same flags, so a crate that does not package or build standalone fails before it ships.

**Requirements before enabling:**
1. A single-crate repository. The job stamps the first `[package]` version in `Cargo.toml`; a workspace with
   several publishable crates is not supported.
2. `Cargo.toml` declares `publish = ["crates-io"]`, a non-empty `description`, and either an SPDX `license`
   expression or a packaged `license-file`.
3. The crate name is owned by the `sonartech` crates.io account, or is unclaimed — the first publish takes
   ownership. Add a team owner immediately after the first publish:
   `cargo owner --add github:SonarSource:<team> <crate>`.
4. Vault permission for `development/kv/data/crates-io`.
5. The build uploads its crate with a synthetic Maven module ID — see
   [Releasability and non-Maven builds](#releasability-and-non-maven-builds).

### The `{ build }` placeholder

The crate version is plain SemVer, but the archives on `binaries.sonarsource.com` are named
`<version>-<build>`. Before packaging, the job replaces every `{ build }` in `Cargo.toml` with the build number
from the `version` input (`46`, for `0.1.0-46`); `{build}` works too. Manifests that do not use it are untouched.

This exists for `cargo binstall`, which reads `[package.metadata.binstall]` from the **published** crate and
templates `{ version }` from crates.io — not enough on its own to name the archive:

```toml
[package.metadata.binstall]
# Published as .../cargo-sonar-scanner-0.1.0-46-x86_64-unknown-linux-musl.tar.gz
pkg-url = "https://binaries.sonarsource.com/Distribution/{ name }/{ name }-{ version }-{ build }-{ target }.tar.gz"
pkg-fmt = "tgz"
```

`{ build }` is ours, not one of binstall's variables, and is gone by the time binstall sees the manifest — so it
only resolves on a real release.

### Releasability and non-Maven builds

Releasability's `CheckManifestValues` reads every Repox build-info module ID through `ArtifactoryId.create`, which
requires `groupId:artifactId:version` and throws `IllegalArgumentException: <id> could not be parsed` otherwise.
`jf rt upload` without `--module` defaults the module ID to the build name, so a project with no Maven/Gradle
build-info collector fails this check on its bare project name.

The fix belongs in the calling repository's build, not here: pass a synthetic GAV, as `sonarqube-cli` does.

```bash
jf rt upload --flat=true --fail-no-op \
  --build-name="$BUILD_NAME" --build-number="$BUILD_NUMBER" \
  --module="org.sonarsource.scanner.cargo:cargo-sonar-scanner:${PROJECT_VERSION}" \
  ...
```

Every `jf rt upload` contributing to the build info needs it, or the ones that lack it register a second module
under the build name and the check throws anyway. An `org.sonarsource.*` group ID also makes the check pass rather
than merely parse: it filters on `isCommercial()` (group ID starting `com.sonarsource.`), so the module is
excluded and the check returns PASSED.

## Recovering from a failed release

Since v6.8.1, when a release workflow fails (releasability checks, Artifactory promotion, etc.) the GitHub release and its tag are **left intact**. This preserves the ability to retry without triggering a full rebuild (~3h for some projects).

### What happens on failure

- The GitHub release stays as a draft (visible in the Releases tab).
- The Git tag stays in place.
- Repox artifacts are reverse-promoted only if this invocation completed its forward promotion and a later step failed, such as binaries publication. A failure before promotion or a failed forward promotion leaves an earlier release in place.
- A Maven Central finalize or drop failure after successful promotion does not reverse-promote Repox. Check the Central deployment and publish or drop it manually. Do not re-run the release in this case.
- Binaries cleanup still runs when binaries publication fails.
- You will see a `::warning::` annotation in the Actions log and a Slack message with retry instructions.

### Retrying without rebuilding

1. Fix the root cause (e.g. merge the missing Jira fix-version, resolve the releasability check).
2. Re-run the failed workflow from the GitHub Actions UI ("Re-run jobs"). No new build is needed.

A re-run is safe for `publishToCratesIo` too: an already-uploaded version is detected and skipped rather than
retried, since crates.io refuses a duplicate. See [Publishing to crates.io](#publishing-to-cratesio).

### Abandoning a failed release

If you decide not to retry with the same version:

```sh
gh release delete <tag> --cleanup-tag --yes --repo <org/repo>
```

> **Note:** After deleting the release, the tag name is protected by GitHub's resurrection protection — it cannot be reused for a new release. A new build (and new tag) is required.

### Manual Maven Central re-sync

If `mavenCentralSync` was disabled at release time, Central rejected the bundle (`maven_central_sync_pending`), or the artifacts need to be pushed to Maven Central after the fact, run `scripts/manual-maven-central-sync.sh <build-name> <build-number>` locally — it mirrors the CI flow (JFrog download + Central Portal upload) without re-running the full release. See [Manual Sync — Maven Central](https://xtranet-sonarsource.atlassian.net/wiki/spaces/Platform/pages/2401697818) for the full procedure and prerequisites.

## Releasability check

To perform a releasability check for a given version without performing an actual release, run
the [releasability_check workflow](https://github.com/SonarSource/gh-action_releasability/actions/workflows/releasability_checks.yml).
The releasability checks execute the lambdas deployed from the https://github.com/SonarSource/ops-releasability project.

## Requirements

### Onboarding to ops-releasability

The repository needs to be onboarded
to [ops-releasability/projects.json](https://github.com/SonarSource/ops-releasability/blob/master/infra/projects.json)
using the `owner/repo` catalog key for the calling GitHub organization.

### Onboarding to Vault

[The repository needs to be onboarded to the Vault](https://xtranet-sonarsource.atlassian.net/wiki/spaces/RE/pages/2466316312/HashiCorp+Vault#Onboarding-a-Repository-on-Vault).

#### Required permissions

```
development/artifactory/token/{REPO_OWNER_NAME_DASH}-promoter
development/kv/data/slack
development/kv/data/repox
development/kv/data/datadog
```

#### Additional permissions if using `publishToBinaries`

```
development/aws/sts/downloads
```

#### Additional permissions if using `publishJavadoc`

```
development/aws/sts/javadocs
```

#### Additional permissions if using `mavenCentralSync`

```
development/kv/data/ossrh
```

#### Additional permissions if using `publishToPyPI`

```
development/artifactory/token/{REPO_OWNER_NAME_DASH}-private-reader
development/kv/data/pypi
```

#### Additional permissions if using `publishToTestPyPI`

```
development/artifactory/token/{REPO_OWNER_NAME_DASH}-private-reader
development/kv/data/pypi-test
```

#### Additional permissions if using `publishToNpmJS`

```
development/artifactory/token/{REPO_OWNER_NAME_DASH}-private-reader
development/kv/data/npmjs
```

#### Additional permissions if using `publishToCratesIo`

```
development/artifactory/token/{REPO_OWNER_NAME_DASH}-private-reader
development/kv/data/crates-io
```

## Versioning

### Tags

All the actions in this repository are released together following semantic versioning,
ie: [`5.0.0`](https://github.com/SonarSource/gh-action_release/releases/tag/5.0.0).

### Branches

Branches prefixed with a `v` are pointers to the last major versions, ie: [`v6`](https://github.com/SonarSource/gh-action_release/tree/v6).

> Note: the `master` branch is used for development and can not be referenced directly. Use a `v` branch or a tag instead.

## Development

The development is done on `master` and the `branch-*` maintenance branches.

### Dry Run

For testing purpose you may want to use this gh-action without really releasing.
There comes the dry run.

What the dry run will do and not do:

* Will not promote any artifacts in repox
* Will not push binaries
* Will not publish to slack

Instead, it will actually print the sequence of operations that would have
been performed based on the provided inputs defined in `with:` section.

### Releasing

To create a release run the [Release workflow](https://github.com/SonarSource/gh-action_release/actions/workflows/release.yml). The workflow
will create a **draft** GitHub Release, then post a summary with the release URL, generated notes (with a template to fill in),
and next steps: review and complete the notes, publish the draft, and communicate on
[#ops-platform-releases](https://sonarsource.enterprise.slack.com/archives/C0A6RL3L9BP) using the `/platform-comms` skill.

To update the v-branch run
the [Update v-branch workflow](https://github.com/SonarSource/gh-action_release/actions/workflows/update-v-branch.yml). The workflow will
update the v-branch to the specified tag.

For more details see [RELEASE.md](./RELEASE.md)

## References

[Xtranet/RE/Artifact Management#GitHub Actions](https://xtranet-sonarsource.atlassian.net/wiki/spaces/RE/pages/872153170/Artifact+Management#GitHub-Actions)

[Semantic Versioning 2.0.0](https://semver.org/)

[GitHub: About Custom Actions](https://docs.github.com/en/actions/creating-actions/about-custom-actions)

[GitHub: Using tags for release management](https://docs.github.com/en/actions/creating-actions/about-custom-actions#using-tags-for-release-management)
