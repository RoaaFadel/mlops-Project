import json
import logging
import unittest
from src.app.tracing import new_trace_id, trace_span


class TestTracing(unittest.TestCase):
    def test_tracing_emits_linked_spans(self):
        logger = logging.getLogger("ai381.tracing")
        logger.setLevel(logging.INFO)
        captured = []

        class ListHandler(logging.Handler):
            def emit(self, record):
                captured.append(json.loads(record.getMessage()))

        handler = ListHandler()
        logger.addHandler(handler)
        try:
            tid = new_trace_id()
            with trace_span(tid, "retrieval", "doc_lookup") as s1:
                with trace_span(tid, "llm", "proxy_call", parent_span_id=s1) as s2:
                    with trace_span(tid, "tool_call", "db_query", parent_span_id=s2):
                        pass
        finally:
            logger.removeHandler(handler)

        self.assertEqual(len(captured), 3)
        self.assertEqual({r["trace_id"] for r in captured}, {tid})
        self.assertTrue(all(r["status"] == "ok" for r in captured))

        by_stage = {r["stage"]: r for r in captured}
        self.assertEqual(set(by_stage.keys()), {"retrieval", "llm", "tool_call"})
        self.assertIsNone(by_stage["retrieval"]["parent_span_id"])
        self.assertEqual(by_stage["llm"]["parent_span_id"], by_stage["retrieval"]["span_id"])
        self.assertEqual(by_stage["tool_call"]["parent_span_id"], by_stage["llm"]["span_id"])


if __name__ == "__main__":
    unittest.main()
