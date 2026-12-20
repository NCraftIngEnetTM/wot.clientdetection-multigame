import os
import re
try:
    import winreg
except ImportError:
    winreg = None
from wotclientdetection.entities.launcher import Launcher, LauncherStandalone
from wotclientdetection.constants import *


class GameDetection:
    def __init__(self, game, path, launcher_flavour, executable=None):
        self.game = game
        self.path = os.path.normpath(path) if path else path
        self.launcher_flavour = launcher_flavour
        self.executable = executable

    def __repr__(self):
        return (
            f'<GameDetection game={self.game} '
            f'launcherFlavour={self.launcher_flavour} path={self.path}>'
        )

class LauncherManager:

    def __init__(self):
        self.__inititalized = False
        self.__launchers = []
        self.__games = []
        self.initialize()

    @property
    def initialized(self):
        return self.__inititalized

    def initialize(self):
        if self.__inititalized:
            return
        self.enumerate_launchers()
        self.enumerate_games()
        self.__inititalized = True

    def finalize(self):
        if not self.__inititalized:
            return
        self.__launchers.clear()
        self.__games.clear()
        self.__inititalized = False

    def enumerate_launchers(self, force=False):
        if force:
            self.__launchers.clear()
        if len(self.__launchers):
            return
        for metadata in LAUNCHERS_METADATA:
            if metadata.flavour == LauncherFlavour.STANDALONE:
                self.__launchers.append(LauncherStandalone(metadata, ''))
                continue
            path = os.path.normpath(os.path.join(os.path.expandvars('%ProgramData%'), metadata.path))
            if not os.path.isdir(path):
                continue
            pointer_file_path = os.path.normpath(os.path.join(path, metadata.pointer))
            if not os.path.isfile(pointer_file_path):
                continue
            try:
                with open(pointer_file_path, 'r', newline='\n') as pointerFile:
                    real_path = os.path.normpath(pointerFile.read().strip())
            except:
                continue
            executable_path = os.path.normpath(os.path.join(real_path, metadata.executable))
            if not os.path.isfile(executable_path):
                continue
            launcher = Launcher(metadata, real_path)
            self.__launchers.append(launcher)

    def get_launcher(self, flavour=None, realm=None) -> Launcher | LauncherStandalone:
        if not self.__inititalized:
            return None
        if flavour is None:
            flavour = CLIENT_REALM_TO_LAUNCHER_FLAVOUR_MAP.get(realm, LauncherFlavour.UNKNOWN)
        for launcher in self.__launchers:
            if launcher.flavour == flavour:
                return launcher
        return None

    def get_launchers(self) -> list[Launcher | LauncherStandalone]:
        if not self.__inititalized:
            return None
        return self.__launchers

    def remove_launcher(self, flavour):
        if not self.__inititalized:
            return
        launcher = self.get_launcher(flavour)
        if launcher is None:
            return
        self.__launchers.remove(launcher)

    def enumerate_games(self, force=False):
        if force:
            self.__games.clear()
        if len(self.__games):
            return

        seen = set()
        for launcher in self.__launchers:
            if isinstance(launcher, Launcher):
                self.__detect_games_from_wargaming_center(launcher, seen)

        self.__detect_games_from_steam(seen)

    def __register_game(self, game, path, launcher_flavour, executable=None, seen=None):
        if not path or not os.path.isdir(path):
            return
        key = (game, os.path.normcase(os.path.normpath(path)))
        if seen is not None:
            if key in seen:
                return
            seen.add(key)
        executable_path = self.__find_executable(path, executable)
        if executable and executable_path is None:
            return
        detection = GameDetection(game, path, launcher_flavour, executable_path)
        self.__games.append(detection)

    def __find_executable(self, path, executable):
        if executable is None:
            return None
        root = os.path.normpath(path)
        candidates = (
            [executable] if isinstance(executable, str) else executable
        )
        for candidate in candidates:
            direct = os.path.join(root, candidate)
            if os.path.isfile(direct):
                return direct
        for _root, _, files in os.walk(root):
            for candidate in candidates:
                for file in files:
                    if candidate.lower() == file.lower():
                        return os.path.join(_root, file)
        return None

    @staticmethod
    def __infer_game(value):
        value = re.sub(r'[^a-z0-9]+', ' ', str(value).lower()).strip()
        compact = value.replace(' ', '')
        if 'world of warships' in value or compact in ('wows',):
            return Game.WORLD_OF_WARSHIPS
        if 'world of tanks blitz' in value or compact in ('wotb', 'wotblitz'):
            return Game.WORLD_OF_TANKS_BLITZ
        if 'tanks blitz' in value or compact in ('tanksblitz', 'tankiblitz'):
            return Game.TANKS_BLITZ
        if 'world of tanks' in value or compact in ('wot', 'tanki'):
            return Game.WORLD_OF_TANKS
        return Game.UNKNOWN

    def __detect_games_from_wargaming_center(self, launcher, seen):
        preferences_path = os.path.join(launcher.path, 'preferences.xml')
        if os.path.isfile(preferences_path):
            try:
                import xml.etree.ElementTree as ET
                root = ET.parse(preferences_path).getroot()
                elements = list(root.iter())
                for element in elements:
                    game = self.__infer_game(
                        element.tag + ' ' + (element.attrib.get('name', '') or '') +
                        ' ' + (element.text or '')
                    )
                    if game == Game.UNKNOWN:
                        continue
                    path = (element.text or '').strip()
                    if path and os.path.isdir(path):
                        metadata = GAME_METADATA[game]
                        self.__register_game(
                            game,
                            path,
                            launcher.flavour,
                            metadata['executable_names'],
                            seen,
                        )
            except (OSError, ET.ParseError):
                pass

        apps_path = os.path.join(launcher.path, 'apps')
        if not os.path.isdir(apps_path):
            return
        for root, dirs, files in os.walk(apps_path):
            for directory in dirs:
                game = self.__infer_game(directory)
                if game != Game.UNKNOWN:
                    candidate = os.path.join(root, directory)
                    if os.path.isdir(candidate):
                        self.__register_game(
                            game,
                            candidate,
                            launcher.flavour,
                            GAME_METADATA[game]['executable_names'],
                            seen,
                        )
            for file in files:
                if not file.lower().endswith(('.txt', '.dat', '.manifest')):
                    continue
                manifest_path = os.path.join(root, file)
                try:
                    with open(manifest_path, 'r', newline='\n') as manifest:
                        path = manifest.read().strip()
                except OSError:
                    continue
                game = self.__infer_game(file + ' ' + root + ' ' + path)
                if game != Game.UNKNOWN:
                    self.__register_game(
                        game,
                        path,
                        launcher.flavour,
                        GAME_METADATA[game]['executable_names'],
                        seen,
                    )

    def __detect_games_from_steam(self, seen):
        if os.name != 'nt' or winreg is None:
            return

        steam_roots = []
        for access in ('registry',):
            try:
                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r'Software\WOW6432Node\Valve\Steam',
                ) as key:
                    steam_roots.append(
                        winreg.QueryValueEx(key, 'InstallPath')[0]
                    )
            except OSError:
                pass
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r'Software\Valve\Steam',
                ) as key:
                    steam_roots.append(
                        winreg.QueryValueEx(key, 'InstallPath')[0]
                    )
            except OSError:
                pass

        for steam_root in set(steam_roots):
            steam_root = os.path.normpath(steam_root)
            library_roots = [steam_root]
            library_file = os.path.join(steam_root, 'steamapps', 'libraryfolders.vdf')
            if os.path.isfile(library_file):
                try:
                    with open(library_file, 'r', encoding='utf-8') as source:
                        content = source.read()
                    library_roots.extend(
                        os.path.normpath(path.replace('\\\\', '\\'))
                        for path in re.findall(r'"path"\s+"([^"]+)"', content)
                    )
                except OSError:
                    pass

            for library_root in set(library_roots):
                steamapps = os.path.join(library_root, 'steamapps')
                if not os.path.isdir(steamapps):
                    continue
                for file in os.listdir(steamapps):
                    match = re.fullmatch(r'appmanifest_(\d+)\.acf', file, re.I)
                    if not match:
                        continue
                    app_id = match.group(1)
                    manifest_path = os.path.join(steamapps, file)
                    try:
                        with open(manifest_path, 'r', encoding='utf-8') as source:
                            content = source.read()
                    except OSError:
                        continue
                    installdir_match = re.search(
                        r'"installdir"\s+"([^"]+)"',
                        content,
                        re.I,
                    )
                    if not installdir_match:
                        continue
                    installdir = installdir_match.group(1)
                    game_path = os.path.join(
                        library_root,
                        'steamapps',
                        'common',
                        installdir,
                    )
                    for game, metadata in GAME_METADATA.items():
                        if app_id in metadata['steam_app_ids']:
                            self.__register_game(
                                game,
                                game_path,
                                LauncherFlavour.STEAM,
                                metadata['executable_names'],
                                seen,
                            )

    def get_game(self, game):
        if not self.__inititalized:
            return None
        for detected in self.__games:
            if detected.game == game:
                return detected
        return None

    def get_games(self, game=None):
        if not self.__inititalized:
            return None
        if game is None:
            return self.__games
        return [detected for detected in self.__games if detected.game == game]
