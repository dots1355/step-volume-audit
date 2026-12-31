import unittest
from fractions import Fraction
from itertools import product

from audit import ALLOCATIONS, escape_probability, best, summarize
from verify import enumerate_pass_counts, DENOMINATORS, SUBSETS


class GateTest(unittest.TestCase):
    def test_all_count_vectors(self):
        checks=0
        for v in product(range(5),repeat=4):
            fail_mask=sum(((1<<f)-1)<<(4*i) for i,f in enumerate(v))
            counts=enumerate_pass_counts(fail_mask)
            for a in ALLOCATIONS:
                self.assertEqual(escape_probability(v,a),Fraction(counts[a],DENOMINATORS[a]))
                checks+=1
            self.assertEqual(escape_probability(v),Fraction(sum(counts.values()),len(SUBSETS)))
        self.assertEqual(checks,21875)

    def test_all_pass_and_all_fail(self):
        self.assertEqual(summarize([(0,0,0,0)],(4,0,0,0))["full_fail_given_accept"],"0")
        self.assertIsNone(summarize([(4,4,4,4)],(4,0,0,0))["full_fail_given_accept"])
        self.assertIsNone(summarize([(0,0,0,0)],None)["false_accept_given_full_fail"])

    def test_gate_conditional_denominators(self):
        v=[(0,0,0,0),(0,0,0,1),(4,4,4,4)]
        r=summarize(v,(1,1,1,1))
        self.assertEqual(r["false_accept_mass"],"3/4")
        self.assertEqual(r["false_accept_given_full_fail"],"3/8")
        self.assertEqual(r["full_fail_given_accept"],"3/7")
        self.assertEqual(r["two_stage_mean_checks"],"11")

    def test_two_stage_verdict_and_cost(self):
        for fail_mask in (0,1,0b1111000000000000,65535,0b1010000100000010):
            vector=tuple((fail_mask>>(4*i)&15).bit_count() for i in range(4))
            checks=0
            for initial,_ in SUBSETS:
                if initial & fail_mask:
                    verdict=False
                    checks+=4
                else:
                    verdict=not ((65535 ^ initial) & fail_mask)
                    checks+=16
                self.assertEqual(verdict,fail_mask==0)
            self.assertEqual(Fraction(checks,len(SUBSETS)),
                             Fraction(summarize([vector],None)["two_stage_mean_checks"]))

    def test_calibration_transfer_can_fail(self):
        self.assertEqual(best([(0,0,0,1)]),(0,0,0,4))
        self.assertEqual(summarize([(1,0,0,0)],(0,0,0,4))["false_accept_mass"],"1")
        self.assertEqual(best([(1,0,0,0)]),(4,0,0,0))


if __name__=="__main__":
    unittest.main()
