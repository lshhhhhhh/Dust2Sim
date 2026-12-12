from pathlib import Path
import unittest
from unittest.mock import patch

import runner


class StrictLineupTests(unittest.TestCase):
    def test_worker_can_load_player_after_changing_directory(self):
        paths = [Path("team") / f"seat {i}.py" for i in range(10)]
        with patch.object(runner, "run_match", return_value=({"bots": []}, None)) as referee:
            runner.match(paths, 42, None, strict=True, record=False)
        _, commands, names, *_ = referee.call_args.args
        self.assertEqual([Path(cmd[-1]) for cmd in commands], [p.resolve() for p in paths])
        self.assertEqual(names, [p.name for p in paths])
