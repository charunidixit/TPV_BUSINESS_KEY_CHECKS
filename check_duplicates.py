import os
import json
import pandas as pd
import streamlit as st
from typing import List, Dict, Any


# ---------------------------------------------------------
# 1. File & Metadata Loaders (Adapted for Your Metadata Format)
# ---------------------------------------------------------
def load_uploaded_file(uploaded_file) -> pd.DataFrame:
    """Loads an uploaded CSV, Excel, or Parquet file into a Pandas DataFrame."""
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
    Extracts business key variable names from your metadata file.
    Matches 'Name' where 'Business Keys' is TRUE (also supports fallback column names & JSON).
    """
    ext = os.path.splitext(uploaded_metadata.name)[1].lower()
    if ext == ".json":
        meta = json.load(uploaded_metadata)
        if "business_keys" in meta and isinstance(meta["business_keys"], list):
            return [str(k).strip() for k in meta["business_keys"]]
        raise KeyError("JSON metadata must contain a 'business_keys' list.")

    elif ext in [".csv", ".xls", ".xlsx"]:
        df_meta = load_uploaded_file(uploaded_metadata)
        # Normalize column headers for case-insensitive matching
        col_map = {c.strip().lower(): c for c in df_meta.columns}

        # Identify variable name column ('name' or 'column_name')
        name_col = col_map.get("name") or col_map.get("column_name")
        # Identify business key flag column ('business keys', 'business_keys', or 'is_business_key')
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
        raise ValueError("No business keys with TRUE value were found in the metadata file.")

    missing_cols = [col for col in business_keys if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Business keys missing from data file: {missing_cols}")

    total_rows = len(df)
    null_counts = df[business_keys].isnull().sum().to_dict()

    # Create a normalized copy of key columns for accurate matching
    key_df = df[business_keys].copy()
    for col in business_keys:
        if pd.api.types.is_string_dtype(key_df[col]) or key_df[col].dtype == object:
            if trim_whitespace:
                key_df[col] = key_df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)
            if case_insensitive:
                key_df[col] = key_df[col].apply(lambda x: x.lower() if isinstance(x, str) else x)

    # Mark all rows that share a duplicate business key (keep=False includes original + duplicates)
    all_dup_mask = key_df.duplicated(keep=False)
    duplicate_records = df[all_dup_mask].copy()

    # Add a helper column showing how many times each duplicate key appears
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
# 3. Streamlit User Interface
# ---------------------------------------------------------
def main():
    st.set_page_config(page_title="Business Key Duplicate Checker", layout="wide")
    st.title("Business Key Duplicate Record Checker")
    st.markdown(
        "Upload your **Actual Data File** and **Metadata File** (`Name` & `Business Keys` columns) "
        "to detect duplicate records and null key violations."
    )

    # Sidebar Options
    st.sidebar.header("Matching Options")
    trim_whitespace = st.sidebar.checkbox("Trim leading/trailing whitespace", value=True)
    case_insensitive = st.sidebar.checkbox("Case-insensitive string matching", value=False)

    with st.sidebar.expander("Expected Metadata Format"):
        st.markdown("Your CSV or Excel metadata file should contain:")
        st.markdown("- **`Name`**: Variable/column name (e.g., `STUDY`, `SUBJECT`, `VISIT`)")
        st.markdown("- **`Business Keys`**: `TRUE` for key variables, `FALSE` otherwise")

    # File Uploaders
    col1, col2 = st.columns(2)
    with col1:
        data_file = st.file_uploader(
            "1. Upload Actual Data File",
            type=["csv", "xls", "xlsx", "parquet"],
            help="Supported formats: CSV, Excel (.xls, .xlsx), Parquet",
        )
    with col2:
        metadata_file = st.file_uploader(
            "2. Upload Metadata File (with Business Keys)",
            type=["csv", "xls", "xlsx", "json"],
            help="Supported formats: CSV, Excel (.xls, .xlsx), JSON",
        )

    # Process when both files are uploaded
    if data_file is not None and metadata_file is not None:
        try:
            df = load_uploaded_file(data_file)
            business_keys = load_uploaded_metadata_keys(metadata_file)

            st.subheader("Detected Business Keys (Business Keys = TRUE)")
            st.info(f"**Configured Keys ({len(business_keys)}):** `{', '.join(business_keys)}`")

            # Optional: Allow user to override or confirm keys via multiselect
            selected_keys = st.multiselect(
                "Confirm or adjust business key columns:",
                options=list(df.columns),
                default=[k for k in business_keys if k in df.columns],
            )

            # Check if any metadata keys were missing from the data file before running
            missing_in_df = [k for k in business_keys if k not in df.columns]
            if missing_in_df:
                st.error(f"Business keys from metadata not found in data file: `{missing_in_df}`")
                st.stop()

            if st.button("Run Duplicate Check", type="primary"):
                results = check_duplicate_records(
                    df=df,
                    business_keys=selected_keys,
                    trim_whitespace=trim_whitespace,
                    case_insensitive=case_insensitive,
                )

                st.divider()
                st.subheader("Duplicate Check Summary")

                # Summary Metrics
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Total Records", results["total_rows"])
                m2.metric("Excess Duplicate Rows", results["excess_duplicate_count"])
                m3.metric("Total Rows Involved", results["total_involved_rows"])
                m4.metric("Total Nulls in Keys", sum(results["null_counts"].values()))

                # Null Breakdown if any nulls exist
                if any(v > 0 for v in results["null_counts"].values()):
                    st.warning(f"Null values detected in business key columns: {results['null_counts']}")

                # Results Display & Export
                if results["excess_duplicate_count"] > 0:
                    st.error(
                        f"FAIL: Found {results['excess_duplicate_count']} excess duplicate record(s) "
                        f"across {results['total_involved_rows']} involved row(s)."
                    )
                    st.dataframe(results["duplicate_records_df"], use_container_width=True)

                    csv_export = results["duplicate_records_df"].to_csv(index=False).encode("utf-8")
                    st.download_button(
                        label="Download Duplicate Records (CSV)",
                        data=csv_export,
                        file_name="duplicate_records.csv",
                        mime="text/csv",
                    )
                else:
                    st.success("PASS: Zero duplicate records found for the configured business keys.")

        except Exception as e:
            st.error(f"Error processing files: {e}")

    elif data_file or metadata_file:
        st.info("Please upload both the Actual Data File and the Metadata File to proceed.")


if __name__ == "__main__":
    main()
