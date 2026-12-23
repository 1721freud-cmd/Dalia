import re
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / 'installer.iss'


class InstallerSafetyTests(unittest.TestCase):
    def setUp(self):
        self.script = SCRIPT.read_text(encoding='utf-8-sig')

    def test_uninstall_never_recursively_deletes_the_install_root(self):
        self.assertNotRegex(self.script, r"(?is)DelTree\s*\(\s*ExpandConstant\s*\(\s*'\{app\}[\\/]?'\s*\)")
        self.assertNotRegex(self.script, r'(?im)^\s*Type:\s*filesandordirs\s*;\s*Name:\s*"\{app\}[\\/]?"')
        self.assertRegex(self.script, r"RemoveDir\s*\(\s*ExpandConstant\s*\(\s*'\{app\}'\s*\)\s*\)")

    def test_uninstall_keeps_untracked_files_in_install_subdirectories(self):
        section = re.search(r'(?s)\n\[UninstallDelete\](.*?)\n\[', self.script).group(1)
        for directory in ('injection\\overlay', 'injection\\mods'):
            self.assertIn(f'Type: dirifempty; Name: "{{app}}\\{directory}"', section)
        # Only Dalia's runtime, which an update replaces with files the uninstall log never saw
        self.assertEqual(re.findall(r'Type: filesandordirs; Name: "([^"]+)"', section), ['{app}\\_internal'])

    def test_installer_upgrades_replace_legacy_uninstall_actions(self):
        self.assertRegex(self.script, r'(?m)^UninstallLogMode=overwrite$')

    def test_installed_files_and_existing_hook_cleanup_remain_registered(self):
        for entry in ('recursesubdirs createallsubdirs',
                      'injection\\mods', '--uninstall --silent', '_RemoveDaliaAutostartTask();',
                      '_CleanupStartupRegistry();', '_RemoveDaliaPenguIfeo(False);',
                      '_RemoveDaliaPenguIfeo(True);'):
            self.assertIn(entry, self.script)
        self.assertRegex(self.script, r'(?m)^AppId=\{\{7C0E5B1A-3D64-4F0B-9A52-D1A11AF10E01\}\}')

    def test_pengu_cleanup_checks_the_command_and_full_dalia_dll_path(self):
        command = self._routine('_PenguCoreFromCommand')
        self.assertIn("CompareText(Launcher, 'rundll32')", command)
        self.assertIn("CompareText(Launcher, 'rundll32.exe')", command)
        self.assertIn("Trim(Copy(EntryPoint, 2, Length(EntryPoint))) = '#6000'", command)

        ownership = self._routine('_IsDaliaPenguCore')
        self.assertIn(r"CompareText(DllPath, ExpandConstant('{app}\_internal\Pengu Loader\core.dll'))", ownership)
        self.assertIn(r"CompareText(DllPath, _UserDataFolder() + '\Pengu Loader Dalia\core.dll')", ownership)
        self.assertIn(r"RegQueryStringValue(HKLM64, ProfileListKey + '\' + Profiles[I], 'ProfileImagePath'", ownership)
        self.assertIn(r"CompareText(DllPath, AddBackslash(ProfileDir) + 'AppData\Local\Rose\Pengu Loader Dalia\core.dll')", ownership)
        self.assertNotIn('Pos(', ownership)
        self.assertRegex(
            self._routine('_RemoveDaliaPenguStartupValues'),
            r"(?s)DllPath := _PenguCoreFromCommand\(Val\);\s*if \(DllPath <> ''\) and _IsDaliaPenguCore\(DllPath\) then"
            r"\s*RegDeleteValue\(RootKey, SubKey, Names\[I\]\)",
        )

    def test_ifeo_cleanup_deletes_an_owned_or_dead_debugger_value(self):
        body = self._routine('_RemoveDaliaPenguIfeo')
        self.assertRegex(
            body,
            r"(?s)DllPath := _PenguCoreFromCommand\(Debugger\);\s*"
            r"if \(DllPath <> ''\) and\s*"
            r"\(\(not FileExists\(DllPath\)\) or \(\(not OnlyIfMissing\) and _IsDaliaPenguCore\(DllPath\)\)\) then\s*"
            r"RegDeleteValue\(HKLM64, IfeoKey, 'Debugger'\)",
        )
        self.assertNotRegex(self.script, r'(?i)RegDeleteKey\w*\([^,]+,\s*IfeoKey\)')

    def test_autostart_cleanup_checks_what_the_task_runs(self):
        body = self._routine('_RemoveDaliaAutostartTask')
        self.assertIn('if Actions.Count <> 1 then', body)
        self.assertIn('ActionPath := Action.Path;', body)
        self.assertIn('Arguments := Action.Arguments;', body)
        self.assertIn('if not (VarIsNull(Arguments) or VarIsEmpty(Arguments)) then', body)
        self.assertRegex(
            body,
            r"(?s)if \(CompareText\(RemoveQuotes\(Trim\(ActionPath\)\), "
            r"ExpandConstant\('\{app\}\\\{#MyAppExeName\}'\)\) = 0\) and\s*"
            r"\(Trim\(ActionArguments\) = ''\) then\s*Folder.DeleteTask\('\{#MyAppName\}', 0\)",
        )
        self.assertNotIn('/Delete /TN Dalia', self.script)

    def test_update_cleanup_preserves_nonempty_recovery_snapshots(self):
        body = self._routine('_RemoveDaliaUpdateWorkspace')
        self.assertNotRegex(body, r'(?i)\bDelTree\b')
        self.assertIn("(Name <> 'staging') and (Name <> 'previous') and (Name <> 'failed')", body)
        self.assertRegex(
            body,
            r'(?s)if not RemoveDir\(Folders\[I\]\) then\s*begin\s*Log\(.*?\);\s*exit;\s*end;\s*'
            r'for I := 0 to Files.Count - 1 do\s*if not DeleteFile\(Files\[I\]\)',
        )

    def _routine(self, name):
        match = re.search(rf'(?ms)^(?:function|procedure) {name}\(.*?^end;', self.script)
        self.assertIsNotNone(match, name)
        return match.group(0)

    def test_inno_owns_the_apps_entry_and_legacy_cleanup_is_guarded(self):
        self.assertNotRegex(self.script, r'(?i)RegWrite(?:String|DWord)Value\s*\(')
        match = re.search(r'(?s)procedure _CleanupLegacyUninstallEntry\(\);(.*?)(?=\nprocedure |\Z)', self.script)
        self.assertIsNotNone(match, 'legacy duplicate entry needs an ownership-checked migration')
        body = match.group(1)
        for value in ("'InstallLocation'", "'DisplayName'", "'Publisher'"):
            self.assertIn(value, body)
        self.assertRegex(body, r'(?s)if .*?then\s+begin\s+RegDeleteKeyIncludingSubkeys\(HKLM, LegacyUninstallKey\)')
        self.assertIn("ExpandConstant('{app}')", body)
        self.assertEqual(self.script.count('_CleanupLegacyUninstallEntry();'), 3)

    def test_the_uninstaller_no_longer_drives_ltk_manager(self):
        """Dalia no longer applies skins through LTK Manager, so uninstalling
        has nothing of Dalia's to remove from it"""
        self.assertNotIn('--remove-ltk-mods', self.script)
        self.assertNotIn('LTK Manager', self.script)
