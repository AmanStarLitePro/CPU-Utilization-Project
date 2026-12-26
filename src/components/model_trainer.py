import pandas as pd
from src.pipelines.training_pipeline import training_pipeline

class ModelTrainer:
    def __init__(self, model_save_path: str):
        """
        Initializes the Model Trainer component.
        
        Args:
            model_save_path (str): The file path where the joblib model will be saved.
        """
        self.model_save_path = model_save_path

    def initiate_model_training(self, train_df: pd.DataFrame) -> str:
        """
        Tunes hyperparameters, trains the Prophet models per IP, and saves them.
        """
        print("--- Starting Hyperparameter Tuning & Model Training ---")
        
        base_trainer = training_pipeline()
        best_params_per_ip = base_trainer.tune_best_parameters(train_df)
        
        meta_model = training_pipeline(best_params_dict=best_params_per_ip)
        
        meta_model.fit(train_df)
        meta_model.save(self.model_save_path)
        
        print(f"Model successfully trained and saved at: {self.model_save_path}")
        return self.model_save_path