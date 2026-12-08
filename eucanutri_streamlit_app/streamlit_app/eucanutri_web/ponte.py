"""Ponte para a lógica de domínio da desktop_app, sem Qt e sem alterar desktop_app/.

1. Põe desktop_app/ no sys.path, para importar `eucanutri_app.chave`, `dominio`, `relatorio`, `sync`, `dados`.
2. `eucanutri_app.relatorio.pdf` importa as cores de `eucanutri_app.ui.tema`, que importa PySide6. Aqui o módulo
   `eucanutri_app.ui.tema` é criado a partir do próprio ficheiro tema.py, sem as linhas `from PySide6 ...`:
   as cores continuam a vir de um só sítio (desktop_app) e o Streamlit não precisa do Qt.
   As funções de tema.py que usam Qt ficam definidas mas nunca são chamadas aqui.

Importar este módulo antes de qualquer `eucanutri_app.*`.
"""
import sys
import types
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]
DESKTOP_APP = RAIZ_REPO / "desktop_app"
TEMA_DESKTOP = DESKTOP_APP / "eucanutri_app" / "ui" / "tema.py"
FONTES_DESKTOP = DESKTOP_APP / "eucanutri_app" / "ui" / "fontes"

if not DESKTOP_APP.is_dir():
    raise ImportError(f"Pasta desktop_app não encontrada em {DESKTOP_APP}: a streamlit_app reutiliza a sua lógica.")

if str(DESKTOP_APP) not in sys.path:
    sys.path.insert(0, str(DESKTOP_APP))


def _tema_sem_qt() -> types.ModuleType:
    import eucanutri_app.ui  # noqa: F401  (pacote vazio; garante o módulo pai)

    fonte = "\n".join(l for l in TEMA_DESKTOP.read_text(encoding="utf-8").splitlines()
                      if not l.lstrip().startswith(("from PySide6", "import PySide6")))
    modulo = types.ModuleType("eucanutri_app.ui.tema")
    modulo.__file__ = str(TEMA_DESKTOP)
    # Nomes Qt usados só em anotações e dentro de funções que a web nunca chama.
    for nome in ("QApplication", "QFontDatabase", "QIcon"):
        modulo.__dict__[nome] = object
    exec(compile(fonte, str(TEMA_DESKTOP), "exec"), modulo.__dict__)
    return modulo


if "eucanutri_app.ui.tema" not in sys.modules:
    sys.modules["eucanutri_app.ui.tema"] = _tema_sem_qt()

tema_desktop = sys.modules["eucanutri_app.ui.tema"]
