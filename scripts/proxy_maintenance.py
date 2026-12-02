"""Publish a small maintenance page for a host-side reverse proxy."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from string import Template

_TEMPLATE = Path(__file__).resolve().parents[1] / "deploy" / "nginx" / "maintenance.html"
_TEXT = {
    "backup": ("Datensicherung läuft", "Die SEO-Werkbank pausiert während der Sicherung."),
    "restart_app": ("App-Neustart läuft", "Die SEO-Werkbank startet gerade neu."),
    "update": ("Update läuft", "Die SEO-Werkbank wird auf den neuen Stand gebracht."),
    "failed": ("Anwendung derzeit nicht verfügbar", "Nach der Wartung ist die Anwendung noch nicht einsatzbereit."),
}


def publish_page(path: Path, phase: str) -> None:
    title, description = _TEXT[phase]
    html = Template(_TEMPLATE.read_text(encoding="utf-8")).substitute(title=title, description=description)
    fd, filename = tempfile.mkstemp(dir=path.parent, prefix=".maintenance-")
    temporary = Path(filename)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(html)
        if os.name == "posix":
            temporary.chmod(0o644)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
