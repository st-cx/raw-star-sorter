# Building Photo Culling Studio

On Windows x64 use PowerShell 7, Python 3.13 and the complete Windows ExifTool distribution (the executable and its adjacent runtime folder). Run these commands from the repository root. The build target must be a new directory.

```powershell
python -m venv .venv
& .venv/Scripts/python.exe -m pip install -r studio/requirements.txt pyinstaller==6.22.3
& .venv/Scripts/python.exe studio/fetch_models.py studio/models
& .venv/Scripts/python.exe studio/fetch_bird_names.py studio/models
./studio/build.ps1 -Python .venv/Scripts/python.exe -Models studio/models -ExifToolDirectory D:/Tools/ExifTool -Destination "$env:TEMP/RawStarStudio-dist" -BuildDirectory "$env:TEMP/RawStarStudio-build"
```

The result is a portable `选片工作台` folder. Transfer the whole folder together. Before redistributing, review the third-party model and data terms in [模型与许可.txt](模型与许可.txt). The bundled bird classifier is for noncommercial use. The application can run manual review, fast quality analysis, original delivery and classic tools offline.
