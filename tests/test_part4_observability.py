import unittest
from prometheus_client import REGISTRY
from monitoring.part4_observability import (
    new_trace_id,
    record_churn_prediction,
    record_llm_usage,
    record_tool_call,
    trace_span,
)

class TestPart4Observability(unittest.TestCase):
    def test_trace_span_records_ok_and_error(self):
        tid = new_trace_id()
        before_ok = REGISTRY.get_sample_value("ai381_trace_spans_total", {"stage": "retrieval", "status": "ok"}) or 0.0
        with trace_span("retrieval", tid) as yielded_id:
            self.assertEqual(yielded_id, tid)
        after_ok = REGISTRY.get_sample_value("ai381_trace_spans_total", {"stage": "retrieval", "status": "ok"}) or 0.0
        self.assertEqual(after_ok, before_ok + 1.0)

        before_err = REGISTRY.get_sample_value("ai381_trace_spans_total", {"stage": "tool_call", "status": "error"}) or 0.0
        with self.assertRaises(RuntimeError):
            with trace_span("tool_call", tid):
                raise RuntimeError("boom")
        after_err = REGISTRY.get_sample_value("ai381_trace_spans_total", {"stage": "tool_call", "status": "error"}) or 0.0
        self.assertEqual(after_err, before_err + 1.0)

    def test_llm_tokens_tool_calls_and_churn_histogram(self):
        before_prompt = REGISTRY.get_sample_value(
            "ai381_llm_tokens_total", {"model": "qwen2.5:3b", "direction": "prompt"}
        ) or 0.0
        record_llm_usage("qwen2.5:3b", prompt_tokens=120, completion_tokens=45)
        after_prompt = REGISTRY.get_sample_value(
            "ai381_llm_tokens_total", {"model": "qwen2.5:3b", "direction": "prompt"}
        ) or 0.0
        self.assertEqual(after_prompt, before_prompt + 120.0)

        record_tool_call("churn_predict", "ok")
        record_churn_prediction(0.72)
        count = REGISTRY.get_sample_value("ai381_churn_probability_count") or 0.0
        self.assertGreaterEqual(count, 1.0)

if __name__ == "__main__":
    unittest.main()
