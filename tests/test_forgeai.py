"""ForgeAI comprehensive test suite."""

import json
import os
import tempfile
from pathlib import Path

import pytest

from forgeai.config import BudgetTracker, chat_json
from forgeai.doc_loader import load_documents, get_folder_manifest
from forgeai.tools_registry import csv_lookup, calculator, open_meteo_weather, current_date
from forgeai.rag_engine import HybridRetriever
from forgeai.intake import run_intake_brief
from forgeai.generator import generate_agent_definition
from forgeai.judge import run_judge, judge_output_contract_valid
from forgeai.optimizer import run_optimizer_cycle
from forgeai.reporter import produce_scorecard, produce_final_report


class TestBudgetTracker:
    def test_init(self):
        bt = BudgetTracker()
        assert bt.total_tokens == 0
        assert bt.latency_sec == 0.0
        assert bt.llm_calls == 0

    def test_check_budget_within(self):
        bt = BudgetTracker()
        assert bt.check_budget(max_tokens=1000, max_seconds=60.0) is True

    def test_check_budget_exceeded_tokens(self):
        bt = BudgetTracker()
        bt.total_tokens = 2000
        assert bt.check_budget(max_tokens=1000) is False

    def test_check_budget_exceeded_seconds(self):
        bt = BudgetTracker()
        bt.latency_sec = 70.0
        assert bt.check_budget(max_seconds=60.0) is False


class TestDocLoader:
    def test_load_documents_creates_docs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            Path(tmpdir, "test.txt").write_text("Hello World")
            docs = load_documents(tmpdir)
            assert len(docs) == 1
            assert docs[0]["text"] == "Hello World"

    def test_load_documents_pdf(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            from fpdf import FPDF
            pdf = FPDF()
            pdf.add_page()
            pdf.set_font("Helvetica", size=11)
            pdf.cell(text="Test PDF content")
            pdf.output(Path(tmpdir, "test.pdf"))
            docs = load_documents(tmpdir)
            assert len(docs) > 0

    def test_get_folder_manifest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            Path(tmpdir, "test.txt").write_text("test")
            manifest = get_folder_manifest(tmpdir)
            assert manifest["total_files"] == 1
            assert ".txt" in manifest["extensions"]


class TestToolsRegistry:
    def test_calculator(self):
        result = calculator("2 + 3 * 4")
        assert result == 14.0

    def test_calculator_simple(self):
        result = calculator("10 - 3")
        assert result == 7.0

    def test_current_date(self):
        result = current_date()
        assert "date" in result
        assert "weekday" in result
        assert "utc_timestamp" in result
        assert "year" in result

    def test_open_meteo_weather(self):
        result = open_meteo_weather(36.82, -121.88, forecast_days=2)
        assert "weathercode" in result.get("daily", {})


class TestRAGEngine:
    def test_hybrid_retriever_index_and_retrieve(self):
        retriever = HybridRetriever(chunk_size=100, chunk_overlap=20, top_k=3, min_similarity_score=0.1, bm25_weight=0.5, tfidf_weight=0.5)
        retriever.index_documents(["chunk one text about horses", "chunk two text about cars", "chunk three text about trucks"])
        results = retriever.retrieve("What about trucks?")
        assert len(results) > 0
        assert results[0]["score"] >= 0.0


class TestIntake:
    def test_run_intake_unattended(self):
        brief = "HR policy assistant"
        docs_dir = "demos/demo1_hr_policy/docs"
        result = run_intake_brief(brief, docs_dir, unattended=True)
        assert "answers" in result
        assert "groundability_report" in result


class TestGenerator:
    def test_generate_agent_definition(self):
        agent_def, tournament_log = generate_agent_definition(
            "HR policy assistant",
            "demos/demo1_hr_policy/docs"
        )
        assert "system_prompt" in agent_def
        assert "retrieval_config" in agent_def
        assert "enabled_tools" in agent_def
        assert "output_contract" in agent_def
        # HR policy brief should select ONLY current_date
        assert agent_def["enabled_tools"] == ["current_date"], f"Expected ['current_date'], got {agent_def['enabled_tools']}"
        # Tournament should have 3 candidates with differentiated scores
        assert "candidates" in tournament_log
        assert len(tournament_log["candidates"]) == 3


class TestJudge:
    def test_judge_output_contract_valid(self):
        response = {"answer": "test", "citations": [], "used_tools": [], "refused": False, "confidence": 0.5}
        result = judge_output_contract_valid(response)
        assert result is True

    def test_judge_invalid_contract(self):
        response = {"answer": "test"}
        result = judge_output_contract_valid(response)
        assert result is False


class TestOptimizer:
    def test_optimizer_run(self):
        result = run_optimizer_cycle(
            {"system_prompt": "test prompt", "enabled_tools": ["current_date"], "retrieval_config": {"chunk_size": 512, "chunk_overlap": 50, "top_k": 5, "min_similarity_score": 0.3, "bm25_weight": 0.5, "tfidf_weight": 0.5}},
            "demos/demo1_hr_policy/docs",
            BudgetTracker(),
            max_iterations=1
        )
        assert "iteration_logs" in result
        assert "classified_failures" in result

    def test_optimizer_has_real_eval_data(self):
        result = run_optimizer_cycle(
            {"system_prompt": "test prompt", "enabled_tools": ["current_date"], "retrieval_config": {"chunk_size": 512, "chunk_overlap": 50, "top_k": 5, "min_similarity_score": 0.3, "bm25_weight": 0.5, "tfidf_weight": 0.5}},
            "demos/demo1_hr_policy/docs",
            BudgetTracker(),
            max_iterations=1
        )
        eval_dataset = result.get("eval_dataset", {}).get("eval_dataset", [])
        assert len(eval_dataset) >= 22, f"Expected at least 22 eval questions, got {len(eval_dataset)}"


class TestReporter:
    def test_produce_scorecard(self):
        scorecard = produce_scorecard(
            [{"eval_results": [{"classification": "correct"}]}],
            {"retrieval_miss": 0}
        )
        assert scorecard["total_questions"] > 0

    def test_produce_final_report(self):
        report = produce_final_report(
            {"system_prompt": "test", "enabled_tools": ["current_date"]},
            [{"eval_results": [{"classification": "correct", "case_id": "1"}]}],
            {"retrieval_miss": 0},
            {"total_questions": 10, "passed": 8, "failed": 2, "classified_failures": {"retrieval_miss": 0}, "iteration_count": 1},
            {"candidates": [{"prompt": "Prompt 1", "scores": [0.8, 0.7, 0.9], "avg_score": 0.8}, {"prompt": "Prompt 2", "scores": [0.6, 0.5, 0.7], "avg_score": 0.6}, {"prompt": "Prompt 3", "scores": [0.7, 0.8, 0.6], "avg_score": 0.7}], "scores": [0.8, 0.6, 0.7], "winner_index": 0}
        )
        assert "FORGEAI" in report
        assert "HONEST FAILURE ANALYSIS" in report