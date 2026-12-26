import os
import pandas as pd

class DataIngestion:
    def __init__(self, file_path: str):
        """
        Initializes the Data Ingestion component.
        
        Args:
            file_path (str): The path to the raw CSV data.
        """
        self.file_path = file_path

    def initiate_data_ingestion(self) -> pd.DataFrame:
        """
        Reads the data from the source and returns a pandas DataFrame.
        """
        print(f"--- Ingesting data from {self.file_path} ---")
        
        if not os.path.exists(self.file_path):
            raise FileNotFoundError(f"The specified data path does not exist: {self.file_path}")
            
        raw_data = pd.read_csv(self.file_path)
        print(f"Data ingested successfully. Shape: {raw_data.shape}")
        
        return raw_data