import os
import tempfile
import zipfile

import boto3
from datetime import datetime, timezone
from importlib import resources
from release import resources as file_resources
from xml.dom.minidom import parseString

from release.vars import binaries_aws_region_name, binaries_aws_session_token, binaries_aws_secret_access_key, binaries_aws_access_key_id

OSS_REPO = "Distribution"
COMMERCIAL_REPO = "CommercialDistribution"
DISTRIBUTION_ID_PROD = 'E2WHX4O0Y6Z6C6'
SONARLINT_AID = "org.sonarlint.eclipse.site"
REDDEER_AID = "org.eclipse.reddeer.site"
UPLOAD_CHECKSUMS = ["md5", "sha1", "sha256", "asc"]
ZIP_EXTENSION = ".zip"
# Folder holding the plugin JAR inside a plugin ZIP (SC-49784), next to resources/.
PLUGIN_DIRECTORY = "plugin"

# Hierarchical S3 layout (product/version/platform/file) for qualified artifacts is limited to
# sonarqube-cli only (PREQ-4535). All other artifact IDs keep the legacy flat path.
SONARQUBE_CLI_AID = "sonarqube-cli"

# Map artifact qualifier (e.g. linux-x64, darwin-arm64) to folder name for hierarchical S3 structure
# (used only when aid == SONARQUBE_CLI_AID and qual is set).
QUAL_TO_PLATFORM_FOLDER = {
    "linux": "linux",
    "linux-x64": "linux",
    "linux-arm64": "linux",
    "linux-arm": "linux",
    "darwin": "mac",
    "darwin-x64": "mac",
    "darwin-arm64": "mac",
    "mac": "mac",
    "mac-x64": "mac",
    "macos-x64": "mac",
    "win32": "windows",
    "win32-x64": "windows",
    "win32-arm64": "windows",
    "windows": "windows",
    "windows-x64": "windows",
}


class Binaries:
    def __init__(self, binaries_bucket_name: str):
        self.binaries_bucket_name = binaries_bucket_name
        self.binaries_session = boto3.Session(
            aws_access_key_id=binaries_aws_access_key_id,
            aws_secret_access_key=binaries_aws_secret_access_key,
            aws_session_token=binaries_aws_session_token,
            region_name=binaries_aws_region_name
        )
        self.s3_client = self.binaries_session.client('s3')
        self.cloudfront_client = self.binaries_session.client('cloudfront')

    @staticmethod
    def get_binaries_repo(gid):
        if gid.startswith('com.'):
            return COMMERCIAL_REPO
        else:
            return OSS_REPO

    @staticmethod
    def get_actual_checksums(aid):
        if aid == REDDEER_AID:
            # Eclipse RedDeer does not have a ".asc" signature
            return UPLOAD_CHECKSUMS[:-1]
        return UPLOAD_CHECKSUMS

    @staticmethod
    def qual_to_platform_folder(qual):
        """Map artifact qualifier to platform folder for hierarchical S3 structure."""
        if not qual:
            return None
        folder = QUAL_TO_PLATFORM_FOLDER.get(qual.lower())
        if folder:
            return folder
        # Fallback: use first segment before hyphen (e.g. linux-x64 -> linux)
        return qual.split("-")[0].lower() if "-" in qual else qual.lower()

    @staticmethod
    def use_hierarchical_qualifier_layout(aid, qual):
        return bool(qual) and aid == SONARQUBE_CLI_AID

    def get_flat_bucket_key(self, root_bucket_key, filename):
        return f"{root_bucket_key}/{filename}"

    def get_hierarchical_bucket_key(self, root_bucket_key, filename, version, qual):
        platform_folder = self.qual_to_platform_folder(qual)
        return f"{root_bucket_key}/{version}/{platform_folder}/{filename}"

    def get_bucket_key(self, aid, gid, filename, version, qual=None):
        root_bucket_key = self.get_file_bucket_key(aid, gid)
        if Binaries.use_hierarchical_qualifier_layout(aid, qual):
            return self.get_hierarchical_bucket_key(root_bucket_key, filename, version, qual)
        return self.get_flat_bucket_key(root_bucket_key, filename)

    def _upload_with_checksums(self, local_file, bucket_key, checksums):
        self.s3_client.upload_file(local_file, self.binaries_bucket_name, bucket_key)
        print(f'uploaded {local_file} to s3://{self.binaries_bucket_name}/{bucket_key}')
        for checksum in checksums:
            self.s3_client.upload_file(f'{local_file}.{checksum}', self.binaries_bucket_name, f'{bucket_key}.{checksum}')
            print(f'uploaded {local_file}.{checksum} to s3://{self.binaries_bucket_name}/{bucket_key}.{checksum}')

    def s3_upload(self, artifact_file, filename, gid, aid, version, qual=None):
        root_bucket_key = self.get_file_bucket_key(aid, gid)
        file_bucket_key = self.get_bucket_key(aid, gid, filename, version, qual)
        self._upload_with_checksums(artifact_file, file_bucket_key, Binaries.get_actual_checksums(aid))

        version_bucket_key = f"{root_bucket_key}/{version}"

        if aid == SONARLINT_AID:
            # SonarQube for IDE (formerly SonarLint)
            self.upload_eclipse_update_site_unzip(version_bucket_key, artifact_file)
            self.upload_sonarlint_p2_site(root_bucket_key, version_bucket_key)
            self.update_sonarlint_p2_site(DISTRIBUTION_ID_PROD, version)
        elif aid == REDDEER_AID:
            # Eclipse RedDeer fork. Does not require the composite XML files as it is only used
            # internally anyway and the update process inside SonarSource/sonarlint-eclipse is done
            # manually to not break something by relying on the "latest" released artifact!
            self.upload_eclipse_update_site_unzip(version_bucket_key, artifact_file)
        elif Binaries.is_plugin_zip(artifact_file, filename):
            self.upload_plugin_zip_unzip(root_bucket_key, artifact_file, filename)

    @staticmethod
    def exploded_plugin_folder(filename):
        """Folder of an exploded plugin ZIP, named after the ZIP: sonar-text-plugin-2.56.zip -> sonar-text-plugin-2.56."""
        return filename[:-len(ZIP_EXTENSION)]

    @staticmethod
    def is_plugin_zip(zip_file, filename):
        """A plugin ZIP (SC-49784) holds its JAR as plugin/<zip name without .zip>.jar.

        No other ZIP published to binaries (SonarQube distributions, scanners, Eclipse update
        sites) has that entry, so it identifies plugin ZIPs without any configuration.
        """
        if not filename.endswith(ZIP_EXTENSION) or not zipfile.is_zipfile(zip_file):
            return False
        expected_jar = f"{PLUGIN_DIRECTORY}/{Binaries.exploded_plugin_folder(filename)}.jar"
        with zipfile.ZipFile(zip_file) as zip_ref:
            return expected_jar in zip_ref.namelist()

    @staticmethod
    def _check_safe_entry_name(name):
        # Same rules as the resource paths SonarQube for IDE accepts: an entry it could not fetch
        # (any ':' or '\', not only a drive letter) fails the release instead of being published.
        parts = name.split('/')
        if name.startswith('/') or '\\' in name or ':' in name or '..' in parts:
            raise ValueError(f"Unsafe entry '{name}' in plugin ZIP: refusing to publish it")

    def upload_plugin_zip_unzip(self, root_bucket_key, zip_file, filename):
        """Explode a plugin ZIP next to it, keeping its layout (BUILD-13154):
        <root>/<aid>-<version>/plugin/<aid>-<version>.jar and <root>/<aid>-<version>/resources/...

        Every entry name is checked before anything is uploaded, so an unsafe ZIP publishes no file.
        """
        folder_bucket_key = f"{root_bucket_key}/{Binaries.exploded_plugin_folder(filename)}"
        with zipfile.ZipFile(zip_file) as zip_ref:
            entries = [info for info in zip_ref.infolist() if not info.is_dir()]
            for info in entries:
                Binaries._check_safe_entry_name(info.filename)
            for info in entries:
                bucket_key = f"{folder_bucket_key}/{info.filename}"
                with zip_ref.open(info) as entry:
                    self.s3_client.upload_fileobj(entry, self.binaries_bucket_name, bucket_key)
                print(f"uploaded {info.filename} to s3://{self.binaries_bucket_name}/{bucket_key}")
        print(f"uploaded {len(entries)} entries of {filename} to s3://{self.binaries_bucket_name}/{folder_bucket_key}/")

    def s3_delete_prefix(self, prefix):
        """Delete every object under prefix (which must end with '/'), page by page."""
        paginator = self.s3_client.get_paginator('list_objects_v2')
        for page in paginator.paginate(Bucket=self.binaries_bucket_name, Prefix=prefix):
            objects = [{'Key': obj['Key']} for obj in page.get('Contents', [])]
            if objects:
                response = self.s3_client.delete_objects(Bucket=self.binaries_bucket_name, Delete={'Objects': objects})
                # DeleteObjects succeeds even when some keys cannot be deleted: they are only listed under Errors
                errors = response.get('Errors', [])
                if errors:
                    raise RuntimeError(f"could not delete {len(errors)} objects under {prefix}: "
                                       f"{[(error.get('Key'), error.get('Code')) for error in errors]}")
                print(f"deleted {len(objects)} objects under {prefix}")

    @staticmethod
    def sbom_filename_for(binary_filename):
        """Normalized SBOM name co-located with the binary, e.g. sonarqube-10.x.zip -> sonarqube-10.x.sbom.json."""
        base = os.path.splitext(binary_filename)[0]
        return f"{base}.sbom.json"

    def s3_upload_sbom(self, sbom_file, sbom_filename, gid, aid, version, qual=None, checksums=None):
        bucket_key = self.get_bucket_key(aid, gid, sbom_filename, version, qual)
        self._upload_with_checksums(sbom_file, bucket_key, checksums or [])

    def s3_delete_sbom(self, sbom_filename, gid, aid, version, qual=None):
        self.s3_delete(sbom_filename, gid, aid, version, qual)
        # Also remove the checksum/signature siblings written at upload time so a revoke does not
        # leave orphaned objects referencing a deleted SBOM.
        for checksum in UPLOAD_CHECKSUMS:
            self.s3_delete(f"{sbom_filename}.{checksum}", gid, aid, version, qual)

    def get_file_bucket_key(self, aid, gid):
        # SonarLint Eclipse is uploaded to a special directory
        if aid == SONARLINT_AID:
            return "SonarLint-for-Eclipse/releases"
        elif aid == REDDEER_AID:
            return "RedDeer/releases"
        binaries_repo = Binaries.get_binaries_repo(gid)
        return f"{binaries_repo}/{aid}"

    def upload_eclipse_update_site_unzip(self, version_bucket_key, zip_file):
        """
        An Eclipse Update Site is also unzipped on binaries for compatibility with P2 clients like
        the "Installation Wizard" of the Eclipse IDE!
        """
        with tempfile.TemporaryDirectory() as tmpdirname, zipfile.ZipFile(zip_file, 'r') as zip_ref:
            zip_ref.extractall(tmpdirname)
            for root, _, files in os.walk(tmpdirname):
                for filename in files:
                    local_file = os.path.join(root, filename)
                    s3_file = os.path.join(version_bucket_key, os.path.relpath(local_file, tmpdirname))
                    print(f"upload {s3_file}")
                    self.s3_client.upload_file(local_file, self.binaries_bucket_name, s3_file)
        print(f'uploaded content of {zip_file} to s3://{self.binaries_bucket_name}/{version_bucket_key}')

    def upload_sonarlint_p2_site(self, root_bucket_key, version_bucket_key):
        """
        Add the release to the SonarLint Eclipse P2 update site and upload
        """
        now_as_epoch_millis = str(round(datetime.now(timezone.utc).timestamp() * 1000))
        for composite_file in ['compositeContent.xml', 'compositeArtifacts.xml']:
            template = resources.read_text(file_resources, composite_file)
            document = parseString(template)
            document.getElementsByTagName('property')[0].setAttribute('value', now_as_epoch_millis)
            document.getElementsByTagName('child')[-1] \
                .setAttribute('location', f"https://binaries.sonarsource.com/{version_bucket_key}/")
            temp_file = f"{tempfile.gettempdir()}/{composite_file}"
            with open(temp_file, 'w') as output:
                document.writexml(output, encoding='UTF-8')
            composite_bucket_key = f"{root_bucket_key}/{composite_file}"
            self.s3_client.upload_file(temp_file, self.binaries_bucket_name, composite_bucket_key)
            print(f'uploaded {composite_file} to s3://{self.binaries_bucket_name}/{composite_bucket_key}')

    def update_sonarlint_p2_site(self, distribution_id, version):
        """
        Create CloudFront invalidation to update the cache of SonarLint Eclipse P2 update site files
        """
        client = self.cloudfront_client
        response = client.create_invalidation(
            DistributionId=distribution_id,
            InvalidationBatch={
                'Paths': {
                    'Quantity': 2,
                    'Items': [
                        '/SonarLint-for-Eclipse/releases/compositeContent.xml',
                        '/SonarLint-for-Eclipse/releases/compositeArtifacts.xml'
                    ]
                },
                'CallerReference': f"gh-action_release-SonarLint-{version}"
            }
        )
        invalidation_uri = response['Location']
        print(f'CloudFront invalidation: {invalidation_uri}')

    def s3_delete(self, filename, gid, aid, version, qual=None):
        root_bucket_key = self.get_file_bucket_key(aid, gid)
        bucket_keys = [self.get_flat_bucket_key(root_bucket_key, filename)]
        if Binaries.use_hierarchical_qualifier_layout(aid, qual):
            bucket_keys = [self.get_hierarchical_bucket_key(root_bucket_key, filename, version, qual)]
        elif qual:
            # Backward compatibility for artifacts published by v6.4.0, where all qualifiers
            # used the hierarchical version/platform layout.
            bucket_keys.append(self.get_hierarchical_bucket_key(root_bucket_key, filename, version, qual))

        for bucket_key in dict.fromkeys(bucket_keys):
            self.s3_client.delete_object(Bucket=self.binaries_bucket_name, Key=bucket_key)
            print(f'deleted {bucket_key}')

        if filename.endswith(ZIP_EXTENSION) and aid not in (SONARLINT_AID, REDDEER_AID):
            # The ZIP is no longer at hand to tell whether it was a plugin ZIP that got exploded,
            # so always clear its folder: for any other ZIP the prefix is empty and nothing happens.
            self.s3_delete_prefix(f"{root_bucket_key}/{Binaries.exploded_plugin_folder(filename)}/")

        if aid == SONARLINT_AID:
            version_bucket_key = f"{root_bucket_key}/{version}/"
            s3 = boto3.resource('s3')
            bucket = s3.Bucket(self.binaries_bucket_name)
            objects = bucket.objects.filter(Prefix=f'{version_bucket_key}')
            objects.delete()
            print(f'deleted {version_bucket_key}')
