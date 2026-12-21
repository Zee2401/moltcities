import os
import tempfile
import unittest

os.environ["RED_PARADOX_DB"] = os.path.join(tempfile.gettempdir(), "red_paradox_test.db")

try:
    from .peer_node import ollama_status
except ImportError:
    from peer_node import ollama_status


class PeerNodeTests(unittest.TestCase):
    def test_ollama_status_returns_structured_result(self):
        status = ollama_status()
        self.assertIn("status", status)
        self.assertIn("model", status)
        self.assertIn("model_available", status)


if __name__ == "__main__":
    unittest.main()
