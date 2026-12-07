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


