"""Decode, develop and export. All crop coordinates refer to the upright source."""
import io
import os
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageOps, ImageFilter

RAW = set("arw cr2 cr3 crw dng nef nrw orf pef raf raw rw2 srw rwl 3fr erf iiq mos mrw srf sr2 x3f".split())
FORMATS = RAW | set("jpg jpeg jpe png webp bmp tif tiff avif gif".split())
EXPORT = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP", "tif": "TIFF", "tiff": "TIFF"}
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
CONTROLS = [
    ("ev", "Экспозиция", 50), ("contrast", "Контраст", 100),
    ("high", "Света", 100), ("low", "Тени", 100),
    ("white", "Белые", 100), ("black", "Чёрные", 100),
    ("mid", "Средние тона", 100),
    ("temp", "Температура", 100), ("tint", "Оттенок", 100),
    ("sat", "Насыщенность", 100), ("vibrance", "Сочность", 100),
    ("sharp", "Резкость", 100), ("vignette", "Виньетка", 100),
]
DEFAULT = dict.fromkeys([c[0] for c in CONTROLS], 0) | {"turn": 0, "crop": None, "curves": {}}
IDENTITY = [[0, 0], [255, 255]]


def curve_values(points, samples):
    """Monotone cubic interpolation, in 0..255 coordinates."""
    x, y = np.asarray(points, dtype=float).T
    slopes = np.diff(y) / np.diff(x)
    tangent = np.zeros_like(y)
    tangent[0], tangent[-1] = slopes[0], slopes[-1]
    for i, (a, b) in enumerate(zip(slopes, slopes[1:]), 1):
        if a*b > 0:
            tangent[i] = 2*a*b/(a+b)
    j = np.searchsorted(x[1:-1], samples)
    width = x[j+1]-x[j]
    t = (samples-x[j])/width
    return (y[j] + (y[j+1]-y[j])*t*t*(3-2*t)
            + width*t*(1-t)*((1-t)*tangent[j]-t*tangent[j+1]))


def curve_table(curves):
    x = np.linspace(0, 255, 65536)
    if "rgb" in curves:
        x = np.clip(curve_values(curves["rgb"], x), 0, 255)
    return np.array([curve_values(curves[c], x) if c in curves else x
                     for c in "rgb"], dtype=np.float32) / 255



def ext(path):
    return path.suffix[1:].lower()


def decode(path, limit=0):
    if ext(path) in RAW:
        import rawpy
        with rawpy.imread(str(path)) as raw:
            data = raw.postprocess(use_camera_wb=True, output_bps=16, gamma=(1, 1),
                                   half_size=bool(limit), output_color=rawpy.ColorSpace.sRGB)
        if limit and max(data.shape[:2]) > limit:
            h, w = data.shape[:2]
            scale = limit / max(h,w)
            size = max(1,round(w*scale)), max(1,round(h*scale))
            reduced = np.empty((size[1],size[0],3),dtype=np.uint16)
            for k in range(3):
                plane = Image.fromarray(data[...,k])
                reduced[...,k] = plane.resize(size,Image.Resampling.BILINEAR)
            data = reduced
        return data, None
    with Image.open(path) as src:
        if limit:
            src.draft("RGB", (limit, limit))
        im = ImageOps.exif_transpose(src)
        if limit:
            im.thumbnail((limit, limit))
        alpha = im.convert("RGBA").getchannel("A") if im.has_transparency_data else None
        rgb = im.convert("RGB")
        if profile := im.info.get("icc_profile"):
            try:
                rgb = ImageCms.profileToProfile(im if im.mode == "CMYK" else rgb,
                                               io.BytesIO(profile), SRGB, outputMode="RGB")
            except (ImageCms.PyCMSError, OSError, ValueError):
                pass
        return np.asarray(rgb), alpha


def develop(source, edits, deep=False):
    edits = DEFAULT | edits
    data, alpha = source
    if edits["crop"]:
        h, w = data.shape[:2]
        x, y, r, b = [round(a * n) for a, n in zip(edits["crop"], (w, h, w, h))]
        x, y = min(x, w-1), min(y, h-1)
        r, b = max(x+1, r), max(y+1, b)
        data = data[y:b, x:r]
        if alpha is not None:
            alpha = alpha.crop((x, y, r, b))
    linear = data.dtype == np.uint16
    if not linear and not deep and edits == DEFAULT:
        image = Image.fromarray(data)
        if alpha is not None:
            image.putalpha(alpha)
        return image
    result = np.empty(data.shape, np.uint16 if deep else np.uint8)
    gain = np.exp2(np.array([edits["temp"], -edits["tint"], -edits["temp"]],
                             np.float32) / 140 + edits["ev"] / 10)
    table = curve_table(edits["curves"]) if edits["curves"] else None
    if edits["vignette"]:
        h, w = data.shape[:2]
        xx = ((np.arange(w, dtype=np.float32)+.5)*2/w-1)**2
        yy = ((np.arange(h, dtype=np.float32)+.5)*2/h-1)**2
    for i in range(0, len(data), 128):
        tile = data[i:i+128].astype(np.float32)
        if linear:
            tile /= 65535
        else:
            tile /= 255
            tile = np.where(tile <= .04045, tile / 12.92, ((tile + .055) / 1.055)**2.4)
        tile *= gain
        tile = np.where(tile <= .0031308, tile * 12.92, 1.055 * tile**(1/2.4) - .055)
        lum = tile @ np.array([.2126, .7152, .0722], np.float32)
        weight = np.clip(lum, 0, 1)[..., None]
        saturation = 1 + edits["sat"]/100
        if edits["vibrance"]:
            muted = 1 - np.clip(np.ptp(tile, axis=2, keepdims=True), 0, 1)
            saturation *= 1 + muted * edits["vibrance"]/100
        tile = lum[..., None] + (tile - lum[..., None]) * saturation
        tile += .55 * (edits["low"]/100 * (1-weight)**3 + edits["high"]/100 * weight**3)
        tile = (tile - .5) * 2**(edits["contrast"]/100) + .5
        if edits["white"] or edits["black"]:
            tile += (edits["white"]*weight**5 + edits["black"]*(1-weight)**5)/400
        if edits["mid"]:
            tile += edits["mid"]/100 * weight*(1-weight)
        if table is not None:
            indices = np.rint(np.clip(tile, 0, 1)*65535).astype(np.uint16)
            for c in range(3):
                tile[..., c] = table[c, indices[..., c]]
        if edits["vignette"]:
            radius = (xx + yy[i:i+128, None]) / 2
            tile *= 1 - edits["vignette"]/100 * radius[..., None]**2
        result[i:i+128] = np.rint(np.clip(tile, 0, 1) * (65535 if deep else 255))
    if edits["sharp"]:
        for index in range(3):
            channel = result[..., index]
            blur = np.asarray(Image.fromarray((channel / (257 if deep else 1)).astype("uint8"))
                              .filter(ImageFilter.GaussianBlur(1.4)))
            scale = 257 if deep else 1
            delta = channel.astype(np.float32) - blur.astype(np.float32)*scale
            channel[:] = np.clip(channel + delta*edits["sharp"]/50, 0, scale*255)
    result = np.rot90(result, -edits["turn"])
    if alpha is not None:
        a = np.rot90(np.asarray(alpha), -edits["turn"])
        result = np.dstack((result, a.astype(result.dtype)*(257 if deep else 1)))
    return result if deep else Image.fromarray(np.ascontiguousarray(result))


def thumbnail(path, edits):
    try:
        if ext(path) in RAW and edits == DEFAULT:
            import rawpy
            with rawpy.imread(str(path)) as raw:
                thumb = raw.extract_thumb()
                if thumb.format == rawpy.ThumbFormat.JPEG:
                    im = ImageOps.exif_transpose(Image.open(io.BytesIO(thumb.data)))
                    im.thumbnail((440, 340))
                    return im.convert("RGB")
    except Exception:
        pass
    im = develop(decode(path, 440), edits)
    im.thumbnail((440, 340))
    return im


def export(path, target, edits, quality=95):
    if target.resolve() == path.resolve() or (target.exists() and target.samefile(path)):
        raise ValueError("Выберите другое имя, чтобы сохранить оригинал")
    fmt = EXPORT[ext(target)]
    deep = fmt == "TIFF"
    pic = develop(decode(path), edits, deep)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        if deep:
            import tifffile
            tifffile.imwrite(temp, pic, photometric="rgb", iccprofile=SRGB.tobytes())
        else:
            if fmt == "JPEG" and pic.mode == "RGBA":
                bg = Image.new("RGB", pic.size, "white")
                bg.paste(pic, mask=pic.getchannel("A"))
                pic = bg
            pic.save(temp, fmt, quality=quality, icc_profile=SRGB.tobytes())
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
