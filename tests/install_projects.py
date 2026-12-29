"""Two invented projects for tests/test_install_e2e.py: what the person answers and what an agent would write for each."""

ROOMS = {  # an empty folder; the person writes in Spanish, works alone, and uses Codex and Claude Code
    'folder': 'salas de reuniones', 'name': 'salas', 'reviewed': False, 'files': None, 'carry': (),
    'answers': ('Reservar las salas de un coworking', '40 personas', 'Nada', 'Elige tú', 'Datos personales: solo correos',
                'Yo sola; código privado'),
    'clis': 'codex,claude-code', 'implementers': ('python=api/**', 'typescript=web/**'),
    'features': (('book-a-room', 'Reservar una sala', 'python-implementer'),
                 ('day-view', 'Ver las reservas de un día', 'typescript-implementer')),
    'texts': {
        'PROJECT.md': {
            'title': 'Reserva de salas',
            'What it is': 'Una web para que las cuarenta personas de un coworking reserven sus tres salas. Hoy usan una '
                          'hoja compartida y las reservas se pisan.',
            'Limits': 'Un servidor pequeño en Europa. Solo guarda nombres y correos (RGPD). Nada a lo que conectarse.',
            'Architecture': 'Una API guarda las reservas; una página la llama.\n\n```\nnavegador -> web -> api -> SQLite\n```',
            'Technologies': '- api: Python con FastAPI, rápido de empezar; alternativa: Flask.\n'
                            '- web: TypeScript con React, por su ecosistema; alternativa: Svelte.',
            'First features': '1. Reservar una sala\n2. Ver las reservas de un día\n3. Cancelar una reserva',
            'Agreement': 'Aprobado por Lucía Ferrer el 2026-12-21.'},
        'README.md': {'title': 'Reserva de salas', 'What it does': 'Reserva las salas de reuniones de un coworking.',
                      'How to run it': 'Todavía no hay código.',
                      'Where to read more': '[PROJECT.md](PROJECT.md) y [DESIGN.md](DESIGN.md).'},
        'DESIGN.md': {'Overview': 'Las personas del coworking reservan, ven y cancelan reservas de tres salas.',
                      'Principles': '- Una reserva nunca se pisa con otra.\n- Se guardan los menos datos posibles.',
                      'Architecture': 'Cliente y servidor: `web -> api -> SQLite`.',
                      'Components': '| Parte | Responsable de | Tecnología |\n|---|---|---|\n'
                                    '| api | reservas | Python |\n| web | pantallas | TypeScript |',
                      'Data': 'Reservas y correos, en SQLite, en el servidor.',
                      'Constraints': 'RGPD; un solo servidor pequeño.'},
        'steering/global-conventions.md': 'Código y nombres en inglés; textos de pantalla en español; una prueba por '
                                          'requisito.',
        'steering/implementer-patterns.md': None}}  # none yet: the page says to delete it

SHOP = {  # a repository with code, its own AGENTS.md, CLAUDE.md and Claude Code settings, and a rule that hides specs/
    'folder': 'the shop', 'name': 'the-shop', 'reviewed': True, 'carry': ('.claude/settings.json',),
    'answers': ('Orders for a bakery', 'Two clerks', 'The code in src/', 'Python, as now', 'Nothing special',
                'Two of us; Marta reviews every change; private'),
    'clis': 'claude-code', 'implementers': ('python=src/**,tests/**',),
    'features': (('online-orders', 'Take orders online', 'python-implementer'),),
    'files': {
        'README.md': '# The shop\n\nOrders for a bakery.\n\nTests: `python3 -m unittest discover -s tests`\n',
        'AGENTS.md': '# Agents\n\nUse four spaces. Never push to main.\n',
        'CLAUDE.md': '# Claude\n\nRun the tests before you finish.\n',
        '.claude/settings.json': '{\n  "permissions": {"allow": ["Bash(python3 -m unittest:*)"]}\n}\n',
        '.gitignore': '__pycache__/\n/specs/\n',
        'pyproject.toml': '[project]\nname = "shop"\nversion = "0.1.0"\n',
        'src/shop/__init__.py': 'def price(units, cents):\n    return units * cents\n',
        'tests/test_price.py': 'import sys\nimport unittest\n\nsys.path.insert(0, "src")\nimport shop  # noqa: E402\n\n\n'
                               'class PriceTest(unittest.TestCase):\n    def test_price(self):\n'
                               '        self.assertEqual(shop.price(3, 120), 360)\n',
        'docs/deploy.md': 'Deployed by hand on Fridays.\n'},
    'texts': {
        'PROJECT.md': {
            'title': 'The shop',
            'What it is': 'The till of a bakery: two clerks record orders and prices. It will take orders online too.',
            'Limits': 'Runs on the shop computer; no personal data beyond a name for each order.',
            'Architecture': 'One Python package, `src/shop`, used by the till today and by a small web page next.',
            'Technologies': '- Python 3, already in use; alternative: none worth a rewrite.',
            'First features': '1. Take orders online\n2. Print the orders of the day',
            'Agreement': 'Agreed by Marta Vidal on 2026-12-21.'},
        'DESIGN.md': {'Overview': 'Clerks record orders; prices come from `shop.price`.',
                      'Principles': '- Prices are integers in cents.\n- Every change has a test.',
                      'Architecture': 'One package and its tests.', 'Components': '| Part | Does | Technology |\n'
                      '|---|---|---|\n| src/shop | prices and orders | Python |',
                      'Data': 'Orders in memory today.', 'Constraints': 'The shop computer only.'},
        'steering/global-conventions.md': 'Use four spaces. Never push to main.',
        'steering/implementer-patterns.md': 'Pure functions for prices, such as `price(units, cents)`.'}}
