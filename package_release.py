"""Package an accepted onefile build together with its instructions and notices."""
from hashlib import sha256
from importlib.metadata import distribution
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

from vpscreat_gui import VERSION

root = Path(__file__).parent.resolve()
exe = root / "dist/vpscreat.exe"
archive = exe.with_name(f"vpscreat-{VERSION}-windows-x64.zip")
with ZipFile(archive, "x", compression=ZIP_DEFLATED) as bundle:
    bundle.write(exe, exe.name)
    bundle.write(root / "README.md", "README.md")
    bundle.write(Path(sys.base_prefix) / "LICENSE.txt", "licenses/Python.txt")
    bundle.write(Path(sys.base_prefix) / "tcl/tk8.6/license.terms", "licenses/Tk.txt")
    for pin in (root / "requirements-build.txt").read_text().splitlines():
        package = distribution(pin.split("==")[0])
        for entry in package.files or ():
            if ".dist-info" in str(entry) and entry.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")):
                bundle.write(package.locate_file(entry), f"licenses/{entry.as_posix()}")
with ZipFile(archive) as bundle:
    assert bundle.testzip() is None and bundle.read(exe.name) == exe.read_bytes()
    assert all(".." not in Path(entry).parts and not Path(entry).is_absolute() for entry in bundle.namelist())
print(archive.name, sha256(archive.read_bytes()).hexdigest())
