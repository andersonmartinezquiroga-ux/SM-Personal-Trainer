"""Validate the WORK 050 C01-C24 inventory document without network access."""
from pathlib import Path
import re
import sys

document = Path(__file__).with_name("RELEVO-050.md")
text = document.read_text(encoding="utf-8")
expected = [f"C{i:02d}" for i in range(1, 25)]
matches = list(re.finditer(r"(?m)^## (C\d{2}) — .+$", text))
ids = [m.group(1) for m in matches]
errors = []

if ids != expected:
    errors.append(f"IDs/order mismatch: expected {expected}, got {ids}")

required = (
    "Dependencias",
    "Estado",
    "Responsable",
    "Evidencia/pruebas",
    "Criterio de aceptación",
    "Plan de cierre",
)

for index, match in enumerate(matches):
    current = match.group(1)
    end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
    section = text[match.end():end]
    for field in required:
        found = re.search(rf"(?m)^- {re.escape(field)}: (.+)$", section)
        if not found or not found.group(1).strip():
            errors.append(f"{current}: missing {field}")
    dep_match = re.search(r"(?m)^- Dependencias: (.+)$", section)
    if dep_match:
        deps = re.findall(r"C\d{2}", dep_match.group(1))
        if len(deps) != len(set(deps)):
            errors.append(f"{current}: duplicate dependency")
        for dep in deps:
            if dep not in expected:
                errors.append(f"{current}: unknown dependency {dep}")
            if dep == current:
                errors.append(f"{current}: self dependency")

if errors:
    print("FAIL — component inventory validation")
    for error in errors:
        print(" - " + error)
    sys.exit(1)

print(
    "PASS — 24/24 IDs únicos y ordenados; 24/24 fichas contienen "
    "dependencias, estado, responsable, evidencia, criterio de aceptación "
    "y plan de cierre; dependencias válidas y sin autorreferencias."
)
