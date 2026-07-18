import sys
import os
import subprocess
import minecraft_launcher_lib
from PySide6.QtWidgets import QApplication, QMainWindow, QListWidgetItem, QMessageBox, QPlainTextEdit
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile, QThread, Signal, Qt
from PySide6.QtGui import QFont

from settings_dialog import load_settings, open_settings_dialog
from instance_dialog import open_new_instance_dialog
import instances
from paths import resource_path

# Import zasobów (obrazki, ikonki) skompilowanych z ui/resources.qrc przez pyside6-rcc.
# Sam import "aktywuje" zasoby - dzięki temu ścieżki typu ":/tlo.jpg" zaczynają działać.
# WAŻNE: ten plik trzeba wygenerować komendą (za każdym razem gdy zmienisz resources.qrc):
#   pyside6-rcc ui/resources.qrc -o src/resources_rc.py
import resources_rc  # noqa: F401

# Folder, w którym launcher trzyma współdzielone pliki wersji Minecrafta (jar, biblioteki)
# Zapisy, mody itd. są osobne dla każdej paczki - patrz instances.py
MINECRAFT_DIR = os.path.join(os.path.expanduser("~"), ".totallynotlauncher")

# Twój nick, którym będziesz grać (offline mode - bez logowania Microsoft, na razie)
USERNAME = "TNLBeta"


class InstallThread(QThread):
    """
    Wątek instalujący paczkę w tle.
    Dla loader="vanilla" instaluje zwykłą wersję Minecrafta.
    Dla innych loaderów (fabric/forge/quilt/neoforge) instaluje mod loader
    dla danej wersji vanilla - biblioteka sama dociągnie wersję bazową, jeśli jej brak.
    """

    progress_update = Signal(int, int, str)  # aktualny postęp, maksimum, opis
    # Przekazuje identyfikator wersji, którego trzeba użyć do URUCHOMIENIA gry
    # (dla loaderów to NIE jest to samo co version_id, np. "fabric-loader-0.16.14-1.21")
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, version_id, loader="vanilla"):
        super().__init__()
        self.version_id = version_id
        self.loader = loader
        self._max = 100

    def run(self):
        try:
            callback = {
                "setStatus": lambda text: self.progress_update.emit(-1, -1, text),
                "setProgress": lambda value: self.progress_update.emit(value, self._max, ""),
                "setMax": lambda value: self._set_max(value),
            }

            # Zawsze najpierw instalujemy zwykłą (vanilla) wersję - niezależnie od loadera.
            # To przy okazji pobiera oficjalną Javę Mojanga, dopasowaną do tej wersji gry,
            # więc gracz NIE musi mieć Javy zainstalowanej samodzielnie w systemie.
            minecraft_launcher_lib.install.install_minecraft_version(
                self.version_id, MINECRAFT_DIR, callback=callback
            )

            if self.loader == "vanilla":
                launch_version_id = self.version_id
            else:
                # Forge/NeoForge uruchamiają swój instalator PRZEZ Javę - bez wskazania jej
                # ścieżki próbują użyć gołej komendy "java", która może nie istnieć w systemie
                # (stąd błąd "WinError 2: nie można odnaleźć określonego pliku" na Windowsie).
                # Wskazujemy więc jawnie Javę, którą pobraliśmy krok wyżej dla samej gry.
                java_path = None
                runtime_info = minecraft_launcher_lib.runtime.get_version_runtime_information(
                    self.version_id, MINECRAFT_DIR
                )
                if runtime_info is not None:
                    java_path = minecraft_launcher_lib.runtime.get_executable_path(
                        runtime_info["name"], MINECRAFT_DIR
                    )

                mod_loader = minecraft_launcher_lib.mod_loader.get_mod_loader(self.loader)
                launch_version_id = mod_loader.install(
                    self.version_id, MINECRAFT_DIR, callback=callback, java=java_path
                )

            self.finished_ok.emit(launch_version_id)
        except Exception as e:
            self.failed.emit(str(e))

    def _set_max(self, value):
        self._max = value if value > 0 else 100


class GameProcessThread(QThread):
    """Czyta logi (stdout/stderr) uruchomionej gry linia po linii i czeka aż proces się zakończy."""

    log_line = Signal(str)
    game_exited = Signal()

    def __init__(self, process):
        super().__init__()
        self.process = process

    def run(self):
        # Czytamy linie na bieżąco, dopóki proces pisze do stdout (czyli działa)
        for line in iter(self.process.stdout.readline, ""):
            self.log_line.emit(line.rstrip("\n"))
        # Gdy pętla się skończy (pipe zamknięty), proces już się kończy - domykamy go
        self.process.wait()
        self.game_exited.emit()


class ConsoleWindow(QMainWindow):
    """Osobne okno pokazujące logi uruchomionej gry na żywo, od startu do zamknięcia."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Konsola - TotallyNotLauncher")
        self.resize(800, 500)

        self.text_console = QPlainTextEdit()
        self.text_console.setReadOnly(True)
        self.text_console.setStyleSheet("background-color: #1e1e1e; color: #dcdcdc;")

        font = QFont("Monospace")
        font.setStyleHint(QFont.TypeWriter)
        self.text_console.setFont(font)

        self.setCentralWidget(self.text_console)

    def clear_log(self):
        self.text_console.clear()

    def append_log(self, line):
        self.text_console.appendPlainText(line)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        # Ścieżka do pliku .ui stworzonego w Qt Designerze
        ui_file_path = resource_path(os.path.join("ui", "main_window.ui"))

        # Wczytanie layoutu z pliku .ui
        loader = QUiLoader()
        ui_file = QFile(ui_file_path)
        ui_file.open(QFile.ReadOnly)
        self.ui = loader.load(ui_file, self)
        ui_file.close()

        # Ustawiamy wczytany widget jako zawartość okna
        self.setCentralWidget(self.ui.centralwidget)
        self.setWindowTitle("TotallyNotLauncher")

        # Startowy rozmiar okna - żeby wszystkie przyciski były od razu widoczne
        self.resize(1159, 650)

        self.install_thread = None
        self.current_instance = None  # nazwa aktualnie wybranej paczki
        self.game_process = None  # subprocess.Popen uruchomionej gry (None = gra nie działa)
        self.game_watch_thread = None
        self.console_window = ConsoleWindow()

        # Podłączenie przycisków
        self.ui.btn_play.clicked.connect(self.on_play_clicked)
        self.ui.btn_settings.clicked.connect(self.on_settings_clicked)
        self.ui.btn_console.clicked.connect(self.on_console_clicked)
        self.ui.btn_add_instance.clicked.connect(self.on_add_instance_clicked)
        self.ui.btn_delete_instance.clicked.connect(self.on_delete_instance_clicked)
        self.ui.btn_open_folder.clicked.connect(self.on_open_folder_clicked)
        self.ui.list_instances.currentTextChanged.connect(self.on_instance_selected)

        # Na start: brak wybranej paczki - blokujemy GRAJ
        self.ui.btn_play.setEnabled(False)
        self.ui.label_title.setText("Wybierz lub dodaj paczkę")
        self.ui.label_status.setText("Brak wybranej paczki")

        # Wczytanie listy paczek zapisanych na dysku
        self.refresh_instance_list()

    def refresh_instance_list(self, select_name=None):
        """Wczytuje listę paczek z dysku do list_instances. Opcjonalnie zaznacza daną paczkę."""
        self.ui.list_instances.clear()
        for name in instances.list_instances():
            self.ui.list_instances.addItem(QListWidgetItem(name))

        if select_name:
            matching = self.ui.list_instances.findItems(select_name, Qt.MatchExactly)
            if matching:
                self.ui.list_instances.setCurrentItem(matching[0])

    def on_instance_selected(self, name):
        if not name:
            self.current_instance = None
            self.ui.btn_play.setEnabled(False)
            return

        try:
            manifest = instances.load_manifest(name)
        except Exception as e:
            self.ui.label_status.setText(f"Błąd wczytywania paczki: {e}")
            return

        self.current_instance = name
        self.ui.label_title.setText(manifest["name"])
        loader = manifest.get("loader", "vanilla")
        loader_info = "" if loader == "vanilla" else f" ({loader})"
        self.ui.label_status.setText(f"Wersja: {manifest['minecraft_version']}{loader_info}")
        self.ui.btn_play.setEnabled(True)

    def on_open_folder_clicked(self):
        if not self.current_instance:
            self.ui.label_status.setText("Najpierw wybierz paczkę!")
            return
        instances.open_instance_folder(self.current_instance)

    def on_add_instance_clicked(self):
        new_name = open_new_instance_dialog(self)
        if new_name:
            self.refresh_instance_list(select_name=new_name)

    def on_delete_instance_clicked(self):
        if not self.current_instance:
            self.ui.label_status.setText("Najpierw wybierz paczkę do usunięcia!")
            return

        answer = QMessageBox.question(
            self,
            "Usuń paczkę",
            f"Czy na pewno chcesz usunąć paczkę '{self.current_instance}'?\n"
            "Usunięte zostaną też wszystkie zapisy i mody tej paczki. Tej operacji nie da się cofnąć.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        instances.delete_instance(self.current_instance)
        self.current_instance = None
        self.ui.label_title.setText("Wybierz lub dodaj paczkę")
        self.ui.label_status.setText("Brak wybranej paczki")
        self.ui.btn_play.setEnabled(False)
        self.refresh_instance_list()

    def on_play_clicked(self):
        # Jeśli gra już działa - ten klik ma ją zatrzymać (hard kill)
        if self.game_process is not None:
            self.stop_game()
            return

        if not self.current_instance:
            self.ui.label_status.setText("Najpierw wybierz paczkę!")
            return

        manifest = instances.load_manifest(self.current_instance)
        version_id = manifest["minecraft_version"]
        loader = manifest.get("loader", "vanilla")

        self.ui.btn_play.setEnabled(False)
        self.ui.progress_bar.setValue(0)
        label = version_id if loader == "vanilla" else f"{version_id} ({loader})"
        self.ui.label_status.setText(f"Przygotowywanie {label}...")

        self.install_thread = InstallThread(version_id, loader)
        self.install_thread.progress_update.connect(self.on_progress_update)
        self.install_thread.finished_ok.connect(self.on_install_finished)
        self.install_thread.failed.connect(self.on_install_failed)
        self.install_thread.start()

    def stop_game(self):
        if self.game_process is not None:
            self.game_process.kill()  # SIGKILL - twarde ubicie procesu
        self.ui.btn_play.setEnabled(False)
        self.ui.label_status.setText("Zatrzymywanie gry...")

    def on_game_exited(self):
        self.game_process = None
        self.game_watch_thread = None
        self.ui.btn_play.setText("GRAJ")
        self.ui.btn_play.setEnabled(True)
        self.ui.label_status.setText("Gotowy do gry")

    def on_progress_update(self, value, max_value, text):
        if text:
            self.ui.label_status.setText(text)
        if value >= 0 and max_value > 0:
            self.ui.progress_bar.setMaximum(max_value)
            self.ui.progress_bar.setValue(value)

    def on_install_finished(self, version_id):
        self.ui.label_status.setText("Uruchamianie gry...")
        self.launch_minecraft(version_id)
        self.ui.btn_play.setEnabled(True)
        self.ui.label_status.setText(f"Gra uruchomiona ({version_id})")
        self.ui.progress_bar.setValue(0)

    def on_install_failed(self, error_message):
        self.ui.btn_play.setEnabled(True)
        self.ui.label_status.setText(f"Błąd instalacji: {error_message}")

    def on_settings_clicked(self):
        open_settings_dialog(self)

    def on_console_clicked(self):
        self.console_window.show()
        self.console_window.raise_()
        self.console_window.activateWindow()

    def launch_minecraft(self, version_id):
        settings = load_settings()

        options = minecraft_launcher_lib.utils.generate_test_options()
        options["username"] = USERNAME
        options["uuid"] = ""
        options["token"] = ""

        # Każda paczka ma własny folder na zapisy i mody
        options["gameDirectory"] = instances.get_instance_dir(self.current_instance)

        # RAM - ustawiamy minimalną i maksymalną wielkość sterty JVM na tę samą wartość
        ram_gb = settings.get("ram_gb", 4)
        options["jvmArguments"] = [f"-Xmx{ram_gb}G", f"-Xms{ram_gb}G"]

        # Własna ścieżka do Javy (jeśli podana - inaczej użyta zostanie domyślna z systemu)
        java_path = settings.get("java_path", "").strip()
        if java_path:
            options["executablePath"] = java_path

        # Rozdzielczość okna gry
        options["customResolution"] = True
        options["resolutionWidth"] = str(settings.get("resolution_width", 854))
        options["resolutionHeight"] = str(settings.get("resolution_height", 480))

        command = minecraft_launcher_lib.command.get_minecraft_command(
            version_id, MINECRAFT_DIR, options
        )

        self.console_window.clear_log()
        self.game_process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=instances.get_instance_dir(self.current_instance),
        )

        # Wątek w tle czyta logi na bieżąco i czeka aż gra się zamknie
        self.game_watch_thread = GameProcessThread(self.game_process)
        self.game_watch_thread.log_line.connect(self.console_window.append_log)
        self.game_watch_thread.game_exited.connect(self.on_game_exited)
        self.game_watch_thread.start()

        self.ui.btn_play.setText("ZATRZYMAJ")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
