#!/usr/bin/env bash

Describe 'resolve-release-commit.sh'

  BeforeEach 'setup_test_dirs'
  AfterEach 'cleanup_test_dirs'

  setup_test_dirs() {
    original_dir=$(pwd)
    test_dir="$original_dir/$(mktemp -u resolve-release-commit.XXXXXXXX)"
    mock_bin="$test_dir/bin"
    mkdir -p "$mock_bin"
    export REPOSITORY="SonarSource/sonarcloud-webapp"
    export FALLBACK_BRANCH="master"
    export ARTIFACTORY_ACCESS_TOKEN="token"
    unset COMMIT_SHA VERSION CURL_FORBIDDEN MOCK_HTTP_CODE FIXTURE GH_TOKEN DISPATCHED_SHA GH_FIXTURE GH_EXIT GH_FORBIDDEN || true
    cat > "$mock_bin/curl" <<'EOF'
#!/usr/bin/env bash
if [[ "${CURL_FORBIDDEN:-}" == "1" ]]; then
  echo "curl should not have been called" >&2
  exit 1
fi
out=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    -o) out=$2; shift 2 ;;
    *) shift ;;
  esac
done
cp "${FIXTURE:?}" "$out"
printf '%s' "${MOCK_HTTP_CODE:-200}"
EOF
    chmod +x "$mock_bin/curl"
    cat > "$mock_bin/gh" <<'EOF'
#!/usr/bin/env bash
if [[ "${GH_FORBIDDEN:-}" == "1" ]]; then
  echo "gh should not have been called" >&2
  exit 1
fi
if [[ "${GH_EXIT:-0}" != "0" ]]; then
  exit "$GH_EXIT"
fi
cat "${GH_FIXTURE:?}"
EOF
    chmod +x "$mock_bin/gh"
  }

  cleanup_test_dirs() {
    cd "$original_dir" || return
    rm -rf "$test_dir"
  }

  resolve() {
    export GITHUB_OUTPUT="$test_dir/github_output"
    export PATH="$mock_bin:$PATH"
    export ARTIFACTORY_URL="https://repox.example/repox"
    : > "$GITHUB_OUTPUT"
    "$original_dir/scripts/resolve-release-commit.sh"
  }

  It 'reads vcsRevision and the branch recorded on the build'
    cat > "$test_dir/build.json" <<'EOF'
{"buildInfo":{"vcsRevision":"0123456789abcdef0123456789abcdef01234567","properties":{"buildInfo.env.GITHUB_REF_NAME":"branch-2026.1"}}}
EOF
    export FIXTURE="$test_dir/build.json"
    export VERSION="10.8.0.12345"

    When call resolve

    The status should be success
    The stdout should include "Looking up Repox build sonarcloud-webapp/12345"
    The stdout should include "Release commit 0123456789abcdef0123456789abcdef01234567 on branch branch-2026.1"
    The contents of file "$GITHUB_OUTPUT" should include "commit_sha=0123456789abcdef0123456789abcdef01234567"
    The contents of file "$GITHUB_OUTPUT" should include "branch=branch-2026.1"
  End

  It 'appends the ProjectName prefix to the build name'
    cat > "$test_dir/build.json" <<'EOF'
{"buildInfo":{"vcsRevision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}}
EOF
    export FIXTURE="$test_dir/build.json"
    export VERSION="scanner-1.2.3.456"
    export REPOSITORY="SonarSource/sonar-scanner-azdo"

    When call resolve

    The status should be success
    The stdout should include "Looking up Repox build sonar-scanner-azdo-scanner/456"
    The contents of file "$GITHUB_OUTPUT" should include "branch=master"
  End

  It 'falls back to buildInfo.env.GITHUB_SHA and refs/heads'
    cat > "$test_dir/build.json" <<'EOF'
{"buildInfo":{"properties":[
  {"key":"buildInfo.env.GITHUB_SHA","value":"BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB"},
  {"key":"buildInfo.env.GITHUB_REF","value":"refs/heads/master"}
]}}
EOF
    export FIXTURE="$test_dir/build.json"
    export VERSION="1.2.3+456"

    When call resolve

    The status should be success
    The stdout should include "Release commit bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb on branch master"
    The contents of file "$GITHUB_OUTPUT" should include "commit_sha=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    The contents of file "$GITHUB_OUTPUT" should include "branch=master"
  End

  It 'uses an explicit commitSha and does not call Repox'
    export CURL_FORBIDDEN=1
    export COMMIT_SHA="abcdef1234567890abcdef1234567890abcdef12"
    unset VERSION || true

    When call resolve

    The status should be success
    The stdout should include "Using commitSha input abcdef1234567890abcdef1234567890abcdef12"
    The contents of file "$GITHUB_OUTPUT" should include "commit_sha=abcdef1234567890abcdef1234567890abcdef12"
    The contents of file "$GITHUB_OUTPUT" should include "branch=master"
  End

  It 'rejects an explicit commitSha that is not a git SHA'
    export CURL_FORBIDDEN=1
    export COMMIT_SHA="master"

    When call resolve

    The status should be failure
    The stderr should include "not a git SHA"
    The contents of file "$GITHUB_OUTPUT" should not include "commit_sha="
  End

  It 'falls back when the build info branch is not a usable name'
    cat > "$test_dir/build.json" <<'EOF'
{"buildInfo":{"vcsRevision":"0123456789abcdef0123456789abcdef01234567","properties":{"buildInfo.env.GITHUB_REF_NAME":"not a branch"}}}
EOF
    export FIXTURE="$test_dir/build.json"
    export VERSION="1.2.3.456"

    When call resolve

    The status should be success
    The stdout should include "Release commit 0123456789abcdef0123456789abcdef01234567 on branch master"
    The stderr should include "not a usable branch name"
    The contents of file "$GITHUB_OUTPUT" should include "commit_sha=0123456789abcdef0123456789abcdef01234567"
    The contents of file "$GITHUB_OUTPUT" should include "branch=master"
  End

  It 'fails when the build info has a branch but no commit'
    cat > "$test_dir/build.json" <<'EOF'
{"buildInfo":{"properties":{"buildInfo.env.GITHUB_REF_NAME":"master"}}}
EOF
    export FIXTURE="$test_dir/build.json"
    export VERSION="1.2.3.456"

    When call resolve

    The status should be failure
    The stdout should include "has no commit"
    The contents of file "$GITHUB_OUTPUT" should not include "commit_sha=master"
  End

  It 'fails when the build info has no commit'
    echo '{"buildInfo":{"properties":{}}}' > "$test_dir/build.json"
    export FIXTURE="$test_dir/build.json"
    export VERSION="1.2.3.456"

    When call resolve

    The status should be failure
    The stdout should include "has no commit"
  End

  Describe 'when the build info has no commit'
    HEAD_SHA="fedcba9876543210fedcba9876543210fedcba98"

    use_dispatched_commit() {
      echo '{"buildInfo":{"properties":{}}}' > "$test_dir/build.json"
      export FIXTURE="$test_dir/build.json"
      export GH_TOKEN="token"
      export DISPATCHED_SHA="$HEAD_SHA"
      export VERSION="${1:-1.2.3.456}"
    }

    It 'uses the dispatched commit when a repox status names the version'
      use_dispatched_commit
      cat > "$test_dir/status.json" <<'EOF'
{"statuses":[
  {"context":"ci/build","state":"success","description":"Latest promoted build of '1.2.3.456'"},
  {"context":"repox-master","state":"success","description":"Latest promoted build of '1.2.3.456' from branch 'refs/heads/master'"}
]}
EOF
      export GH_FIXTURE="$test_dir/status.json"

      When call resolve

      The status should be success
      The stdout should include "Release commit $HEAD_SHA on branch master"
      The stdout should include "commit status repox-master reports as promoted 1.2.3.456"
      The contents of file "$GITHUB_OUTPUT" should include "commit_sha=$HEAD_SHA"
    End

    It 'matches the version without the ProjectName prefix'
      use_dispatched_commit "sq-1.2.3.456"
      cat > "$test_dir/status.json" <<'EOF'
{"statuses":[{"context":"repox-master","state":"success","description":"Latest promoted build of '1.2.3.456' from branch 'refs/heads/master'"}]}
EOF
      export GH_FIXTURE="$test_dir/status.json"

      When call resolve

      The status should be success
      The stdout should include "Looking up Repox build sonarcloud-webapp-sq/456"
      The contents of file "$GITHUB_OUTPUT" should include "commit_sha=$HEAD_SHA"
    End

    It 'matches a status that uses another build separator'
      use_dispatched_commit "6.5.0.91377"
      cat > "$test_dir/status.json" <<'EOF'
{"statuses":[{"context":"repox-master","state":"success","description":"Latest promoted build of '6.5.0+91377' from branch 'refs/heads/master'"}]}
EOF
      export GH_FIXTURE="$test_dir/status.json"

      When call resolve

      The status should be success
      The stdout should include "reports as promoted 6.5.0.91377"
      The contents of file "$GITHUB_OUTPUT" should include "commit_sha=$HEAD_SHA"
    End

    It 'does not match another patch version with the same build number'
      use_dispatched_commit "6.5.0.91377"
      cat > "$test_dir/status.json" <<'EOF'
{"statuses":[{"context":"repox-master","state":"success","description":"Latest promoted build of '6.5.1+91377' from branch 'refs/heads/master'"}]}
EOF
      export GH_FIXTURE="$test_dir/status.json"

      When call resolve

      The status should be failure
      The stdout should include "has no commit"
    End

    It 'fails when the status names another build'
      use_dispatched_commit
      cat > "$test_dir/status.json" <<'EOF'
{"statuses":[{"context":"repox-master","state":"success","description":"Latest promoted build of '1.2.3.457' from branch 'refs/heads/master'"}]}
EOF
      export GH_FIXTURE="$test_dir/status.json"

      When call resolve

      The status should be failure
      The stdout should include "has no commit"
      The stdout should include "Pass commitSha"
      The contents of file "$GITHUB_OUTPUT" should not include "commit_sha="
    End

    It 'does not match a longer build number sharing the prefix'
      use_dispatched_commit "1.2.3.45"
      cat > "$test_dir/status.json" <<'EOF'
{"statuses":[{"context":"repox-master","state":"success","description":"Latest promoted build of '1.2.3.456' from branch 'refs/heads/master'"}]}
EOF
      export GH_FIXTURE="$test_dir/status.json"

      When call resolve

      The status should be failure
      The stdout should include "has no commit"
    End

    It 'fails when the status is not successful'
      use_dispatched_commit
      cat > "$test_dir/status.json" <<'EOF'
{"statuses":[{"context":"repox-master","state":"failure","description":"Latest promoted build of '1.2.3.456'"}]}
EOF
      export GH_FIXTURE="$test_dir/status.json"

      When call resolve

      The status should be failure
      The stdout should include "has no commit"
    End

    It 'fails when the status context is not a repox one'
      use_dispatched_commit
      cat > "$test_dir/status.json" <<'EOF'
{"statuses":[{"context":"ci/build","state":"success","description":"Latest promoted build of '1.2.3.456'"}]}
EOF
      export GH_FIXTURE="$test_dir/status.json"

      When call resolve

      The status should be failure
      The stdout should include "has no commit"
    End

    It 'fails when the commit status cannot be read'
      use_dispatched_commit
      export GH_EXIT=1

      When call resolve

      The status should be failure
      The stdout should include "has no commit"
    End

    It 'fails without a dispatched commit'
      use_dispatched_commit
      unset DISPATCHED_SHA
      export GH_FORBIDDEN=1

      When call resolve

      The status should be failure
      The stdout should include "has no commit"
    End

    It 'ignores a dispatched commit that is not a full SHA'
      use_dispatched_commit
      export DISPATCHED_SHA="fedcba9"
      export GH_FORBIDDEN=1

      When call resolve

      The status should be failure
      The stdout should include "has no commit"
    End

    It 'fails when the branch to use is not a usable name'
      use_dispatched_commit
      cat > "$test_dir/status.json" <<'EOF'
{"statuses":[{"context":"repox-master","state":"success","description":"Latest promoted build of '1.2.3.456' from branch 'refs/heads/master'"}]}
EOF
      export GH_FIXTURE="$test_dir/status.json"
      export FALLBACK_BRANCH="bad@branch"

      When call resolve

      The status should be failure
      The stdout should include "Looking up Repox build"
      The stderr should include "not a usable releasability branch name"
      The contents of file "$GITHUB_OUTPUT" should not include "commit_sha="
    End

    It 'does not read the commit status when the build info has a commit'
      echo '{"buildInfo":{"vcsRevision":"0123456789abcdef0123456789abcdef01234567"}}' > "$test_dir/build.json"
      export FIXTURE="$test_dir/build.json"
      export GH_TOKEN="token" DISPATCHED_SHA="$HEAD_SHA" GH_FORBIDDEN=1
      export VERSION="1.2.3.456"

      When call resolve

      The status should be success
      The stdout should include "Release commit 0123456789abcdef0123456789abcdef01234567"
      The contents of file "$GITHUB_OUTPUT" should include "commit_sha=0123456789abcdef0123456789abcdef01234567"
    End
  End

  It 'fails when Repox does not have the build'
    echo '{}' > "$test_dir/build.json"
    export FIXTURE="$test_dir/build.json"
    export MOCK_HTTP_CODE=404
    export VERSION="1.2.3.456"

    When call resolve

    The status should be failure
    The stdout should include "HTTP 404"
  End

  It 'rejects a version with no build number'
    export VERSION="1.2.3"
    export FIXTURE="$test_dir/build.json"
    echo '{}' > "$FIXTURE"

    When call resolve

    The status should be failure
    The stdout should include "must follow"
  End
End
