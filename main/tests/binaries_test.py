import os
import tempfile
from unittest.mock import patch, MagicMock, call
from xml.dom.minidom import parse

import pytest

from release.utils.binaries import Binaries, SONARLINT_AID

SONARQUBE_GID = 'org.sonarsource.sonarqube'


def test_upload_sonarlint_p2_site(capsys):
    binaries_session = MagicMock()
    client = MagicMock()
    binaries_session.client.return_value = client
    with patch('boto3.Session', return_value=binaries_session), \
        patch.object(client, 'upload_file') as upload_file:
        binaries = Binaries("test_bucket")
        binaries.upload_sonarlint_p2_site('SonarLint-for-Eclipse/releases', 'SonarLint-for-Eclipse/releases/7.9.0.63244')
        captured = capsys.readouterr().out.split('\n')
        assert captured[0] == 'uploaded compositeContent.xml to s3://test_bucket/SonarLint-for-Eclipse/releases/compositeContent.xml'
        assert captured[
                   1] == 'uploaded compositeArtifacts.xml to s3://test_bucket/SonarLint-for-Eclipse/releases/compositeArtifacts.xml'
        upload_file.assert_has_calls([
            call(f'{tempfile.gettempdir()}/compositeContent.xml', 'test_bucket', 'SonarLint-for-Eclipse/releases/compositeContent.xml'),
            call(f'{tempfile.gettempdir()}/compositeArtifacts.xml', 'test_bucket',
                 'SonarLint-for-Eclipse/releases/compositeArtifacts.xml')
        ])
        for composite_file in ['compositeContent.xml', 'compositeArtifacts.xml']:
            document = parse(os.path.join(tempfile.gettempdir(), composite_file))
            assert document.getElementsByTagName('child')[-1].getAttribute(
                'location') == "https://binaries.sonarsource.com/SonarLint-for-Eclipse/releases/7.9.0.63244/"


def test_update_sonarlint_p2_site(capsys):
    binaries_session = MagicMock()
    client = MagicMock()
    binaries_session.client.return_value = client
    with patch('boto3.Session', return_value=binaries_session):
        with patch.object(client, 'create_invalidation') as create_invalidation:
            create_invalidation.return_value = {'Location': 'URI_123'}
            binaries = Binaries("test_bucket")
            binaries.update_sonarlint_p2_site('1234567890', '7.9.0.63244')
            captured = capsys.readouterr().out.split('\n')
            assert captured[0] == 'CloudFront invalidation: URI_123'
            create_invalidation.assert_called()


def test_s3_delete_sonarlint_eclipse():
    binaries_session = MagicMock()
    client = MagicMock()
    binaries_session.client.return_value = client
    with patch('boto3.Session', return_value=binaries_session):
        resource = MagicMock()
        with patch('boto3.resource', return_value=resource):
            bucket = MagicMock()
            with patch.object(resource, 'Bucket', return_value=bucket):
                Binaries('bucket').s3_delete('filename', 'whatever', SONARLINT_AID, 'version')
    client.delete_object.assert_called_once_with(Bucket='bucket', Key='SonarLint-for-Eclipse/releases/filename')
    bucket.objects.filter.assert_called_once_with(Prefix='SonarLint-for-Eclipse/releases/version/')
    bucket.objects.filter.return_value.delete.assert_called_once()


def test_sbom_filename_for():
    assert Binaries.sbom_filename_for('sonarqube-10.0.0.66185.zip') == 'sonarqube-10.0.0.66185.sbom.json'
    assert Binaries.sbom_filename_for('sonar-java-plugin-8.0.jar') == 'sonar-java-plugin-8.0.sbom.json'
    assert Binaries.sbom_filename_for('sonarlint-vscode-10.0.vsix') == 'sonarlint-vscode-10.0.sbom.json'


def test_s3_upload_sbom_flat_layout(capsys):
    binaries_session = MagicMock()
    client = MagicMock()
    binaries_session.client.return_value = client
    sbom = f"{tempfile.gettempdir()}/sbom.json"
    with patch('boto3.Session', return_value=binaries_session), \
        patch.object(client, 'upload_file') as upload_file:
        binaries = Binaries("test_bucket")
        binaries.s3_upload_sbom(sbom, 'sonarqube-10.0.sbom.json', SONARQUBE_GID,
                                'sonarqube', '10.0', '', checksums=['md5', 'sha256', 'asc'])
        key = 'Distribution/sonarqube/sonarqube-10.0.sbom.json'
        upload_file.assert_any_call(sbom, 'test_bucket', key)
        upload_file.assert_any_call(f"{sbom}.md5", 'test_bucket', f"{key}.md5")
        upload_file.assert_any_call(f"{sbom}.sha256", 'test_bucket', f"{key}.sha256")
        upload_file.assert_any_call(f"{sbom}.asc", 'test_bucket', f"{key}.asc")


def test_s3_upload_sbom_hierarchical_layout_for_sonarqube_cli():
    binaries_session = MagicMock()
    client = MagicMock()
    binaries_session.client.return_value = client
    sbom = f"{tempfile.gettempdir()}/sbom.json"
    with patch('boto3.Session', return_value=binaries_session), \
        patch.object(client, 'upload_file') as upload_file:
        binaries = Binaries("test_bucket")
        binaries.s3_upload_sbom(sbom, 'sonarqube-cli-1.0-linux-x64.sbom.json',
                                SONARQUBE_GID, 'sonarqube-cli', '1.0', 'linux-x64',
                                checksums=['md5'])
        upload_file.assert_any_call(
            sbom, 'test_bucket',
            'Distribution/sonarqube-cli/1.0/linux/sonarqube-cli-1.0-linux-x64.sbom.json')


def test_qual_to_platform_folder():
    assert Binaries.qual_to_platform_folder(None) is None
    assert Binaries.qual_to_platform_folder('') is None
    assert Binaries.qual_to_platform_folder('linux-x64') == 'linux'
    assert Binaries.qual_to_platform_folder('darwin-arm64') == 'mac'
    assert Binaries.qual_to_platform_folder('win32-x64') == 'windows'
    assert Binaries.qual_to_platform_folder('unknown-platform') == 'unknown'


def test_use_hierarchical_qualifier_layout():
    assert Binaries.use_hierarchical_qualifier_layout('sonarqube-cli', 'linux-x64') is True
    assert Binaries.use_hierarchical_qualifier_layout('sonarqube-cli', '') is False
    assert Binaries.use_hierarchical_qualifier_layout('sonar-scanner-cli', 'linux-x64') is False
    assert Binaries.use_hierarchical_qualifier_layout('dummy', 'cyclonedx') is False


@pytest.mark.parametrize(
    'group_id, root_bucket_key',
    [
        ('org.whatever', 'Distribution'),
        ('com.whatever', 'CommercialDistribution')
    ]
)
def test_s3_delete_common_case(group_id, root_bucket_key):
    binaries_session = MagicMock()
    client = MagicMock()
    binaries_session.client.return_value = client
    with patch('boto3.Session', return_value=binaries_session):
        Binaries('bucket').s3_delete('filename', group_id, "aid", 'version')
    client.delete_object.assert_called_once_with(Bucket='bucket', Key=f'{root_bucket_key}/aid/filename')


def test_s3_delete_sonarqube_cli_qualified():
    binaries_session = MagicMock()
    client = MagicMock()
    binaries_session.client.return_value = client
    with patch('boto3.Session', return_value=binaries_session):
        Binaries('bucket').s3_delete(
            'sonarqube-cli-1.0.0-linux-x64.zip', 'org.sonarsource.sonarqube', 'sonarqube-cli', '1.0.0', 'linux-x64')
    client.delete_object.assert_called_once_with(
        Bucket='bucket', Key='Distribution/sonarqube-cli/1.0.0/linux/sonarqube-cli-1.0.0-linux-x64.zip')


def test_s3_delete_non_cli_qualified_deletes_flat_and_legacy_hierarchical():
    binaries_session = MagicMock()
    client = MagicMock()
    binaries_session.client.return_value = client
    with patch('boto3.Session', return_value=binaries_session):
        Binaries('bucket').s3_delete(
            'other-1.0.0-linux-x64.zip', 'org.sonarsource.foo', 'other', '1.0.0', 'linux-x64')
    client.delete_object.assert_has_calls([
        call(Bucket='bucket', Key='Distribution/other/other-1.0.0-linux-x64.zip'),
        call(Bucket='bucket', Key='Distribution/other/1.0.0/linux/other-1.0.0-linux-x64.zip')
    ])
    assert client.delete_object.call_count == 2


TEXT_PLUGIN = 'sonar-text-plugin-2.56.0.14025'
TEXT_PLUGIN_ZIP = f'{TEXT_PLUGIN}.zip'
TEXT_FOLDER_KEY = f'Distribution/sonar-text-plugin/{TEXT_PLUGIN}'


def make_zip(path, entries):
    """Write a ZIP at path; entries maps entry name to content, or to None for a directory entry."""
    import zipfile
    with zipfile.ZipFile(path, 'w') as zip_file:
        for name, content in entries.items():
            if content is None:
                zip_file.writestr(zipfile.ZipInfo(name), '')
            else:
                zip_file.writestr(name, content)
    return str(path)


def plugin_zip(tmp_path, extra_entries=None):
    entries = {
        'plugin/': None,
        f'plugin/{TEXT_PLUGIN}.jar': 'jar-bytes',
        'resources/linux-x64/native-tool': 'native',
        'resources/models/base-model.bin': 'model',
    }
    entries.update(extra_entries or {})
    return make_zip(tmp_path / TEXT_PLUGIN_ZIP, entries)


def binaries_with_client():
    binaries_session = MagicMock()
    client = MagicMock()
    binaries_session.client.return_value = client
    with patch('boto3.Session', return_value=binaries_session):
        return Binaries('test_bucket'), client


def test_is_plugin_zip(tmp_path):
    assert Binaries.is_plugin_zip(plugin_zip(tmp_path), TEXT_PLUGIN_ZIP) is True


@pytest.mark.parametrize('entries, filename', [
    # JAR at the root, not under plugin/
    ({f'{TEXT_PLUGIN}.jar': 'jar'}, TEXT_PLUGIN_ZIP),
    # JAR under plugin/ but named after another artifact
    ({'plugin/other-1.0.jar': 'jar'}, TEXT_PLUGIN_ZIP),
    # SonarQube-like distribution
    ({'sonarqube-10.0/bin/sonar.sh': 'sh'}, 'sonarqube-10.0.zip'),
    # Not a ZIP name, even if the content matches
    ({f'plugin/{TEXT_PLUGIN}.jar': 'jar'}, f'{TEXT_PLUGIN}.jar'),
])
def test_is_not_plugin_zip(tmp_path, entries, filename):
    assert Binaries.is_plugin_zip(make_zip(tmp_path / 'archive.zip', entries), filename) is False


def test_is_not_plugin_zip_when_file_is_not_a_zip(tmp_path):
    not_a_zip = tmp_path / TEXT_PLUGIN_ZIP
    not_a_zip.write_text('not a zip')
    assert Binaries.is_plugin_zip(str(not_a_zip), TEXT_PLUGIN_ZIP) is False


def test_s3_upload_explodes_plugin_zip_next_to_it(tmp_path):
    binaries, client = binaries_with_client()
    zip_path = plugin_zip(tmp_path)
    # upload_fileobj receives a stream that is closed right after the call: capture contents during the call
    streamed = {}
    client.upload_fileobj.side_effect = lambda fileobj, bucket, key: streamed.__setitem__(key, fileobj.read().decode())

    binaries.s3_upload(zip_path, TEXT_PLUGIN_ZIP, 'org.sonarsource.text', 'sonar-text-plugin', '2.56.0.14025')

    client.upload_file.assert_any_call(zip_path, 'test_bucket', f'Distribution/sonar-text-plugin/{TEXT_PLUGIN_ZIP}')
    client.upload_file.assert_any_call(f'{zip_path}.asc', 'test_bucket', f'Distribution/sonar-text-plugin/{TEXT_PLUGIN_ZIP}.asc')
    assert streamed == {
        f'{TEXT_FOLDER_KEY}/plugin/{TEXT_PLUGIN}.jar': 'jar-bytes',
        f'{TEXT_FOLDER_KEY}/resources/linux-x64/native-tool': 'native',
        f'{TEXT_FOLDER_KEY}/resources/models/base-model.bin': 'model',
    }


def test_s3_upload_uses_commercial_distribution_for_com_plugins(tmp_path):
    binaries, client = binaries_with_client()

    binaries.s3_upload(plugin_zip(tmp_path), TEXT_PLUGIN_ZIP, 'com.sonarsource.text', 'sonar-text-plugin', '2.56.0.14025')

    keys = [c.args[2] for c in client.upload_fileobj.call_args_list]
    assert f'CommercialDistribution/sonar-text-plugin/{TEXT_PLUGIN}/plugin/{TEXT_PLUGIN}.jar' in keys


def test_s3_upload_does_not_explode_other_zips(tmp_path):
    binaries, client = binaries_with_client()
    zip_path = make_zip(tmp_path / 'sonar-scanner-cli-5.0.zip', {'sonar-scanner-5.0/bin/sonar-scanner': 'sh'})

    binaries.s3_upload(zip_path, 'sonar-scanner-cli-5.0.zip', 'org.sonarsource.scanner.cli', 'sonar-scanner-cli', '5.0')

    client.upload_file.assert_any_call(zip_path, 'test_bucket', 'Distribution/sonar-scanner-cli/sonar-scanner-cli-5.0.zip')
    client.upload_fileobj.assert_not_called()


@pytest.mark.parametrize('unsafe_name', [
    'resources/../../evil.sh',
    '/absolute/evil.sh',
    'resources\\evil.sh',
    'C:/evil.sh',
    'resources/foo:bar.txt',
    './evil.sh',
    'resources//evil.sh',
    'resources/./evil.sh',
    'resources/ /evil.sh',
])
def test_s3_upload_refuses_a_plugin_zip_with_an_unsafe_entry(tmp_path, unsafe_name):
    binaries, client = binaries_with_client()
    zip_path = plugin_zip(tmp_path, {unsafe_name: 'evil'})

    with pytest.raises(ValueError, match="Unsafe entry"):
        binaries.s3_upload(zip_path, TEXT_PLUGIN_ZIP, 'org.sonarsource.text', 'sonar-text-plugin', '2.56.0.14025')

    # No entry is published, not even the safe ones listed before the unsafe one
    client.upload_fileobj.assert_not_called()


def test_s3_delete_zip_removes_its_exploded_folder():
    binaries, client = binaries_with_client()
    client.get_paginator.return_value.paginate.return_value = [
        {'Contents': [{'Key': f'{TEXT_FOLDER_KEY}/plugin/{TEXT_PLUGIN}.jar'},
                      {'Key': f'{TEXT_FOLDER_KEY}/resources/models/base-model.bin'}]},
        {'Contents': [{'Key': f'{TEXT_FOLDER_KEY}/resources/linux-x64/native-tool'}]},
    ]

    client.delete_objects.return_value = {'Deleted': []}

    binaries.s3_delete(TEXT_PLUGIN_ZIP, 'org.sonarsource.text', 'sonar-text-plugin', '2.56.0.14025')

    client.delete_object.assert_called_once_with(Bucket='test_bucket', Key=f'Distribution/sonar-text-plugin/{TEXT_PLUGIN_ZIP}')
    client.get_paginator.assert_called_once_with('list_objects_v2')
    client.get_paginator.return_value.paginate.assert_called_once_with(Bucket='test_bucket', Prefix=f'{TEXT_FOLDER_KEY}/')
    client.delete_objects.assert_has_calls([
        call(Bucket='test_bucket', Delete={'Objects': [{'Key': f'{TEXT_FOLDER_KEY}/plugin/{TEXT_PLUGIN}.jar'},
                                                       {'Key': f'{TEXT_FOLDER_KEY}/resources/models/base-model.bin'}]}),
        call(Bucket='test_bucket', Delete={'Objects': [{'Key': f'{TEXT_FOLDER_KEY}/resources/linux-x64/native-tool'}]}),
    ])


def test_s3_delete_zip_fails_when_s3_reports_keys_it_could_not_delete():
    binaries, client = binaries_with_client()
    client.get_paginator.return_value.paginate.return_value = [
        {'Contents': [{'Key': f'{TEXT_FOLDER_KEY}/plugin/{TEXT_PLUGIN}.jar'},
                      {'Key': f'{TEXT_FOLDER_KEY}/resources/models/base-model.bin'}]},
    ]
    # DeleteObjects answers 200 and lists the keys it could not delete under Errors
    client.delete_objects.return_value = {
        'Deleted': [{'Key': f'{TEXT_FOLDER_KEY}/plugin/{TEXT_PLUGIN}.jar'}],
        'Errors': [{'Key': f'{TEXT_FOLDER_KEY}/resources/models/base-model.bin', 'Code': 'AccessDenied',
                    'Message': 'Access Denied'}],
    }

    with pytest.raises(RuntimeError, match=r"could not delete 1 objects under .*base-model\.bin.*AccessDenied"):
        binaries.s3_delete(TEXT_PLUGIN_ZIP, 'org.sonarsource.text', 'sonar-text-plugin', '2.56.0.14025')


def test_s3_delete_zip_without_exploded_folder_deletes_nothing_else():
    binaries, client = binaries_with_client()
    client.get_paginator.return_value.paginate.return_value = [{'KeyCount': 0}]

    binaries.s3_delete('sonar-scanner-cli-5.0.zip', 'org.sonarsource.scanner.cli', 'sonar-scanner-cli', '5.0')

    client.delete_object.assert_called_once_with(Bucket='test_bucket', Key='Distribution/sonar-scanner-cli/sonar-scanner-cli-5.0.zip')
    client.delete_objects.assert_not_called()


def test_s3_delete_jar_does_not_look_for_an_exploded_folder():
    binaries, client = binaries_with_client()

    binaries.s3_delete('sonar-java-plugin-8.0.jar', 'org.sonarsource.java', 'sonar-java-plugin', '8.0')

    client.get_paginator.assert_not_called()
