import os
import json
import pandas as pd
from typing import List, Dict, Any


# ---------------------------------------------------------
# 1. File & Metadata Loaders
# ---------------------------------------------------------
def load_file(file_path: str) -> pd.DataFrame:
    """Loads CSV, Excel, or Parquet into a Pandas DataFrame."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        return pd.read_csv(file_path)
    elif ext in [".xls", ".xlsx"]:
        return pd.read_excel(file_path)
    elif ext == ".parquet":
        return pd.read_parquet(file_path)
    else:
        raise ValueError(f"Unsupported file format: {ext}")


def load_metadata_keys(metadata_path: str) -> List[str]:
    """
    Extracts business key variable names from a metadata file.
    Supports:
      - JSON: {"business_keys": ["col1", "col2"]}
      - CSV/Excel: Tabular metadata with 'column_name' and 'is_business_key' columns
    """
    ext = os.path.splitext(metadata_path)[1].lower()
    if ext == ".json":
        with open(metadata_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        if "business_keys" in meta and isinstance(meta["business_keys"], list):
            return meta["business_keys"]
        raise KeyError("JSON metadata must contain a 'business_keys' list.")

    elif ext in [".csv", ".xls", ".xlsx"]:
        df_meta = load_file(metadata_path)
        df_meta.columns = [c.strip().lower() for c in df_meta.columns]
        if "column_name" in df_meta.columns and "is_business_key" in df_meta.columns:
            mask = df_meta["is_business_key"].astype(str).str.strip().str.lower().isin(
                ["true", "1", "yes", "y"]
            )
            return df_meta.loc[mask, "column_name"].astype(str).str.strip().tolist()
        raise KeyError("Tabular metadata must contain 'column_name' and 'is_business_key' columns.")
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
        raise ValueError("No business keys were provided in the metadata file.")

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
# 3. Main Execution Runner
# ---------------------------------------------------------
def run_duplicate_check(
    data_file_path: str,
    metadata_file_path: str,
    export_duplicates_path: str = None,
    trim_whitespace: bool = True,
    case_insensitive: bool = False,
):
    df = load_file(data_file_path)
    business_keys = load_metadata_keys(metadata_file_path)

    results = check_duplicate_records(
        df=df,
        business_keys=business_keys,
        trim_whitespace=trim_whitespace,
        case_insensitive=case_insensitive,
    )

    print("=== DUPLICATE CHECK SUMMARY ===")
    print(f"Data File              : {data_file_path}")
    print(f"Metadata File          : {metadata_file_path}")
    print(f"Business Keys          : {results['business_keys']}")
    print(f"Total Records          : {results['total_rows']}")
    print(f"Nulls in Key Columns   : {results['null_counts']}")
    print(f"Excess Duplicate Rows  : {results['excess_duplicate_count']}")
    print(f"Total Rows Involved    : {results['total_involved_rows']}")

    if results["excess_duplicate_count"] > 0:
        print("\n=== DUPLICATE RECORDS FOUND ===")
        print(results["duplicate_records_df"].to_string(index=False))

        if export_duplicates_path:
            results["duplicate_records_df"].to_csv(export_duplicates_path, index=False)
            print(f"\nExported duplicate records to: {export_duplicates_path}")
    else:
        print("\nResult: PASS - Zero duplicate records found.")


# ---------------------------------------------------------
# Example Usage
# ---------------------------------------------------------
if __name__ == "__main__":
    # 1. Create sample data file
    sample_data = pd.DataFrame({
        "Order_ID": ["ORD-101", "ORD-101", "ORD-102", "ORD-103", "ORD-103"],
        "Product_SKU": ["SKU-A", "SKU-B", "SKU-A", "SKU-C", "SKU-C "],  # Note trailing space on last SKU
        "Customer_ID": ["CUST-1", "CUST-1", "CUST-2", "CUST-3", "CUST-3"],
        "Amount": [100.0, 250.0, 75.0, 300.0, 300.0],
    })
    sample_data.to_csv("actual_data.csv", index=False)

    # 2. Create sample metadata file (JSON or CSV/Excel supported)
    sample_metadata = {
        "business_keys": ["Order_ID", "Product_SKU"]
    }
    with open("metadata.json", "w", encoding="utf-8") as f:
        json.dump(sample_metadata, f, indent=2)

    # 3. Execute duplicate check
    run_duplicate_check(
        data_file_path="actual_data.csv",
        metadata_file_path="metadata.json",
        export_duplicates_path="duplicate_records.csv",
        trim_whitespace=True,
        case_insensitive=False,
    )