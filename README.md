# DocAudit

Windows tool to check whether a scanned/photographed document has been fully filled out.

## How it works

1. Upload a blank template, a fully completed reference, and the document to check.
2. Click Scan.
3. DocAudit aligns the images, detects fields, and marks any incomplete fields in red.
4. Download the annotated image.

## Download

Latest Windows build: see [Releases](../../releases/latest) — `DocAudit.exe`.
A new build is published automatically on every push to `main`.

## Run from source

```
pip install -r requirements.txt
python src/main.py
```
