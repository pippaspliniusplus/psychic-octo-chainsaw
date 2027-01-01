#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Click signing tools. Never generate, store, or export a release private key."""
import argparse
import hashlib
import pathlib
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile

UNSIGNED = ('debian-binary', '_click-binary', 'control.tar.gz', 'data.tar.gz')
SIGNED = UNSIGNED + ('_gpgorigin',)
# Debian origin signature covers these three members in this exact order.
# The separate complete ZIP signature also authenticates the Click marker,
# archive headers, installer and helpers.
ORIGIN_MEMBERS = ('debian-binary', 'control.tar.gz', 'data.tar.gz')
MAX_ARCHIVE = 128 * 1024 * 1024
# debsig-verify >= 0.18 uses the HTTPS namespace; Ubuntu Noble ships 0.29.
DEBSIG_NAMESPACE = 'https://www.debian.org/debsig/1.0/'


def fingerprint(value):
    value = value.upper()
    if not re.fullmatch(r'[A-F0-9]{40}', value):
        raise ValueError('Specify the complete 40-character OpenPGP primary fingerprint.')
    return value


def members(data):
    """Recognize only the standard, simple ar layout emitted by this project."""
    if len(data) > MAX_ARCHIVE or not data.startswith(b'!<arch>\n'):
        raise ValueError('Invalid Click archive.')
    pos, result = 8, {}
    while pos < len(data):
        header = data[pos:pos + 60]
        if len(header) != 60 or header[58:60] != b'`\n':
            raise ValueError('Malformed Click archive header.')
        name = header[:16].decode('ascii').strip().removesuffix('/')
        size_field = header[48:58].decode('ascii').strip()
        if not size_field.isdecimal() or name in result:
            raise ValueError('Invalid or duplicate Click archive member.')
        size = int(size_field)
        start, end = pos + 60, pos + 60 + size
        if end > len(data) or (size % 2 and data[end:end+1] != b'\n'):
            raise ValueError('Truncated or malformed Click archive member.')
        result[name] = data[start:end]
        pos = end + size % 2
    if tuple(result) not in (UNSIGNED, SIGNED):
        raise ValueError('Unexpected Click members or signature layout.')
    if result['debian-binary'] != b'2.0\n' or result['_click-binary'] != b'0.4\n':
        raise ValueError('Incorrect Click format marker.')
    if '_gpgorigin' in result and not result['_gpgorigin']:
        raise ValueError('Empty origin signature.')
    return result


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def primary_fingerprints(colons):
    current = None
    result = []
    for line in colons.splitlines():
        fields = line.split(':')
        if fields[0] in ('pub', 'sec'):
            current = fields[0]
        elif fields[0] in ('sub', 'ssb'):
            current = None
        elif fields[0] == 'fpr' and current:
            result.append(fields[9].upper())
            current = None
    return result


def gpg_public(key_file, expected, dest):
    """Normalize exactly one explicitly selected public key using an isolated keyring."""
    expected = fingerprint(expected)
    with tempfile.TemporaryDirectory(prefix='oe-pub-') as home:
        gpg = ('gpg', '--no-options', '--homedir', home, '--batch', '--no-autostart')
        # Refuse private material before importing anything into even the temporary keyring.
        packets = run(*gpg, '--list-packets', str(key_file), capture_output=True, text=True)
        if re.search(r':secret (?:sub )?key packet:', packets.stdout):
            raise ValueError('A secret key was supplied; use only the exported public key.')
        keys = run(*gpg, '--with-colons', '--show-keys', str(key_file), capture_output=True, text=True)
        if primary_fingerprints(keys.stdout) != [expected]:
            raise ValueError('Public key fingerprint mismatch (or more than one key).')
        if any(fields[0] == 'pub' and fields[1] in ('r', 'e', 'd', 'i')
               for fields in (line.split(':') for line in keys.stdout.splitlines())):
            raise ValueError('Public signing key is revoked, expired, disabled or invalid.')
        # Importing even public keys can unexpectedly require gpg-agent. Convert
        # only the already inspected public packet stream into the native keyring.
        run(*gpg, '--dearmor', '--output', str(dest), str(key_file), capture_output=True)
        if not dest.is_file() or not dest.stat().st_size:
            raise ValueError('Could not export public key.')



def prepare_trust(key_file, expected, dest):
    """Construct an isolated debsig policy/keyring tree; no OS changes."""
    expected = fingerprint(expected)
    keyid = expected[-16:]
    dest.mkdir(parents=True, exist_ok=False)
    policy = dest / 'policies' / keyid
    keyring = dest / 'keyrings' / keyid
    policy.mkdir(parents=True)
    keyring.mkdir(parents=True)
    gpg_public(key_file, expected, keyring / 'openexpress.gpg')
    # The policy uses the long issuer key ID required by debsig-verify. The
    # referenced keyring contains exactly one public key, already checked above
    # against the full independently supplied primary fingerprint. The short
    # policy selector is not a substitute for that cryptographic key pin.
    (policy / 'openexpress.pol').write_text(f'''<?xml version="1.0"?>
<!DOCTYPE Policy SYSTEM "{DEBSIG_NAMESPACE}policy.dtd">
<Policy xmlns="{DEBSIG_NAMESPACE}">
  <!-- Independently verified primary fingerprint: {expected} -->
  <Origin Name="openExpress-UT" id="{keyid}" Description="Owner-controlled release key"/>
  <Selection>
    <Required Type="origin" File="openexpress.gpg" id="{keyid}"/>
  </Selection>
  <Verification MinOptional="0">
    <Required Type="origin" File="openexpress.gpg" id="{keyid}"/>
  </Verification>
</Policy>
''')
    return keyid


def origin_payload(parts):
    return b''.join(parts[name] for name in ORIGIN_MEMBERS)


def make_origin(click, original, expected, work):
    # Direct GnuPG signing passed both independent and native verification on
    # Ubuntu Touch / Noble Libertine, unlike the debsigs 0.1.26 signing path.
    payload = work / 'origin-payload'
    payload.write_bytes(origin_payload(original))
    signature = work / '_gpgorigin'
    run('gpg', '--no-options', '--pinentry-mode', 'loopback',
        '--local-user', expected + '!', '--no-armor', '--detach-sign',
        '--output', str(signature), str(payload))
    run('ar', 'rD', str(click), str(signature))
    signed = click.read_bytes()
    updated = members(signed)
    if tuple(updated) != SIGNED or any(original[k] != updated[k] for k in UNSIGNED):
        raise ValueError('The signing utility modified the Click payload or did not add an origin signature.')
    # Verify the actual embedded bytes, rather than only the original
    # standalone signature or pre-sign payload.
    payload.write_bytes(origin_payload(updated))
    signature.write_bytes(updated['_gpgorigin'])
    return signed, payload, signature


def verify_pinned(keyring, signature, data):
    with tempfile.TemporaryDirectory(prefix='oe-verify-') as home:
        run('gpgv', '--homedir', home, '--keyring', str(keyring),
            str(signature), str(data))


def package_sha(data, name):
    return f'{hashlib.sha256(data).hexdigest()}  {name}\n'.encode()


def sign_release(source, expected, output):
    expected = fingerprint(expected)
    if output.exists():
        raise ValueError('Output directory must not exist; keep unsigned and signed bundles separate.')
    match = re.fullmatch(r'openExpress-UT-(\d+\.\d+\.\d+)\.zip', source.name)
    if not match:
        raise ValueError('Expected openExpress-UT-VERSION.zip.')
    version = match[1]
    prefix = f'openExpress-UT-{version}/'
    click_name = f'openexpress.private_{version}_all.click'
    archive_path, checksum_path = prefix + click_name, prefix + 'CLICK-SHA256SUMS'
    for tool in ('gpg', 'gpgv', 'ar', 'debsig-verify'):
        if not shutil.which(tool):
            raise ValueError(f'{tool} is required on the signing computer.')
    keys = run('gpg', '--with-colons', '--list-secret-keys', expected, capture_output=True, text=True)
    if primary_fingerprints(keys.stdout) != [expected]:
        raise ValueError('The selected primary signing key is not available in the local GPG keyring.')
    with tempfile.TemporaryDirectory(prefix='oe-sign-', dir=output.parent) as tmp:
        tmp = pathlib.Path(tmp)
        stage = tmp / 'result'
        stage.mkdir()
        with zipfile.ZipFile(source) as src:
            entries = src.infolist()
            names = [entry.filename for entry in entries]
            if len(names) != len(set(names)) or sum(e.file_size for e in entries) > MAX_ARCHIVE:
                raise ValueError('Unexpected or oversized release archive.')
            for entry in entries:
                p = pathlib.PurePosixPath(entry.filename)
                mode = entry.external_attr >> 16
                if (not entry.filename.startswith(prefix) or '..' in p.parts or
                    '\\' in entry.filename or stat.S_ISLNK(mode)):
                    raise ValueError('Unexpected release archive path.')
            raw = src.read(archive_path)
            original = members(raw)
            if tuple(original) != UNSIGNED or src.read(checksum_path) != package_sha(raw, click_name):
                raise ValueError('Release must contain an unsigned Click matching its checksum.')
            click = stage / click_name
            click.write_bytes(raw)
            public = stage / 'openexpress-release-key.gpg'
            public.write_bytes(run('gpg', '--export', expected, capture_output=True).stdout)
            keyid = prepare_trust(public, expected, tmp / 'trust')
            keyring = tmp / 'trust' / 'keyrings' / keyid / 'openexpress.gpg'
            signed, payload, origin = make_origin(click, original, expected, tmp)
            print('Verifying embedded origin signature with pinned public key...', flush=True)
            verify_pinned(keyring, origin, payload)
            print('Verifying Click with native debsig policy...', flush=True)
            native_args = ('--policies-dir', str(tmp / 'trust' / 'policies'),
                           '--keyrings-dir', str(tmp / 'trust' / 'keyrings'), str(click))
            try:
                run('debsig-verify', '--verbose', *native_args)
            except subprocess.CalledProcessError:
                # --verbose after --debug would override debug verbosity.
                try:
                    run('debsig-verify', '--debug', *native_args)
                except subprocess.CalledProcessError:
                    pass
                raise
            # The signed release ZIP authenticates the installer and helper code too.
            archive = stage / source.name
            with zipfile.ZipFile(archive, 'w') as dst:
                for entry in entries:
                    data = signed if entry.filename == archive_path else (
                        package_sha(signed, click_name) if entry.filename == checksum_path else src.read(entry))
                    dst.writestr(entry, data)
        signature = stage / (source.name + '.asc')
        run('gpg', '--no-options', '--pinentry-mode', 'loopback',
            '--local-user', expected + '!', '--armor', '--detach-sign',
            '--output', str(signature), str(archive))
        # Verify the full ZIP with only the already pinned public keyring.
        # gpgv needs no secret-key agent, import or user trust database.
        verify_pinned(keyring, signature, archive)
        (stage / 'SIGNING-FINGERPRINT.txt').write_text(expected + '\n')
        (stage / 'SHA256SUMS').write_bytes(b''.join(
            package_sha(p.read_bytes(), p.name) for p in (archive, click, signature, public)))
        # Rename an entirely verified output tree; no unsigned fallback or overwrite.
        stage.rename(output)
    print(f'Signed release verified: {output} (embedded origin, native debsig and detached ZIP signature).')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    inspect = sub.add_parser('inspect', help='Recognize unsigned or signed project Click layout')
    inspect.add_argument('click', type=pathlib.Path)
    trust = sub.add_parser('prepare-trust', help='Generate isolated public-only policy/keyring tree')
    trust.add_argument('public_key', type=pathlib.Path)
    trust.add_argument('fingerprint')
    trust.add_argument('output', type=pathlib.Path)
    sign = sub.add_parser('sign-release', help='Sign a complete release ZIP on the key owner computer')
    sign.add_argument('unsigned_zip', type=pathlib.Path)
    sign.add_argument('fingerprint')
    sign.add_argument('output', type=pathlib.Path)
    args = parser.parse_args()
    try:
        if args.command == 'inspect':
            print('signed' if tuple(members(args.click.read_bytes())) == SIGNED else 'unsigned')
        elif args.command == 'prepare-trust':
            print(prepare_trust(args.public_key, args.fingerprint, args.output))
        else:
            sign_release(args.unsigned_zip.resolve(), args.fingerprint, args.output.resolve())
    except (ValueError, OSError, subprocess.CalledProcessError, KeyError, zipfile.BadZipFile) as exc:
        parser.exit(1, f'Signing tool: {exc}\n')


if __name__ == '__main__':
    main()
