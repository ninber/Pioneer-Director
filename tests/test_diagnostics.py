import unittest

from pioneer_director.diagnostics import worker_error_summary


class DiagnosticTests(unittest.TestCase):
    def test_final_exception_is_visible(self):
        output = "Traceback\n" + "long path\n" * 300 + "error: OSError: missing language model\n"
        self.assertEqual(worker_error_summary(output), "error: OSError: missing language model")

    def test_bounded_and_ansi_free(self):
        result = worker_error_summary("\x1b[31merror: " + "a" * 700 + " actual cause\x1b[0m")
        self.assertLess(len(result), 350)
        self.assertTrue(result.endswith("actual cause"))
        self.assertNotIn("\x1b", result)
