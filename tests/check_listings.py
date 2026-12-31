"""Check that the listings runner detects deliberately broken comparisons."""
import subprocess
import unittest

from listings import Result, compare, coverage_errors, normalize


class Listings(unittest.TestCase):
    def test_tokens(self):
        source = '10 print "{cm p*5}{sh asterisk}{cm pound}{sh +}{arrow left}{l*4}£":x={pi}—1\n'
        prg = subprocess.run(["petcat", "-w2"], input=normalize(source),
                             capture_output=True, check=True).stdout
        self.assertEqual(prg[6:], bytes.fromhex(
            "99 20 22 af af af af af c0 a8 db 5f 4c 4c 4c 4c 5c 22 3a 58 b2 ff ab 31 00 00 00"))

    def test_timeouts(self):
        ram = bytes(65536)
        limit = ("limit", None, None)
        question = ("input", 20, ram)
        self.assertEqual(compare("", [limit], [limit]).verdict, "NOCHECK")
        for last in ("end", "error:0b"):
            self.assertEqual(compare("", [question, limit],
                                     [question, (last, 30, ram)]).verdict, "DIFF")
        for stops in ([question, limit], [question, question, limit]):
            self.assertEqual(compare("", [question, limit], stops).verdict, "DIFF")

    def test_replay_and_graphics(self):
        def changed(address, value, kind="step:16", replayed=True):
            ram = bytearray(65536)
            ram[address] = value
            return compare("10 print ti", [(kind, 10, bytes(65536))],
                           [(kind, 10, ram)], replayed=replayed).verdict

        self.assertEqual(changed(1024, 1, "get", False), "TIMING")
        self.assertEqual(changed(1024, 1, "get"), "DIFF")
        self.assertEqual(changed(0xd800, 0xf0), "SAME")
        self.assertEqual(changed(0xd011, 0x80), "SAME")
        for address in (0x7a, 0x8b, 832, 1024, 2040, 0x2000, 0x4400, 0x6000,
                        0xc000, 0xd000, 0xd011, 0xd016, 0xd800, 0xdd00):
            self.assertEqual(changed(address, 1), "DIFF", hex(address))

    def test_coverage(self):
        baseline = {"example": "3 error:0b:200"}
        good = Result("SAME_ERROR", "", "3 error:0b:200")
        self.assertFalse(list(coverage_errors({"example": good}, baseline)))
        self.assertTrue(list(coverage_errors({}, baseline)))
        self.assertTrue(list(coverage_errors({"extra": good}, baseline)))
        for status in ("SKIP", "NOCHECK", "TIMING", "DIFF", "ERROR", "UNKNOWN"):
            result = good._replace(verdict=status)
            self.assertTrue(list(coverage_errors({"example": result}, baseline)))
        for coverage in ("", "2 error:0b:200", "3 error:0e:200", "3 error:0b:201", "3 step:512:200"):
            result = good._replace(coverage=coverage)
            self.assertTrue(list(coverage_errors({"example": result}, baseline)))


if __name__ == "__main__":
    unittest.main()
