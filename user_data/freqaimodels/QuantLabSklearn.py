"""Small deterministic scikit-learn models using FreqAI's regression pipeline."""

from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge

from freqtrade.freqai.base_models.BaseRegressionModel import BaseRegressionModel


class QuantLabRegression(BaseRegressionModel):
    def fit(self, data_dictionary, dk, **kwargs):
        model = self.estimator(**self.model_training_parameters)
        return model.fit(
            data_dictionary["train_features"],
            data_dictionary["train_labels"].iloc[:, 0],
            sample_weight=data_dictionary["train_weights"],
        )


class QuantLabRidge(QuantLabRegression):
    estimator = Ridge


class QuantLabRandomForest(QuantLabRegression):
    estimator = RandomForestRegressor


class QuantLabGradientBoosting(QuantLabRegression):
    estimator = GradientBoostingRegressor
