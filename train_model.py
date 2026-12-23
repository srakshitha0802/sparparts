"""Train and evaluate demand forecasting models on spare parts usage history."""

import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import (
    ExtraTreesRegressor,
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
MODELS_DIR = BASE_DIR / "models"
OUTPUTS_DIR = BASE_DIR / "outputs"

CRITICALITY_MAP = {"Low": 0, "Medium": 1, "High": 2, "Critical": 3}

FEATURE_COLS = [
    "lag_1",
    "lag_2",
    "lag_3",
    "lag_4",
    "roll_mean_4",
    "roll_mean_8",
    "roll_mean_12",
    "roll_std_4",
    "roll_std_8",
    "ewm_mean_4",
    "trend_4_vs_12",
    "zero_ratio_8",
    "week_of_year",
    "month",
    "criticality_num",
    "lead_days",
    "reorder_level",
    "safety_stock",
]


def build_feature_frame(usage_df: pd.DataFrame, parts_df: pd.DataFrame) -> pd.DataFrame:
    """Build supervised time-series features per part_code."""
    df = usage_df.copy()
    df["week_start"] = pd.to_datetime(df["week_start"])
    df = df.sort_values(["part_code", "week_start"]).reset_index(drop=True)

    parts_meta = parts_df[
        ["part_code", "criticality", "lead_days", "reorder_level", "safety_stock"]
    ].copy()
    parts_meta["criticality_num"] = (
        parts_meta["criticality"].map(CRITICALITY_MAP).fillna(1)
    )
    parts_meta["lead_days"] = pd.to_numeric(parts_meta["lead_days"], errors="coerce").fillna(7.0)
    parts_meta["reorder_level"] = pd.to_numeric(parts_meta["reorder_level"], errors="coerce").fillna(5.0)
    parts_meta["safety_stock"] = pd.to_numeric(parts_meta["safety_stock"], errors="coerce").fillna(2.0)

    frames = []
    for part_code, grp in df.groupby("part_code", sort=False):
        g = grp.copy()
        y = g["qty_used"].astype(float)
        g["lag_1"] = y.shift(1)
        g["lag_2"] = y.shift(2)
        g["lag_3"] = y.shift(3)
        g["lag_4"] = y.shift(4)

        shifted = y.shift(1)
        g["roll_mean_4"] = shifted.rolling(4, min_periods=1).mean()
        g["roll_mean_8"] = shifted.rolling(8, min_periods=1).mean()
        g["roll_mean_12"] = shifted.rolling(12, min_periods=1).mean()
        g["roll_std_4"] = shifted.rolling(4, min_periods=1).std().fillna(0.0)
        g["roll_std_8"] = shifted.rolling(8, min_periods=1).std().fillna(0.0)
        g["ewm_mean_4"] = shifted.ewm(span=4, adjust=False).mean()
        g["trend_4_vs_12"] = g["roll_mean_4"] - g["roll_mean_12"]
        g["zero_ratio_8"] = (shifted == 0).rolling(8, min_periods=1).mean()
        g["week_of_year"] = g["week_start"].dt.isocalendar().week.astype(int)
        g["month"] = g["week_start"].dt.month.astype(int)
        frames.append(g)

    feat_df = pd.concat(frames, ignore_index=True)
    feat_df = feat_df.merge(
        parts_meta[
            ["part_code", "criticality_num", "lead_days", "reorder_level", "safety_stock"]
        ],
        on="part_code",
        how="left",
    )
    feat_df[["criticality_num", "lead_days", "reorder_level", "safety_stock"]] = (
        feat_df[["criticality_num", "lead_days", "reorder_level", "safety_stock"]].fillna(0.0)
    )
    return feat_df


def train_and_evaluate():
    usage_df = pd.read_csv(DATA_DIR / "usage_history.csv")
    parts_df = pd.read_csv(DATA_DIR / "parts.csv")

    feat_df = build_feature_frame(usage_df, parts_df)
    # Drop initial rows without lag_1
    train_ready = feat_df.dropna(subset=["lag_1"]).copy()
    train_ready[FEATURE_COLS] = train_ready[FEATURE_COLS].fillna(0.0)

    # Time-based holdout: last 10 weeks
    max_date = train_ready["week_start"].max()
    cutoff = max_date - pd.Timedelta(weeks=10)
    train_split = train_ready[train_ready["week_start"] <= cutoff]
    val_split = train_ready[train_ready["week_start"] > cutoff]

    X_train, y_train = train_split[FEATURE_COLS], train_split["qty_used"]
    X_val, y_val = val_split[FEATURE_COLS], val_split["qty_used"]

    candidates = {
        "HistGradientBoosting": HistGradientBoostingRegressor(
            max_iter=200,
            learning_rate=0.05,
            max_depth=4,
            l2_regularization=1.0,
            random_state=42,
        ),
        "GradientBoosting": GradientBoostingRegressor(
            n_estimators=200,
            learning_rate=0.04,
            max_depth=3,
            subsample=0.85,
            random_state=42,
        ),
        "Random Forest": RandomForestRegressor(
            n_estimators=300,
            max_depth=8,
            min_samples_leaf=3,
            random_state=42,
            n_jobs=-1,
        ),
        "ExtraTrees": ExtraTreesRegressor(
            n_estimators=300,
            max_depth=8,
            min_samples_leaf=3,
            random_state=42,
            n_jobs=-1,
        ),
        "Ridge Regression": Pipeline(
            [("scaler", StandardScaler()), ("ridge", Ridge(alpha=10.0))]
        ),
    }

    metrics = []
    # Baseline: 4-week rolling mean
    baseline_pred = np.clip(val_split["roll_mean_4"].values, 0, None)
    metrics.append(
        {
            "Model": "Recent Average Baseline",
            "MAE": mean_absolute_error(y_val, baseline_pred),
            "RMSE": root_mean_squared_error(y_val, baseline_pred),
        }
    )

    best_name = None
    best_mae = float("inf")
    best_model = None

    for name, model in candidates.items():
        model.fit(X_train, y_train)
        preds = np.clip(model.predict(X_val), 0, None)
        mae = mean_absolute_error(y_val, preds)
        rmse = root_mean_squared_error(y_val, preds)
        metrics.append({"Model": name, "MAE": mae, "RMSE": rmse})
        if mae < best_mae:
            best_mae = mae
            best_name = name
            best_model = model

    metrics_df = pd.DataFrame(metrics).sort_values("MAE").reset_index(drop=True)
    print("Model Evaluation Results (10-week time-series holdout):")
    print(metrics_df.to_string(index=False))

    # Retrain best model on all available data
    X_all = train_ready[FEATURE_COLS]
    y_all = train_ready["qty_used"]
    best_model.fit(X_all, y_all)

    # Save model artifacts
    MODELS_DIR.mkdir(exist_ok=True)
    OUTPUTS_DIR.mkdir(exist_ok=True)
    model_bundle = {
        "model_name": best_name,
        "model": best_model,
        "features": FEATURE_COLS,
        "val_mae": round(float(best_mae), 4),
    }
    with open(MODELS_DIR / "demand_model.pkl", "wb") as f:
        pickle.dump(model_bundle, f)
    with open(OUTPUTS_DIR / "demand_model.pkl", "wb") as f:
        pickle.dump(model_bundle, f)

    metrics_df.to_csv(OUTPUTS_DIR / "forecast_model_metrics.csv", index=False)

    # Generate forecasts for all parts in parts.csv
    forecast_rows = []
    usage_grouped = {k: v.sort_values("week_start") for k, v in usage_df.groupby("part_code")}
    parts_lookup = parts_df.set_index("part_code")

    for part_code in parts_df["part_code"]:
        hist = usage_grouped.get(part_code)
        if hist is None or len(hist) == 0:
            forecast_rows.append(
                {
                    "part_code": part_code,
                    "history_weeks": 0,
                    "confidence": "Unavailable",
                    "forecast_7_days": np.nan,
                    "forecast_30_days": np.nan,
                    "forecast_90_days": np.nan,
                    "method": "Insufficient history",
                }
            )
            continue

        n_weeks = len(hist)
        recent_8 = hist["qty_used"].tail(8).values
        if np.all(recent_8 == 0):
            forecast_rows.append(
                {
                    "part_code": part_code,
                    "history_weeks": n_weeks,
                    "confidence": "High" if n_weeks >= 26 else "Medium",
                    "forecast_7_days": 0.0,
                    "forecast_30_days": 0.0,
                    "forecast_90_days": 0.0,
                    "method": "ZERO_RECENT_DEMAND_RULE",
                }
            )
            continue

        if n_weeks < 12:
            avg_w = float(hist["qty_used"].mean())
            forecast_rows.append(
                {
                    "part_code": part_code,
                    "history_weeks": n_weeks,
                    "confidence": "Low",
                    "forecast_7_days": round(avg_w, 2),
                    "forecast_30_days": round(avg_w * (30.0 / 7.0), 2),
                    "forecast_90_days": round(avg_w * (90.0 / 7.0), 2),
                    "method": "Recent Average",
                }
            )
            continue

        # Iterative 13-week (90-day) recursive forecast using the trained ML model
        p_meta = parts_lookup.loc[part_code]
        crit_num = float(CRITICALITY_MAP.get(p_meta.get("criticality", "Medium"), 1))
        lead_days = float(pd.to_numeric(p_meta.get("lead_days", 7), errors="coerce") or 7.0)
        reorder_lvl = float(pd.to_numeric(p_meta.get("reorder_level", 5), errors="coerce") or 5.0)
        safety_stk = float(pd.to_numeric(p_meta.get("safety_stock", 2), errors="coerce") or 2.0)

        history_vals = list(hist["qty_used"].astype(float).values)
        last_date = pd.to_datetime(hist["week_start"].max())
        weekly_preds = []

        for step in range(1, 14):
            pred_date = last_date + pd.Timedelta(weeks=step)
            s = pd.Series(history_vals)
            row = {
                "lag_1": history_vals[-1],
                "lag_2": history_vals[-2] if len(history_vals) >= 2 else history_vals[-1],
                "lag_3": history_vals[-3] if len(history_vals) >= 3 else history_vals[-1],
                "lag_4": history_vals[-4] if len(history_vals) >= 4 else history_vals[-1],
                "roll_mean_4": float(s.tail(4).mean()),
                "roll_mean_8": float(s.tail(8).mean()),
                "roll_mean_12": float(s.tail(12).mean()),
                "roll_std_4": float(s.tail(4).std(ddof=1)) if len(s) >= 2 else 0.0,
                "roll_std_8": float(s.tail(8).std(ddof=1)) if len(s) >= 2 else 0.0,
                "ewm_mean_4": float(s.ewm(span=4, adjust=False).mean().iloc[-1]),
                "trend_4_vs_12": float(s.tail(4).mean() - s.tail(12).mean()),
                "zero_ratio_8": float((s.tail(8) == 0).mean()),
                "week_of_year": int(pred_date.isocalendar().week),
                "month": int(pred_date.month),
                "criticality_num": crit_num,
                "lead_days": lead_days,
                "reorder_level": reorder_lvl,
                "safety_stock": safety_stk,
            }
            X_step = pd.DataFrame([row])[FEATURE_COLS].fillna(0.0)
            pred_w = float(max(0.0, best_model.predict(X_step)[0]))
            weekly_preds.append(pred_w)
            history_vals.append(pred_w)

        f7 = weekly_preds[0]
        f30 = sum(weekly_preds[:4]) + (2.0 / 7.0) * weekly_preds[4]
        f90 = sum(weekly_preds[:12]) + (6.0 / 7.0) * weekly_preds[12]

        forecast_rows.append(
            {
                "part_code": part_code,
                "history_weeks": n_weeks,
                "confidence": "High" if n_weeks >= 26 else "Medium",
                "forecast_7_days": round(f7, 2),
                "forecast_30_days": round(f30, 2),
                "forecast_90_days": round(f90, 2),
                "method": best_name,
            }
        )

    forecast_df = pd.DataFrame(forecast_rows)
    forecast_df.to_csv(OUTPUTS_DIR / "demand_forecasts.csv", index=False)
    print(f"\nSaved best model ({best_name}) and updated outputs/demand_forecasts.csv ({len(forecast_df)} parts).")


if __name__ == "__main__":
    train_and_evaluate()
