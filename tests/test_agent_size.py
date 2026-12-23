"""Every out/agent/*.txt stays under the 32,000-byte limit for an agent's context."""
import os
import unittest

LIMIT = 32000
AGENT = os.path.join(os.path.dirname(__file__), "..", "out", "agent")


class AgentSize(unittest.TestCase):
    def test_every_agent_file_is_under_the_limit(self):
        names = sorted(n for n in os.listdir(AGENT) if n.endswith(".txt"))
        self.assertTrue(names)
        for n in names:
            with self.subTest(file=n):
                size = os.path.getsize(os.path.join(AGENT, n))
                self.assertLess(size, LIMIT, "%s is %d bytes" % (n, size))


if __name__ == "__main__":
    unittest.main()
