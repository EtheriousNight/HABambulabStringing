"""Tests für die Stringing-Spezialist-Simulation im Benchmark."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_PATH = ROOT / "benchmark" / "run_benchmark.py"


def _load_benchmark():
    spec = importlib.util.spec_from_file_location(
        "benchmark_run_benchmark", BENCHMARK_PATH
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _result(rb, *, model, image_file, category, stringing, confidence, cost):
    return rb.ModelResult(
        model=model,
        image_file=image_file,
        category=category,
        latency_ms=1000.0,
        est_cost_usd=cost,
        scores={
            "stringing_score": stringing,
            "spaghetti_score": 0,
            "warping_score": 0,
            "layer_shift_score": 0,
            "bed_adhesion_failure": False,
        },
        observations="Test",
        confidence=confidence,
    )


def test_simulate_stringing_specialist_only_escalates_uncertain_frames():
    rb = _load_benchmark()

    main = rb.BenchmarkSummary(
        model="main",
        results=[
            _result(
                rb,
                model="main",
                image_file="stringing_1.jpg",
                category="stringing",
                stringing=35,
                confidence=0.9,
                cost=0.001,
            ),
            _result(
                rb,
                model="main",
                image_file="clean_1.jpg",
                category="clean",
                stringing=0,
                confidence=0.95,
                cost=0.001,
            ),
        ],
    )
    specialist = rb.BenchmarkSummary(
        model="specialist",
        results=[
            _result(
                rb,
                model="specialist",
                image_file="stringing_1.jpg",
                category="stringing",
                stringing=40,
                confidence=0.95,
                cost=0.002,
            ),
            _result(
                rb,
                model="specialist",
                image_file="clean_1.jpg",
                category="clean",
                stringing=0,
                confidence=0.95,
                cost=0.002,
            ),
        ],
    )

    combo = rb.simulate_stringing_specialist(
        main,
        specialist,
        main_threshold=40,
        margin=15,
        confidence_threshold=0.85,
    )

    assert combo.specialist_calls == 1
    assert combo.trigger_rate_pct == 50.0
    assert combo.summary.results[0].scores["stringing_score"] == 40
    # Clean-Frame bleibt beim Hauptmodell (kein Spezialisten-Call)
    assert combo.summary.results[1].scores["stringing_score"] == 0
    assert combo.summary.results[1].est_cost_usd == 0.001
    assert combo.estimated_cost_per_scan_cents == 0.2


def test_simulate_stringing_specialist_keeps_higher_main_score():
    rb = _load_benchmark()

    main = rb.BenchmarkSummary(
        model="main",
        results=[
            _result(
                rb,
                model="main",
                image_file="stringing_1.jpg",
                category="stringing",
                stringing=50,
                confidence=0.6,
                cost=0.001,
            )
        ],
    )
    specialist = rb.BenchmarkSummary(
        model="specialist",
        results=[
            _result(
                rb,
                model="specialist",
                image_file="stringing_1.jpg",
                category="stringing",
                stringing=20,
                confidence=0.95,
                cost=0.002,
            )
        ],
    )

    combo = rb.simulate_stringing_specialist(
        main,
        specialist,
        main_threshold=40,
        margin=15,
        confidence_threshold=0.85,
    )

    assert combo.specialist_calls == 1
    assert combo.summary.results[0].scores["stringing_score"] == 50
