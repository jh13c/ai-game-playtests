"""Build stand-alone playtest pages from the four pinned source repositories.

Python 3.9+ and Git. No Python packages or build system required.
Use --sources for an existing set of checkouts, or omit it to fetch the pins.
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


GAMES = {
    "water": ("Water-Sort", "mashukui/web-games", "b718ed3c2b92aea243023a7cd07668481584027f", "B"),
    "gem": ("Gem-Match", "gamelabz/html5-game-match-3", "54013e77223fa7a2f426a1c08253382899630f0d", "A"),
    "tiles": ("2048", "Hanazar-Games/2048-Original", "d5623620faa81a7f11dc92fa1dca235a64e96063", "B"),
    "retro": ("Retroban", "607011/Retroban", "4769498c5a939304983255149391743d5e8b68db", "A"),
}

# A fresh page is a fresh trial. Game data survives in-game actions, including
# Undo, Restart, and New Board, but cannot cross to the next study condition.
STORAGE = """window.playtestStorage = (() => {
  const values = new Map();
  return {
    get length() { return values.size; },
    key(index) { return Array.from(values.keys())[index] ?? null; },
    getItem(key) { return values.get(String(key)) ?? null; },
    setItem(key, value) { values.set(String(key), String(value)); },
    removeItem(key) { values.delete(String(key)); },
    clear() { values.clear(); }
  };
})();"""


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected one occurrence of {old[:75]!r}, found {text.count(old)}")
    return text.replace(old, new)


def b64(data):
    return base64.b64encode(data).decode("ascii")


def data_url(path, mime):
    return f"data:{mime};base64,{b64(path.read_bytes())}"


def script(code):
    # Preserve JavaScript string contents while escaping HTML raw-text delimiters.
    code = re.sub(r"</script", lambda m: "<\\/script", code, flags=re.I)
    code = code.replace("<!--", "\\x3c!--")
    return "<script>\n" + code + "\n</script>"


def portable_storage(code):
    return re.sub(r"\blocalStorage\b", "playtestStorage", code)


def finish(page, license_text):
    page = once(page, "</head>", "<!--\n" + license_text.rstrip() + "\n-->\n</head>")
    return page if page.endswith("\n") else page + "\n"


def water(root, read):
    page = portable_storage(read("water-sort/index.html"))
    i18n = portable_storage(read("i18n.js"))
    hub = "https://mashukui.github.io/web-games/"
    page = page.replace('href="../"', f'href="{hub}"')
    i18n = once(i18n, "a.href = '../';", f"a.href = '{hub}';")
    i18n = once(i18n, "\n  var GC_SITE = 'https://mashukui.goatcounter.com/count';", "\n  var GC_SITE = '';")
    page = once(page, '<script src="../i18n.js"></script>', script(STORAGE) + "\n" + script(i18n))
    return finish(page, read("LICENSE"))


def gem(root, read):
    page = once(read("index.html"), '<link rel="stylesheet" href="style.css" />',
                "<style>\n" + read("style.css") + "\n</style>")
    page = once(page, '<script src="game.js"></script>', script(STORAGE) + "\n" + script(portable_storage(read("game.js"))))
    return finish(page, read("LICENSE"))


def tiles(root, read):
    page = once(read("index.html"), "<title>2048 Original | Hanazar Products</title>",
                "<title>2048 | Hanazar Products</title>")
    fonts = read("style/fonts/clear-sans.css")
    # All supported study browsers use the upstream WOFFs.
    pattern = r'    src: url\("[^"]+\.eot"\);\s+src:.*?url\("([^"]+\.woff)"\) format\("woff"\);'
    def font_src(match):
        url = data_url(root / "style/fonts" / match[1], "font/woff")
        return f'    src: url("{url}") format("woff");'
    fonts, count = re.subn(pattern, font_src, fonts, flags=re.S)
    if count != 3:
        raise ValueError("Expected all three Clear Sans font faces")
    css = once(read("style/main.css"), '@import url("fonts/clear-sans.css");', fonts)
    page = once(page, '<link href="style/main.css?v=2.8.0" rel="stylesheet" type="text/css">',
                "<style>\n" + css + "\n</style>")
    page = page.replace('  <link rel="manifest" href="manifest.json">\n', "")
    for name, mime in [("favicon.ico", "image/x-icon"), ("meta/apple-touch-icon.png", "image/png"),
                       ("apple-touch-icon-precomposed.png", "image/png")]:
        page = once(page, f'href="{name}"', f'href="{data_url(root / name, mime)}"')
    # Keep the bootstrap script order exactly. Every module is already present
    # in the file; it does not need a network loader or a service worker.
    modules = re.search(r"var scripts = (\[.*?\]);", read("js/bootstrap.js"), re.S)[1]
    names = re.findall(r"'([a-z_]+)'", modules)
    if len(names) != 16 or names[-1] != "application":
        raise ValueError("Unexpected 2048 bootstrap order")
    scripts = [script(STORAGE)]
    scripts.extend(script(portable_storage(read(f"js/{name}.js"))) for name in names)
    page = once(page, '<script src="js/bootstrap.js?v=2.8.0"></script>', "\n".join(scripts))
    font_license = Path(__file__).with_name("Clear-Sans-LICENSE.txt").read_text(encoding="utf-8")
    return finish(page, read("LICENSE.txt") + "\nClear Sans (Intel).\n" + font_license)


def gzip64(data):
    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=buffer, mode="wb", compresslevel=6, mtime=0) as stream:
        stream.write(data)
    return b64(buffer.getvalue())


def retro(root, read):
    page = read("index.html")
    # Drop the PWA installation/preload tags. Icons, sprite sheet, sound, and
    # level collections are embedded, so the game can run on a file:// URL.
    page = re.sub(r'    <link rel="(?:manifest|preload|apple-touch-icon|icon)"[^\n]+\n', "", page)
    css = read("themes/default.css")
    sprite = data_url(root / "images/tileset-colors-8x8.png", "image/png")
    css = once(css, 'url("images/tileset-colors-8x8.png")', f'url("{sprite}")')
    icon = data_url(root / "images/favicon.svg", "image/svg+xml")
    page = once(page, '<link rel="stylesheet" href="themes/default.css" />',
                f'<link rel="icon" href="{icon}">\n    <style>\n{css}\n    </style>')
    for ext, mime in [("eot", "application/vnd.ms-fontobject"), ("otf", "font/otf"),
                      ("woff", "font/woff"), ("woff2", "font/woff2"), ("ttf", "font/ttf")]:
        path = "fonts/C64_Pro_Mono-STYLE." + ext
        page = once(page, f'url("{path}")', f'url("{data_url(root / path, mime)}")')
    game = portable_storage(read("js/game.js"))
    # Use the same Response API as the network version. Only loading changes.
    game = game.replace("fetch(", "readPlaytestAsset(")
    worker_start = game.index('        if ("serviceWorker" in navigator)')
    worker_end = game.index('        customElements.define', worker_start)
    game = game[:worker_start] + game[worker_end:]
    archives = {path.relative_to(root).as_posix(): gzip64(path.read_bytes())
                for path in sorted((root / "puzzles/xsb-concat").glob("*.xsb"))}
    files = {path.relative_to(root).as_posix(): data_url(path, "audio/mpeg")
             for path in sorted((root / "sounds").glob("*.mp3"))}
    files["puzzles/list.txt"] = data_url(root / "puzzles/list.txt", "text/plain")
    loader = """const playtestLevels = __LEVELS__;
const playtestFiles = __FILES__;
async function readPlaytestAsset(path) {
  if (Object.hasOwn(playtestFiles, path)) return fetch(playtestFiles[path]);
  if (!Object.hasOwn(playtestLevels, path)) throw new Error("Unknown collection: " + path);
  const bytes = Uint8Array.from(atob(playtestLevels[path]), c => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream, {headers: {"Content-Type": "application/octet-stream"}});
}"""
    loader = loader.replace("__LEVELS__", json.dumps(archives, indent=1))
    loader = loader.replace("__FILES__", json.dumps(files, indent=1))
    page = once(page, '<script src="js/game.js" defer></script>',
                "\n".join([script(STORAGE), script(loader), script(game)]))
    return finish(page, read("LICENSE"))


def build_game(key, source, output):
    slug, repo, commit, modified_label = GAMES[key]
    pinned = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if pinned != commit:
        raise ValueError(f"{repo}: expected {commit}, found {pinned}")
    patch = Path(__file__).resolve().parent / "patches" / (slug + ".patch")
    shutil.copyfile(patch, output / "patches" / patch.name)
    builder = {"water": water, "gem": gem, "tiles": tiles, "retro": retro}[key]

    def write_page(root, label):
        def read(path):
            return (root / path).read_text(encoding="utf-8")
        contents = builder(root, read).encode("utf-8")
        filename = f"{slug}-{label}.html"
        (output / "games" / filename).write_bytes(contents)
        print(f"{filename}  {hashlib.sha256(contents).hexdigest()}")

    original_label = "B" if modified_label == "A" else "A"
    write_page(source, original_label)
    with tempfile.TemporaryDirectory() as temp:
        modified = Path(temp) / "source"
        shutil.copytree(source, modified, ignore=shutil.ignore_patterns(".git"))
        subprocess.run(["git", "apply", str(patch)], cwd=modified, check=True)
        write_page(modified, modified_label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, help="Parent of clean checkouts named water, gem, tiles and retro")
    parser.add_argument("--output", type=Path, required=True, help="A new directory for games and patches")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "games").mkdir()
    (args.output / "patches").mkdir()
    with tempfile.TemporaryDirectory() as temp:
        for key, (_, repo, pin, _) in GAMES.items():
            source = (args.sources or Path(temp)) / key
            if not args.sources:
                subprocess.run(["git", "init", "-q", str(source)], check=True)
                subprocess.run(["git", "-C", str(source), "fetch", "-q", "--depth=1",
                                f"https://github.com/{repo}.git", pin], check=True)
                subprocess.run(["git", "-C", str(source), "checkout", "-q", "--detach", "FETCH_HEAD"], check=True)
            build_game(key, source, args.output)


if __name__ == "__main__":
    main()
