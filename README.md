# DocAudit

Windows tool to check whether a scanned/photographed document has been fully filled out.

## How it works

**Document Library tab** — add each document type once: upload its blank template
and a fully completed reference, give it a name, and DocAudit stores both
permanently (in `%APPDATA%/DocAudit/library`) along with a fingerprint of the page.

**Check a Scan tab** — upload any new scan or photo. DocAudit recognizes which
stored document type it matches, aligns it, detects fields, and marks any
incomplete fields in red. Download the annotated image.

There's no limit on how many document types you store, and no need to re-upload
the blank/filled reference every time — once a document type is in the library,
DocAudit remembers it.

## Download

Latest Windows build: see [Releases](../../releases/latest) — `DocAudit.exe`.
A new build is published automatically on every push to `main`.

## Run from source

```
pip install -r requirements.txt
python src/main.py
```
