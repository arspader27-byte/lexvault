# ⚖ LexVault — Self-Hosted eDiscovery Platform

A complete, self-hosted eDiscovery platform for solo and small firm attorneys.
No per-GB fees. No cloud. Your data stays on your machine.

## Features

- **Document Ingestion** — PDF, Word, Excel, Email (.msg/.eml), images, text, RTF
- **Full-Text Search** — Powered by OpenSearch with keyword highlighting
- **OCR** — Automatic text extraction from scanned documents and images
- **Deduplication** — MD5/SHA hash-based exact duplicate detection
- **Review Workflow** — Code documents as Responsive/Non-Responsive/Privileged
- **Tagging** — Custom color-coded tags per matter
- **Bulk Actions** — Code multiple documents at once
- **Production Export** — Concordance DAT/OPT load files, Bates stamping, privilege log
- **CSV Export** — Spreadsheet export of all documents and coding

## Requirements

- **Docker Desktop** (Windows, Mac, or Linux)
  - Download: https://www.docker.com/products/docker-desktop/
- 8GB RAM recommended (4GB minimum)
- 20GB+ free disk space

## Quick Start

```bash
# 1. Unzip or clone to a folder
cd lexvault

# 2. Run setup (first run takes ~5-10 minutes to download images)
bash setup.sh

# 3. Open your browser
open http://localhost:8080
```

That's it. No other software needed.

## Usage Guide

### Creating a Matter
1. Click **+ New Matter** on the home page
2. Enter the matter name, number, and client name
3. Click **Create Matter**

### Uploading Documents
1. Open a matter and click **↑ Upload**
2. Optionally enter a custodian name (e.g. "John Smith" or "Acme Corp IT")
3. Drag files onto the drop zone or click to browse
4. Click **Upload Files**
5. Documents process in the background — the page updates automatically

### Reviewing Documents
1. Click any document in the list to open the review panel
2. Use the right-side coding panel to set:
   - **Review Status** — Reviewed / Needs Review / Unreviewed
   - **Responsiveness** — Responsive / Non-Responsive / Unknown
   - **Privilege** — Not Privileged / Privileged / Work Product / Redact
3. Add **tags** using the tag selector
4. Leave **notes** in the notes field

#### Keyboard Shortcuts (in review view)
| Key | Action |
|-----|--------|
| `→` or `n` | Next document |
| `←` or `p` | Previous document |
| `r` | Mark Reviewed |
| `u` | Mark Unreviewed |
| `1` | Mark Responsive |
| `2` | Mark Non-Responsive |
| `3` | Mark Privileged |

### Searching
- Use the search bar to search full text, metadata, custodians, and subjects
- Use sidebar filters to narrow by review status, responsiveness, privilege, tags, and date range
- Check **Exclude duplicates** to hide duplicate documents

### Producing Documents
1. Click **⚡ Produce** in the matter header
2. Set the Bates prefix (e.g. `SMITH` → `SMITH000001`)
3. Choose scope: Responsive only / All reviewed / All documents
4. Click **Generate Production**
5. Download the ZIP file containing:
   - `loadfile.dat` — Concordance load file
   - `imagelog.opt` — Image reference file
   - `privilege_log.csv` — Documents withheld for privilege
   - `NATIVES/` — Native files with Bates names
   - `TEXT/` — Extracted text files
   - `production_summary.txt` — Summary statistics

### Exporting to CSV
Click **⬇ CSV** to download a spreadsheet of all documents with metadata and coding.

## Data Storage

All data is stored in the `./data/` directory:
- `data/uploads/` — Uploaded native files
- `data/processed/` — Processing artifacts
- `data/exports/` — Generated productions and exports

**Back up the `./data/` directory** to preserve everything.

## Stopping and Starting

```bash
# Stop (data preserved)
docker compose down

# Start again
docker compose up -d

# View logs
docker compose logs -f app

# View all logs
docker compose logs -f
```

## Updating

```bash
docker compose down
git pull   # or replace files manually
docker compose up -d --build
```

## Troubleshooting

**Port 8080 already in use:**
Edit `docker-compose.yml` and change `"8080:80"` to another port like `"8888:80"`.

**Documents stuck in "Processing":**
```bash
docker compose logs app
```
Check for errors. Large files (especially scanned PDFs) can take several minutes.

**Search not working:**
OpenSearch may still be starting up. Wait 60 seconds and retry. Check with:
```bash
docker compose logs opensearch
```

**Out of disk space:**
Productions and uploads accumulate in `./data/`. Delete old export files in `data/exports/` to reclaim space.

## Architecture

| Component | Technology | Purpose |
|-----------|-----------|---------|
| Web App | Python / Flask | API + UI server |
| Database | PostgreSQL 15 | Document metadata, coding, tags |
| Search | OpenSearch 2.11 | Full-text search and faceting |
| Text Extraction | Apache Tika + pdfplumber | Document parsing |
| OCR | Tesseract | Scanned document text extraction |
| Proxy | Nginx | Static files + SSL termination |
| Containers | Docker Compose | One-command deployment |

## Security Notes

- LexVault is designed for **local or private network use only**
- Do not expose port 8080 to the public internet without adding authentication
- Passwords are auto-generated in `.env` on first run — do not share this file
- For remote access, use a VPN or SSH tunnel rather than opening a public port
