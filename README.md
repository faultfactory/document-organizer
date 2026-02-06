# Document Organizer

Automated document classification and organization using local LLM inference via Ollama.

## Features

- 📄 OCR text extraction from PDFs
- 🤖 LLM-powered document classification
- 📁 Intelligent directory structure generation
- 🎯 Customizable categories for specific use cases
- 📊 CSV output for review before file operations
- 🏠 Property-specific document routing

## Architecture
```
Scanner → Tiny11 VM (ScanSnap) → NAS folder
                                      ↓
                                Processing Container
                                      ↓
                                Ollama Server (Z4)
                                      ↓
                                CSV Classification
                                      ↓
                                Organized Folders
```

## Prerequisites

- Ollama server running with a model (tested with llama3.3:70b-instruct-q2_K)
- Python 3.7+
- `pdftotext` (from poppler-utils)

## Quick Start

### 1. Setup Configuration
```bash
cp config.example.json config.json
# Edit config.json with your settings
```

### 2. Install Dependencies
```bash
# Ubuntu/Debian
sudo apt install python3-pip poppler-utils
pip install -r requirements.txt

# Or use the Proxmox container script
./scripts/create_python_container.sh
```

### 3. Run
```bash
python document_organizer.py
```

The script will:
1. Connect to your Ollama server
2. Process PDFs in the input directory
3. Generate `document_proposals.csv` with organization suggestions
4. Display directory structure statistics

### 4. Review & Execute

Review the CSV, then create a separate script to execute the file moves based on approved classifications.

## Configuration

Edit `config.json`:
```json
{
  "ollama_url": "http://your-server:11434/api/generate",
  "model": "llama3.3:70b-instruct-q2_K",
  "input_dir": "/mnt/scans",
  "output_csv": "document_proposals.csv",
  "max_chars": 1000,
  "timeout": 600,
  "file_limit": null,
  "custom_categories": [
    "property_a",
    "property_b"
  ],
  "custom_directory_rules": {
    "property_a": "Documents related to first property",
    "property_b": "Documents related to second property"
  }
}
```

### Key Settings

- **custom_categories**: Add document types specific to your needs
- **custom_directory_rules**: Define routing logic for custom categories  
- **file_limit**: Set to a number for testing, `null` for full batch
- **max_chars**: OCR text sent to LLM (balance speed vs context)

## Infrastructure Scripts

### Proxmox Upgrade
```bash
./scripts/upgrade_proxmox.sh
```

Upgrades Proxmox VE to latest and installs dark mode theme.

### Python Processing Container
```bash
./scripts/create_python_container.sh
```

Creates LXC container with Python and dependencies pre-installed.

### Tiny11 VM for ScanSnap
```bash
./scripts/create_tiny11_vm.sh
```

Provisions VM for running ScanSnap Home software (always-on scanning).

## Workflow

1. **Scan**: Documents hit NAS folder via ScanSnap
2. **Classify**: Python script analyzes with Ollama
3. **Review**: Check CSV for accuracy
4. **Execute**: Move files to proposed directories
5. **Maintain**: Continuous scanning to organized structure

## Performance

With llama3.3:70b-instruct-q2_K on Intel Arc A770:
- ~50-100 seconds per document
- Batch of 200+ documents: 3-6 hours
- Perfect for overnight processing

## License

MIT

## Contributing

Issues and PRs welcome!
```

---

**`requirements.txt`:**
```
requests>=2.31.0