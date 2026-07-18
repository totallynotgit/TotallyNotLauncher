import os
import minecraft_launcher_lib
from PySide6.QtWidgets import QDialog, QMessageBox
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile

import instances
from paths import resource_path


def open_new_instance_dialog(parent):
    """Otwiera okno tworzenia nowej paczki. Zwraca nazwę utworzonej paczki albo None."""
    ui_file_path = resource_path(os.path.join("ui", "new_instance_dialog.ui"))
    loader = QUiLoader()
    ui_file = QFile(ui_file_path)
    ui_file.open(QFile.ReadOnly)
    dialog = loader.load(ui_file, parent)
    ui_file.close()

    # Ogranicza liczbę widocznych naraz pozycji w rozwijanej liście (reszta przewijana scrollem)
    # - bez tego combo_new_version (60+ wersji Minecrafta) próbowało zmieścić wszystko naraz
    dialog.combo_new_version.setMaxVisibleItems(12)
    dialog.combo_loader.setMaxVisibleItems(12)

    # Wszystkie oficjalne wydania Minecrafta (używane dla trybu Vanilla)
    try:
        versions = minecraft_launcher_lib.utils.get_version_list()
        all_release_versions = [v["id"] for v in versions if v["type"] == "release"]
    except Exception as e:
        QMessageBox.warning(parent, "Błąd", f"Nie udało się pobrać listy wersji: {e}")
        return None

    def update_version_list():
        """Filtruje combo_new_version tak, żeby pokazywać tylko wersje wspierane przez wybrany loader."""
        loader_id = dialog.combo_loader.currentText().strip().lower()

        dialog.combo_new_version.clear()

        if loader_id == "vanilla":
            dialog.combo_new_version.addItems(all_release_versions)
            return

        try:
            mod_loader = minecraft_launcher_lib.mod_loader.get_mod_loader(loader_id)
            supported_versions = set(mod_loader.get_minecraft_versions(True))
        except Exception as e:
            QMessageBox.warning(parent, "Błąd", f"Nie udało się pobrać wersji dla {loader_id}: {e}")
            return

        # Pokazujemy tylko wersje, które są zarówno oficjalnym release'em, jak i wspierane przez loader
        filtered = [v for v in all_release_versions if v in supported_versions]
        dialog.combo_new_version.addItems(filtered)

    # Za każdym razem, gdy zmienisz loader, lista wersji się odświeży
    dialog.combo_loader.currentTextChanged.connect(update_version_list)
    update_version_list()  # wypełnienie od razu dla domyślnie zaznaczonego loadera

    if dialog.exec() != QDialog.Accepted:
        return None

    name = dialog.line_instance_name.text().strip()
    version_id = dialog.combo_new_version.currentText()
    loader_display = dialog.combo_loader.currentText()  # np. "Vanilla", "Fabric"...
    loader = loader_display.strip().lower()  # "vanilla", "fabric", "forge", "quilt", "neoforge"

    if not name:
        QMessageBox.warning(parent, "Błąd", "Podaj nazwę paczki.")
        return None

    if not version_id:
        QMessageBox.warning(parent, "Błąd", f"Brak dostępnych wersji dla loadera {loader_display}.")
        return None

    success = instances.create_instance(name, version_id, loader=loader)
    if not success:
        QMessageBox.warning(parent, "Błąd", f"Paczka o nazwie '{name}' już istnieje.")
        return None

    return name
