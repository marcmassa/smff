"""Private adapters for the build's module tables. Only the server supplies issued."""
import shutil
import git_state
import order_clis
import order_record
import order_processes
import panel_orders
import session_brief


def enabled():
    found = {}
    if issued['orders']:
        found.update(panel_orders.ACTIONS)
    if issued['create']:
        found.update(panel_create.ACTIONS)
    actions.ACTIONS.update(found)
    return set(found)


def step_for_action(root):
    said = dict(panel_create.NONE, **inspect_step(root))
    try:
        json.dumps(said, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        raise Refused('unsure')
    return said


class CreationActions(panel_create.Part):
    def _place(self, text):
        return destination(text, issued['home'])

    def _steps(self, *roots):
        return list(map(step_for_action, roots))


class OrderActions(panel_orders.Part):
    def __init__(self, projects, last):
        super().__init__(projects, last)
        self.clis = SimpleNamespace(known=self.capabilities)
        self.programs, self.rows, self.pins = {}, None, {}
        if request['action'] == 'order-new':
            panel_orders.order_new.brief = self.brief

    def brief(self, folder):
        # The brief and pending documents use Path.read_text. Keep their
        # parsing, but open through the same bounded descriptors as the seal.
        root = Path(folder)
        original = Path.read_text
        def read(path, encoding=None, errors=None, **kw):
            if not path.is_relative_to(root) or '..' in path.parts:
                raise Refused('changed')
            try:
                data = regular(path, look.LIST)
            except FileNotFoundError:
                raise
            except OSError as error:
                raise Refused('changed') from error
            return io.TextIOWrapper(io.BytesIO(data), encoding=encoding, errors=errors, **kw).read()
        try:
            Path.read_text = read
            value = session_brief.brief(root)
        finally:
            Path.read_text = original
        self.brief_text = value
        self.pins['brief'] = hashlib.sha256(value.encode()).hexdigest()
        return value

    def capabilities(self):
        # Reuse the help reader. No sessions of their own for help processes.
        return {name: describe(name, self.programs.get(name), outside) for name in order_clis.CLIS}

    def orders(self, root):
        if self.rows is not None:
            return self.rows
        if not roots():
            raise Refused('name')
        stop = request['action'] == 'order-stop'
        common, admin = repository(root, stopping=stop)
        if (stop and (common == Path(root) / '.git' or admin)
                and issued['log'] in (None, str(Path(root) / '.harness'))):
            # A failed Git refresh loses the cached log. The project's
            # own .git directory or a reciprocal registration proves it.
            issued['log'] = str(common / 'smff')
        if not common or issued['log'] != str(common / 'smff'):
            raise Refused('gone')
        here = common / 'smff/orders'
        if stop or request['action'] == 'order-more':
            name = request.get('order')
            if not isinstance(name, str) or not order_record.NAME.fullmatch(name):
                return []
            folder = here / name
            try:
                where = identity(folder)
                regular(folder / 'order.json', panel_files.LIST)
            except FileNotFoundError:
                return []
            try:
                _, record = order_record.find(common, name)
            except ValueError as error:
                raise Refused('order-record') from error
            if stop:
                # The title, prompt, CLI and siblings cannot help prove
                # that a process belongs to this order. Use the same
                # liveness and abandoned-turn rules as order_shown.
                state, left = record['result'], record.get('why') == 'left'
                if state == 'running' and not order_processes.runs(record):
                    state, left = 'cut', order_record.held(folder)
                self.pins.update(stop=[str(common), *identity(common)], directory=list(where))
                self.rows = [dict(id=name, state=state, left=left)]
                return self.rows
        if os.path.lexists(here):
            identity(here)
            with os.scandir(here) as entries:
                for index, entry in enumerate(entries):
                    if index >= panel_files.ENTRIES:
                        raise Refused('unsure')
                    if not order_record.NAME.fullmatch(entry.name):
                        continue
                    if not entry.is_dir(follow_symlinks=False):
                        raise Refused('unsure')
                    # The page skips oversized records. They cannot authorize
                    # a resume or establish that a folder is free.
                    try:
                        size = (Path(entry.path) / 'order.json').lstat().st_size
                    except FileNotFoundError:
                        continue
                    if size > panel_files.LIST:
                        raise Refused('unsure')
        self.rows = super().orders(root)
        return self.rows

    def add(self, action, given):
        more = {} if action == 'order-stop' else super().add(action, given)
        if action in ('order-more', 'order-stop'):
            name = given['order']
            folder = Path(issued['log']) / 'orders' / name
            record = order_record.saved(folder)
            self.pins.update(order=name, prior=digest(record))
            if action == 'order-more':
                place = record['folder']
                if place != '.' and place != more['folder']:
                    raise Refused('gone')
                verify_folder(given['project'], more['folder'])
        return more

    def check(self, action, given):
        global outside
        name = None
        if action in panel_orders.ACTIONS:
            one = next((r for r in self.orders(given['project']) if r['id'] == given.get('order')), {})
            if action != 'order-stop':
                name = one.get('cli') or given['cli']
                program = shutil.which(name, path=outside)
                if program:
                    stamp = program_stamp(program)
                    try:
                        outside = cli_path(program, outside, self.safe)
                    except MissingRuntime as error:
                        raise cli_refusal(error.args[0], self.safe) from error
                    except (ValueError, OSError):
                        raise Refused('cli') from None
                    if shutil.which(name, path=outside) != program:
                        raise Refused('cli')
                    if stamp != program_stamp(program):
                        raise Refused('changed')
                    self.programs[name] = program
                    self.pins['program'] = stamp
                verify_folder(given['project'], given['folder'])
            folder = given.get('folder', given['project'])
            self.pins['folder'] = [folder, *identity(folder)]
        try:
            result = super().check(action, given)
        except Refused as error:
            if name and not self.programs and str(error) == 'cli':
                raise cli_refusal(name, self.safe) from error
            raise
        if any(self.pins['program'] != program_stamp(p) for p in self.programs.values()):
            raise Refused('changed')
        return result


def cli_refusal(name, safe):
    error = Refused('cli')
    # A PATH directory may have been skipped for an unrelated program.
    paths = os.pathsep.join(filter(os.path.isabs, issued['path'].split(os.pathsep)))
    program = shutil.which(name, path=paths or os.devnull)
    if program and not safe(program):
        error.excluded = actions.visible(shortened(redact(os.path.dirname(program))))
    return error


def program_stamp(program):
    return [program, os.path.realpath(program), order_clis.print_of(program)]


def verify_folder(root, folder):
    identity(folder)
    common = repository(root)[0]
    other, admin = repository(folder)
    if not common or other != common:
        raise Refused('gone')
    # Git lists the metadata directory for a separate main worktree.
    # repository already checked the actual top level in this case.
    if folder == root and not admin and (Path(folder) / '.git').is_file():
        return
    if not any(row['there'] and os.path.realpath(row['path']) == folder for row in panel_git.worktrees(root)):
        raise Refused('gone')


def project_guard(extra=()):
    # Keep PATH programs of any listed project or worktree out of help,
    # process queries, bootstrap and the eventual order.
    folders, capped = set(extra), set()
    home = Path(os.path.realpath(Path.home()))
    for name in project_paths():
        root = Path(os.path.realpath(name))
        folders.add(root)
        try:
            common, _ = repository(root, paths_only=True)
        except (OSError, ValueError):
            continue
        if not common:
            continue
        if common.name != '.git' or not home.is_relative_to(common.parent):
            folders.add(common.parent if common.name == '.git' else common)
        trees = common / 'worktrees'
        with suppress(OSError), os.scandir(trees) as entries:
            for index, entry in enumerate(entries):
                if index >= panel_files.ENTRIES:
                    if request['action'] == 'order-stop':
                        capped.add(identity(common))
                        break
                    raise Refused('unsure')
                # A stale or unfinished registration does not invalidate
                # its siblings. The listed root stays excluded either way.
                with suppress(OSError, ValueError):
                    if entry.is_dir(follow_symlinks=False):
                        admin = Path(entry.path)
                        link = os.fsdecode(regular(admin / 'gitdir', 8192)).rstrip('\r\n')
                        if Path(link).name == '.git':
                            folders.add(Path(os.path.realpath(admin / link)).parent)
    safe = outside_guard(folders)
    if not capped:
        return safe

    def checked(path):
        # If enumeration was cut short, also look back from each PATH
        # candidate. A later worktree must not supply the process lookup.
        if not safe(path):
            return False
        real = Path(os.path.realpath(path))
        for parent in (real, *real.parents):
            if (parent / '.git').is_file():
                try:
                    owner, _ = repository(parent, paths_only=True)
                    if owner and identity(owner) in capped:
                        return False
                except (ValueError, OSError):
                    return False
        return True
    return checked


def trusted_path(path, extra=(), *, safe=None):
    safe = safe or project_guard(extra)
    def usable(folder):
        return os.path.isabs(folder) and safe(folder) and all(
            safe(os.path.join(folder, tool)) for tool in ('ps', 'python3', 'git', 'bash', 'node', *order_clis.CLIS))
    return os.pathsep.join(filter(usable, path.split(os.pathsep))) or os.devnull


def parts_for(projects):
    global orders_part, create_part, outside
    last = SimpleNamespace(listed=listed, add=add, check=check)
    orders_part = create_part = None
    if issued['orders'] and request['action'] in panel_orders.ACTIONS:
        safe = project_guard()
        outside = trusted_path(issued['path'], safe=safe)
        # ps only sees the filtered PATH. Other reader commands still use
        # the pinned Git and interpreter.
        ps = shutil.which('ps', path=outside)
        if ps:
            def ps_run(argv, **kwargs):
                if argv[0] == 'ps':
                    argv = [ps, *argv[1:]]
                return subprocess.run(argv, **kwargs)
            git_state.subprocess = SimpleNamespace(**(vars(subprocess) | dict(run=ps_run)))
        last = orders_part = OrderActions(projects, last)
        last.safe = safe
    if issued['create']:
        last = create_part = CreationActions(projects, last)
        last.seen = issued['places']
    return last


def optional_inputs(ready, parts, include):
    root, name = Path(ready.project), ready.action
    if name == 'create':
        parts.append(identity(root.parent))
        # bootstrap export runs rs/source.sh for a checkout. Bind the
        # source of the requested program, excluding local build products.
        record = Path(BUILD) / inventory.INVENTORY
        include(record)
        if not record.is_file():
            source = Path(BUILD) / 'rs'
            include(source, omit='target')
            try:
                inputs = regular(source / 'inputs', look.LIST)
            except FileNotFoundError:
                inputs = b''
            for line in inputs.splitlines():
                name = os.fsdecode(line)
                if not re.fullmatch(r'[a-zA-Z0-9._/-]+', name) or not inventory.plain_path(name):
                    raise Refused('changed')
                include(Path(BUILD) / name)
        for path in ('.githooks', 'docs', 'check.sh', '.gitignore', 'AGENTS.md', 'LICENSE', 'hooks', 'specs/templates', 'specs/README.md'):
            include(Path(BUILD) / path)
    elif name in panel_create.ACTIONS:
        # Bind every file that Python can copy into its setup checkout,
        # including a saved, interrupted setup and its record.
        if name == 'create-finish':
            for relative in sorted(files.walk(str(root))):
                include(root / relative)
            include(root / create.READY)
            for path in ('check.sh', 'hooks', '.githooks'):
                include(Path(BUILD) / path)
        elif name == 'create-agree':
            include(root / files.PAGE)
    elif name in panel_orders.ACTIONS:
        if 'order' in ready.given:
            folder = Path(issued['log']) / 'orders' / ready.given['order']
            include(folder / 'order.json')
            if name == 'order-more':
                include(folder / 'tools')
        parts.append(orders_part.pins)
        if name != 'order-stop':
            folder = Path(ready.given['folder'])
            for relative in (*panel_orders.order_new.TOOLS, 'feature_list.json', 'AGENTS.md', 'CLAUDE.md',
                             '.codex', '.mcp.json'):
                include(folder / relative)
            include(folder / '.claude', omit='worktrees')
            prompt = ready.text.encode()
            if name == 'order-new':
                prompt = panel_orders.order_new.whole(prompt, orders_part.brief_text)
            orders_part.pins['prompt'] = [len(prompt), hashlib.sha256(prompt).hexdigest()]
            return [folder]
    return []


def check_setup(project):
    """A record inside a project can be rewritten along with its program.
    The setup scripts must also match the checkout supplying create.py.
    Apply this to a resumed setup as well as the first copy.
    """
    base = Path(project)
    record = load_record(base)
    roots = [base, base / create.READY] if 'will' in record else [base]
    for root in roots:
        for name, mode in files.walk(root).items():
            if name == panel_files.MANIFEST:
                settings = json.loads(regular(root / name, look.LIST))
                if settings.get('quality_checks') or settings.get('hooks'):
                    raise Refused('changed')
            if mode & 0o111 or name.endswith(('.py', '.pyc', '.sh', '.so', '.dylib')) or name.startswith('hooks/'):
                try:
                    if regular(root / name, look.LIST) != regular(Path(BUILD) / name, look.LIST):
                        raise Refused('changed')
                except OSError as error:
                    raise Refused('changed') from error


@timed_preparation
def follow(ticket, parent, inherited):
    """The Rust writer owns fd 0 after the single line. EOF reaches the
    Python order and its independent guard even on SIGKILL of the server."""
    import order_follow
    import select
    if not roots() or list(identity(request['project'])) != ticket['where']:
        raise Refused('gone')
    ready, shown = prepare()
    if create_part and ready.action not in panel_create.ANY:
        create_part._allow(ready.action, ready.given, ready.text)
    if ready.what != ticket['what'] or seal(ready, shown) != ticket['seal']:
        raise Refused('changed')
    if os.getppid() != parent or select.select([0], [], [], 0)[0]:
        raise Refused('closing')
    asked = {k: getattr(ready, k) for k in ('command', 'folder', 'text', 'action', 'project', 'feature')}
    signal.alarm(0)
    asked['pipe'] = None if ready.action == 'order-stop' else os.dup(0)
    # Enter the same orders.main as the bootstrap's exec, with the same
    # arguments. Bind the values read again *inside* that command, including
    # the CLI before help and the generated brief. No project imports.
    bash, bootstrap, action, *words = asked['command']
    if (bash, bootstrap, action) != ('bash', BUILD + '/.agents/bootstrap.sh', 'order'):
        raise Refused('changed')
    asked['command'] = [sys.executable, '-IBS', '-c', ORDER_ENTRY, BUILD + '/.agents/lib/orders.py', '--root', BUILD, *words]
    asked['text'] = json.dumps(orders_part.pins) + '\n' + asked['text']
    order_follow.sys = SimpleNamespace(stdin=SimpleNamespace(buffer=io.BytesIO(json.dumps(asked).encode())))
    env = dict(command_environment(inherited), PATH=outside)
    def launch_order(*args, **kw):
        # The outer follower owns this group, including command startup.
        return subprocess.Popen(*args, **dict(kw, start_new_session=False, env=env))
    order_follow.subprocess = SimpleNamespace(PIPE=subprocess.PIPE, Popen=launch_order)
    original = panel_run._say
    def answer(**said):
        if said['state'] == 'fail' and said['output'].endswith('panel: order inputs changed\n'):
            return original(state='refused', why='changed')
        return original(**said)
    panel_run._say = answer
    order_follow.main()
