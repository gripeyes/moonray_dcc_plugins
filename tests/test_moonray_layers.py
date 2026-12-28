# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs without Houdini: python3 tests/test_moonray_layers.py"""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'houdini' / 'python3.13libs'))
import moonray_layers


class FindLayers(unittest.TestCase):
    def find(self, *names, **kwargs):
        with tempfile.TemporaryDirectory() as folder:
            for name in names:
                pathlib.Path(folder, name).touch()
            return [(number, name, {key: pathlib.Path(path).name for key, path in channels.items()})
                    for number, name, channels in moonray_layers.find_layers(folder, **kwargs)]

    def test_udims_order_and_tx(self):
        layers = self.find('Face_Layer10_Dust_Mask.1001.tx', 'Face_Layer02_Warm_Stain_Mask.1001.exr',
                           'Face_Layer02_Warm_Stain_Mask.1001.tx', 'Face_Layer02_Warm_Stain_Mask.1002.tx',
                           'Face_Layer02_Warm_Stain_BaseColor.1001.tx', 'Face_BaseColor.1001.tx')
        self.assertEqual(layers, [
            (2, 'Warm_Stain', {'albedo': 'Face_Layer02_Warm_Stain_BaseColor.<UDIM>.tx',
                               'mask': 'Face_Layer02_Warm_Stain_Mask.<UDIM>.tx'}),
            (10, 'Dust', {'mask': 'Face_Layer10_Dust_Mask.<UDIM>.tx'})])

    def test_without_udim(self):
        self.assertEqual(self.find('Layer1_Yellow_Mask.exr'), [(1, 'Yellow', {'mask': 'Layer1_Yellow_Mask.exr'})])

    def test_errors(self):
        for names in (('A_Layer1_Dust_Color.tx',), ('A_Layer1_Dust_Mask.tx', 'A_Layer1_Dirt_Mask.tx'),
                      ('A_Layer1_Dust_Mask.tx', 'B_Layer1_Dust_Mask.tx')):
            with self.assertRaises(ValueError):
                self.find(*names)

    def test_prefix(self):
        names = ('A_Layer1_Dust_Mask.tx', 'B_Layer1_Dust_Mask.tx')
        self.assertEqual(self.find(*names, prefix='B')[0][2]['mask'], names[1])

    def test_texture_sets(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ('Face_Layer01_A_Mask.tx', 'Face_Layer02_B_Mask.tx', 'Cloth_Layer01_A_Mask.tx', 'x.tx'):
                pathlib.Path(folder, name).touch()
            self.assertEqual(moonray_layers.texture_sets(folder), ['Cloth', 'Face'])

    def test_png_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'Convert to .tx'):
            self.find('Layer1_Yellow_Mask.png')


if __name__ == '__main__':
    unittest.main()
