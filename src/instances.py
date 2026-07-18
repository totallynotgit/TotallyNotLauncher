import os
import sys
import json
import shutil
import subprocess

INSTANCES_DIR = os.path.join(os.path.expanduser("~"), ".totallynotlauncher", "instances")


def list_instances():
    """Zwraca posortowaną listę nazw paczek (na podstawie folderów)."""
    if not os.path.exists(INSTANCES_DIR):
        return []
    return sorted([
        name for name in os.listdir(INSTANCES_DIR)
        if os.path.isdir(os.path.join(INSTANCES_DIR, name))
    ])


def get_instance_dir(name):
    return os.path.join(INSTANCES_DIR, name)


def get_manifest_path(name):
    return os.path.join(get_instance_dir(name), "manifest.json")


def load_manifest(name):
    """Wczytuje manifest.json danej paczki (wersja MC, loader, lista modów)."""
    with open(get_manifest_path(name), "r", encoding="utf-8") as f:
        return json.load(f)


def create_instance(name, version_id, loader="vanilla"):
    """
    Tworzy nową paczkę: folder + manifest.json + podfolder na mody.
    Zwraca False, jeśli paczka o tej nazwie już istnieje (nie nadpisujemy).
    """
    instance_dir = get_instance_dir(name)
    if os.path.exists(instance_dir):
        return False

    os.makedirs(instance_dir, exist_ok=True)
    os.makedirs(os.path.join(instance_dir, "mods"), exist_ok=True)

    manifest = {
        "name": name,
        "minecraft_version": version_id,
        "loader": loader,
        "mods": [],  # listę modów z Modrintha uzupełnimy w kolejnym kroku
    }

    with open(get_manifest_path(name), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    return True


def delete_instance(name):
    """Usuwa paczkę (cały folder wraz z zapisami i modami). Nieodwracalne!"""
    instance_dir = get_instance_dir(name)
    if os.path.exists(instance_dir):
        shutil.rmtree(instance_dir)
        return True
    return False


def open_instance_folder(name):
    """
    Otwiera folder paczki w domyślnym eksploratorze plików systemu.
    Działa na Windows, macOS i Linuksie - każdy ma inną komendę do tego.
    """
    path = get_instance_dir(name)
    if not os.path.exists(path):
        return False

    if sys.platform == "win32":
        # os.startfile istnieje TYLKO na Windowsie - to wbudowany sposób
        # otwierania plików/folderów tak, jakby kliknięto je w Eksploratorze
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        # Linux (i większość innych uniksowych systemów) - standard freedesktop.org
        subprocess.Popen(["xdg-open", path])

    return True
