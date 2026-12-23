from pathlib import Path

from flask import Flask, render_template, jsonify, request
from datetime import date
import math
import numbers

# =========================================================
# BACKEND IMPORTS
# =========================================================

from core.analytics import get_analytics

from core.forecasting import (
    get_all_forecasts,
    get_forecast_summary
)

from core.inventory import (
    get_inventory_overview,
    get_all_inventory,
    get_part_inventory
)

from core.suppliers import (
    get_all_suppliers,
    get_supplier,
    get_supplier_summary
)

from core.anomalies import (
    get_all_anomalies,
    get_anomaly_summary,
    get_part_anomalies
)

from core.simulation import (
    get_all_simulations,
    get_scenario_names,
    get_scenario_results,
    get_part_simulations,
    get_simulation_summary
)

from core.search import search_spare_parts

from core.rag import (
    retrieve_policy_chunks,
    get_policy_sources
)

from agents.coordinator import run_coordinator
from core.database import get_db_status, query_df


# =========================================================
# FLASK APPLICATION
# =========================================================

app = Flask(__name__)


# =========================================================
# SAFE JSON CONVERSION
# =========================================================

def clean_json_data(data):
    """Convert NaN and Infinity into JSON-safe None values."""

    if isinstance(data, dict):
        return {
            key: clean_json_data(value)
            for key, value in data.items()
        }

    if isinstance(data, (list, tuple)):
        return [clean_json_data(value) for value in data]

    if isinstance(data, numbers.Real) and not isinstance(data, bool):
        if not math.isfinite(float(data)):
            return None

    return data


def safe_jsonify(data, status=200):
    """Return JSON after cleaning non-finite numeric values."""
    return jsonify(clean_json_data(data)), status


# =========================================================
# HOME AND DASHBOARD PAGES
# =========================================================

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/analytics")
def analytics_page():
    return render_template("analytics.html")


@app.route("/api/analytics")
def analytics_api():
    return safe_jsonify(get_analytics())


@app.route("/inventory")
def inventory_page():
    return render_template("inventory.html")


@app.route("/forecasts")
def forecasts_page():
    return render_template("forecasts.html")


@app.route("/suppliers")
def suppliers_page():
    return render_template("suppliers.html")


@app.route("/anomalies")
def anomalies_page():
    return render_template("anomalies.html")


@app.route("/simulation")
def simulation_page():
    return render_template("simulation.html")


@app.route("/search")
def search_page():
    return render_template("search.html")


@app.route("/policies")
def policies_page():
    return render_template("policies.html")


@app.route("/procurement")
def procurement_page():
    return render_template("procurement.html")


# =========================================================
# HEALTH API
# =========================================================

@app.route("/health")
def health():
    return safe_jsonify({
        "status": "success",
        "application": "Predictive Spare Parts AI"
    })


# =========================================================
# FORECASTING APIs
# =========================================================

@app.route("/api/forecasts")
def forecasts_api():
    return safe_jsonify(get_all_forecasts())


@app.route("/api/forecast-summary")
def forecast_summary_api():
    return safe_jsonify(get_forecast_summary())


# =========================================================
# INVENTORY APIs
# =========================================================

@app.route("/api/inventory")
def inventory_api():
    return safe_jsonify(get_all_inventory())


@app.route("/api/inventory-overview")
def inventory_overview_api():
    return safe_jsonify(get_inventory_overview())


@app.route("/api/inventory/<part_code>")
def part_inventory_api(part_code):
    result = get_part_inventory(part_code)

    if result is None:
        return safe_jsonify({
            "status": "error",
            "message": "Part not found"
        }, 404)

    return safe_jsonify(result)


# =========================================================
# SUPPLIER APIs
# =========================================================

@app.route("/api/suppliers")
def suppliers_api():
    return safe_jsonify(get_all_suppliers())


@app.route("/api/supplier-summary")
def supplier_summary_api():
    return safe_jsonify(get_supplier_summary())


@app.route("/api/suppliers/<supplier_id>")
def supplier_details_api(supplier_id):
    result = get_supplier(supplier_id)

    if result is None:
        return safe_jsonify({
            "status": "error",
            "message": "Supplier not found"
        }, 404)

    return safe_jsonify(result)


# =========================================================
# ANOMALY DETECTION APIs
# =========================================================

@app.route("/api/anomalies")
def anomalies_api():
    return safe_jsonify(get_all_anomalies())


@app.route("/api/anomaly-summary")
def anomaly_summary_api():
    return safe_jsonify(get_anomaly_summary())


@app.route("/api/anomalies/part/<part_code>")
def part_anomalies_api(part_code):
    return safe_jsonify(get_part_anomalies(part_code))


# =========================================================
# WHAT-IF SIMULATION APIs
# =========================================================

@app.route("/api/simulations")
def simulations_api():
    return safe_jsonify(get_all_simulations())


@app.route("/api/simulation-summary")
def simulation_summary_api():
    return safe_jsonify(get_simulation_summary())


@app.route("/api/simulation-scenarios")
def simulation_scenarios_api():
    return safe_jsonify(get_scenario_names())


@app.route("/api/simulations/scenario/<scenario_name>")
def scenario_results_api(scenario_name):
    return safe_jsonify(get_scenario_results(scenario_name))


@app.route("/api/simulations/part/<part_code>")
def part_simulations_api(part_code):
    return safe_jsonify(get_part_simulations(part_code))


# =========================================================
# INTELLIGENT SPARE PARTS SEARCH API
# =========================================================

@app.route("/api/search")
def search_api():

    query = request.args.get("q", "").strip()

    try:
        limit = int(request.args.get("limit", 10))
        limit = max(1, min(limit, 50))

    except ValueError:
        return safe_jsonify({
            "status": "error",
            "message": "Limit must be a valid integer."
        }, 400)

    if not query:
        return safe_jsonify({
            "status": "error",
            "message": "Please enter a search query."
        }, 400)

    results = search_spare_parts(query, limit)

    return safe_jsonify({
        "query": query,
        "total_results": len(results),
        "results": results
    })


# =========================================================
# RAG POLICY RETRIEVAL APIs
# =========================================================

@app.route("/api/policies/search")
def policy_search_api():

    query = request.args.get("q", "").strip()
    request_date = request.args.get("date")

    try:
        limit = int(request.args.get("limit", 5))
        limit = max(1, min(limit, 20))

    except ValueError:
        return safe_jsonify({
            "status": "error",
            "message": "Limit must be a valid integer."
        }, 400)

    if not query:
        return safe_jsonify({
            "status": "error",
            "message": "Please enter a policy search query."
        }, 400)

    try:
        results = retrieve_policy_chunks(
            query=query,
            request_date=request_date,
            limit=limit
        )

        return safe_jsonify({
            "query": query,
            "request_date": request_date or date.today().isoformat(),
            "total_results": len(results),
            "results": results
        })

    except (ValueError, TypeError) as error:
        return safe_jsonify({
            "status": "error",
            "message": str(error)
        }, 400)


@app.route("/api/policies/sources")
def policy_sources_api():

    query = request.args.get("q", "").strip()
    request_date = request.args.get("date")

    if not query:
        return safe_jsonify({
            "status": "error",
            "message": "Please enter a policy search query."
        }, 400)

    try:
        results = get_policy_sources(
            query=query,
            request_date=request_date
        )

        return safe_jsonify({
            "query": query,
            "total_sources": len(results),
            "sources": results
        })

    except (ValueError, TypeError) as error:
        return safe_jsonify({
            "status": "error",
            "message": str(error)
        }, 400)


# =========================================================
# MULTI-AGENT PROCUREMENT WORKFLOW API
# =========================================================

@app.route("/api/agent/process", methods=["POST"])
def agent_process_api():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return safe_jsonify({
            "status": "error",
            "message": "Please provide a valid JSON request."
        }, 400)

    message = data.get("message", "").strip()
    request_date = data.get("request_date")

    if not message:
        return safe_jsonify({
            "status": "error",
            "message": "Maintenance request message is required."
        }, 400)

    try:
        result = run_coordinator(
            message=message,
            request_date=request_date
        )

        return safe_jsonify(result)

    except (ValueError, TypeError) as error:
        return safe_jsonify({
            "status": "error",
            "message": str(error)
        }, 400)

    except Exception:
        app.logger.exception("Multi-agent workflow failed.")

        return safe_jsonify({
            "status": "error",
            "message": "The procurement workflow could not be completed."
        }, 500)


import portal

portal.init_app(app)
import employee
employee.init_app(app)


# =========================================================
# APPLICATION ENTRY POINT
# =========================================================



@app.route("/api/db-status")
def api_db_status():
    """Return live SQLite database status and table row counts."""
    return safe_jsonify(get_db_status())


@app.route("/api/model-metrics")
def api_model_metrics():
    """Return ML model evaluation metrics from SQLite."""
    df = query_df("SELECT * FROM forecast_model_metrics ORDER BY MAE ASC")
    return safe_jsonify(df.to_dict(orient="records"))



@app.route("/api/chat", methods=["POST"])
def api_chat():
    """Gemini-powered chatbot & voice assistant with full SQLite, ML, and RAG context."""
    import os, json, urllib.request
    payload = request.get_json(silent=True) or {}
    user_msg = (payload.get("message") or "").strip()
    if not user_msg:
        return safe_jsonify({"error": "Empty message"}, status=400)

    env_path = Path(__file__).resolve().parent / ".env"
    if "GEMINI_API_KEY" not in os.environ and env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.strip().startswith("GEMINI_API_KEY="):
                os.environ["GEMINI_API_KEY"] = line.split("=", 1)[1].strip().strip('"').strip("'")

    api_key = os.environ.get("GEMINI_API_KEY", "")

    inv_df = query_df("SELECT part_code, on_hand, reserved, (on_hand - reserved) AS usable, stockout_risk, excess_inventory_risk, suggested_order_qty FROM inventory_risk_analysis")
    fc_df = query_df("SELECT part_code, forecast_7_days, forecast_30_days, forecast_90_days, confidence, method FROM demand_forecasts")
    metrics_df = query_df("SELECT * FROM forecast_model_metrics ORDER BY MAE ASC")
    sup_df = query_df("SELECT * FROM suppliers")

    context_str = (
        "Inventory & Risk (27 parts):\n" + inv_df.to_string(index=False) +
        "\n\nDemand Forecasts (ExtraTrees ML):\n" + fc_df.to_string(index=False) +
        "\n\nML Model Benchmarks:\n" + metrics_df.to_string(index=False) +
        "\n\nSuppliers:\n" + sup_df.to_string(index=False)
    )

    if api_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
            prompt = (
                "You are SmartSpare AI, an Industry 4.0 Predictive Spare Parts & Procurement Assistant. "
                "Answer any user question concisely, accurately, and cite exact numbers from the live database below. "
                "Never approve unconfirmed substitutes or real orders without human approval.\n\n"
                f"{context_str}\n\nUser Question: {user_msg}"
            )
            body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                reply = res["candidates"][0]["content"]["parts"][0]["text"]
                return safe_jsonify({"reply": reply, "source": "gemini-2.5-flash"})
        except Exception:
            pass

    low = user_msg.lower()
    if low in {"hi", "hello", "hey", "hii", "good morning", "good afternoon", "good evening"}:
        return safe_jsonify({
            "reply": "Hello! I am SmartSpare AI. Ask me about any spare part (e.g. BRG-204), ML model accuracy, suppliers, anomalies, or procurement policies.",
            "source": "smartspare-assistant"
        })

    if any(k in low for k in ["model", "accuracy", "mae", "rmse", "extratrees", "forecast"]):
        top = metrics_df.iloc[0]
        return safe_jsonify({
            "reply": f"Our best demand forecasting model is {top['Model']} with MAE {top['MAE']:.4f} and RMSE {top['RMSE']:.4f} on a 10-week time-series holdout (beating Recent Average Baseline MAE 0.8402).",
            "source": "sqlite-metrics"
        })

    if any(k in low for k in ["supplier", "lead time", "delay", "express"]):
        lines = [f"{r.get('supplier_id', '')} ({r.get('supplier_name') or r.get('name', 'Supplier')}): {r.get('default_lead_days', r.get('lead_days', 'N/A'))}d lead, Express: {r.get('express_available', 'N/A')} (+{r.get('express_surcharge_pct', 0)}%)" for r in sup_df.to_dict(orient="records")]
        return safe_jsonify({"reply": "Suppliers: " + " | ".join(lines), "source": "sqlite-suppliers"})

    if any(k in low for k in ["anomaly", "anomalies", "mismatch", "spike"]):
        anom = get_anomaly_summary()
        return safe_jsonify({
            "reply": f"Detected {anom.get('total_anomalies', 0)} total anomalies ({anom.get('high_severity', 0)} high severity), including stock count mismatches and usage spikes.",
            "source": "anomaly-engine"
        })

    if any(k in low for k in ["policy", "approval", "substitute", "rule", "limit"]):
        chunks = retrieve_policy_chunks(user_msg)
        if chunks:
            c = chunks[0]
            return safe_jsonify({
                "reply": f"Policy ({c.get('source_file', 'DOC')}): {c.get('text', '')[:280]}",
                "source": "rag-policy"
            })

    for row in inv_df.to_dict(orient="records"):
        pc = str(row["part_code"])
        if pc.lower() in low:
            fc_match = fc_df[fc_df["part_code"] == pc]
            f30 = fc_match.iloc[0]["forecast_30_days"] if not fc_match.empty else "N/A"
            return safe_jsonify({
                "reply": f"{pc}: On-hand {row['on_hand']}, Reserved {row['reserved']}, Usable {row['usable']}. Stock-out risk: {row['stockout_risk']}, Excess risk: {row['excess_inventory_risk']}. 30-day ML forecast: {f30} units. Suggested order qty: {row['suggested_order_qty']}.",
                "source": "sqlite-live"
            })

    return safe_jsonify({
        "reply": "I can help with spare parts inventory (e.g. BRG-204), ExtraTrees ML forecasts, supplier lead times, anomalies, and procurement policies. What would you like to check?",
        "source": "smartspare-assistant"
    })


if __name__ == "__main__":
    app.run(debug=True)
