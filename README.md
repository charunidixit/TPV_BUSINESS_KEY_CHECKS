# TPV_BUSINESS_KEY_CHECKS
Check Duplicate Records in the file based on business key variables and apply AI for business key variable suggestion and check if business keys are correctly configured

Windows (PowerShell):
@"
streamlit>=1.35.0
pandas>=2.0.0
openpyxl>=3.1.0
xlrd>=2.0.1
pyarrow>=14.0.0
"@ | Out-File -FilePath requirements.txt -Encoding utf8

pip install -r requirements.txt
python -m streamlit run check_duplicates.py

macOS / Linux / Git Bash:

cat << 'EOF' > requirements.txt
streamlit>=1.35.0
pandas>=2.0.0
openpyxl>=3.1.0
xlrd>=2.0.1
pyarrow>=14.0.0
EOF

pip install -r requirements.txt
python -m streamlit run check_duplicates.py


####### USER GUIDE ########
A Streamlit web application that validates data integrity by detecting duplicate records and null key violations based on business keys defined in a metadata specification file.

1. Quick Start & Local Execution
Prerequisites
Python 3.9 or higher

requirements.txt installed in your environment

Installation & Run
# 1. Clone the repository
git clone https://github.com/charunidixit/TPV_BUSINESS_KEY_CHECKS.git
cd TPV_BUSINESS_KEY_CHECKS

# 2. Install dependencies
pip install -r requirements.txt

# 3. Launch the Streamlit application
python -m streamlit run check_duplicates.py

The application will open automatically in your browser at http://localhost:8501
A. Actual Data File
Supported Formats: .csv, .xls, .xlsx, .parquet

Requirement: Must contain column headers matching the variable names marked TRUE in the metadata file.
B. Metadata File (Business Key Definition)
Supported Formats: .csv, .xls, .xlsx (or .json)

Required Columns:

Name: The exact column/variable name in the Actual Data File (e.g., STUDY, SUBJECT, VISIT).

Business Keys: Boolean or text flag (TRUE / FALSE). Only rows where Business Keys is TRUE are used to check for duplicates.

Number,Name,Type,Label,Business Keys
0,STUDY,Char,Study Code,TRUE
1,SUBJECT,Char,Enrolment Code,TRUE
2,VISIT,Char,Visit Number,TRUE
3,VISITTYP,Char,Visit Type,FALSE
13,SPECID,Char,Specimen ID,TRUE

From the table above, the composite business key extracted is: ['STUDY', 'SUBJECT', 'VISIT', 'SPECID']


3. Code Explanation
The check_duplicates.py script is organized into three modular layers:

load_uploaded_file() & load_uploaded_metadata_keys() (Ingestion Layer):

Detects the file extension and loads data into a Pandas DataFrame.

Performs case-insensitive header lookup for Name and Business Keys, filtering only variables flagged as TRUE (True, "TRUE", "1", "YES").

check_duplicate_records() (Validation Engine):

Verifies that all configured business keys exist in the data file.

Counts missing/null values across key columns.

Applies optional string normalization (trim_whitespace and case_insensitive) on a temporary key copy so hidden trailing spaces (e.g., "SUB01 " vs "SUB01") do not mask duplicates while keeping original data untouched.

Uses duplicated(keep=False) to isolate both original and repeated rows, and appends _duplicate_occurrence_count to show how many times each key combination appears.

main() (Streamlit UI Layer):

Renders side-by-side file uploaders, sidebar matching toggles, an interactive multiselect box to confirm/adjust keys before execution, KPI metric cards, and a one-click CSV download button for flagged duplicates.

4. Output Metrics Explained
When you click Run Duplicate Check, the dashboard displays four key metrics. Consider a sample dataset of 5 rows where STUDY-01 | SUB-101 appears 3 times, and STUDY-01 | SUB-102 appears 2 times:

Total Records (5)

The total number of rows present in your uploaded Actual Data File.

Excess Duplicate Rows (3)

The count of extra rows beyond the first valid occurrence of each business key (duplicated(keep="first")).

Example math: SUB-101 has 2 extra rows + SUB-102 has 1 extra row = 3 excess duplicate rows that would need to be removed to make the dataset unique.

Total Rows Involved (5)

**Total Rows Involved** is the total number of rows you need to inspect to clean up duplicates—meaning both the **original row** and its **repeated copies** combined.

### Concrete Example

Suppose you upload a file with **6 rows** total, and your Business Key is `STUDY` + `SUBJECT`:

| Row # | STUDY | SUBJECT | LBORRES (Lab Result) | Status |
| --- | --- | --- | --- | --- |
| **1** | STUDY-01 | SUB-101 | 5.2 | **First occurrence** (Part of a duplicate group) |
| **2** | STUDY-01 | SUB-101 | 5.2 | **Repeat 1** (Excess duplicate) |
| **3** | STUDY-01 | SUB-101 | 6.1 | **Repeat 2** (Excess duplicate) |
| **4** | STUDY-01 | SUB-102 | 4.8 | **First occurrence** (Part of a duplicate group) |
| **5** | STUDY-01 | SUB-102 | 4.8 | **Repeat 1** (Excess duplicate) |
| **6** | STUDY-01 | SUB-103 | 7.0 | **Unique** (No duplicates) |

---

### How the Numbers Break Down

* **Total Records = `6**`
All rows in your file (Rows 1 through 6).
* **Excess Duplicate Rows = `3**`
Only the *extra* copies that shouldn't be there:
* Row 2 and Row 3 (extra copies of `SUB-101`) = **2**
* Row 5 (extra copy of `SUB-102`) = **1**
* Total = **3 rows** to delete.


* **Total Rows Involved = `5**`
Every row that belongs to a duplicated key—**including the original rows (Rows 1 and 4)** so you can compare them against their duplicates:
* All rows for `SUB-101` (Rows 1, 2, 3) = **3 rows**
* All rows for `SUB-102` (Rows 4, 5) = **2 rows**
* Row 6 (`SUB-103`) is excluded because it has no duplicates.
* Total = **5 rows** exported in your `duplicate_records.csv` report.



### Why Both Numbers Are Useful

Look at **Row 1** (`5.2`) vs. **Row 3** (`6.1`) for `SUB-101` above: their business keys match, but their lab results (`LBORRES`) are different. If the tool only showed you the **Excess Duplicate Rows (3)**, you wouldn't see Row 1 (`5.2`) to compare which lab result is the real one. **Total Rows Involved (5)** gives you the full picture of every conflicting row.

Total Nulls in Keys (0)

The sum of blank/missing (NaN/None) values found across all configured business key columns. A valid business key should never be null; if this count is greater than 0, a warning lists the exact null count per column.

5. Sample Output
PASS State: Displayed in green when Excess Duplicate Rows == 0.

FAIL State: Displayed in red when Excess Duplicate Rows > 0, accompanied by an interactive data grid sorted by business keys, the _duplicate_occurrence_count column, and a Download Duplicate Records (CSV) button.

