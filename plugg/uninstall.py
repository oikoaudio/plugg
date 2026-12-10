"""Remove a registered product in its existing environment, through its vendor.

MSI product codes let Plugg supply the confirmation UI. Other uninstallers
keep their registered arguments and their own UI unless the vendor registered
a quiet command. No commands are interpreted by a shell.
"""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import time

from . import core, licensing, vendors

GUID = r'\{[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\}'


def windows_arguments(command):
    """Split Windows quoting, preserving backslashes in paths and arguments."""
    args, word, quoted, started = [], [], False, False
    i = 0
    while i < len(command):
        char = command[i]
        if char in ' \t' and not quoted:
            if started:
                args.append(''.join(word))
                word, started = [], False
            i += 1
            continue
        started = True
        if char == '\\':
            end = i
            while end < len(command) and command[end] == '\\':
                end += 1
            count = end - i
            if end < len(command) and command[end] == '"':
                word.extend('\\' * (count // 2))
                if count % 2:
                    word.append('"')
                    i = end + 1
                    continue
            else:
                word.extend('\\' * count)
                i = end
                continue
            i = end
            char = command[i]
        if char == '"':
            quoted = not quoted
        else:
            word.append(char)
        i += 1
    if quoted:
        raise ValueError('Unclosed quote in the registered uninstaller')
    if started:
        args.append(''.join(word))
    return args


def command_for(directory, entry):
    """Return (argv, quiet), or None for entries this action cannot safely run."""
    key = entry['key']
    raw = entry.get('uninstallstring', '')
    # A GUID-shaped key alone is not evidence of an MSI product.
    msi = entry.get('windowsinstaller') == 'dword:00000001' or bool(re.fullmatch(
        r'(?i)"?(?:C:\\windows\\system32\\)?msiexec(?:\.exe)?"?\s+/[ix]\s*"?'
        + re.escape(key) + r'"?', raw.strip()))
    if re.fullmatch(GUID, key) and msi:
        return ['msiexec', '/x', key, '/qn', '/norestart'], True
    for field in ('quietuninstallstring', 'uninstallstring'):
        try:
            args = windows_arguments(entry.get(field, ''))
        except ValueError:
            continue
        if not args or not re.match(r'(?i)^c:[\\/]', args[0]):
            continue
        drive = (Path(directory) / 'prefix/drive_c').resolve()
        program = (drive / args[0][3:].replace('\\', '/')).resolve()
        # Only a concrete executable inside this prefix. Refuse shell commands,
        # external drive mappings, traversal and shared Windows infrastructure.
        if (not program.is_relative_to(drive) or program.suffix.lower() != '.exe'
                or program.relative_to(drive).parts[0].casefold() == 'windows'
                or not program.is_file()):
            continue
        return [str(program), *args[1:]], field == 'quietuninstallstring'
    return None


def products(directory):
    """Installed packages, including hidden-from-DAW and unactivated products."""
    result = []
    for entry in vendors.uninstall_entries(directory):
        name = entry.get('displayname', '').strip()
        publisher = entry.get('publisher', '').strip()
        if (not name or entry.get('systemcomponent') == 'dword:00000001'
                or entry.get('noremove') == 'dword:00000001' or entry.get('parentkeyname')):
            continue
        # These support all products in the environment; they are not plug-ins.
        if re.search(r'(?i)\b(pace|ilok|microsoft|wine|vulkan|directx)\b', name + ' ' + publisher):
            continue
        command = command_for(directory, entry)
        if command is None:
            continue
        args, quiet = command
        identity = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()[:24]
        result.append({'id': identity, 'key': entry['key'], 'hive': entry['hive'],
                       'name': name, 'publisher': publisher,
                       'version': entry.get('displayversion', ''), 'command': args, 'quiet': quiet})
    return sorted(result, key=lambda item: (item['name'].casefold(), item['id']))


def environment(store, identity):
    directory = store.root / 'environments' / identity
    if (not identity or Path(identity).name != identity or identity in ('.', '..')
            or directory.is_symlink() or not (directory / 'prefix').is_dir()
            or not (directory / 'launch-full-proton').is_file()):
        raise core.HostError('Choose an installed environment in this library.')
    jobs = [job for job in store.jobs() if job['env_id'] == identity]
    if not jobs:
        raise core.HostError('This environment has no installation record.')
    return directory, jobs


def remove(store, env_id, product_id):
    directory, jobs = environment(store, env_id)
    licensing.guard(directory, 'uninstall_product')
    with ExitStack() as locks:
        locks.enter_context(core.lock(directory / 'helper.lock', blocking=False))
        for job in sorted(jobs, key=lambda item: item['id']):
            locks.enter_context(core.lock(store.root / 'jobs' / job['id'] / 'job.lock', blocking=False))
        if any(job['status'] not in core.TERMINAL for job in jobs):
            raise core.HostError('Wait for this environment’s installation to finish first.')
        if vendors.applications(directory / 'prefix'):
            raise core.HostError('Close this environment’s plug-ins, DAW and vendor windows before uninstalling.')
        # Re-read under the locks. A stale dialog must not run a changed command.
        product = next((item for item in products(directory) if item['id'] == product_id), None)
        if product is None:
            raise core.HostError('This product’s installation record changed. Reopen Uninstall plug-ins and try again.')

        def report(status, message):
            core.atomic_json(directory / 'helper-state.json', {
                'status': status, 'message': message, 'pid': os.getpid(), 'updated': time.time()})

        name = product['name']
        log = directory / 'uninstall.log'
        command = list(product['command'])
        if command[0] == 'msiexec':
            command += ['/l*v', 'Z:' + str(directory / 'uninstall-msi.log').replace('/', '\\')]
        try:
            report('running', 'Uninstalling ' + name + '…' if product['quiet'] else
                   'Waiting for you in the uninstaller for ' + name + '…')
            code = core.run_process([directory / 'launch-full-proton', *command],
                                    os.environ.copy(), log, timeout=600 if product['quiet'] else 7200, cwd=directory)
            # Some EXE uninstallers hand off to a child and exit immediately.
            deadline, quiet_since = time.monotonic() + 600, None
            while time.monotonic() < deadline:
                if vendors.applications(directory / 'prefix'):
                    quiet_since = None
                elif quiet_since is None:
                    quiet_since = time.monotonic()
                elif time.monotonic() - quiet_since >= 3:
                    break
                time.sleep(0.5)
            else:
                raise core.HostError('The uninstaller is still open. Close it before refreshing the library.')
            # Removal needs no activation probes, including for other trials.
            removed = vendors.retire_uninstalled(store, jobs[0]['id'])
            registry = directory / 'prefix' / product['hive']
            if not registry.is_file() or registry.stat().st_size > licensing.MAX_REGISTRY_BYTES:
                raise core.HostError('Could not verify the installation record after uninstalling ' + name + '.')
            remaining = any((item['key'], item['hive']) == (product['key'], product['hive'])
                            for item in vendors.uninstall_entries(directory))
            # Unix process statuses truncate Windows' exit codes. Do not treat
            # a zero exit as removal: require the registration to disappear too.
            if code not in (0, 3010, 3010 % 256) or remaining:
                raise core.HostError('Uninstallation was cancelled or did not finish for ' + name
                                     + '. See ' + str(log))
            report('ready', name + ' was uninstalled.')
            return {'name': name, 'removed': removed}
        except KeyboardInterrupt:
            message = 'Stopped uninstalling ' + name + '. Removal may be incomplete; check the product before retrying.'
            report('needs_attention', message)
            raise core.HostError(message) from None
        except Exception as exc:
            message = str(exc) + '\nUninstaller log: ' + str(log)
            report('needs_attention', message)
            raise core.HostError(message) from exc
