"""Engine choice must never route a Peanuts click into an nx2arm build."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from main import Window


class EngineRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def test_selectors_agree_and_peanuts_opens_its_own_page(self):
        with patch.object(Window, 'load'), patch.object(Window, 'save'):
            window = Window()
            window.build_engine_choice.setCurrentIndex(1)
            self.assertEqual(window.engine_choice.currentIndex(), 1)
            with patch.object(window, 'run') as run:
                window.build_game(); run.assert_not_called()
            self.assertEqual(window.pages.currentIndex(), 5)
            window.engine_choice.setCurrentIndex(0)
            self.assertEqual(window.build_engine_choice.currentIndex(), 0)
            self.assertIn('nx2arm', window.build_btn.text())
            window.close()

    def test_pc_build_needs_no_selected_phone(self):
        with patch.object(Window, 'load'), patch.object(Window, 'save'):
            window = Window()
            window.peanuts_plan = {'plan':'local-plan.json','compatibility':{'supported':True}}
            self.assertFalse(window.devices.currentData())
            with patch.object(window, 'run') as run:
                window.build_peanuts_pc()
                args, kind = run.call_args.args
                self.assertEqual(args[:2], ['peanuts','pc-build'])
                self.assertNotIn('--device', args)
                self.assertEqual(kind, 'peanuts')
            window.close()

    def test_export_routes_selected_plan_device_and_destination(self):
        with patch.object(Window, 'load'), patch.object(Window, 'save'):
            window = Window()
            window.peanuts_plan = {'plan':'selected-plan.json'}
            window.devices.addItem('Phone', 'serial123')
            with patch('main.QFileDialog.getExistingDirectory', return_value='C:/exports'), patch.object(window, 'run') as run:
                window.export_peanuts()
                args, kind = run.call_args.args
                self.assertEqual(args[:2], ['peanuts','export'])
                self.assertEqual(args[args.index('--device')+1], 'serial123')
                self.assertEqual(args[args.index('--plan')+1], 'selected-plan.json')
                self.assertEqual(args[args.index('--output')+1], 'C:/exports')
                self.assertEqual(kind, 'peanuts')
            window.close()
