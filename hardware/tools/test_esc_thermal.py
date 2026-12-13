import subprocess
import sys
import unittest

import esc_thermal as model


class SharedInput(unittest.TestCase):
    def test_channels_share_one_shunt(self):
        for key, resistance in [('20x20', .0002), ('30x30', .0001)]:
            for n in range(1, 5):
                result = model.calc_losses(30, 16.8, .8, 24_000, True, 200e-9,
                                           model.PROFILES[key], n)
                shunt = (24 * n) ** 2 * resistance
                self.assertAlmostEqual(result['p_shunt'], shunt)
                self.assertAlmostEqual(result['p_board'], n * result['p_channel'] + shunt)

    def test_both_dead_times_come_out_of_the_low_side(self):
        p = model.PROFILES['20x20']
        result = model.calc_losses(12, 16.8, .5, 24_000, True, 200e-9, p, 1)
        fraction = 2 * 200e-9 * 24_000
        self.assertAlmostEqual(result['p_dead'], p['vf_body_hot'] * 12 * fraction)
        self.assertAlmostEqual(result['p_cond_ls'] / result['p_cond_hs'], 1 - 2 * fraction)

    def test_no_partial_output_for_invalid_inputs(self):
        for args in [['--sweep', '5,10,0'], ['--comp-pwm', '-d', '99'], ['-v', '6'],
                     ['--compare', '--sweep', '5'], ['--compare', '-v', '33.6']]:
            with self.subTest(args=args):
                p = subprocess.run([sys.executable, model.__file__, *args],
                                   capture_output=True, text=True)
                self.assertEqual(p.returncode, 2)
                self.assertEqual(p.stdout, '')
