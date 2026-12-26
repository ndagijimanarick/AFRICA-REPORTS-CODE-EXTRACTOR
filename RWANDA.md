# Deep collection • Rwanda • Version 5
Extract all files together in F:\Africa_Reports_banks\Africa_v5. Use the existing webscrapper environment. In a VS Code CMD terminal in the extracted directory run

    python -m pip install -r requirements.txt
    python -m playwright install chromium
    python banks.py --country Rwanda --deep --headed --start 2000 --out "F:\Africa_Reports_banks\Downloaded_Reports"

After installation Rwanda_deep.cmd starts the same job with the output folder next to Africa_v5. It looks for the webscrapper environment in the parent directory before using the current Python. The CMD launcher is for Windows. It was not tested on Windows here.

## Options
Use --only BPR,IM_Bank,RSE for just the three examples. Omit --only to include all configured sources. --deep selects browser mode. --headed shows the browser windows. Keep them open. --delay 2500 gives dynamic controls more time in milliseconds. --limit 150 increases the default cap of 100 pages per seed and 100 pagination actions per visited state. --start affects gap reporting only. Use --country Kenya for a different country. Source coverage varies by country.

--scan discovers links without saving new documents. A site can still transmit a file when its Open Document control is exercised. The next full run repeats discovery because signed links can change. --backup-only and --deep cannot be combined. A normal deep run supplements live results with bundled links. --live-only omits backup.csv but still includes direct catalog entries.

## Review after collection
* bank_audit.csv summarizes links, saved URL references, unique file hashes and errors by source. A zero in unresolved only applies to detected candidates.
* controls.csv tracks observed tabs, filter selections and direct links. control_review.csv lists unresolved observations, repeated pagination, options without a new link and interaction errors. Blank selectors or years without reports can produce review items. An observation is not a document count. An entirely inaccessible page appears in errors.csv.
* BPR_checklist.csv uses the eight observed reference titles or exact URLs because signed links change. Equity_checklist.csv checks 44 reference URLs. Signed backup URLs may expire even when a newer URL for the title works.
* errors.csv records unsuccessful page and file requests. unresolved.csv lists detected URLs without a saved reference. archives.csv records crawled pages per archive. Check for blocked pages even when every known URL has been saved.
* manifest.csv accumulates URL, title, year, period, SHA-256 and saved file. Content-identical documents share a path. review.csv flags uncertain classifications. The exchange carries nonbank and group filings. Keep them separate from local bank statements in research. Source labels identify the archive and are not proof of the issuer. Always verify the PDF.
* Close CSV files in Excel during the run. Logs other than the manifest cover the last run of each mode. Scan outputs have a scan_ prefix. Use a consistent --out and one running process. On interruption rerun the command. Downloaded PDFs recorded in the manifest are reused unless --refresh is set.

## Limits and test
Rwanda_links.csv contains 276 candidate URLs, including expired or unavailable links and group/central bank sources. It is a starting inventory. The project does not certify every licensed institution or every historical publication. Zigama reports are by request. GTBank, AB Bank and Unguka lack verified archives in this release. Hidden custom selects, embedded viewers, unlinked reports and access restrictions may prevent collection. Do not disable TLS verification. The live BPR download requests returned 403 in the development environment. Compare the checklists with the reports shown in your browser.

Run python test_deep.py for an isolated Chromium test using a local server. It exercises three tabs, two years, two quarters, popup PDFs, an extensionless signed-style URL and three numbered exchange pages. The expected total is 12 distinct PDFs. python verify.py checks the bundled inventories, without accessing websites.
