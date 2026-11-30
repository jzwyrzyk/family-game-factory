#!/usr/bin/env python3
"""Run the already-approved GitHub and DEV cloud setup in one admin session.

Requires existing gh/gcloud administrator logins. Never reads an App private key.
The inputs are the new private App slug, App ID and installation ID, all nonsecret.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

FILES = {
    'b1_github_admin_setup.py': '8362e2c4d38c60069bab36682440bcd15c0eff68b54dd629b5fec78ec2793c03',
    'b1_admin_bootstrap.py': 'f9ff99f846367bfbbbb40eee4be890e1335b092279070b3e4180b165f1020c72',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    args = parser.parse_args()
    reports = {}
    def stop(reason):
        print(json.dumps({'status': 'stopped', 'reason': reason, 'completed_reports': reports}, indent=2))
        return 1
    if not re.fullmatch(r'[a-f0-9]{40}', args.source): return stop('immutable_source_sha_required')
    slug = os.environ.get('JEMS_DEV_APP_SLUG', 'jems-dev-plan-initiator')
    installation = os.environ.get('JEMS_DEV_INSTALLATION_ID', '')
    app_id = os.environ.get('JEMS_DEV_APP_ID', '')
    repository_id = os.environ.get('JEMS_DEV_DISPATCH_REPOSITORY_ID', '')
    if repository_id and not re.fullmatch(r'[1-9][0-9]*', repository_id): return stop('invalid_existing_repository_id')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', slug) or not re.fullmatch(r'[1-9][0-9]*', installation) or not re.fullmatch(r'[1-9][0-9]*', app_id):
        return stop('set_nonsecret_private_app_id_slug_and_installation_id_from_admin_console')
    missing = [name for name in ('gh', 'gcloud') if not shutil.which(name)]
    if missing: return stop('missing_local_cli:' + ','.join(missing) + '; no_setup_changes_attempted')
    try:
        user = subprocess.run(['gh', 'api', '/user', '--jq', '.login'], capture_output=True, text=True, timeout=30)
        if user.returncode or user.stdout.strip() != 'jzwyrzyk': return stop('authenticate_your_existing_owner_account_with_gh_auth_login; no_setup_changes_attempted')
        auth = subprocess.run(['gcloud', 'auth', 'print-access-token', '--quiet'], capture_output=True, text=True, timeout=60)
        if auth.returncode or not auth.stdout.strip(): return stop('cloud_shell_administrator_login_required; no_setup_changes_attempted')
        del auth
        with tempfile.TemporaryDirectory(prefix='jems-b1-setup-') as directory:
            root = pathlib.Path(directory)
            for name, checksum in FILES.items():
                url = f'https://raw.githubusercontent.com/jzwyrzyk/family-game-factory/{args.source}/scripts/ops/{name}'
                with urllib.request.urlopen(url, timeout=30) as response: data = response.read()
                if hashlib.sha256(data).hexdigest() != checksum: return stop('setup_source_checksum_mismatch; no_setup_changes_attempted')
                (root / name).write_bytes(data)
            commands = [('github', [sys.executable, str(root / 'b1_github_admin_setup.py'), '--apply', '--app-slug', slug, '--app-id', app_id, '--installation-id', installation])]
            if repository_id:
                commands[0][1].extend(['--expected-repository-id', repository_id])
            for phase, command in commands:
                result = subprocess.run(command, capture_output=True, text=True, timeout=600)
                try: report = json.loads(result.stdout)
                except Exception: return stop(phase + '_result_unreadable; inspect_state_before_retry')
                reports[phase] = report
                if result.returncode: return stop(phase + '_setup_stopped; preserve_completed_changes')
            app = reports['github']['app_identity']
            command = [sys.executable, str(root / 'b1_admin_bootstrap.py'), '--apply', '--bot-login', app['RELEASE_BOT_LOGIN'], '--bot-id', app['RELEASE_BOT_ID']]
            result = subprocess.run(command, capture_output=True, text=True, timeout=900)
            try: reports['cloud'] = json.loads(result.stdout)
            except Exception: return stop('cloud_result_unreadable; inspect_state_before_retry')
            if result.returncode: return stop('cloud_setup_stopped; preserve_completed_changes')
        print(json.dumps({'status': 'setup_staged_not_activated', 'reports': reports,
                          'next': 'Upload the new App key directly to the private repository secret. Keep Actions disabled until source review and activation acceptance.',
                          'secret_url': 'https://github.com/family-game-factory-lab/jems-release-dispatch-dev/settings/secrets/actions/new',
                          'secret_name': 'RELEASE_APP_PRIVATE_KEY'}, indent=2))
        return 0
    except Exception:
        return stop('operation_uncertain; inspect_state_before_retry; raw_error_suppressed')


if __name__ == '__main__': sys.exit(main())
