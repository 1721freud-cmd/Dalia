# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for Dalia
Builds a standalone executable with Windows UI API support
"""

import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules
from pathlib import Path

block_cipher = None

# The license ships with every copy (MIT)
LICENSE_DATA = [('LICENSE', '.')]

# Collect all data files for packages that need them
datas = list(LICENSE_DATA)
datas += [('vendor/PenguLoader-1.1.6/LICENSE', 'Pengu Loader')]

# Assets folder - verify and add entire directory
import os
if Path('assets').exists() and Path('assets').is_dir():
    asset_files = os.listdir('assets')
    if asset_files:
        # Add entire assets folder (preserves directory structure)
        datas += [('assets', 'assets')]
        print(f"[OK] Assets directory found with {len(asset_files)} files: {', '.join(asset_files)}")
    else:
        print("[WARNING] Assets directory is empty")
else:
    print("[WARNING] Assets directory not found")

# Icons have been moved to assets folder, no separate icons directory needed

# The tray collector ships within assets, using the same frozen path resolver.
if not Path('assets/diagnostics/Diagnose-Dalia.ps1').is_file():
    raise RuntimeError("Startup diagnostic collector is missing from assets/diagnostics.")

import os

# Base list for PyInstaller binaries (no bundled injection tools are needed).
binaries = []

# The Global.wad.client slots custom mods may borrow (scripts/build_host_slots.py)
if not Path('injection/wadalign/host_slots.json').is_file():
    raise RuntimeError("injection/wadalign/host_slots.json is missing: run scripts/build_host_slots.py.")
datas += [('injection/wadalign/host_slots.json', 'injection/wadalign')]

# Add mods_map.json
if Path('injection/mods_map.json').exists():
    datas += [('injection/mods_map.json', 'injection')]
else:
    print("[WARNING] injection/mods_map.json not found")

# Collect Pillow data files (fonts, etc.) to prevent version mismatch issues
try:
    pillow_datas = collect_data_files('PIL')
    if pillow_datas:
        datas += pillow_datas
        print(f"[OK] Collected {len(pillow_datas)} Pillow data files")
except Exception as e:
    print(f"[WARNING] Could not collect Pillow data files: {e}")

# Include the source-built Pengu Loader runtime used for Dalia activation/deactivation
# Runtime-generated files (logs, per-user state) must be excluded so they don't
# leak local test data into the shipped installer.
pengu_loader_dir = Path('Pengu Loader')
PENGU_LOADER_EXCLUDED_ROOT_NAMES = {
    'config',
    'datastore',
}

def _pengu_path_excluded(rel_path: Path) -> bool:
    name = rel_path.name.lower()

    if rel_path.parts and rel_path.parts[0].lower() in PENGU_LOADER_EXCLUDED_ROOT_NAMES:
        return True

    return name.endswith('.log') or name.endswith('.log.old')

if pengu_loader_dir.exists() and pengu_loader_dir.is_dir():
    if not (pengu_loader_dir / 'Pengu Loader.exe').exists():
        raise RuntimeError("Source-built Pengu Loader.exe is missing. Run scripts/build_pyinstaller.py first.")

    bundled_count = 0
    skipped = []
    for src in pengu_loader_dir.rglob('*'):
        if not src.is_file():
            continue
        rel = src.relative_to(pengu_loader_dir)
        if _pengu_path_excluded(rel):
            skipped.append(str(rel))
            continue
        dest_dir = (Path('Pengu Loader') / rel).parent
        datas += [(str(src), str(dest_dir))]
        bundled_count += 1
    print(f"[OK] Pengu Loader directory bundled ({bundled_count} files)")
    if skipped:
        print(f"[INFO] Skipped runtime/local files: {', '.join(skipped)}")
else:
    print("[WARNING] Pengu Loader directory not found – Pengu features will be disabled")

# Hidden imports - modules PyInstaller might not detect
hiddenimports = [
    # Main package modules
    'main',
    'main.setup',
    'main.setup.console',
    'main.setup.arguments',
    'main.setup.initialization',
    'main.core',
    'main.core.state',
    'main.core.lockfile',
    'main.core.signals',
    'main.core.initialization',
    'main.core.threads',
    'main.core.lcu_handler',
    'main.core.cleanup',
    'main.runtime',
    'main.runtime.loop',
    # Core app modules
    'injection',
    'injection.classic',
    'injection.core',
    'injection.core.backend',
    'injection.core.injector',
    'injection.core.manager',
    'injection.game',
    'injection.game.game_monitor',
    'injection.game.game_detector',
    'injection.config',
    'injection.config.config_manager',
    'injection.config.threshold_manager',
    'injection.mods',
    'injection.mods.mod_manager',
    'injection.mods.zip_resolver',
    'injection.wadalign',
    'injection.wadalign.bintree',
    'injection.wadalign.build',
    'injection.wadalign.gamedata',
    'injection.wadalign.mods',
    'injection.wadalign.objindex',
    'injection.wadalign.patch',
    'injection.wadalign.plans',
    'injection.wadalign.propbin',
    'injection.wadalign.wad',
    'injection.wadalign.xxh3_align',
    'yaml',
    'lcu',
    'lcu.core',
    'lcu.core.client',
    'lcu.core.lcu_api',
    'lcu.core.lcu_connection',
    'lcu.core.lockfile',
    'lcu.data',
    'lcu.data.skin_scraper',
    'lcu.data.skin_cache',
    'lcu.data.types',
    'lcu.data.utils',
    'lcu.features',
    'lcu.features.lcu_properties',
    'lcu.features.lcu_skin_selection',
    'lcu.features.lcu_game_mode',
    'lcu.features.lcu_swiftplay',
    'pengu',
    'pengu.core',
    'pengu.core.skin_monitor',
    'pengu.core.websocket_server',
    'pengu.core.http_handler',
    'pengu.communication',
    'pengu.communication.message_handler',
    'pengu.communication.broadcaster',
    'pengu.processing',
    'pengu.processing.skin_processor',
    'pengu.processing.skin_mapping',
    'pengu.processing.flow_controller',
    'state',
    'state.core',
    'state.core.app_status',
    'state.core.shared_state',
    'threads',
    'threads.core',
    'threads.core.phase_thread',
    'threads.core.websocket_thread',
    'threads.core.lcu_monitor_thread',
    'threads.handlers',
    'threads.handlers.champ_thread',
    'threads.handlers.champion_lock_handler',
    'threads.handlers.game_mode_detector',
    'threads.handlers.injection_trigger',
    'threads.handlers.lobby_processor',
    'threads.handlers.phase_handler',
    'threads.handlers.swiftplay_handler',
    'threads.utilities',
    'threads.utilities.appear_offline',
    'threads.utilities.riot_client_presence',
    'threads.utilities.auto_accept',
    'threads.utilities.loadout_ticker',
    'threads.utilities.timer_manager',
    'threads.utilities.skin_name_resolver',
    'threads.websocket',
    'threads.websocket.websocket_connection',
    'threads.websocket.websocket_event_handler',
    'utils',
    'utils.core',
    'utils.core.logging',
    'utils.core.paths',
    'utils.core.startup_diagnostics',
    'utils.core.utilities',
    'utils.core.validation',
    'utils.core.normalization',
    'utils.core.historic',
    'utils.core.modpkg',
    'utils.system',
    'utils.system.admin_utils',
    'utils.system.folder_watch',
    'utils.system.win32_base',
    'utils.system.window_utils',
    'utils.system.resolution_utils',
    'utils.download',
    'utils.download.repo_downloader',
    'utils.download.skin_downloader',
    'utils.download.smart_skin_downloader',
    'utils.integration',
    'utils.integration.tray_manager',
    'utils.integration.diagnostics_progress',
    'utils.integration.pengu_loader',
    'utils.integration.startup_verifier',
    'utils.threading',
    'utils.threading.thread_manager',
    'ui',
    'ui.core',
    'ui.core.user_interface',
    'ui.core.lifecycle_manager',
    'ui.chroma',
    'ui.chroma.panel',
    'ui.chroma.preview_manager',
    'ui.chroma.selector',
    'ui.chroma.ui',
    'ui.chroma.selection_handler',
    'ui.chroma.special_cases',
    'ui.handlers',
    'ui.handlers.historic_mode_handler',
    'ui.handlers.randomization_handler',
    'ui.handlers.skin_display_handler',
    
    # Launcher module
    'launcher',
    'launcher.core',
    'launcher.core.launcher',
    'launcher.sequences',
    'launcher.sequences.game_index_sequence',
    'launcher.sequences.skin_sync_sequence',
    'launcher.ui',
    'launcher.ui.update_dialog',
    
    # Image processing (PIL/Pillow)
    'PIL',
    'PIL.Image',
    'PIL.ImageDraw',
    'PIL.ImageFont',
    # Pillow compiled extensions (fixes version mismatch issues)
    'PIL._imaging',
    'PIL._imagingtk',
    'PIL._tkinter_finder',
    
    # Networking
    'requests',
    'urllib3',
    # A SOCKS system proxy (#454): requests loads it through urllib3's contrib
    'socks',
    'urllib3.contrib.socks',
    'websocket',
    'websockets',

    'certifi',
    
    # System tray
    'pystray',
    'pystray._win32',
    
    # Native dialogs and settings (already covered by utils.integration and utils.system above)
    
    # Other dependencies
    'psutil',
    'xxhash',  # .modpkg checksums
    'zstandard',  # .modpkg compression
    'numpy',  # the injection solves the slots' checksums with it
    'yaml',  # a mod's GameData edits
    
    # Top-level modules
    'config',
]

# numpy's C code imports some of its Python modules itself (numpy._core._exceptions),
# which PyInstaller does not see: without them the .exe cannot load numpy
hiddenimports += collect_submodules('numpy._core', filter=lambda name: '.tests' not in name)

# Exclusions - modules we don't need (reduces size and build time)
excludes = [
    'matplotlib',
    'pytest',
    'setuptools',
    'pip',
    'wheel',
    'PySide2',
    'PySide6',
    # Exclude removed packages
    'easyocr',
    'torch',
    'torchvision',
    'cv2',
    'scipy',
    'mss',
    # Exclude heavy data science packages we don't use
    'pandas',
    'pyarrow',
    'statsmodels',
    'patsy',
    'tables',
    'openpyxl',
    'xlrd',
    'xlwt',
    'sqlalchemy',
    # Exclude Jupyter/notebook packages
    'IPython',
    'jupyter',
    'notebook',
    'nbformat',
    'nbconvert',
    # Exclude documentation/development tools
    'sphinx',
    'docutils',
    'jinja2',
    'pygments',
    'black',
    'mypy',
    # Exclude distributed computing packages
    'dask',
    'distributed',
    'numba',
    'llvmlite',
    # Exclude plotting packages
    'plotly',
    'bokeh',
    'panel',
    'holoviews',
    'pyviz_comms',
    'markdown',
    # Exclude cloud/AWS packages
    'botocore',
    'boto3',
    's3transfer',
]

a = Analysis(
    ['main.py'],
    pathex=[str(Path.cwd())],  # Add current directory to Python path
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# What Windows shows of the .exe: its properties, and the administrator prompt
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)
import re
app_version = re.search(r'^APP_VERSION = "([\d.]+)"', Path('config.py').read_text(encoding='utf-8'), re.M).group(1)
version_numbers = tuple((list(map(int, app_version.split('.'))) + [0] * 4)[:4])
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=version_numbers, prodvers=version_numbers),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'Dalia'),
            StringStruct('ProductName', 'Dalia'),
            StringStruct('FileVersion', app_version),
            StringStruct('ProductVersion', app_version),
            StringStruct('OriginalFilename', 'Dalia.exe'),
            StringStruct('LegalCopyright', 'MIT License, see _internal/LICENSE'),
        ])]),
        VarFileInfo([VarStruct('Translation', [0x409, 1200])]),
    ],
)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Dalia',
    version=version_info,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # Don't use UPX (can cause issues)
    console=False,  # No console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='assets/icon.ico',
    uac_admin=True,  # Request admin rights (required for injection)
)

# The download: the same program in one file, which unpacks itself to a temporary
# folder each time it starts. It goes to dist/Dalia.exe
single = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='Dalia',
    version=version_info,
    debug=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon='assets/icon.ico',
    uac_admin=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Dalia',
)
