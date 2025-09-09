from logger_config import logger
import os
import json
import pandas as pd
from typing import Dict, Any, List

def load_benchmark_datasets() -> Dict[str, Any]:
    """
    Load the raw benchmark dataset for LLM analysis without any hardcoded processing.
    The LLM will analyze the data directly and flexibly.
    """
    logger.info("Loading raw benchmark dataset for LLM analysis...")
    
    try:
        # Load benchmark dataset
        benchmark_path = "../datasets/camera_dataset.csv"
        benchmark_df = pd.read_csv(benchmark_path)
        
        # Convert ALL data to records for LLM (no filtering, no hardcoded limits)
        benchmark_records = benchmark_df.to_dict('records')
        
        # Get column names for LLM understanding
        column_names = list(benchmark_df.columns)
        
        benchmark_data = {
            'benchmark_records': benchmark_records,
            'column_names': column_names,
            'total_records': len(benchmark_df),
            'dataset_info': f"Complete benchmark dataset with {len(benchmark_df)} camera records"
        }
        
        logger.info(f"Loaded complete benchmark dataset: {len(benchmark_records)} camera records")
        logger.info(f"Available columns: {column_names}")
        return benchmark_data
        
    except Exception as e:
        logger.error(f"Error loading benchmark dataset: {e}")
        return {}

def format_benchmark_for_llm(benchmark_data: Dict[str, Any]) -> str:
    """
    Format raw benchmark data for LLM analysis without hardcoded processing.
    """
    if not benchmark_data:
        return "No benchmark data available."
    
    formatted = f"""BENCHMARK DATASET:

{benchmark_data.get('dataset_info', 'No info available')}

AVAILABLE COLUMNS:
{', '.join(benchmark_data.get('column_names', []))}

COMPLETE BENCHMARK DATA:
"""
    
    # Include ALL benchmark records for LLM to analyze
    benchmark_records = benchmark_data.get('benchmark_records', [])
    
    # Show all data (LLM can handle it and make its own analysis)
    for i, record in enumerate(benchmark_records, 1):
        formatted += f"\nRecord {i}: {json.dumps(record, indent=2)}"
        
        # Add separator every 10 records for readability
        if i % 10 == 0:
            formatted += f"\n{'='*50}"
    
    return formatted
