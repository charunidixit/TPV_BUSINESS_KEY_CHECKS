import os
import re
import json
import pandas as pd
import streamlit as st
from typing import List, Dict, Any, Optional


# ---------------------------------------------------------
# 1. File & Metadata Loaders
# ---------------------------------------------------------
def load_uploaded_file(uploaded_file) -> pd.DataFrame:
    """Loads an uploaded CSV, Excel, or Parquet file into a Pandas DataFrame."""
    uploaded_file.seek(0)
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext == ".csv":
        return pd.read_csv(uploaded_file)
    elif ext in [".xls", ".xlsx"]:
        return pd.read_excel(uploaded_file)
    elif ext == ".parquet":
        return pd.read_parquet(uploaded_file)
    else:
        raise ValueError(f"Unsupported file format: {ext}")


def load_uploaded_metadata_keys(uploaded_metadata) -> List[str]:
    """
    Extracts business key variable names from an uploaded metadata file.
    Matches 'Name' where 'Business Keys' is TRUE (also supports fallback column names & JSON).
    """
    uploaded_metadata.seek(0)
    ext = os.path.splitext(uploaded_metadata.name)[1].lower()
    if ext == ".json":
        meta = json.load(uploaded_metadata)
        if "business_keys" in meta and isinstance(meta["business_keys"], list):
            return [str(k).strip() for k in meta["business_keys"]]
        raise KeyError("JSON metadata must contain a 'business_keys' list.")

    elif ext in [".csv", ".xls", ".xlsx"]:
        df_meta = load_uploaded_file(uploaded_metadata)
        col_map = {c.strip().lower(): c for c in df_meta.columns}

        name_col = col_map.get("name") or col_map.get("column_name")
        key_col = (
            col_map.get("business keys")
            or col_map.get("business_keys")
            or col_map.get("is_business_key")
        )

        if name_col and key_col:
            mask = (
                df_meta[key_col]
                .astype(str)
                .str.strip()
                .str.upper()
                .isin(["TRUE", "1", "YES", "Y"])
            )
            return df_meta.loc[mask, name_col].astype(str).str.strip().tolist()

        raise KeyError(
            f"Metadata file must contain 'Name' and 'Business Keys' columns. Found: {list(df_meta.columns)}"
        )
    else:
        raise ValueError(f"Unsupported metadata format: {ext}")


def normalize_stem(filename: str) -> str:
    """
    Normalizes a filename stem to automatically pair data files with their metadata files.
    Example: 'LB_metadata.xlsx' and 'LB.csv' both normalize to 'lb'.
    """
    stem = os.path.splitext(filename)[0].lower().strip()
    stem = re.sub(r"(_metadata|_meta|_spec|_dictionary|_dict|_keys|-metadata|-meta|-spec)$", "", stem)
    stem = re.sub(r"^(metadata_|meta_|spec_|dict_|keys_|metadata-|meta-|spec-)", "", stem)
    return stem.strip("_- ")


def auto_match_metadata(data_filename: str, metadata_files: List[Any]) -> Optional[str]:
    """Finds the best matching metadata filename for a given data file."""
    data_stem = normalize_stem(data_filename)
    for meta in metadata_files:
        if normalize_stem(meta.name) == data_stem:
            return meta.name
    return None


# ---------------------------------------------------------
# 2. Duplicate Detection Logic
# ---------------------------------------------------------
def check_duplicate_records(
    df: pd.DataFrame,
    business_keys: List[str],
    trim_whitespace: bool = True,
    case_insensitive: bool = False,
) -> Dict[str, Any]:
    """
    Checks for duplicate records and null values based on business key variables.
    """
    if not business_keys:
        raise ValueError("No business keys with TRUE value were found in the paired metadata file.")

    missing_cols = [col for col in business_keys if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Business keys missing from data file: {missing_cols}")

    total_rows = len(df)
    null_counts = df[business_keys].isnull().sum().to_dict()

    key_df = df[business_keys].copy()
    for col in business_keys:
        if pd.api.types.is_string_dtype(key_df[col]) or key_df[col].dtype == object:
            if trim_whitespace:
                key_df[col] = key_df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)
            if case_insensitive:
                key_df[col] = key_df[col].apply(lambda x: x.lower() if isinstance(x, str) else x)

    all_dup_mask = key_df.duplicated(keep=False)
    duplicate_records = df[all_dup_mask].copy()

    if not duplicate_records.empty:
        duplicate_records["_duplicate_occurrence_count"] = (
            key_df.groupby(business_keys, dropna=False)[business_keys[0]]
            .transform("count")[all_dup_mask]
        )
        duplicate_records = duplicate_records.sort_values(by=business_keys)

    excess_duplicates = int(key_df.duplicated(keep="first").sum())

    return {
        "total_rows": total_rows,
        "business_keys": business_keys,
        "null_counts": null_counts,
        "excess_duplicate_count": excess_duplicates,
        "total_involved_rows": len(duplicate_records),
        "duplicate_records_df": duplicate_records,
    }


# ---------------------------------------------------------
# 3. Streamlit Multi-File Study Interface
# ---------------------------------------------------------
def main():
    st.set_page_config(page_title="Study Business Key Duplicate Checker", layout="wide")
    st.title("Study Business Key Duplicate Record Checker")
    st.markdown(
        "Upload **multiple Actual Data Files** and their corresponding **Metadata Files** (`Name` & `Business Keys` columns) "
        "for a study. Each data file is validated strictly against its own paired metadata file."
    )

    # Sidebar Options
    st.sidebar.header("Matching Options")
    trim_whitespace = st.sidebar.checkbox("Trim leading/trailing whitespace", value=True)
    case_insensitive = st.sidebar.checkbox("Case-insensitive string matching", value=False)

    with st.sidebar.expander("File Pairing & Metadata Rules"):
        st.markdown("**Automatic Pairing Convention:**")
        st.markdown(
            "Files are auto-paired by base name (ignoring `_metadata`, `_meta`, `_spec`, `_dict`). "
            "For example:\n"
            "- `LB.csv` ↔ `LB_metadata.xlsx`\n"
            "- `VS.xlsx` ↔ `VS_spec.csv`\n\n"
            "You can also manually adjust any pairing before running the check."
        )
        st.markdown("**Metadata Columns Required:**")
        st.markdown("- **`Name`**: Variable/column name")
        st.markdown("- **`Business Keys`**: `TRUE` for key variables, `FALSE` otherwise")

    # Multi-File Uploaders
    col1, col2 = st.columns(2)
    with col1:
        data_files = st.file_uploader(
            "1. Upload Actual Data Files (Multiple)",
            type=["csv", "xls", "xlsx", "parquet"],
            accept_multiple_files=True,
            help="Select all study data files (CSV, Excel, Parquet)",
        )
    with col2:
        metadata_files = st.file_uploader(
            "2. Upload Metadata Files (Multiple)",
            type=["csv", "xls", "xlsx", "json"],
            accept_multiple_files=True,
            help="Select corresponding metadata files for each data file",
        )

    if data_files and metadata_files:
        st.subheader("Step 1: Verify File-to-Metadata Pairing")
        st.caption(
            "Each actual data file will be checked ONLY against the metadata file selected in its row."
        )

        meta_map = {m.name: m for m in metadata_files}
        meta_options = ["-- Select Metadata File --"] + list(meta_map.keys())
        paired_jobs = []

        for idx, d_file in enumerate(data_files):
            auto_match = auto_match_metadata(d_file.name, metadata_files)
            default_index = meta_options.index(auto_match) if auto_match in meta_options else 0

            p_col1, p_col2, p_col3 = st.columns([2, 2, 1])
            with p_col1:
                st.text_input(
                    "Actual Data File",
                    value=d_file.name,
                    disabled=True,
                    key=f"data_name_{idx}",
                    label_visibility="collapsed" if idx > 0 else "visible",
                )
            with p_col2:
                chosen_meta_name = st.selectbox(
                    "Paired Metadata File",
                    options=meta_options,
                    index=default_index,
                    key=f"meta_select_{idx}",
                    label_visibility="collapsed" if idx > 0 else "visible",
                )
            with p_col3:
                if idx == 0:
                    st.markdown("**Status**")
                if chosen_meta_name != "-- Select Metadata File --":
                    st.success("Paired")
                    paired_jobs.append((d_file, meta_map[chosen_meta_name]))
                else:
                    st.warning("Unpaired")

        if not paired_jobs:
            st.warning("Please pair at least one Actual Data File with its Metadata File to proceed.")
            st.stop()

        st.divider()
        if st.button(f"Run Duplicate Check on {len(paired_jobs)} Paired File(s)", type="primary"):
            summary_rows = []
            detailed_results = []
            all_duplicates_combined = []

            for d_file, m_file in paired_jobs:
                try:
                    df = load_uploaded_file(d_file)
                    business_keys = load_uploaded_metadata_keys(m_file)
                    res = check_duplicate_records(
                        df=df,
                        business_keys=business_keys,
                        trim_whitespace=trim_whitespace,
                        case_insensitive=case_insensitive,
                    )

                    total_nulls = sum(res["null_counts"].values())
                    status = "FAIL" if res["excess_duplicate_count"] > 0 else "PASS"

                    summary_rows.append({
                        "Data File": d_file.name,
                        "Metadata File": m_file.name,
                        "Status": status,
                        "Business Keys": ", ".join(business_keys),
                        "Total Records": res["total_rows"],
                        "Excess Duplicate Rows": res["excess_duplicate_count"],
                        "Total Rows Involved": res["total_involved_rows"],
                        "Total Nulls in Keys": total_nulls,
                    })

                    detailed_results.append({
                        "data_name": d_file.name,
                        "meta_name": m_file.name,
                        "status": status,
                        "result": res,
                    })

                    if not res["duplicate_records_df"].empty:
                        tagged_df = res["duplicate_records_df"].copy()
                        tagged_df.insert(0, "_Source_Data_File", d_file.name)
                        tagged_df.insert(1, "_Source_Metadata_File", m_file.name)
                        all_duplicates_combined.append(tagged_df)

                except Exception as e:
                    summary_rows.append({
                        "Data File": d_file.name,
                        "Metadata File": m_file.name,
                        "Status": f"ERROR: {e}",
                        "Business Keys": "-",
                        "Total Records": 0,
                        "Excess Duplicate Rows": 0,
                        "Total Rows Involved": 0,
                        "Total Nulls in Keys": 0,
                    })

            # Study-Level Summary Dashboard
            st.subheader("Step 2: Study-Wide Duplicate Check Summary")
            summary_df = pd.DataFrame(summary_rows)

            total_files_checked = len(summary_df)
            passed_count = int((summary_df["Status"] == "PASS").sum())
            failed_count = int((summary_df["Status"] == "FAIL").sum())
            error_count = total_files_checked - passed_count - failed_count

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Files Checked", total_files_checked)
            m2.metric("Passed (0 Duplicates)", passed_count)
            m3.metric("Failed (Duplicates Found)", failed_count)
            m4.metric("Configuration Errors", error_count)

            st.dataframe(summary_df, use_container_width=True)

            # Combined Export for all failed datasets in the study
            if all_duplicates_combined:
                combined_df = pd.concat(all_duplicates_combined, ignore_index=True)
                combined_csv = combined_df.to_csv(index=False).encode("utf-8")
                st.download_button(
                    label="Download All Study Duplicate Records (Combined CSV)",
                    data=combined_csv,
                    file_name="study_all_duplicate_records.csv",
                    mime="text/csv",
                )

            # Per-File Expandable Breakdown
            st.subheader("Step 3: Detailed Results per File Pair")
            for item in detailed_results:
                res = item["result"]
                header_label = (
                    f"{item['status']} | {item['data_name']} (Metadata: {item['meta_name']}) — "
                    f"Excess Duplicates: {res['excess_duplicate_count']} | "
                    f"Rows Involved: {res['total_involved_rows']}"
                )
                with st.expander(header_label, expanded=(item["status"] == "FAIL")):
                    st.markdown(f"**Business Keys Checked:** `{', '.join(res['business_keys'])}`")

                    if any(v > 0 for v in res["null_counts"].values()):
                        st.warning(f"Null values in keys: {res['null_counts']}")

                    if res["excess_duplicate_count"] > 0:
                        st.dataframe(res["duplicate_records_df"], use_container_width=True)
                        file_stem = os.path.splitext(item["data_name"])[0]
                        single_csv = res["duplicate_records_df"].to_csv(index=False).encode("utf-8")
                        st.download_button(
                            label=f"Download {file_stem} Duplicates (CSV)",
                            data=single_csv,
                            file_name=f"{file_stem}_duplicates.csv",
                            mime="text/csv",
                            key=f"dl_{item['data_name']}",
                        )
                    else:
                        st.success("Zero duplicate records found for this file.")

    elif data_files or metadata_files:
        st.info("Please upload both your Actual Data Files and your Metadata Files to configure pairing.")


if __name__ == "__main__":
    main()
