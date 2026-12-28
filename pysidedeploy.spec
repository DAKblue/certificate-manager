[app]
title = CertificateManager
project_dir = .
input_file = desktop_main.py
exec_directory = dist
project_file = pyproject.toml
icon = app.ico

[python]
python_path =
packages = Nuitka[onefile]

[qt]
modules = Core,Gui,Widgets
plugins = platforminputcontexts,platforms,imageformats
qml_files =
excluded_qml_plugins =

[nuitka]
mode = onefile
extra_args = --quiet --noinclude-qt-translations --windows-console-mode=disable --assume-yes-for-downloads --include-data-dir=desktop_ui/assets=desktop_ui/assets
