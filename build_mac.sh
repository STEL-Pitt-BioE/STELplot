#!/bin/bash
# Build STELplot.app on macOS. Author: Daniel Shiwarski
# Run from the STELplot folder inside the activated stelplot environment.
set -e
cd "$(dirname "$0")"
python3 -m pip install pyinstaller
pyinstaller --noconfirm --clean --windowed --name STELplot \
    --osx-bundle-identifier edu.pitt.shiwarskilab.stelplot \
    --icon stelplot/icons/STEL_Plot.icns --add-data "stelplot/icons:stelplot/icons" \
    --add-data "stelplot/docs:stelplot/docs" --add-data "README.md:." \
    --hidden-import matplotlib.backends.backend_svg --hidden-import matplotlib.backends.backend_pdf \
    --hidden-import matplotlib.backends.backend_ps stelplot_app.py
# Put STELplot's version in the app (Finder, Get Info, crash reports), then re-sign the bundle
VERSION=$(python3 -c "import stelplot; print(stelplot.__version__)")
PLIST=dist/STELplot.app/Contents/Info.plist
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleVersion string $VERSION" "$PLIST" 2>/dev/null \
    || /usr/libexec/PlistBuddy -c "Set :CFBundleVersion $VERSION" "$PLIST"
codesign --force --deep --sign - dist/STELplot.app
echo "Done. The app is dist/STELplot.app (version $VERSION)"
