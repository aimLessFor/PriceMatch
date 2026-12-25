"""Build an isolated copy for one explicitly chosen HTTPS site, preserving local files."""
import argparse
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED


def build(url, target):
    match = re.fullmatch(r"https://([a-z0-9][a-z0-9-]*\.onrender\.com)/?", url.strip().lower())
    if not match:
        raise SystemExit("Введите точный адрес своего приложения https://имя.onrender.com без пути.")
    host = match[1]
    origin = "https://" + host
    src = Path(__file__).resolve().parents[1] / "browser-extension"
    manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8-sig"))
    local = manifest["content_scripts"][0]["matches"]
    if not local or any(not item.startswith(("http://127.0.0.1:", "http://localhost:")) for item in local):
        raise SystemExit("Нужна исходная локальная версия расширения.")
    manifest["host_permissions"] = [s for s in manifest["host_permissions"] if s not in local] + [origin+"/*"]
    manifest["content_scripts"][0]["matches"] = [origin+"/*"]
    manifest["name"] = "PriceMatch · " + host
    files = {"manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2)}
    for name in ("bridge.js","card.js","popup.css","popup.html","popup.js","worker.js"):
        code = (src / name).read_text(encoding="utf-8-sig")
        if name in ("worker.js","popup.js"):
            for pattern in (True,False):
                entries = local if pattern else [s[:-2] for s in local]
                code = code.replace(json.dumps(entries), json.dumps([origin + ("/*" if pattern else "")]))
            if "localhost" in code or "127.0.0.1" in code or origin not in code:
                raise SystemExit("Изменился формат расширения. Сборка остановлена.")
        files[name] = code
    path = target / ("PriceMatch-" + host + ".zip")
    with ZipFile(path,"x",ZIP_DEFLATED) as out:
        for name,code in files.items():
            out.writestr(name,code)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("url",nargs="?")
    args = parser.parse_args()
    print(build(args.url or input("Адрес вашего приложения на Render: "),Path.home()))
