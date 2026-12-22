"""Camera information is optional and must never prevent viewing a photo."""
from datetime import datetime
from PIL import Image


def describe(path):
    stat = path.stat()
    date = datetime.fromtimestamp(stat.st_mtime).strftime("%d.%m.%Y  ·  %H:%M")
    size = f"{stat.st_size/1048576:.1f} МБ"
    fields = []
    try:
        with Image.open(path) as image:
            tags = image.getexif()
            exif = dict(tags)
            exif.update(tags.get_ifd(34665))
            width, height = image.size
            if tags.get(274,1) in (5,6,7,8):
                width,height = height,width
            fields.append(f"{width} × {height}")
            if exif.get(272):
                fields.append(str(exif[272]).strip())
            if exif.get(37386):
                fields.append(f"{float(exif[37386]):g} мм")
            if exif.get(33437):
                fields.append(f"ƒ/{float(exif[33437]):g}")
            if exif.get(33434):
                t = float(exif[33434])
                fields.append(f"1/{round(1/t)} с" if t<.5 else f"{t:g} с")
            if exif.get(34855):
                fields.append(f"ISO {exif[34855]}")
            stamp = exif.get(36867) or exif.get(306)
            if stamp:
                date = datetime.strptime(stamp[:19], "%Y:%m:%d %H:%M:%S").strftime("%d.%m.%Y  ·  %H:%M")
    except Exception:
        pass
    return date, "    ·    ".join(fields+[size])
