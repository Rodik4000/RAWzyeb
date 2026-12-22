"""Build the portable source archive, excluding local settings and the venv."""
from pathlib import Path
import tarfile

base = Path(__file__).parent
files = ["widgets.py", "metadata.py", "rawzyeb.svg", "rawzyeb.py", "engine.py", "requirements.txt", "test_rawzyeb.py", "run.sh", "README.md", "pack.py"]
archive = base / "RAWzyeb-Linux.tar.gz"
with tarfile.open(archive, "w:gz") as tar:
    for name in files:
        with (base / name).open("rb") as f:
            entry = tar.gettarinfo(fileobj=f, arcname="RAWzyeb/" + name)
            entry.uid = entry.gid = 0
            entry.uname = entry.gname = ""
            entry.mode = 0o755 if name == "run.sh" else 0o644
            tar.addfile(entry, f)
with tarfile.open(archive) as tar:
    for name in files:
        assert tar.extractfile("RAWzyeb/" + name).read() == (base / name).read_bytes()
print(archive, archive.stat().st_size)
