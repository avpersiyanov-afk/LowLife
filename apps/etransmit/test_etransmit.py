"""Windows desktop tests. No network or Revit required."""
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import lowlife_etransmit as ui
import transfer


class TransferTests(unittest.TestCase):
    model = 'RSN://test-host/Проект/Модель.rvt'

    def test_journal(self):
        journal = transfer.journal(self.model, Path('C:/Папка с пробелами')).decode('mbcs')
        self.assertIn('"APIStringStringMapJournalData", 23,', journal)
        for key in ('RevitLinksIncluded', 'CADLinksIncluded', 'DWFMarkupsIncluded',
                    'KeynotesIncluded', 'DecalsIncluded', 'SystemsReportsIncluded',
                    'OpenAndUpgrade', 'RemoveWorksets', 'MultipleOutputFolders', 'SaveSettings'):
            self.assertIn('"{}", "no"'.format(key), journal)
        self.assertIn('"GenerateReport", "yes"', journal)
        self.assertIn('"CentralServerName", "test-host"', journal)
        self.assertIn(self.model, journal)
        self.assertIn('ID_APP_EXIT', journal)

    def test_invalid_input(self):
        for model in ('', 'C:/x.rvt', 'RSN://host/', 'RSN://host/../x.rvt',
                      'RSN://host/x.rvt"\nJrn.Command "x.rvt'):
            with self.assertRaises(ValueError):
                transfer.parse_model(model)

    def test_paths_and_window(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, APPDATA=folder):
            root = ui.tk.Tk()
            root.withdraw()
            try:
                app = ui.App(root)
                app.model.set(self.model)
                app.folder.set(folder)
                self.assertTrue(app.save())
                self.assertEqual(transfer.defaults(), (self.model, folder))
            finally:
                root.destroy()

    def test_partial_result_is_not_published(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(transfer, 'playback'), \
                patch.object(transfer, 'LOCAL', Path(folder)), \
                patch.object(transfer, 'MANIFEST', Path(__file__)), \
                patch.object(transfer, 'REVIT', Path(__file__)):
            with self.assertRaises(RuntimeError):
                transfer.transfer(self.model, Path(folder), threading.Event(), None)
            self.assertFalse(list(Path(folder).glob('LL-*')))
