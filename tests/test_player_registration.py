"""Cross-platform checks of Windows install and shell launch contract."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class PlayerRegistration(unittest.TestCase):
    def test_every_native_playable_extension_is_registered_without_claiming_default(self):
        player = (ROOT / "browser" / "MediaPlayerWindow.cs").read_text(encoding="utf-8")
        setup = (ROOT / "installer" / "kasa_sr.iss").read_text(encoding="utf-8")
        declaration = player.split("string[] Playable =", 1)[1].split(";", 1)[0]
        extensions = re.findall(r'"(\.[a-z0-9]+)"', declaration)
        self.assertGreaterEqual(len(extensions), 10)
        for extension in extensions:
            with self.subTest(extension=extension):
                self.assertIn(f'\\{extension}\\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue', setup)
                self.assertIn(f'\\SupportedTypes"; ValueType: string; ValueName: "{extension}"', setup)
                self.assertIn(f'\\FileAssociations"; ValueType: string; ValueName: "{extension}"; ValueData: "TechVisionGh.KasaPlayer.Media"', setup)
                self.assertNotIn(f'\\Classes\\{extension}"; ValueType:', setup)
        self.assertNotIn('\\UserChoice"', setup)
        self.assertIn('ChangesAssociations=yes', setup)
        self.assertIn('ValueData: """{app}\\Browser\\KasaPlayer.exe"" ""%1"""', setup)
        self.assertNotIn('Root: HKLM; Subkey: "Software\\Classes\\Applications\\KasaPlayer.exe"', setup)

    def test_distinct_executable_is_installed_and_launches_player(self):
        build = (ROOT / "scripts" / "build_windows.ps1").read_text(encoding="utf-8")
        program = (ROOT / "browser" / "Program.cs").read_text(encoding="utf-8")
        self.assertIn('KasaBrowser.exe" -Destination "dist/KasaScreenReader/Browser/KasaPlayer.exe"', build)
        self.assertIn('KasaBrowser.exe.config" -Destination "dist/KasaScreenReader/Browser/KasaPlayer.exe.config"', build)
        self.assertIn('IsPlayerExecutable(Application.ExecutablePath)', program)
        self.assertIn('Application.Run(new PlayerHost(PlayerFiles(args)))', program)
        self.assertIn('args.FirstOrDefault() == "--player"', program)


if __name__ == "__main__":
    unittest.main()
