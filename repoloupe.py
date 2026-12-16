"""RepoLoupe RL001 v1. Draf kerja untuk tinjauan. Hanya untuk data lokal."""
import argparse
import re
from pathlib import Path
import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode
from yaml.tokens import AliasToken, AnchorToken, TagToken

LIMIT = 65536
TEXT = re.compile(r"""\bpermissions[ \t]*:[ \t]*(['"]?)write-all\1(?![\w-])""")
ADVICE = ("Periksa kebutuhan tiap job. Batasi izin di akar, lalu berikan hanya "
          "cakupan yang dibutuhkan, misalnya contents: read untuk membaca kode.")


class FormatError(ValueError):
    """Input di luar profil penelitian."""


def read_local(file):
    if file.is_symlink() or not file.is_file():
        raise FormatError("Masukan harus berkas biasa.")
    with file.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise FormatError("Ukuran melebihi 64 KiB.")
    return raw.decode("utf-8-sig")


def baseline(text):
    return [(n, "teks") for n, line in enumerate(text.splitlines(), 1)
            if TEXT.search(line)]


def fields(node):
    if not isinstance(node, MappingNode):
        raise FormatError("Mapping diperlukan.")
    result = {}
    for key, value in node.value:
        if not isinstance(key, ScalarNode) or key.value == "<<":
            raise FormatError("Kunci kompleks atau merge tidak didukung.")
        if key.value in result:
            raise FormatError(f"Kunci ganda pada baris {key.start_mark.line + 1}.")
        result[key.value] = (key.start_mark.line + 1, value)
    return result


def structure(text):
    # Compose membangun node beserta posisi, tanpa memanggil konstruktor objek YAML.
    for token in yaml.scan(text, Loader=yaml.BaseLoader):
        if isinstance(token, (AliasToken, AnchorToken, TagToken)):
            raise FormatError("Alias, anchor, dan tag eksplisit tidak didukung.")
    root = yaml.compose(text, Loader=yaml.BaseLoader)
    pending = [root]
    while pending:
        node = pending.pop()
        if isinstance(node, MappingNode):
            pending.extend(v for _, v in fields(node).values())
        elif isinstance(node, SequenceNode):
            pending.extend(node.value)
    workflow = fields(root)
    scopes = [("permissions", workflow)]
    if "jobs" in workflow:
        for job, (_, node) in fields(workflow["jobs"][1]).items():
            scopes.append((f"jobs.{job}.permissions", fields(node)))
    hits = []
    for path, mapping in scopes:
        if "permissions" in mapping:
            line, value = mapping["permissions"]
            if isinstance(value, ScalarNode) and value.value == "write-all":
                hits.append((line, path))
    return sorted(hits)


def main():
    parser = argparse.ArgumentParser(description="RL001 • Audit statis write-all")
    parser.add_argument("path", type=Path, help="Berkas atau direktori YAML lokal")
    parser.add_argument("--method", choices=["yaml", "text"], default="yaml")
    args = parser.parse_args()
    path = args.path
    if path.is_symlink():
        parser.error("Tautan simbolis tidak didukung.")
    files = sorted(path.rglob("*")) if path.is_dir() else [path]
    files = [p for p in files if p.suffix.lower() in (".yaml", ".yml") and not p.is_dir()]
    if not files:
        parser.error("Tidak ada berkas YAML.")
    errors = 0
    print(f"RepoLoupe | RL001 | {args.method} | Draf kerja untuk tinjauan")
    for file in files:
        try:
            text = read_local(file)
            hits = (structure if args.method == "yaml" else baseline)(text)
        except (OSError, ValueError, yaml.YAMLError, RecursionError) as exc:
            errors += 1
            mark = getattr(exc, "problem_mark", None)
            where = f":{mark.line + 1}" if mark else ""
            print(f"ERROR {file}{where} | {type(exc).__name__} | Tidak dinilai.")
            continue
        if not hits:
            print(f"{file} | Tidak ada kecocokan RL001 dengan metode ini.")
        for line, key in hits:
            note = ("Kandidat teks, periksa struktur." if args.method == "text" else
                    "Deklarasi izin luas. Izin efektif belum diketahui.")
            print(f"RL001 {file}:{line} | {key!r} | write-all | {note}")
            print("  Saran:", ADVICE)
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
