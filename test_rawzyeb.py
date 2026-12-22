import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import time
import tempfile
from pathlib import Path
import numpy as np
import tifffile
from PIL import Image
from rawzyeb import create_app, Window, Qt, QSettings, QMessageBox
from engine import decode, develop, DEFAULT, export


def dng(path):
    cfa = np.arange(256*384, dtype=np.uint16).reshape(256,384) % 4096
    tags = [
        (50706, "B", 4, (1,4,0,0), False), (50707, "B", 4, (1,1,0,0), False),
        (50708, "s", 0, "RAWzyeb Test", False), (33421, "H", 2, (2,2), False),
        (33422, "B", 4, (0,1,1,2), False), (50717, "I", 1, 4095, False),
        (50721, "2i", 9, tuple(v for a in (1,0,0,0,1,0,0,0,1) for v in (a,1)), False),
        (50728, "2I", 3, (1,1,1,1,1,1), False), (50778, "H", 1, 21, False)]
    tifffile.imwrite(path, cfa, photometric=32803, extratags=tags, metadata=None)


def wait(condition):
    until = time.monotonic()+15
    while not condition():
        app.processEvents()
        time.sleep(.01)
        assert time.monotonic() < until, (w.grid.count(), w.pending, errors, w.status.text())


app = create_app()
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tmp)
    raw = root/"test.dng"
    dng(raw)
    original = raw.read_bytes()
    source = decode(raw)
    assert source[0].dtype == np.uint16
    print("DNG", source[0].shape)
    data = np.random.default_rng(42).integers(256, size=(240,320,4), dtype=np.uint8)
    img = root/"photo.png"
    Image.fromarray(data).save(img)
    assert np.array_equal(develop(decode(img), DEFAULT), data)
    try:
        export(img, img, DEFAULT)
        raise AssertionError()
    except ValueError:
        pass
    errors = []
    QMessageBox.warning = lambda *args: errors.append(args[-1])
    w = Window()
    assert w.windowTitle()=="RAWзъеб"
    w.show()
    w.open_folder(root)
    wait(lambda: w.grid.count()==2 and all(w.grid.item(i).data(Qt.UserRole) is not None for i in range(2)))
    w.grab().save("gallery.png") if os.getenv("RAWZYEB_CHECK") else None
    w.filter_by(2)
    assert w.rows == [raw]
    assert decode(raw,64)[0].shape == (43,64,3)
    w.view(0)
    assert w.scroll.isHidden()
    w.panel_btn.click()
    assert w.scroll.isVisible() and w.film.currentIndex().row()==0
    wait(lambda: not w.canvas.photo.pixmap().isNull())
    w.sliders["ev"][0].setValue(8)
    w.change(turn=1)
    w.crop([0,0,.5,1])
    assert w.edits["crop"] == [0,.5,1,1]
    w.undo(False)
    assert not w.edits["crop"]
    w.undo(True)
    w.favorite()
    w.copy_recipe()
    w.change(ev=0)
    w.apply_recipe()
    assert w.edits["ev"]==8 and w.edits["crop"] == [0,.5,1,1]
    w.render()
    wait(lambda: w.canvas.photo.pixmap().width()==64)
    w.grab().save("check.png") if os.getenv("RAWZYEB_CHECK") else None
    for fmt in ("jpg","png","webp","tif"):
        dest = root/("out."+fmt)
        export(raw, dest, w.edits)
        if fmt == "tif":
            out = tifffile.imread(dest)
            assert out.dtype == np.uint16 and out.shape == (384,128,3)
        else:
            with Image.open(dest) as pic:
                assert pic.size == (128,384)
    assert raw.read_bytes() == original
    w.leave()
    assert w.scroll.isHidden()
    w.set_format(2)
    assert not w.rows
    w.set_format(0)
    w.filter_by(1)
    assert w.rows == [raw] and w.record(raw)["edits"]["ev"] == 8
    w.close()
    w.thumb_pool.waitForDone()
    w.pool.waitForDone()
    w.worker.waitForDone()
    assert not errors, errors
    print("OK")
