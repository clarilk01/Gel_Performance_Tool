import io
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gel_tool import (  # noqa: E402
    assess, kpi_score, load_runs, recommend, runs_until_action, score_runs, simulate_runs, status_of,
)
from gel_tool.config import KPIS  # noqa: E402


def test_weights_add_up_to_one():
    assert sum(cfg["weight"] for cfg in KPIS.values()) == pytest.approx(1.0)


@pytest.mark.parametrize("kpi", list(KPIS))
def test_kpi_score_is_100_when_new_and_0_at_limit(kpi):
    assert kpi_score(kpi, KPIS[kpi]["new"]) == 100
    assert kpi_score(kpi, KPIS[kpi]["limit"]) == 0


def test_kpi_score_is_halfway_between_new_and_limit():
    assert kpi_score("pressure_bar", 2.25) == pytest.approx(50)   # halfway 1.5 -> 3.0
    assert kpi_score("plates_per_m", 2250) == pytest.approx(50)   # halfway 3000 -> 1500


def test_kpi_score_stays_between_0_and_100():
    assert kpi_score("pressure_bar", 9.0) == 0
    assert kpi_score("pressure_bar", 1.0) == 100


def test_asymmetry_is_bad_in_both_directions():
    assert kpi_score("asymmetry", 1.4) == pytest.approx(50)   # tailing, halfway to 1.8
    assert kpi_score("asymmetry", 0.9) == pytest.approx(50)   # fronting, halfway to 0.8
    assert kpi_score("asymmetry", 0.8) == 0


def test_overall_score_is_weighted_sum():
    runs = pd.DataFrame({"run": [1], "date": ["2025-01-01"], "pressure_bar": [2.25],
                         "plates_per_m": [3000], "asymmetry": [1.0], "yield_pct": [80.0]})
    # 0.3*50 + 0.3*100 + 0.2*100 + 0.2*0 = 65
    assert score_runs(runs)["score"].iloc[0] == pytest.approx(65)


def test_status_thresholds():
    assert status_of(70) == "Good"
    assert status_of(69.9) == "Watch"
    assert status_of(40) == "Watch"
    assert status_of(39.9) == "Action needed"


def test_weakest_kpi_decides_the_action():
    row = {"score": 30, "pressure_bar_score": 80, "plates_per_m_score": 10,
           "asymmetry_score": 50, "yield_pct_score": 60}
    weakest, action, _ = recommend(row)
    assert weakest == "plates_per_m" and action == "Repack the column"
    row["pressure_bar_score"] = 5
    assert recommend(row)[1] == "Fluidize the bed"


def test_good_column_needs_no_action():
    row = {"score": 90, "pressure_bar_score": 80, "plates_per_m_score": 95,
           "asymmetry_score": 90, "yield_pct_score": 99}
    assert recommend(row)[1] == "No action needed"


def test_forecast_on_a_straight_line():
    scored = pd.DataFrame({"run": range(1, 11), "score": [100 - 5 * i for i in range(10)]})
    # last score 55 at run 10, falling 5 per run -> reaches 40 at run 13
    assert runs_until_action(scored) == 3


def test_forecast_none_when_not_falling():
    scored = pd.DataFrame({"run": range(1, 11), "score": [80.0] * 10})
    assert runs_until_action(scored) is None


def test_example_column_wears_out():
    scored = score_runs(simulate_runs(100))
    assert assess(scored, 1)["status"] == "Good"
    assert assess(scored, 100)["status"] == "Action needed"


def test_load_runs_reports_missing_columns():
    csv = io.StringIO("run,date,pressure_bar\n1,2025-01-01,1.6\n")
    with pytest.raises(ValueError, match="plates_per_m"):
        load_runs(csv)
