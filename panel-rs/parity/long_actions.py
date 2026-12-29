"""Optional wall-clock regression. Run separately because it takes over two minutes."""
import json
import os
from pathlib import Path
import signal
import unittest

from act import fake_tip, write
import optional_actions
import order_record
from queue_checks import wait_for


class LongActions(optional_actions.Optional):
    def test_repeat_and_order_outlive_two_minutes(self):
        tip = fake_tip(self.root)
        place = Path(self.pipe.get('/tip', self.project)['words']['verify']).parent
        write(place / 'verified.json', {tip: dict(result='pass')})
        write(self.tool, 'echo $$ > "$HOME/check.pid"\n/bin/sleep 150\necho "check finished"\n')
        check = self.home / 'check.pid'
        detached = self.home / 'detached.pid'
        # This child is outside the fake process table and CLI group. Its
        # inherited descriptor must not keep the order turn after success.
        write(self.does, """begun()
time.sleep(125)
if not os.fork():
    os.setsid()
    with open(os.path.join(ran, 'detached.pid'), 'w') as stream:
        print(os.getpid(), file=stream)
    time.sleep(45)
    os._exit(0)
say()
""")
        try:
            self.send(dict(project=self.project, action='verify-again', commit=tip))
            os.kill(int(check.read_text()), 0)
            row = self.send(self.order | dict(minutes='4'))
            name = row['result']['id']
            lock = order_record.turn(self.mine, self.root)
            self.assertEqual(order_record.holder(lock)[0], name)
            wait_for(lambda: not order_record.holder(lock)[0], 150)
            self.assertEqual(json.loads((self.mine / name / 'order.json').read_text())['result'], 'pass')
            wait_for(detached.exists)
            os.kill(int(detached.read_text()), 0)
            wait_for(lambda: 'check finished' in (place / 'repeat.log').read_text(), 45)
        finally:
            for path in (detached, check):
                if path.exists():
                    try:
                        os.killpg(int(path.read_text()), signal.SIGKILL)
                    except ProcessLookupError:
                        pass


if __name__ == '__main__':
    unittest.main()
