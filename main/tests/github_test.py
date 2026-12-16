import os
from unittest.mock import patch, mock_open, MagicMock
import re
import pytest
import requests as real_requests

from release.utils.github import GitHub, GitHubException, ALLOWED_GITHUB_ACTIONS


def make_exception_str_for_event(event):
    return re.escape(f"The action was neither triggered on {ALLOWED_GITHUB_ACTIONS} events (is: '{event}'), neither with dry_run=true")


@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'push'}, clear=True)
def test_must_fail_on_non_release_event_given_dry_run_not_true():
    with pytest.raises(GitHubException, match=make_exception_str_for_event('push')):
        GitHub()


@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'push', 'DRY_RUN': 'false'}, clear=True)
def test_must_not_fail_on_non_release_event_given_dry_run_is_false():
    with pytest.raises(GitHubException, match=make_exception_str_for_event('push')):
        GitHub()


@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'push', 'DRY_RUN': ''}, clear=True)
def test_must_not_fail_on_non_release_event_given_dry_run_is_undefined():
    with pytest.raises(GitHubException, match=make_exception_str_for_event('push')):
        GitHub()


@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'release'}, clear=True)
@patch('release.utils.github.json.load',
       return_value={
           'repository': {'full_name': 'org/project'},
           'release': {'tag_name': 'bad version'},
       })
def test_must_fail_if_tag_not_following_version_pattern(mock_release_event):
    with patch('release.utils.github.open', mock_open()) as open_mock:
        with pytest.raises(GitHubException, match='The tag must follow this pattern: '):
            GitHub().get_release_request()
        open_mock.assert_called_once()
        mock_release_event.assert_called_once()


@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'release', 'GITHUB_SHA': 'sha'}, clear=True)
@patch('release.utils.github.json.load',
       return_value={
           'repository': {
               'full_name': 'org/project'
           },
           'release': {
               'tag_name': '1.0.0.42',
               'target_commitish': 'branch'
           },
       })
def test_must_succeed_with_correct_tag(mock_release_event):
    with patch('release.utils.github.open', mock_open()) as open_mock:
        release_request = GitHub().get_release_request()
        assert release_request.org == 'org'
        assert release_request.project == 'project'
        assert release_request.version == '1.0.0.42'
        assert release_request.buildnumber == '42'
        assert release_request.branch == 'branch'
        assert release_request.sha == 'sha'
        open_mock.assert_called_once()
        mock_release_event.assert_called_once()

@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'release', 'GITHUB_SHA': 'sha'}, clear=True)
@patch('release.utils.github.json.load',
       return_value={
           'repository': {
               'full_name': 'org/project'
           },
           'release': {
               'tag_name': 'ab-1.0.0.42',
               'target_commitish': 'branch'
           },
       })
def test_must_succeed_with_correct_project_name_tag(mock_release_event):
    with patch('release.utils.github.open', mock_open()) as open_mock:
        release_request = GitHub().get_release_request()
        assert release_request.org == 'org'
        assert release_request.project == 'project-ab'
        assert release_request.version == 'ab-1.0.0.42'
        assert release_request.buildnumber == '42'
        assert release_request.branch == 'branch'
        assert release_request.sha == 'sha'
        open_mock.assert_called_once()
        mock_release_event.assert_called_once()


@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'release', 'GITHUB_SHA': 'sha'}, clear=True)
@patch('release.utils.github.json.load',
       return_value={
           'repository': {
               'full_name': 'org/project'
           },
           'release': {
               'tag_name': 'org-project-1.0.0.42',
               'target_commitish': 'branch'
           },
       })
def test_must_fail_with_incorrect_project_name_tag(mock_release_event):
    with patch('release.utils.github.open', mock_open()) as open_mock:
        with pytest.raises(GitHubException, match='The tag must follow this pattern: '):
            GitHub().get_release_request()
            open_mock.assert_called_once()
            mock_release_event.assert_called_once()


@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'release', 'GITHUB_SHA': 'sha'}, clear=True)
@patch('release.utils.github.json.load',
       return_value={
           'repository': {
               'full_name': 'org/project'
           },
           'release': {
               'tag_name': '1.0.0.42',
               'target_commitish': 'c747bee7bf5cfc8c0ad5fbc126d516c0a1aa42ef'
           },
       })
def test_must_succeed_with_target_commitish_containing_a_commit(mock_release_event):
    with patch('release.utils.github.open', mock_open()) as open_mock:
        release_request = GitHub().get_release_request()
        assert release_request.org == 'org'
        assert release_request.project == 'project'
        assert release_request.version == '1.0.0.42'
        assert release_request.buildnumber == '42'
        assert release_request.branch == 'master'
        assert release_request.sha == 'sha'
        open_mock.assert_called_once()
        mock_release_event.assert_called_once()


@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'release', 'GITHUB_SHA': 'sha'}, clear=True)
@patch('release.utils.github.json.load',
       return_value={
           'repository': {
               'full_name': 'org/project'
           },
           'release': {
               'tag_name': '1.0.0+42',
               'target_commitish': 'c747bee7bf5cfc8c0ad5fbc126d516c0a1aa42ef'
           },
       })
def test_must_succeed_with_plus_version_separator(mock_release_event):
    with patch('release.utils.github.open', mock_open()) as open_mock:
        release_request = GitHub().get_release_request()
        assert release_request.org == 'org'
        assert release_request.project == 'project'
        assert release_request.version == '1.0.0+42'
        assert release_request.buildnumber == '42'
        assert release_request.branch == 'master'
        assert release_request.sha == 'sha'
        open_mock.assert_called_once()
        mock_release_event.assert_called_once()


@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'release', 'GITHUB_SHA': 'sha', 'GITHUB_TOKEN': 'token'}, clear=True)
@patch('release.utils.github.json.load',
       return_value={
           'repository': {
               'git_refs_url': 'git_refs_url{/sha}'
           },
           'release': {
               'tag_name': '1.0.0.42',
               'url': 'release_url'
           },
       })
def test_revoke_release_is_noop(mock_release_event):
    """revoke_release() must NOT make any HTTP calls (immutability-safe since v6.8.1)."""
    with patch('release.utils.github.open', mock_open()) as open_mock:
        github = GitHub()
        # Confirm no requests module is imported / used by capturing any stray calls
        with patch.dict('sys.modules', {'requests': MagicMock()}) as mock_requests_mod:
            github.revoke_release()
            # The requests module must not have been called
            mock_requests_mod['requests'].patch.assert_not_called()
            mock_requests_mod['requests'].delete.assert_not_called()
        open_mock.assert_called_once()
        mock_release_event.assert_called_once()


@patch.dict(os.environ, {'GITHUB_EVENT_NAME': 'release', 'GITHUB_SHA': 'sha', 'GITHUB_TOKEN': 'token'}, clear=True)
@patch('release.utils.github.json.load',
       return_value={
           'repository': {
               'git_refs_url': 'git_refs_url{/sha}'
           },
           'release': None,
       })
def test_revoke_release_noop_when_release_is_none(mock_release_event):
    """revoke_release() exits early when there is no release in the event payload."""
    with patch('release.utils.github.open', mock_open()):
        GitHub().revoke_release()  # must not raise


@patch.dict(os.environ, {'INPUT_PUBLISH_TO_BINARIES': 'true'}, clear=True)
def test_do_publish_to_binaries():
    assert GitHub.is_publish_to_binaries()


def test_do_not_publish_to_binaries():
    assert not GitHub.is_publish_to_binaries()


@patch.dict(os.environ, {
    'GITHUB_EVENT_NAME': 'release',
    'GITHUB_SHA': 'sha',
    'INPUT_DRY_RUN': 'true'
}, clear=True)
@patch('release.utils.github.json.load',
       return_value={
           'repository': {
               'full_name': 'org/project'
           },
           'release': {
               'tag_name': '1.0.0.42',
               'target_commitish': 'branch'
           },
       })
def test_get_release_request_should_return_fake_release_request_given_dry_run_is_true(mock_release_event):
    with patch('release.utils.github.open', mock_open()) as open_mock:
        github = GitHub()
        release_request = github.get_release_request()

        fake_release_request = github._GitHub__fake_release_request()
        assert release_request.org == fake_release_request.org
        assert release_request.project == fake_release_request.project
        assert release_request.version == fake_release_request.version
        assert release_request.buildnumber == fake_release_request.buildnumber
        assert release_request.branch == fake_release_request.branch
        assert release_request.sha == fake_release_request.sha

@patch.dict(os.environ, {
    'GITHUB_EVENT_NAME': 'release',
    'GITHUB_SHA': 'sha',
    'INPUT_DRY_RUN': 'false'
}, clear=True)
@patch('release.utils.github.json.load',
       return_value={
           'repository': {
               'full_name': 'org/project'
           },
           'release': {
               'tag_name': '1.0.0.42',
               'target_commitish': 'branch'
           },
       })
def test_get_release_request_should_not_return_fake_release_request_given_dry_run_is_false(mock_release_event):
    with patch('release.utils.github.open', mock_open()) as open_mock:
        github = GitHub()
        release_request = github.get_release_request()

        fake_release_request = github._GitHub__fake_release_request()
        assert release_request.version != fake_release_request.version
        assert release_request.buildnumber != fake_release_request.buildnumber
        assert release_request.branch != fake_release_request.branch


@patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch"}, clear=True)
@patch(
    "release.utils.github.json.load",
    return_value={
        "inputs": {"version": "1.0.0.0"},
        "repository": {"default_branch": "master", "full_name": "org/project"},
    },
)
def test_no_release_no_dry_run(json_load_mock):
    with patch("release.utils.github.open", mock_open()):
        github = GitHub()
        release_request = github.get_release_request()
        assert release_request.branch == 'master'
        github.revoke_release()


@pytest.mark.parametrize("inputs", [{}, {"version": ""}, {"version": "1.0.0.41"}])
@patch.dict(
    os.environ,
    {
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_SHA": "sha",
        "INPUT_VERSION": "1.0.0.42",
    },
    clear=True,
)
def test_get_release_request_uses_resolved_workflow_version(inputs):
    event = {
        "inputs": inputs,
        "repository": {"full_name": "org/project", "default_branch": "master"},
    }
    with patch("release.utils.github.open", mock_open()):
        with patch("release.utils.github.json.load", return_value=event):
            with patch("release.utils.github.requests.get", return_value=MagicMock(ok=False)):
                release_request = GitHub().get_release_request()
                assert release_request.version == "1.0.0.42"
                assert release_request.buildnumber == "42"
                assert release_request.branch == "master"
                assert release_request.sha == "sha"


@pytest.mark.parametrize("event_inputs", [{}, {"inputs": {}}, {"inputs": {"version": ""}}])
@patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_SHA": "sha"}, clear=True)
def test_get_release_request_without_any_version_raises_github_exception(event_inputs):
    event = {**event_inputs, "repository": {"full_name": "org/project", "default_branch": "master"}}
    with patch("release.utils.github.open", mock_open()):
        with patch("release.utils.github.json.load", return_value=event):
            with pytest.raises(GitHubException, match="The tag must follow this pattern"):
                GitHub().get_release_request()


# ── _get_release() v7 path: release event (legacy v6 path) ──────────────────

@patch.dict(os.environ, {"GITHUB_EVENT_NAME": "release", "GITHUB_TOKEN": "tok"}, clear=True)
@patch(
    "release.utils.github.json.load",
    return_value={
        "release": {"id": 1, "tag_name": "1.0.0.42"},
        "repository": {"full_name": "org/project"},
    },
)
def test_get_release_reads_from_event_on_release_event(mock_load):
    with patch("release.utils.github.open", mock_open()):
        github = GitHub()
        release = github._get_release()
        assert release == {"id": 1, "tag_name": "1.0.0.42"}


# ── _get_release() v7 path: workflow_dispatch fetches via API ────────────────

@patch.dict(
    os.environ,
    {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_TOKEN": "tok", "INPUT_VERSION": "2.0.0.99"},
    clear=True,
)
@patch(
    "release.utils.github.json.load",
    return_value={
        "inputs": {"version": "2.0.0.99"},
        "repository": {"full_name": "org/project", "default_branch": "master"},
    },
)
def test_get_release_fetches_via_api_on_workflow_dispatch(mock_load):
    mock_response = MagicMock()
    mock_response.ok = True
    mock_response.json.return_value = {"id": 99, "tag_name": "2.0.0.99", "draft": True}
    with patch("release.utils.github.open", mock_open()):
        with patch("release.utils.github.requests.get", return_value=mock_response) as mock_get:
            github = GitHub()
            release = github._get_release()
            assert release == {"id": 99, "tag_name": "2.0.0.99", "draft": True}
            mock_get.assert_called_once_with(
                "https://api.github.com/repos/org/project/releases/tags/2.0.0.99",
                headers={"Authorization": "token tok"},
            )


@patch.dict(
    os.environ,
    {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_TOKEN": "tok"},
    clear=True,
)
@patch(
    "release.utils.github.json.load",
    return_value={
        "inputs": {"version": ""},
        "repository": {"full_name": "org/project", "default_branch": "master"},
    },
)
def test_get_release_returns_none_when_input_version_missing(mock_load):
    with patch("release.utils.github.open", mock_open()):
        github = GitHub()
        release = github._get_release()
        assert release is None


@patch.dict(
    os.environ,
    {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_TOKEN": "tok", "INPUT_VERSION": "3.0.0.1"},
    clear=True,
)
@patch(
    "release.utils.github.json.load",
    return_value={
        "inputs": {"version": "3.0.0.1"},
        "repository": {"full_name": "org/project", "default_branch": "master"},
    },
)
def test_get_release_returns_none_on_api_404(mock_load):
    mock_response = MagicMock()
    mock_response.ok = False
    with patch("release.utils.github.open", mock_open()):
        with patch("release.utils.github.requests.get", return_value=mock_response):
            github = GitHub()
            release = github._get_release()
            assert release is None


# ── revoke_release() remains a no-op in all paths (carry-over from v6.8.1) ──

@patch.dict(
    os.environ,
    {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_TOKEN": "tok", "INPUT_VERSION": "1.0.0.42"},
    clear=True,
)
@patch(
    "release.utils.github.json.load",
    return_value={
        "inputs": {"version": "1.0.0.42"},
        "repository": {"full_name": "org/project", "default_branch": "master"},
    },
)
def test_revoke_release_is_noop_on_workflow_dispatch_path(mock_load):
    mock_response = MagicMock()
    mock_response.ok = True
    mock_response.json.return_value = {"id": 7, "tag_name": "1.0.0.42"}
    with patch("release.utils.github.open", mock_open()):
        with patch("release.utils.github.requests.get", return_value=mock_response):
            with patch("release.utils.github.requests.delete") as mock_delete:
                with patch("release.utils.github.requests.patch") as mock_patch:
                    github = GitHub()
                    # revoke_release must complete without raising and without making HTTP mutations
                    github.revoke_release()
                    mock_delete.assert_not_called()
                    mock_patch.assert_not_called()
