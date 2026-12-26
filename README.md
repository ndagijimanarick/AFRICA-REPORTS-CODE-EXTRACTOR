# Africa bank reports v5

For the new browser scan, read RWANDA.md first.

Unzip everything together. In Windows VS Code with the existing virtual environment active, open CMD in the extracted folder.

    python -m pip install -r requirements.txt
    python -m playwright install chromium
    python banks.py --countries
    python banks.py --country Uganda --browser --start 2000

To choose one country interactively, run the following and type a code such as UG or KE.

    python banks.py --browser --start 2000

The program stops after one country. To work on another, rerun with its name or two-letter code. Quote names containing spaces. Use CD for DR Congo, CG for Republic of the Congo. Default output is Reports in the current working directory. To reuse the existing collection, append the same option to every command, including --countries.

    --out "F:\Africa_Reports_banks\Downloaded_Reports"

## Useful options
* --scan discovers links without fetching the candidate documents. Combine with --browser to render JavaScript pages. A normal collection repeats discovery. --list prints configured source labels for a country.
* --backup-only skips archive browsing and uses direct PDF seeds plus bundled candidate links. --live-only skips backup.csv. For a short test use --country UG --only Ecobank --backup-only.
* --only accepts comma-separated source labels. --limit sets the page cap per seed and pagination click cap per page (100 by default). --refresh fetches previously saved URLs again. Reruns otherwise reuse saved PDFs, and failures are retried on a full rerun.
* --start and --end set the audit period only. All discovered years are collected. Use --offline --local with a directory to import existing PDFs. Outside Rwanda local imports use Unknown issuer. Eritrea can be imported locally with --country ER --offline --local "F:\EritreaPDFs".
* Run python verify.py to exercise bundled link selection without network requests. Close CSVs in Excel before running. Use one process per output directory.

## Read the results
coverage_by_country.csv is the packaged inventory, not a list of licensed banks. Archive seeds include homepages. Some countries have only a few direct PDFs or regulatory sources. The registry covers 54 African UN members. Eritrea has no verified public source here. This release does not automatically discover new banks or certify coverage of historic institutions. Reports may be unavailable, behind dynamic controls or outside linked archives. Direct links may expire. No API key is needed.

Reports/Africa_progress.csv tracks the last activity, latest warning count and unique saved files. Rebuild it with --countries after an interruption. A scan or collection status does not establish completeness. Each country has its own manifest.csv (URL, archive, label, file, hash, issuer, year and period), coverage.csv (candidate periods and gaps), errors.csv, archives.csv, links.csv and review.csv. Scan-only logs start with scan_. Exit code 2 indicates a warning or argument error. Logs cover the last run of that mode; the manifest accumulates. Count unique hashes, not rows. Inspect missing years against each original index. FY includes December statements, H1 is Q2. Separate annual reports may contain the same year-end statements.

Issuer labels often identify the web host. Review subsidiaries, group reports, central banks, mixed-country pages and non-English dates before analysis. Ecobank uses explicit country names in document labels. Generic labels may be missed. Scans have no OCR. The included links are candidates and may include other publications. Inspect downloaded PDFs and respect each publisher's terms. Do not disable TLS validation.
