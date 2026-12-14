"""
Build script to compile Battery Guardian into a single standalone Windows executable.
"""
import subprocess
import sys
from pathlib import Path

def build():
    base_dir = Path(__file__).resolve().parent
    main_file = base_dir / "main.py"
    icon_file = base_dir / "assets" / "icons" / "app_icon.ico"
    assets_dir = base_dir / "assets"
    localization_dir = base_dir / "localization"

    cmd = [
        sys.executable,
        "-m", "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--windowed",
        f"--icon={str(icon_file)}",
        f"--add-data={str(assets_dir)};assets",
        f"--add-data={str(localization_dir)};localization",
        "--name=BatteryGuardian",
        str(main_file)
    ]

    print("Executing PyInstaller command:")
    print(" ".join(cmd))
    res = subprocess.run(cmd)
    if res.returncode == 0:
        print("\n[SUCCESS] Build completed! Check the 'dist/BatteryGuardian' folder.")
    else:
        print("\n[ERROR] PyInstaller build failed.")

if __name__ == "__main__":
    build()
