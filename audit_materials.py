"""Detecta PDFs idênticos sem alterar a coleção e sem conexão com o banco."""
import argparse
from collections import defaultdict
from hashlib import file_digest
from pathlib import Path
import json
import sys
import os


def inspect(roots):
    sizes = defaultdict(set)
    errors = []
    for root in roots:
        for base, _, names in os.walk(root, onerror=lambda e: errors.append(str(e))):
            for name in names:
                if not name.lower().endswith(".pdf"):
                    continue
                path = Path(base) / name
                try:
                    if not path.is_symlink() and path.is_file():
                        sizes[path.stat().st_size].add(path)
                except OSError as exc:
                    errors.append(str(exc))
    groups = defaultdict(list)
    for size, paths in sizes.items():
        if size and len(paths) > 1:
            for path in sorted(paths):
                try:
                    with path.open("rb") as source:
                        digest = file_digest(source, "sha256").hexdigest()
                    groups[digest].append(str(path))
                except OSError as exc:
                    errors.append(str(exc))
    copies = [paths for paths in groups.values() if len(paths) > 1]
    return dict(pdfs=sum(map(len, sizes.values())), empty=len(sizes[0]),
                duplicate_groups=len(copies), extra_copies=sum(len(g)-1 for g in copies),
                errors=errors, groups=copies)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args()
    if not all(p.is_dir() for p in args.folders):
        parser.error("Confira os caminhos das pastas")
    result = inspect({p.resolve() for p in args.folders})
    for key in ("pdfs", "empty", "duplicate_groups", "extra_copies"):
        print(key, result[key], file=sys.stderr)
    print("Erros de leitura:", len(result["errors"]), file=sys.stderr)
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
