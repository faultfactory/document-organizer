import requests
from pathlib import Path
import csv
import time
import sys
import json
from collections import defaultdict

def load_config():
    """Load configuration from config.json"""
    config_path = Path("config.json")
    if not config_path.exists():
        print("ERROR: config.json not found!")
        print("Copy config.example.json to config.json and customize it.")
        sys.exit(1)
    
    with open(config_path) as f:
        return json.load(f)

# Load configuration
CONFIG = load_config()

OLLAMA_URL = CONFIG["ollama_url"]
MODEL = CONFIG["model"]
INPUT_DIR = Path(CONFIG["input_dir"])
OUTPUT_CSV = Path(CONFIG["output_csv"])
MAX_CHARS = CONFIG["max_chars"]
TIMEOUT = CONFIG["timeout"]
FILE_LIMIT = CONFIG.get("file_limit")

# ----------------------------

def test_ollama():
    print("Testing Ollama server...")
    try:
        base_url = OLLAMA_URL.replace("/api/generate", "/api/tags")
        r = requests.get(base_url, timeout=5)
        print(f"Ollama reachable. Available models: {[m['name'] for m in r.json()['models']]}\n")
    except Exception as e:
        print(f"Ollama not reachable: {e}")
        sys.exit(1)

# ----------------------------

def build_prompt(text, session_dirs, config):
    """Build the analysis prompt with custom categories"""
    
    dirs_context = ""
    if session_dirs:
        dirs_context = f"\nDirectories created so far (for reference only - create new ones as needed):\n{json.dumps(list(session_dirs.keys()), indent=2)}\n"
    
    # Build type list with custom categories
    base_types = [
        "invoice", "receipt", "contract", "tax_document", "medical", 
        "utility_bill", "bank_statement", "insurance", "letter", 
        "employment", "education", "legal", "government", "personal", "other"
    ]
    custom_types = config.get("custom_categories", [])
    all_types = base_types + custom_types
    type_list = "|".join(all_types)
    
    # Build custom directory examples
    custom_rules = config.get("custom_directory_rules", {})
    custom_examples = "\n".join([
        f"   - {key}: {desc}" 
        for key, desc in custom_rules.items()
    ])
    
    prompt = f"""Analyze this scanned document. The text may contain OCR errors - focus on recognizable patterns.

{dirs_context}

Document text (OCR output, may contain errors):
{text}

Respond ONLY with valid JSON:
{{
  "type": "{type_list}",
  "date": "YYYY-MM-DD or null",
  "vendor": "company/sender name or null",
  "filename": "descriptive_name.pdf",
  "directory": "appropriate/path/with_year",
  "confidence": 0.0-1.0,
  "notes": "brief explanation"
}}

Rules:
- Infer meaning despite OCR errors
- Use lowercase with underscores for filename
- Directory should be hierarchical (2-3 levels)
- Reuse existing directories only when appropriate but do not limit yourself to what already exists
- Below confidence 0.6, set directory to "uncategorized/needs_review"
- Date format must be YYYY-MM-DD
- If OCR is very poor, lower confidence score
- No markdown, no explanation, ONLY the JSON object

CRITICAL RULES FOR DIRECTORY CREATION:
1. Create directories that match the document type logically
2. Examples of good directory structures:
   - Insurance docs: insurance/auto/2023, insurance/home/2024, insurance/health/2023
   - Tax docs: taxes/federal/2023, taxes/state/2024
   - Medical: medical/bills/2023, medical/insurance/2024, medical/records/2023
   - Utilities: utilities/electric/2023, utilities/gas/2024
   - Financial: banking/statements/2023, investments/2024
   - Legal: legal/contracts/2023, legal/correspondence/2024
   - Education: education/transcripts, education/financial_aid/2023
   - Employment: employment/paystubs/2023, employment/benefits/2024
{custom_examples}
3. DO NOT force unrelated documents into existing directories
4. If confidence < 0.6, use directory: "uncategorized/needs_review"
5. Always include year in directory if date is known
6. Use document type as primary category, then subcategory, then year"""

    return prompt

def analyze_document(text, session_dirs):
    """Ask the LLM to analyze document and propose organization."""
    
    prompt = build_prompt(text, session_dirs, CONFIG)
    
    print("\n--- ANALYZING ---")
    print(f"Sending request to Ollama... (timeout={TIMEOUT}s)")
    start_time = time.time()
    
    try:
        r = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "prompt": prompt,
                "options": {
                    "num_predict": 300,
                    "temperature": 0.3
                },
                "stream": False
            },
            timeout=TIMEOUT
        )
        
        elapsed = time.time() - start_time
        print(f"Response received in {elapsed:.1f}s")
        
        response_text = r.json()["response"].strip()
        
        # Extract JSON from response
        start = response_text.find('{')
        end = response_text.rfind('}') + 1
        
        if start >= 0 and end > start:
            json_str = response_text[start:end]
            result = json.loads(json_str)
            return result
        else:
            print(f"WARNING: Could not find JSON in response: {response_text[:200]}")
            return None
            
    except json.JSONDecodeError as e:
        print(f"JSON parse error: {e}")
        print(f"Response was: {response_text[:500]}")
        return None
    except Exception as e:
        print(f"Request error: {e}")
        return None

# ----------------------------

import subprocess
import re

def clean_text(text):
    text = text.replace("\x00", " ")
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def extract_text(path):
    """Extract text from PDF or text file"""
    if path.suffix.lower() == ".pdf":
        try:
            result = subprocess.run(
                ["pdftotext", str(path), "-"],
                capture_output=True,
                text=True,
                timeout=30
            )
            raw = result.stdout
        except Exception as e:
            print(f"pdftotext failed: {e}")
            raw = ""
    else:
        raw = path.read_text(errors="ignore")

    cleaned = clean_text(raw)
    sliced = cleaned[:MAX_CHARS]

    print(f"Extracted {len(sliced)} chars")
    print(f"Sample: {sliced[:200]}...")

    if len(sliced.strip()) < 50:
        print("WARNING: Very little text extracted")

    return sliced

# ----------------------------

def main():
    test_ollama()
    
    rows = []
    session_dirs = defaultdict(int)
    batch_start = time.time()
    
    files = [f for f in INPUT_DIR.iterdir() if f.is_file()]
    total_files = len(files)
    
    if FILE_LIMIT:
        files = files[:FILE_LIMIT]
    
    print(f"\nProcessing {len(files)} of {total_files} files...\n")
    
    for idx, file in enumerate(files, 1):
        print(f"\n{'='*60}")
        print(f"[{idx}/{len(files)}] {file.name}")
        
        start = time.time()
        
        try:
            text = extract_text(file)
            result = analyze_document(text, session_dirs)
            
            if result:
                session_dirs[result['directory']] += 1
                elapsed = time.time() - start
                
                print(f"Type:       {result['type']}")
                print(f"Date:       {result['date']}")
                print(f"Vendor:     {result['vendor']}")
                print(f"Filename:   {result['filename']}")
                print(f"Directory:  {result['directory']}")
                print(f"Confidence: {result['confidence']:.2f}")
                print(f"Notes:      {result['notes']}")
                print(f"Time:       {elapsed:.1f}s")
                
                rows.append([
                    file.name,
                    result['type'],
                    result['date'] or '',
                    result['vendor'] or '',
                    result['filename'],
                    result['directory'],
                    result['confidence'],
                    result['notes']
                ])
            else:
                print("ERROR: No valid result")
                rows.append([file.name, "ERROR", "", "", "", "", 0, "Failed to parse"])
                
        except Exception as e:
            print(f"ERROR: {e}")
            rows.append([file.name, "ERROR", "", "", "", "", 0, str(e)])
    
    total = time.time() - batch_start
    
    with open(OUTPUT_CSV, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "original_filename",
            "document_type", 
            "date",
            "vendor",
            "proposed_filename",
            "proposed_directory",
            "confidence",
            "notes"
        ])
        writer.writerows(rows)
    
    print(f"\n{'='*60}")
    print(f"BATCH COMPLETE")
    print(f"Total time: {total/60:.1f} minutes")
    print(f"Avg per file: {total/len(rows):.1f}s")
    print(f"Files processed: {len(rows)}")
    print(f"\nDirectory structure discovered:")
    for dir_path, count in sorted(session_dirs.items(), key=lambda x: -x[1]):
        print(f"  {dir_path:<40} ({count} files)")
    print(f"\nResults written to: {OUTPUT_CSV}")

if __name__ == "__main__":
    main()