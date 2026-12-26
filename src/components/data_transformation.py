import pandas as pd
from src.pipelines.data_pipeline import data_pipeline

class DataTransformation:
    def __init__(self):
        """
        Initializes the Data Transformation component.
        """
        self.processor = data_pipeline()

    def initiate_data_transformation(self, raw_data: pd.DataFrame) -> pd.DataFrame:
        """
        Cleans the raw data and prepares it for Prophet model training.
        """
        print("--- Starting Data Transformation ---")
        
        cleaned_data = self.processor.data_processing(raw_data)
        
        train_df = cleaned_data[["data_received_on", "Cpu usage", "ip"]].rename(
            columns={'data_received_on': 'ds', 'Cpu usage': 'y'}
        )
        
        print(f"Data transformed successfully for Prophet. Shape: {train_df.shape}")
        return train_df