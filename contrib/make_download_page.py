"""Build both buddy zips (with forward-slash paths, so macOS unzip works) and one self-contained
download page that carries them inside. Run: python -I make_download_page.py <dist dir> <output dir>"""
import base64
import io
import pathlib
import sys
import zipfile

dist, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
page = (pathlib.Path(__file__).parent / "download-page.html").read_text(encoding="utf-8")
for name, key in (("freefall-buddy-windows", "__WIN__"), ("freefall-buddy-mac", "__MAC__")):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((dist / name).rglob("*")):
            if f.is_file():
                info = zipfile.ZipInfo(f"{name}/{f.relative_to(dist / name).as_posix()}", (2026, 12, 17, 12, 0, 0))
                info.external_attr = (0o755 if f.suffix == ".sh" else 0o644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, f.read_bytes())
    data = buf.getvalue()
    (out / f"{name}.zip").write_bytes(data)
    page = page.replace(key + "KB", str(round(len(data) / 1024))).replace(key, base64.b64encode(data).decode())
(out / "jarvis-buddy-download.html").write_text(page, encoding="utf-8")
print("built", out / "jarvis-buddy-download.html")
