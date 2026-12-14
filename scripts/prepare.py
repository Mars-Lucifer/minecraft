#!/usr/bin/env python3
"""Готовит сервер из папки modpack/ перед каждым запуском.

modpack/mods (все моды)  -> .build/server-mods            (без клиентских)
modpack/*                -> data/automodpack/host-modpack (раздаётся игрокам)
modpack/kubejs, server-config -> data/
"""
import hashlib, io, json, os, re, shutil, sys, tomllib, urllib.request, zipfile
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "/work")
OFFLINE = "--offline" in sys.argv
PACK, DATA, BUILD = ROOT / "modpack", ROOT / "data", ROOT / ".build"
UA = {"User-Agent": "minecraft-server-prepare/1.0", "Content-Type": "application/json"}

# Моды самого сервера. Качаются один раз, файл сверяется по sha512.
EXTRAS = [
    ("automodpack-mc1.21.1-neoforge-4.0.7.jar",
     "https://cdn.modrinth.com/data/k68glP2e/versions/QpFRQTSU/automodpack-mc1.21.1-neoforge-4.0.7.jar",
     "30a37438215c7cbee43f5761fc53d92f07a2a19094800df612647d77257850de65d7d66f19205e13ece7c85f41719bed2714d67504c2da6e5d483abfbf0361fd"),
    ("Chunky-NeoForge-1.4.23.jar",
     "https://cdn.modrinth.com/data/fALzjamp/versions/LuFhm4eU/Chunky-NeoForge-1.4.23.jar",
     "2db769dd723f243a21e1881e7c9f825e9c193da6f2bed454b70cb6fa9e51c57f63fdcf017c0657bbd26f7bba30815413e27c74d3c7be0783390a96ee9baa4bf7"),
]


def rules(name):
    lines = (ROOT / "rules" / name).read_text(encoding="utf-8").splitlines()
    return {l.strip() for l in lines if l.strip() and not l.startswith("#")}


def own(path):
    if hasattr(os, "chown"):
        os.chown(path, 1000, 1000)


def mkdirs(path):
    missing = []
    while not path.exists():
        missing.append(path)
        path = path.parent
    for p in reversed(missing):
        p.mkdir()
        own(p)


def mod_info(path):
    """(id модов, помечен ли мод в своём файле как клиентский)"""
    try:
        with zipfile.ZipFile(path) as z:
            name = next((n for n in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml") if n in z.namelist()), None)
            if not name:
                return set(), False
            text = z.read(name).decode("utf-8", "replace")
    except zipfile.BadZipFile:
        sys.exit(f"ОШИБКА: {path.name} повреждён или загружен не до конца")
    try:
        t = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return set(re.findall(r'^\s*modId\s*=\s*"([^"]+)"', text, re.M)[:1]), False
    ids = {m["modId"] for m in t.get("mods", []) if "modId" in m}
    deps = t.get("dependencies", {})
    sides = set()
    for i in ids:
        for d in deps.get(i, []) if isinstance(deps, dict) else []:
            if d.get("modId") in ("minecraft", "neoforge"):
                sides.add(str(d.get("side", "BOTH")).upper())
    return ids, sides == {"CLIENT"} or bool(t.get("clientSideOnly"))


def api(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(url, data, UA), timeout=30) as r:
        return json.load(r)


def modrinth_client_only(jars):
    """Для незнакомых модов спрашивает Modrinth, нужен ли мод серверу."""
    cache_file = BUILD / "sides.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    sha = {j: hashlib.sha1(j.read_bytes()).hexdigest() for j in jars}
    ask = [h for h in sha.values() if h not in cache]
    if ask and not OFFLINE:
        try:
            found = api("https://api.modrinth.com/v2/version_files", {"hashes": ask, "algorithm": "sha1"})
            ids = sorted({v["project_id"] for v in found.values()})
            side = {}
            for i in range(0, len(ids), 100):
                q = urllib.request.quote(json.dumps(ids[i:i + 100]))
                side.update({p["id"]: p["server_side"] for p in api("https://api.modrinth.com/v2/projects?ids=" + q)})
            for h in ask:
                cache[h] = side.get(found[h]["project_id"], "unknown") if h in found else "unknown"
            cache_file.write_text(json.dumps(cache))
        except OSError as e:
            print(f"ВНИМАНИЕ: Modrinth недоступен ({e}), использую только rules/")
    return {j for j, h in sha.items() if cache.get(h) == "unsupported"}


def link(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)
    os.chmod(dst, 0o644)


def mirror(files, dst):
    """Делает dst точной копией files {относительный путь: источник}."""
    mkdirs(dst)
    for old in [p for p in dst.rglob("*") if p.is_file()]:
        if old.relative_to(dst).as_posix() not in files:
            old.unlink()
    for rel, src in files.items():
        out = dst / rel
        if out.exists():
            if os.path.samefile(src, out):
                continue
            a, b = src.stat(), out.stat()
            if a.st_size == b.st_size and int(a.st_mtime) == int(b.st_mtime):
                continue
            out.unlink()
        mkdirs(out.parent)
        link(src, out)


def tree(base):
    return {p.relative_to(base).as_posix(): p for p in base.rglob("*") if p.is_file()}


def copy_over(base, dst):
    for rel, src in tree(base).items():
        out = dst / rel
        mkdirs(out.parent)
        shutil.copyfile(src, out)
        own(out)


def extras():
    folder = BUILD / "extras"
    mkdirs(folder)
    out = []
    for name, url, want in EXTRAS:
        f = folder / name
        if not (f.exists() and hashlib.sha512(f.read_bytes()).hexdigest() == want):
            if OFFLINE:
                print("offline: пропускаю", name)
                continue
            print("Скачиваю", name)
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                data = r.read()
            if hashlib.sha512(data).hexdigest() != want:
                sys.exit(f"ОШИБКА: у {name} не совпала контрольная сумма")
            f.write_bytes(data)
        out.append(f)
    return out


def main():
    jars = sorted((PACK / "mods").glob("*.jar"))
    if not jars:
        sys.exit("ОШИБКА: папка modpack/mods пуста")
    mkdirs(BUILD)
    mkdirs(DATA)
    client_rule, server_rule = rules("client-only.txt"), rules("server-too.txt")
    client, unknown, seen = set(), [], {}
    for j in jars:
        ids, marked = mod_info(j)
        for i in ids:
            if i in seen:
                sys.exit(f"ОШИБКА: мод {i} лежит дважды: {seen[i]} и {j.name}. Удалите старую версию.")
            seen[i] = j.name
        if ids & server_rule:
            continue
        if ids & client_rule:
            client.add(j)
        elif marked:
            client.add(j)
            print("клиентский (по метке мода):", j.name)
        else:
            unknown.append(j)
    for j in sorted(modrinth_client_only(unknown)):
        client.add(j)
        print("клиентский (по данным Modrinth):", j.name)

    ext = extras()
    server = {j.name: j for j in jars if j not in client}
    server.update({f.name: f for f in ext})
    mirror(server, BUILD / "server-mods")

    # AutoModpack сам себя не раздаёт, поэтому в пак он не входит
    mirror(tree(PACK), DATA / "automodpack" / "host-modpack" / "main")
    cfg_file = DATA / "automodpack" / "automodpack-server.json"
    cfg = json.loads(cfg_file.read_text(encoding="utf-8")) if cfg_file.exists() else {"DO_NOT_CHANGE_IT": 2}
    cfg.update(modpackName=os.environ.get("PACK_NAME", "The Age of Ashes"), modpackHost=True,
               generateModpackOnStart=True, syncedFiles=[], allowEditsInFiles=["/options.txt", "/config/**"],
               requireAutoModpackOnClient=True, selfUpdater=False)
    cfg_file.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    own(cfg_file)

    for part in ("assets", "data", "client_scripts", "server_scripts", "startup_scripts"):
        shutil.rmtree(DATA / "kubejs" / part, ignore_errors=True)
    if (PACK / "kubejs").exists():
        copy_over(PACK / "kubejs", DATA / "kubejs")
    copy_over(ROOT / "server-config", DATA / "config")
    print(f"Готово: игрокам {len(jars)} модов, серверу {len(server)} (клиентских пропущено {len(client)})")


main()
