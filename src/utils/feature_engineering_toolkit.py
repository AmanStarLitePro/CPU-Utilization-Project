import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.feature_selection import mutual_info_regression
import numpy as np
import warnings
import pandas as pd

warnings.filterwarnings('ignore')

class DataVisualizer:
    """
    A dynamic utility class for automated exploratory data analysis and visualization.
    """
    def __init__(self, df, resample_data: bool = False, n_points : int = 50, figsize=(10, 6), palette="viridis"):
        """
        Initialize the visualizer with a Pandas DataFrame.
        """
        if not isinstance(df, pd.DataFrame):
            raise ValueError("Input must be a Pandas DataFrame.")

        if resample_data and n_points:
            df = self.resample_by_bins(df, n_points=n_points)

        self.df = df
        self.figsize = figsize
        self.palette = palette
        
        sns.set_theme(style="whitegrid", palette=self.palette)

    def plot_line(self, x_column, y_column, title = None , hue=None, marker='o', errorbar=None):
        """
        Plots a line graph to show trends over continuous data.
        
        Parameters:
        -----------
        x_column : str
            The column to be used for the X-axis (usually time or sequential data).
        y_column : str
            The column to be used for the Y-axis.
        hue : str, optional
            Grouping variable that will produce lines with different colors.
        marker : str, default='o'
            Marker style for the data points. Set to None for a plain line.
        errorbar : str or None, default=None
            Set to None to disable confidence interval calculations for massive speed gains.
        """
        cols_to_check = [x_column, y_column]
        if hue: 
            cols_to_check.append(hue)
        self._validate_columns(cols_to_check)
        
        plt.figure(figsize=self.figsize)
        
        sns.lineplot(
            data=self.df, 
            x=x_column, 
            y=y_column, 
            hue=hue, 
            marker=marker,
            errorbar=errorbar
        )
        
        if title is None:
            title = f'Line Plot: {y_column} vs {x_column}'
        if hue:
            title += f' (grouped by {hue})'
            
        plt.title(title, fontsize=14, pad=15)
        plt.xlabel(x_column)
        plt.ylabel(y_column)
        plt.xticks(rotation=45, ha='right')
        plt.tight_layout()
        plt.show()

    def _validate_columns(self, columns):
        """Helper to ensure requested columns exist in the DataFrame."""
        missing = [col for col in columns if col not in self.df.columns]
        if missing:
            raise ValueError(f"Columns not found in DataFrame: {missing}")

    def resample_by_bins(self, df: pd.DataFrame, n_points: int) -> pd.DataFrame:
        total_len = len(df) 
        bins = np.linspace(0, total_len, n_points + 1) 
        bin_index = np.digitize(np.arange(total_len), bins) - 1 

        print(bin_index)

        unix_timestamps_ns = df.index.to_series().view(np.int64)
        
        average_unix_timestamp_ns = unix_timestamps_ns.groupby(bin_index).mean()
        
        average_time_index = pd.to_datetime(average_unix_timestamp_ns, unit='ns')
        
        df_num = df.select_dtypes(include=[np.number]) 
        df_cat = df.select_dtypes(exclude=[np.number]) 

        df_num = df_num.apply(pd.to_numeric, errors='coerce')

        df_num_resampled = df_num.groupby(bin_index).mean().iloc[:n_points]

        df_cat_resampled = df_cat.groupby(bin_index).agg(
            lambda x: x.mode().iloc[0] if not x.mode().empty else None
        ).iloc[:n_points]

        df_resampled = pd.concat([df_num_resampled, df_cat_resampled], axis=1)

        df_resampled.index = average_time_index.iloc[:n_points] #type:ignore
        
        return df_resampled

    def plot_histogram(self, column, bins=30, kde=False):
        """Plots a histogram to show the distribution of a numerical column."""
        self._validate_columns([column])
        
        plt.figure(figsize=self.figsize)
        sns.histplot(data=self.df, x=column, bins=bins, kde=kde, color=sns.color_palette()[0])
        plt.title(f'Histogram of {column}', fontsize=14, pad=15)
        plt.xlabel(column)
        plt.ylabel('Frequency')
        plt.tight_layout()
        plt.show()

    def plot_pdf(self, column, hue=None):
        """Plots a Probability Density Function (KDE) to smooth the distribution."""
        cols_to_check = [column] if hue is None else [column, hue]
        self._validate_columns(cols_to_check)
        
        plt.figure(figsize=self.figsize)
        sns.kdeplot(data=self.df, x=column, hue=hue, fill=True, common_norm=False, alpha=0.5)
        plt.title(f'Probability Density Function (PDF) of {column}', fontsize=14, pad=15)
        plt.xlabel(column)
        plt.ylabel('Density')
        plt.tight_layout()
        plt.show()

    def plot_boxplot(self, y_column, x_column=None):
        """Plots a boxplot to identify outliers and spread. Can be grouped by a category."""
        cols_to_check = [y_column] if x_column is None else [y_column, x_column]
        self._validate_columns(cols_to_check)
        
        plt.figure(figsize=self.figsize)
        sns.boxplot(data=self.df, y=y_column, x=x_column)
        title = f'Boxplot of {y_column}' + (f' grouped by {x_column}' if x_column else '')
        plt.title(title, fontsize=14, pad=15)
        plt.tight_layout()
        plt.show()

    def plot_scatter(self, x_column, y_column, hue=None, size=None):
        """Plots a scatter plot to analyze relationships between two numerical variables."""
        cols = [x_column, y_column]
        if hue: cols.append(hue)
        if size: cols.append(size)
        self._validate_columns(cols)
        
        plt.figure(figsize=self.figsize)
        sns.scatterplot(data=self.df, x=x_column, y=y_column, hue=hue, size=size, alpha=0.7)
        plt.title(f'Scatter Plot: {y_column} vs {x_column}', fontsize=14, pad=15)
        plt.tight_layout()
        plt.show()

    def plot_correlation_heatmap(self, numeric_only=True):
        """Plots a heatmap showing correlation coefficients between numerical columns."""
        df_corr = self.df.select_dtypes(include=[np.number]) if numeric_only else self.df
        
        if df_corr.empty:
            print("No numerical columns available for correlation heatmap.")
            return
            
        corr_matrix = df_corr.corr()
        
        plt.figure(figsize=(max(8, len(df_corr.columns)*0.8), max(6, len(df_corr.columns)*0.6)))
        sns.heatmap(corr_matrix, annot=True, fmt=".2f", cmap="coolwarm", vmin=-1, vmax=1, square=True)
        plt.title('Correlation Heatmap', fontsize=14, pad=15)
        plt.tight_layout()
        plt.show()

    def plot_bar(self, x_column, y_column=None, estimator='mean'):
        """
        Plots a bar chart. 
        If y_column is None, it plots value counts of x_column.
        If y_column is provided, it aggregates y_column by x_column using the estimator.
        """
        self._validate_columns([x_column] if y_column is None else [x_column, y_column])
        
        plt.figure(figsize=self.figsize)
        if y_column is None:
            sns.countplot(data=self.df, x=x_column, order=self.df[x_column].value_counts().index)
            plt.ylabel('Count')
        else:
            sns.barplot(data=self.df, x=x_column, y=y_column, estimator=estimator)
            plt.ylabel(f'{estimator.capitalize()} of {y_column}')
            
        plt.title(f'Bar Chart of {x_column}', fontsize=14, pad=15)
        plt.xticks(rotation=45, ha='right')
        plt.tight_layout()
        plt.show()

    def print_dataframe_info(self, name="DataFrame", max_unique=20):
        """
        Print comprehensive information about a pandas DataFrame.
        
        Parameters:
        -----------
        df : pd.DataFrame
            The DataFrame to analyze
        name : str, optional
            Name to identify the DataFrame (default: "DataFrame")
        max_unique : int, optional
            Maximum number of unique values to display for categorical columns (default: 20)
        """
        print(f"\n{'='*70}")
        print(f"Comprehensive Analysis for: {name}")
        print(f"{'='*70}\n")
        
        print("1. BASIC INFORMATION")
        print("-" * 70)
        print(f"Shape: {self.df.shape[0]} rows x {self.df.shape[1]} columns")
        print(f"Memory Usage: {self.df.memory_usage(deep=True).sum() / 1024**2:.2f} MB")
        print(f"Duplicate Rows: {self.df.duplicated().sum()}")
        print()
        
        print("2. DATAFRAME INFO")
        print("-" * 70)
        self.df.info()
        print()
        
        print("3. COLUMN TYPES BREAKDOWN")
        print("-" * 70)
        dtype_counts = self.df.dtypes.value_counts()
        for dtype, count in dtype_counts.items():
            print(f"  {dtype}: {count} column(s)")
        print()
        
        print("4. DETAILED COLUMN INFORMATION")
        print("-" * 70)
        for col in self.df.columns:
            dtype = self.df[col].dtype
            non_null = self.df[col].notna().sum()
            null_count = self.df[col].isnull().sum()
            null_pct = (null_count / len(self.df)) * 100
            unique_count = self.df[col].nunique()
            
            print(f"\nColumn: '{col}'")
            print(f"  Data Type: {dtype}")
            print(f"  Non-Null: {non_null} | Null: {null_count} ({null_pct:.1f}%)")
            print(f"  Unique Values: {unique_count}")
            
            if dtype == 'object' or dtype.name == 'category' or unique_count <= max_unique:
                value_counts = self.df[col].value_counts()
                print(f"  Value Counts (top {min(10, len(value_counts))}):")
                for val, count in value_counts.head(10).items():
                    pct = (count / len(self.df)) * 100
                    print(f"    {val}: {count} ({pct:.1f}%)")
        
        print()
        
        # ============== MISSING VALUES SUMMARY ==============
        print("5. MISSING VALUES SUMMARY")
        print("-" * 70)
        missing = self.df.isnull().sum()
        if missing.sum() > 0:
            missing_df = pd.DataFrame({
                'Column': missing[missing > 0].index,
                'Missing Count': missing[missing > 0].values,
                'Missing %': (missing[missing > 0].values / len(self.df) * 100).round(2)
            })
            print(missing_df.to_string(index=False))
        else:
            print("No missing values found!")
        print()
        
        # ============== NUMERIC COLUMNS ANALYSIS ==============
        numeric_cols = self.df.select_dtypes(include=[np.number]).columns
        if len(numeric_cols) > 0:
            print("6. NUMERIC COLUMNS - DESCRIPTIVE STATISTICS")
            print("-" * 70)
            print(self.df[numeric_cols].describe())
            print()
            
            print("Additional Numeric Statistics:")
            print("-" * 70)
            for col in numeric_cols:
                print(f"\n{col}:")
                print(f"  Mean: {self.df[col].mean():.2f}")
                print(f"  Median: {self.df[col].median():.2f}")
                print(f"  Mode: {self.df[col].mode().values[0] if len(self.df[col].mode()) > 0 else 'N/A'}")
                print(f"  Std Dev: {self.df[col].std():.2f}")
                print(f"  Variance: {self.df[col].var():.2f}")
                print(f"  Range: {self.df[col].min():.2f} to {self.df[col].max():.2f}")
                print(f"  IQR: {self.df[col].quantile(0.75) - self.df[col].quantile(0.25):.2f}")
            print()
        
        categorical_cols = self.df.select_dtypes(include=['object', 'category']).columns
        if len(categorical_cols) > 0:
            print("7. CATEGORICAL COLUMNS - UNIQUE VALUES")
            print("-" * 70)
            for col in categorical_cols:
                unique_count = self.df[col].nunique()
                print(f"\n{col}: {unique_count} unique value(s)")
                
                if unique_count <= max_unique:
                    print(f"  All unique values and counts:")
                    value_counts = self.df[col].value_counts()
                    for val, count in value_counts.items():
                        pct = (count / len(self.df)) * 100
                        print(f"    '{val}': {count} ({pct:.1f}%)")
                else:
                    print(f"  (Too many unique values to display. Showing top 10)")
                    value_counts = self.df[col].value_counts().head(10)
                    for val, count in value_counts.items():
                        pct = (count / len(self.df)) * 100
                        print(f"    '{val}': {count} ({pct:.1f}%)")
            print()
        
        print("8. DATA PREVIEW")
        print("-" * 70)
        print("First 5 rows:")
        print(self.df.head())
        print("\nLast 5 rows:")
        print(self.df.tail())
        print()
        
        print(f"{'='*70}\n")
        
    def create_correlation_heatmap(self, method='pearson', figsize=(12, 10), title="Correlation Heatmap"):
        """
        Create a heatmap for correlation between numeric features.
        
        Parameters:
        -----------
        df : pd.DataFrame
            Input dataframe with numeric features
        method : str, default='pearson'
            Correlation method: 'pearson', 'spearman', or 'kendall'
        figsize : tuple, default=(12, 10)
            Figure size (width, height)
        title : str, default="Correlation Heatmap"
            Title of the heatmap
        
        Returns:
        --------
        fig, ax : matplotlib figure and axes objects
        """
        numeric_df = self.df.select_dtypes(include=[np.number])
        
        corr_matrix = numeric_df.corr(method=method)
        
        fig, ax = plt.subplots(figsize=figsize)
        
        sns.heatmap(
            corr_matrix, 
            annot=True, 
            fmt='.2f', 
            cmap='coolwarm', 
            center=0,
            square=True, 
            linewidths=0.5,
            cbar_kws={'label': 'Correlation'},
            ax=ax
        )
        
        ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
        plt.xticks(rotation=45, ha='right')
        plt.yticks(rotation=0)
        plt.tight_layout()
        
        return fig, ax

    def create_mutual_information_heatmap(self, figsize=(12, 10), title="Mutual Information Heatmap"):
        """
        Create a heatmap for mutual information between features.
        
        Parameters:
        -----------
        df : pd.DataFrame
            Input dataframe with numeric features
        target_col : str, optional
            Name of target column. If None, uses all features
        figsize : tuple, default=(12, 10)
            Figure size (width, height)
        title : str, default="Mutual Information Heatmap"
            Title of the heatmap
        
        Returns:
        --------
        fig, ax : matplotlib figure and axes objects
        """
        numeric_df = self.df.select_dtypes(include=[np.number]).dropna()
        
        if numeric_df.empty:
            raise ValueError("No numeric columns found in dataframe")
        
        mi_matrix = np.zeros((len(numeric_df.columns), len(numeric_df.columns)))
        
        for i, col1 in enumerate(numeric_df.columns):
            for j, col2 in enumerate(numeric_df.columns):
                if i == j:
                    mi_matrix[i, j] = 1.0
                else:
                    try:
                        mi = mutual_info_regression(numeric_df[[col2]].values, numeric_df[col1].values, random_state=42)
                        mi_matrix[i, j] = mi[0] if len(mi) > 0 else 0
                    except:
                        mi_matrix[i, j] = 0
        
        mi_max = np.max(mi_matrix)
        if mi_max > 0:
            mi_matrix = mi_matrix / mi_max
        
        fig, ax = plt.subplots(figsize=figsize)
        
        sns.heatmap(
            mi_matrix,
            annot=True,
            fmt='.3f',
            cmap='YlOrRd',
            square=True,
            linewidths=0.5,
            xticklabels=numeric_df.columns,
            yticklabels=numeric_df.columns,
            cbar_kws={'label': 'Normalized MI'},
            ax=ax
        )
        
        ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
        plt.xticks(rotation=45, ha='right')
        plt.yticks(rotation=0)
        plt.tight_layout()
        
        return fig, ax

    def create_combined_heatmap(self, figsize=(16, 6)):
        """
        Create side-by-side heatmaps for both correlation and mutual information.
        
        Parameters:
        -----------
        df : pd.DataFrame
            Input dataframe with numeric features
        figsize : tuple, default=(16, 6)
            Figure size (width, height)
        
        Returns:
        --------
        fig, axes : matplotlib figure and axes objects
        """
        numeric_df = self.df.select_dtypes(include=[np.number]).dropna()
        
        fig, axes = plt.subplots(1, 2, figsize=figsize)
        
        corr_matrix = numeric_df.corr(method='pearson')
        sns.heatmap(
            corr_matrix,
            annot=True,
            fmt='.2f',
            cmap='coolwarm',
            center=0,
            square=True,
            linewidths=0.5,
            ax=axes[0],
            cbar_kws={'label': 'Correlation'}
        )
        axes[0].set_title('Pearson Correlation', fontsize=12, fontweight='bold')
        axes[0].set_xticklabels(axes[0].get_xticklabels(), rotation=45, ha='right')
        
        mi_matrix = np.zeros((len(numeric_df.columns), len(numeric_df.columns)))
        for i, col1 in enumerate(numeric_df.columns):
            for j, col2 in enumerate(numeric_df.columns):
                if i == j:
                    mi_matrix[i, j] = 1.0
                else:
                    try:
                        mi = mutual_info_regression(numeric_df[[col2]].values, numeric_df[col1].values, random_state=42)
                        mi_matrix[i, j] = mi[0] if len(mi) > 0 else 0
                    except:
                        mi_matrix[i, j] = 0
        
        mi_max = np.max(mi_matrix)
        if mi_max > 0:
            mi_matrix = mi_matrix / mi_max
        
        sns.heatmap(
            mi_matrix,
            annot=True,
            fmt='.3f',
            cmap='YlOrRd',
            square=True,
            linewidths=0.5,
            xticklabels=numeric_df.columns,
            yticklabels=numeric_df.columns,
            ax=axes[1],
            cbar_kws={'label': 'Normalized MI'}
        )
        axes[1].set_title('Mutual Information', fontsize=12, fontweight='bold')
        axes[1].set_xticklabels(axes[1].get_xticklabels(), rotation=45, ha='right')
        
        plt.tight_layout()
        return fig, axes

# if __name__ == "__main__":
#     data = pd.read_csv("data/data.csv")

#     viz = DataVisualizer(data, resample_data = True, n_points = 50, figsize=(8, 5))
#     viz.print_dataframe_info(name="Employee Data", max_unique=20)
#     viz.plot_histogram('Employee Data', bins=20, kde=True)
#     viz.plot_pdf('Employee Data', hue='species')
#     viz.plot_bar(x_column='Employee Data')
#     viz.plot_scatter('Employee Data', 'Employee Data', hue='species')
#     viz.plot_boxplot(y_column='Employee Data', x_column='timestamp')
#     viz.plot_correlation_heatmap()