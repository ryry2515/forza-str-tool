"""Build the downloadable program with PyInstaller. Build on the system you want the program for.

    pip install -r packaging/requirements-build.txt
    python packaging/build.py [--version X] [--out build] [--smoke]

Windows: <NAME>-<version>-windows.zip (the .exe, README.txt, LICENSE).
macOS:   <NAME>-<version>-macos-<arch>.zip (the .app, README.txt, LICENSE). Not code-signed.
Also writes <zip>.sha256. --smoke starts the built program for a few seconds and fails if it exits.
"""
import argparse
import hashlib
import platform
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import forza_str_gui  # noqa: E402

NAME = "ForzaStrTool"
ENTRY = "forza_str_gui.py"
README_WIN = """Forza String Editor {version} (Windows)

Double-click ForzaStrTool.exe. No Python needed.

1. Open... a .str file from your Forza Horizon 1 game.
2. Type in Search to find a line. Double-click a line to change its text.
3. Save as... to write a new file (or Save to overwrite; the original is kept once as .bak).

Keep a backup of any game file you replace. Windows may warn about an unknown publisher because the exe is not code-signed.
Source and notes: https://github.com/ryry2515/forza-str-tool  (MIT license)
"""
README_MAC = """Forza String Editor {version} (macOS)

Open ForzaStrTool.app.

This app is not signed by Apple, so macOS blocks it the first time:
right-click (or Control-click) the app, choose Open, then click Open again. After that it opens normally.
Apple Silicon Macs only (M1 and newer). On an Intel Mac, run it from source with Python instead (see the project page).

1. Open... a .str file from your Forza Horizon 1 game.
2. Type in Search to find a line. Double-click a line to change its text.
3. Save as... to write a new file (or Save to overwrite; the original is kept once as .bak).

Keep a backup of any game file you replace.
Source and notes: https://github.com/ryry2515/forza-str-tool  (MIT license)
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default=forza_str_gui.__version__)
    ap.add_argument("--out", default=str(ROOT / "build"))
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    win, mac = sys.platform == "win32", sys.platform == "darwin"
    if not (win or mac):
        raise SystemExit("Build on Windows or macOS.")
    import PyInstaller.__main__ as pi
    out = Path(a.out)
    work, dist = out / "work", out / "dist"
    if dist.exists():
        raise SystemExit(f"Output already exists: {dist}. Choose a new --out folder.")
    icon = ROOT / "packaging" / ("icon.ico" if win else "icon.icns")
    args = [str(ROOT / ENTRY), "--name", NAME, "--windowed", "--noconfirm", "--clean", "--distpath", str(dist),
            "--workpath", str(work), "--specpath", str(work), "--paths", str(ROOT), "--onefile" if win else "--onedir",
            "--exclude-module", "matplotlib", "--exclude-module", "scipy", "--exclude-module", "pytest"]
    if icon.is_file():
        args += ["--icon", str(icon)]
    pi.run(args)
    program = dist / (f"{NAME}.exe" if win else f"{NAME}.app")
    if a.smoke:
        exe = program if win else program / "Contents" / "MacOS" / NAME
        proc = subprocess.Popen([str(exe)])
        time.sleep(8)
        if proc.poll() is not None:
            raise SystemExit(f"The program exited after less than 8 seconds (code {proc.returncode}).")
        proc.terminate()
        print("smoke test: the program started and stayed open")
    stage = out / "stage" / NAME
    stage.mkdir(parents=True)
    (stage / "README.txt").write_text((README_WIN if win else README_MAC).format(version=a.version), encoding="utf-8")
    shutil.copy(ROOT / "LICENSE", stage / "LICENSE")
    if win:
        zp = out / f"{NAME}-{a.version}-windows.zip"
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            z.write(program, program.name)
            z.write(stage / "README.txt", "README.txt")
            z.write(stage / "LICENSE", "LICENSE")
    else:
        shutil.copytree(program, stage / program.name, symlinks=True)
        zp = out / f"{NAME}-{a.version}-macos-{platform.machine()}.zip"
        subprocess.run(["ditto", "-c", "-k", "--keepParent", str(stage), str(zp)], check=True)
    h = hashlib.sha256(zp.read_bytes()).hexdigest()
    (out / (zp.name + ".sha256")).write_text(f"{h}  {zp.name}\n")
    print(f"\n{zp}  {zp.stat().st_size / 2**20:.1f} MB\nSHA-256 {h}")


if __name__ == "__main__":
    main()
