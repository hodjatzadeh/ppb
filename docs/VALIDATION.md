# Validation and release checks

From the repository root: `python -m pip install -e '.[test]'`, then `python -m pytest -ra`. The MP3 package test needs FFmpeg. To include a LibreOffice integration run, set `PPB_OFFICE_HELPER` to the path of a Python converter that accepts `source.pptx pdf output-dir`; the sandbox used the supplied office conversion helper. Normal app usage does not require that variable: install LibreOffice and PPB will look on PATH and in common Windows/macOS locations, or set `SOFFICE_BINARY`.

Manual Windows checks: import the basic XML, prepare and apply responses, export with the supplied layout and fonts, build with local assets, check the expected size and appearance in PDF, and hear each included MP3 start when entering the slide in slideshow mode. A package check alone does not establish playback. Use a real to-be-published template and confirm font redistribution permissions.

HTML smoke: open `site/index.html` from disk, generate/download a strategy prompt, confirm research refuses to proceed without the brief, generate a research prompt, upload a generated `.data_request.json`, and confirm its slide IDs and limits appear. No data or shell commands should leave the browser.

Public release gate: write a license, clear the supplied template/examples or use replacements, inspect files before pushing, and run the matrix on GitHub. CI has been configured but not remotely executed. An editable install from the source checkout is supported, not a self-contained installer or wheel with bundled template resources.
