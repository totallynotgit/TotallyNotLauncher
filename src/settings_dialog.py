import os
import json
from PySide6.QtWidgets import QDialog, QFileDialog
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile

from paths import resource_path

MINECRAFT_DIR = os.path.join(os.path.expanduser("~"), ".totallynotlauncher")
SETTINGS_FILE = os.path.join(MINECRAFT_DIR, "launcher_settings.json")

DEFAULT_SETTINGS = {
    "ram_gb": 4,
    "java_path": "",
    "resolution_width": 854,
    "resolution_height": 480,
}


def load_settings():
    """Wczytuje ustawienia z pliku JSON. Jeśli plik nie istnieje, zwraca wartości domyślne."""
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            merged = DEFAULT_SETTINGS.copy()
            merged.update(data)
            return merged
        except Exception:
            return DEFAULT_SETTINGS.copy()
    return DEFAULT_SETTINGS.copy()


def save_settings(settings):
    """Zapisuje ustawienia do pliku JSON."""
    os.makedirs(MINECRAFT_DIR, exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)


def open_settings_dialog(parent):
    """Otwiera okno ustawień. Zwraca aktualne ustawienia (zapisane, jeśli kliknięto OK)."""
    ui_file_path = resource_path(os.path.join("ui", "settings_dialog.ui"))
    loader = QUiLoader()
    ui_file = QFile(ui_file_path)
    ui_file.open(QFile.ReadOnly)
    dialog = loader.load(ui_file, parent)
    ui_file.close()

    settings = load_settings()

    # Wypełnienie okna aktualnymi wartościami
    dialog.spin_ram.setValue(settings["ram_gb"])
    dialog.line_java_path.setText(settings["java_path"])
    dialog.spin_width.setValue(settings["resolution_width"])
    dialog.spin_height.setValue(settings["resolution_height"])

    def browse_java():
        path, _ = QFileDialog.getOpenFileName(dialog, "Wybierz plik wykonywalny Javy")
        if path:
            dialog.line_java_path.setText(path)

    dialog.btn_browse_java.clicked.connect(browse_java)

    # Przyciski OK/Anuluj z szablonu Designera są już podłączone do accept()/reject()
    result = dialog.exec()

    if result == QDialog.Accepted:
        settings["ram_gb"] = dialog.spin_ram.value()
        settings["java_path"] = dialog.line_java_path.text().strip()
        settings["resolution_width"] = dialog.spin_width.value()
        settings["resolution_height"] = dialog.spin_height.value()
        save_settings(settings)

    return settings
