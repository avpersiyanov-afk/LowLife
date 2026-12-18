"""Run from repository root with python -m apps.engineering.inventory."""

from pathlib import Path
import re
import subprocess
from .schema_v1 import meta, labels

out = Path("docs/engineering-base")
paths = (
    subprocess.check_output(["git", "-c", "core.quotepath=false", "ls-files", "-z"])
    .decode()
    .split("\0")
)
paths = sorted(
    set(paths)
    | {
        p.as_posix()
        for pattern in (
            "LowLife.tab/Tools.panel/*Engineering.pushbutton/*",
            "lib/lowlife/engineering*.py",
            "apps/engineering/**/*.py",
            "apps/engineering/static/*",
        )
        for p in Path(".").glob(pattern)
        if p.is_file()
    }
)
libraries = {
    Path(p).stem for p in paths if p.startswith("lib/lowlife/") and p.endswith(".py")
}
matrix = ["|Путь|Зависимости LowLife|Маркеры|", "|---|---|---|"]
signals = dict(
    ids="ElementId|type_id",
    keywords="keyword|classify|mask",
    settings="JsonStore|_settings",
    storage="DataStorage|ExtensibleStorage",
    web="http|WebRequest",
    cache="cache|кеш",
    exchange="xlsx|csv|export|import_",
    backup="backup|резерв",
    mappings="mapping|schematic",
    families="FamilySymbol|GetFamilySymbolIds",
    parameters="LookupParameter|get_Parameter",
)
for p in paths:
    if not p.endswith((".py", ".html", ".json", ".js", ".yaml")) or p.startswith(
        ("tests/", "docs/brand/")
    ):
        continue
    text = Path(p).read_text(encoding="utf-8-sig", errors="replace")
    refs = sorted(set(re.findall(r"\b\w+\b", text)) & libraries - {Path(p).stem})
    flags = [k for k, v in signals.items() if re.search(v, text, re.I)]
    matrix.append("|" + p + "|" + ", ".join(refs) + "|" + ", ".join(flags) + "|")
(out / "inventory.md").write_text("\n".join(matrix) + "\n", encoding="utf8")
erd = ["# Связи", "", "```mermaid", "erDiagram"]
dictionary = [
    "# Столбцы",
    "",
    "Звёздочка означает NOT NULL. Ссылка ведёт на первичный ключ.",
]
for t in meta.sorted_tables:
    dictionary.append("\n## " + t.name + " · " + labels.get(t.name, "Служебная") + "\n")
    erd.append("    " + t.name + " {")
    for col in t.primary_key:
        erd.append(
            "        " + str(col.type).split("(")[0].lower() + " " + col.name + " PK"
        )
    erd.append("    }")
    for c in t.c:
        dictionary.append(
            "- " + c.name + ("" if c.nullable else "*") + " — " + str(c.type)
        )
        for fk in c.foreign_keys:
            dictionary[-1] += " → " + fk.target_fullname
            erd.append(
                "    "
                + fk.column.table.name
                + (" |o" if c.nullable else " ||")
                + "--o{ "
                + t.name
                + " : "
                + c.name
            )
(out / "erd.md").write_text("\n".join(erd + ["```", ""]), encoding="utf8")
(out / "data-dictionary.md").write_text("\n".join(dictionary) + "\n", encoding="utf8")
print(len(matrix) - 2, sum(".pushbutton/script.py" in p for p in paths))
