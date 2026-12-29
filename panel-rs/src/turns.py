"""Read locks without settling them. A peer can publish only a summary."""
import fcntl
import panel_run


def current(folder, name):
    metadata = os.stat(name, dir_fd=folder, follow_symlinks=False)
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
        raise ValueError('not a turn')
    handle = os.open(name, FLAGS | os.O_RDONLY, dir_fd=folder)
    try:
        if not os.path.samestat(metadata, os.fstat(handle)):
            raise ValueError('turn changed')
        # Only the next writer settles an unlocked stale record.
        if metadata.st_size > panel_run.LARGEST:
            raise ValueError('large turn')
        raw = os.pread(handle, panel_run.LARGEST + 1, 0)
        if len(raw) > panel_run.LARGEST:
            raise ValueError('large turn')
        try:
            record = json.loads(raw.decode())
            if not isinstance(record.get('ended'), dict):
                raise ValueError('invalid turn')
            if 'running' not in record:
                raise ValueError('incomplete turn')
            running = record['running']
            if running is None:
                return None
        except (AttributeError, ValueError, RecursionError):
            running = None
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if not isinstance(running, dict) or not isinstance(running.get('id'), str):
                raise ValueError('incomplete turn')
            return running
    finally:
        os.close(handle)


def summary(row):
    # No output, command, input or internal fingerprint is public here.
    keys = ('id', 'action', 'project', 'feature', 'state', 'why', 'since', 'seconds', 'pid', 'open', 'recorded')
    found = {k: v for k, v in row.items() if k in keys}
    if any(isinstance(v, (list, dict)) for k, v in found.items() if k != 'open'):
        raise ValueError('invalid summary')
    blockers = found.get('open')
    if blockers is not None:
        if not isinstance(blockers, list):
            raise ValueError('invalid blockers')
        for one in blockers:
            if not isinstance(one, dict) or set(one) - {'what', 'who', 'since', 'why'} or any(
                    isinstance(v, (list, dict)) for v in one.values()):
                raise ValueError('invalid blocker')
    return found


def peers():
    base = Path(panel_run._turns())
    # smff can be a shared configuration link. No redirect from turns down.
    parts = Path(os.path.realpath(base.parent)).parts[1:] + (base.name,)
    try:
        fd = directory(parts, os.O_RDONLY)
    except FileNotFoundError:
        return
    failed = False
    try:
        with os.scandir(fd) as listing:
            for index, entry in enumerate(listing):
                if index == panel_files.ENTRIES:
                    failed = True
                    break
                try:
                    row = current(fd, entry.name)
                    if row:
                        print(json.dumps(summary(row), allow_nan=False), flush=True)
                except FileNotFoundError:
                    pass  # a peer removed its file
                except (ValueError, TypeError, RecursionError, OSError, AttributeError):
                    failed = True
    finally:
        os.close(fd)
    if failed:
        raise ValueError('incomplete')


try:
    peers()
except (OSError, ValueError):
    print('null', flush=True)
else:
    print('{}', flush=True)
