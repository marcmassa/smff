"""Only the questions about a destination. Loaded after look.py."""
import fcntl
from types import SimpleNamespace
import create_files as files


class Uncertain(ValueError):
    pass


def abandoned(holder):
    # Reopen the resolved holder. Lock only real directories, relative to
    # that descriptor, even if an ancestor or the entry has been replaced.
    parent = directory(Path(holder).parts[1:], os.O_RDONLY)
    try:
        found = []
        with os.scandir(parent) as entries:
            for entry in entries:
                if not entry.name.startswith(files.NEW):
                    continue
                try:
                    info = os.stat(entry.name, dir_fd=parent, follow_symlinks=False)
                    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
                        continue
                    child = os.open(entry.name, os.O_DIRECTORY | os.O_RDONLY | FLAGS, dir_fd=parent)
                    try:
                        if not os.path.samestat(info, os.fstat(child)):
                            raise OSError('folder changed')
                        try:
                            fcntl.flock(child, fcntl.LOCK_SH | fcntl.LOCK_NB)
                        except BlockingIOError:
                            continue
                    finally:
                        os.close(child)
                except FileNotFoundError:
                    continue
                except OSError as error:
                    name = redact(look.visible(os.path.join(holder, entry.name)))
                    raise Uncertain(f'Could not check the unfinished creation in {name}') from error
                if len(found) == panel_files.ENTRIES:
                    raise Uncertain('Too many unfinished creation folders to check')
                found.append(os.path.join(holder, entry.name))
        return sorted(found)
    finally:
        os.close(parent)


def exists(name):
    # A linked destination is occupied even if a different project at
    # the far end was begun with create. Never check its record there.
    if name.endswith('/' + files.RECORD):
        try:
            parent = directory(Path(name).parts[1:-1], TRAVERSE)
        except (FileNotFoundError, NotADirectoryError):
            return False
        except OSError as error:
            if error.errno in (errno.ELOOP, errno.EMLINK):
                return False
            raise
        try:
            return stat.S_ISREG(os.stat('create.json', dir_fd=parent, follow_symlinks=False).st_mode)
        except FileNotFoundError:
            return False
        finally:
            os.close(parent)
    try:
        os.lstat(name)
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False


class Destination:
    # place() only needs to know whether a directory has any entry.
    path, sep = SimpleNamespace(**vars(os.path)), os.sep
    path.lexists = exists
    access, fsencode, stat = os.access, os.fsencode, os.stat
    R_OK, W_OK, X_OK = os.R_OK, os.W_OK, os.X_OK

    @staticmethod
    def listdir(folder):
        fd = directory(Path(folder).parts[1:], os.O_RDONLY)
        try:
            with os.scandir(fd) as entries:
                return next(entries, None)
        finally:
            os.close(fd)


# Only the source/installation distinction comes from the selected
# catalogue. The imported modules always belong to the build.
def destination(text, home):
    original = look.HERE, files.os, files._left, os.environ['PATH']
    if home:
        look.HERE = Path(home)
    files.os = Destination
    files._left = abandoned
    os.environ['PATH'] = '/bin:/usr/bin'
    try:
        return files.asked(text)
    except Uncertain as error:
        return dict(folder=None, why=str(error), warn=None, left=[])
    except (OSError, ValueError):
        return dict(folder=None, why='system', warn=None, left=[])
    finally:
        look.HERE, files.os, files._left, os.environ['PATH'] = original


if len(sys.argv) > 3:
    print(json.dumps(destination(json.loads(sys.argv[2]), sys.argv[3])), flush=True)
