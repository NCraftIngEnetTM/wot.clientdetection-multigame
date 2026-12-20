import unittest

from wotclientdetection import Game
from wotclientdetection.constants import GAME_METADATA
from wotclientdetection.manager import LauncherManager


class GameDetectionTests(unittest.TestCase):

    def test_game_metadata_contains_supported_games(self):
        self.assertIn(Game.WORLD_OF_TANKS, GAME_METADATA)
        self.assertIn(Game.WORLD_OF_TANKS_BLITZ, GAME_METADATA)
        self.assertIn(Game.WORLD_OF_WARSHIPS, GAME_METADATA)
        self.assertIn(Game.TANKS_BLITZ, GAME_METADATA)

    def test_infer_game_names(self):
        cases = {
            'World of Warships': Game.WORLD_OF_WARSHIPS,
            'wows': Game.WORLD_OF_WARSHIPS,
            'World of Tanks Blitz': Game.WORLD_OF_TANKS_BLITZ,
            'WOTB': Game.WORLD_OF_TANKS_BLITZ,
            'Tanks Blitz': Game.TANKS_BLITZ,
            'World of Tanks': Game.WORLD_OF_TANKS,
            'unknown game': Game.UNKNOWN,
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(
                    LauncherManager._LauncherManager__infer_game(value),
                    expected,
                )


if __name__ == '__main__':
    unittest.main()
