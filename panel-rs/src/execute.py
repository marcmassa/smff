
# Continuation of act.py. Only the server can supply a ticket.
from contextlib import suppress, contextmanager
import fcntl
import math
import signal
import subprocess
import tempfile


def reader_git(*args, **options):
    # The outer reader owns the process group. Stopping a preview must
    # reach Git even if its own timer dies with the interpreter.
    return subprocess.Popen(*args, **dict(options, start_new_session=False))


def stop_git(process):
    with suppress(ProcessLookupError):
        process.kill()


panel_git.subprocess = SimpleNamespace(Popen=reader_git, PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL)
panel_git.kill = stop_git


def private(path):
    """Make missing directories without following a redirected component."""
    if not path.is_absolute() or '..' in path.parts:
        raise Refused('changed')
    fd = directory((), TRAVERSE)
    try:
        for name in path.parts[1:]:
            try:
                child = os.open(name, TRAVERSE | FLAGS | os.O_DIRECTORY, dir_fd=fd)
            except FileNotFoundError:
                with suppress(FileExistsError):
                    os.mkdir(name, 0o700, dir_fd=fd)
                child = os.open(name, TRAVERSE | FLAGS | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        if os.fstat(fd).st_uid != os.getuid():
            raise Refused('turn')
        return fd
    except BaseException:
        os.close(fd)
        raise


class DamagedTurn(Refused):
    def __init__(self, path):
        super().__init__('damaged')
        self.path = actions.visible(str(path))


def history(handle, path):
    # Never reset the replay barrier on a torn or malformed record.
    if not os.fstat(handle).st_size:
        return
    try:
        prior = json.loads(os.pread(handle, panel_run.LARGEST, 0).decode())
        ended, running = prior['ended'], prior['running']
        valid = (isinstance(ended, dict)
                 and all(type(t) in (int, float) and math.isfinite(t) for t in ended.values())
                 and (running is None or isinstance(running.get('what'), str)))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError) as error:
        raise DamagedTurn(path) from error
    if not valid:
        raise DamagedTurn(path)


def take(ticket):
    """panel_run.take, also rejecting parent links and special files."""
    handle = None
    try:
        where = ticket['where']
        if where and list(identity(request['project'])) != where:
            raise Refused('gone')
        base = config_file().parent
        fd = private(base / 'turns')
        try:
            name = '{}-{}'.format(*(where or identity(base)))
            handle = os.open(name, os.O_CREAT | os.O_RDWR | FLAGS, 0o600, dir_fd=fd)
        finally:
            os.close(fd)
        item = os.fstat(handle)
        if (not stat.S_ISREG(item.st_mode) or item.st_nlink != 1 or item.st_uid != os.getuid()
                or item.st_size > panel_run.LARGEST or item.st_mode & 0o077):
            raise Refused('turn')
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        history(handle, base / 'turns' / name)
        ended = panel_run._settle(handle)
        if ended.get(ticket['what'], 0) >= ticket['made']:
            raise Refused('done')
        return handle, ended
    except Exception as error:
        if handle is not None:
            os.close(handle)
        if isinstance(error, Refused):
            raise
        raise Refused('busy' if isinstance(error, BlockingIOError) else 'turn') from error


def output_file(log):
    if not log:
        return panel_run._output()
    path = Path(log)
    if path.name != 'repeat.log':
        raise Refused('changed')
    fd = private(path.parent)
    try:
        with suppress(FileNotFoundError):
            os.unlink(path.name, dir_fd=fd)
        output = os.open(path.name, os.O_RDWR | os.O_CREAT | os.O_EXCL | FLAGS, 0o600, dir_fd=fd)
        writer = os.open(path.name, os.O_WRONLY | os.O_APPEND | FLAGS, dir_fd=fd)
        if not os.path.samestat(os.fstat(output), os.fstat(writer)):
            raise Refused('changed')
        return output, writer
    finally:
        os.close(fd)


def supervise(process, output, seconds, grace):
    try:
        return panel_run._follow(process, output, dict(seconds=seconds, grace=grace, most=actions.MOST, kept=actions.OUTPUT))
    finally:
        # Even a successful leader can leave a writer or a grandchild.
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)


def command_environment(inherited):
    # Use the exact policy of the build checkout without exposing PATH,
    # startup scripts or Git configuration to any reader.
    original = actions.os
    try:
        actions.os = SimpleNamespace(environ=inherited)
        return actions.environment()
    finally:
        actions.os = original


@contextmanager
def input_stream(ready):
    if ready.action != 'create':
        with tempfile.TemporaryFile() as text:
            text.write(ready.text.encode())
            text.seek(0)
            yield text
        return
    # Never block the supervisor on a full pipe before its timer starts.
    read, write = os.pipe()
    def feed():
        with suppress(BrokenPipeError), os.fdopen(write, 'wb') as stream:
            stream.write(ready.text.encode())
    with os.fdopen(read, 'rb') as text:
        threading.Thread(target=feed, daemon=True).start()
        yield text


def launch(turn, ended, ready, running, parent, inherited):
    with input_stream(ready) as text:
        if os.getppid() != parent:
            raise Refused('closing')
        log = ready.given.get('log')
        try:
            output, writer = output_file(log)
        except (OSError, Refused) as error:
            raise Refused('log' if log else 'system') from error
        began = time.monotonic()
        try:
            panel_run._write(turn, running, ended)
        except OSError as error:
            raise Refused('system') from error
        try:
            process = subprocess.Popen(ready.command, cwd=ready.folder, env=command_environment(inherited),
                                       stdin=text, stdout=writer, stderr=subprocess.STDOUT, start_new_session=True,
                                       pass_fds=() if log else (turn,))
        except OSError as error:
            os.write(writer, str(error).encode('utf-8', 'replace'))
            code, late = None, False
        else:
            running['pid'] = process.pid
            with suppress(OSError):
                panel_run._write(turn, running, ended)
            if log:
                # panel_run.main reports startup. The verification owns the
                # log and continues in its own session without the turn.
                late = False
                try:
                    code = process.wait(panel_run.BEGINS)
                except subprocess.TimeoutExpired:
                    code = 0
            else:
                late = supervise(process, output, ready.minutes * 60, actions.GRACE)
                code = process.returncode
        os.close(writer)
        seconds = round(time.monotonic() - began, 1)
        data, cut = panel_run._tail(output, actions.OUTPUT)
        os.close(output)
        state = 'pass' if code == 0 else 'limit' if late else 'fail'
        why = actions.ACTIONS[ready.action].whys.get(code) if state == 'fail' else None
        return dict(state=state, why=why, since=running['since'], seconds=seconds, pid=running['pid'], open=running['open'],
                    output=actions.visible((panel_run.CUT if cut else '') + data.decode('utf-8', 'replace'), True))


@timed_preparation
def execute(ticket, parent, inherited):
    signal.signal(signal.SIGINT, lambda *_: None)
    # workflow_cli and reports reject these inside an order. Do not rely
    # on the workflow_cli version installed by a particular project.
    if os.environ.get('SMFF_ORDER') and request['action'] in ('approve', 'answer', 'create-agree'):
        raise Refused('order')

    if request['action'] not in ('add', 'create') and not roots():
        raise Refused('gone')
    turn, ended = take(ticket)
    try:
        ready, shown = prepare()
        if ready.action in panel_create.ACTIONS:
            # create._path only runs after the shell and Python have started.
            inherited['PATH'] = trusted_path(inherited.get('PATH', ''), [Path(ready.project)])
        if ready.action == 'create-finish':
            check_setup(ready.project)
        if ready.what != ticket['what'] or seal(ready, shown) != ticket['seal']:
            raise Refused('changed')
        running = dict(id=ticket['code'], action=ready.action, project=ready.project, feature=ready.feature, state='running',
                       why=None, since=int(time.time()), seconds=None, pid=None, open=shown['open'], what=ready.what)
        signal.alarm(0)
        try:
            said = launch(turn, ended, ready, running, parent, inherited)
            ended[ready.what] = time.time()
            panel_run._write(turn, None, ended)
        except OSError:
            return dict(state='lost')
    finally:
        # A child in another session can still share this open file description.
        try:
            fcntl.flock(turn, fcntl.LOCK_UN)
        finally:
            os.close(turn)
    if actions.ACTIONS[ready.action].logged:
        panel_run._record(running, 'pass' if said['state'] == 'pass' else 'fail', said['seconds'])
    decisions.ended(ready.action, ready.given, said)
    if render := decisions.updates.rendered.get(ready.project):
        said['rendered'] = render[1]
    return said


def main():
    global issued, request
    data = json.loads(sys.stdin.buffer.readline())
    request, issued = data['request'], data['issued']
    if data['ticket']:
        # Both panel_run and order_follow record the event in this interpreter.
        os.environ['HARNESS_AGENT'] = 'panel'
        try:
            if request['action'] in panel_orders.ACTIONS:
                return follow(data['ticket'], data['parent'], data['environment'])
            return execute(data['ticket'], data['parent'], data['environment'])
        except DamagedTurn as error:
            return dict(state='refused', why=str(error), output=error.path)
        except Refused as error:
            if hasattr(error, 'excluded'):
                return dict(state='refused', why='cli', output='PATH — ' + error.excluded)
            return dict(state='refused', why=str(error))
        except (ValueError, OSError):
            return dict(state='refused', why='system')
    try:
        return confirm()
    except Refused as error:
        if hasattr(error, 'excluded'):
            return dict(status=409, why='cli', excluded=error.excluded)
        return dict(status=409, why=str(error))
    except ValueError as error:
        return dict(status=400, why=str(error))
    except Exception:
        return dict(status=409, why='system')


with suppress(BrokenPipeError):
    reply = main()
    if reply is not None:
        print(json.dumps(reply), flush=True)
