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

    def test_journal_and_output_activity(self):
        with tempfile.TemporaryDirectory() as folder:
            stage = Path(folder)
            monitor = transfer.TransferProgress(stage)
            start = monitor.sample(1, b'')[0]
            command = b'%eTransmit%eTransmit:\r\n'
            reading = monitor.sample(2, command)[0]
            self.assertNotEqual(start, reading)
            partial = command + b'Returned from: DownloadFile\r\nModelPath Created: Path = "A\\'
            monitor.sample(3, partial)
            log = partial + 'Связь.rvt"\r\n'.encode('mbcs')
            checking, name, idle = monitor.sample(4, log)
            self.assertNotEqual(reading, checking)
            self.assertEqual((name, idle), ('Связь.rvt', 0))
            self.assertEqual(monitor.sample(124, log)[2], 120)
            package = stage / 'package'
            package.mkdir()
            preparing = monitor.sample(125, log)
            self.assertNotEqual(preparing[0], checking)
            self.assertEqual(preparing[2], 0)
            model = package / 'model.rvt'
            model.write_bytes(b'1')
            writing = monitor.sample(126, log)[0]
            self.assertNotEqual(writing, preparing[0])
            model.write_bytes(b'12')
            self.assertEqual(monitor.sample(250, log)[2], 0)
            self.assertNotEqual(monitor.sample(251, log + b'ID_APP_EXIT')[0], writing)

    def test_paths_and_window(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, APPDATA=folder):
            root = ui.tk.Tk()
            root.withdraw()
            try:
                app = ui.App(root)
                self.assertTrue(app.fast.get())
                app.fast.set(False)
                self.assertFalse(app.fast.get())
                app.show_progress(154, 'Revit', 'model.rvt', 119)
                self.assertFalse(app.warning.get())
                app.show_progress(155, 'Revit', 'model.rvt', 120)
                self.assertIn('2:00', app.warning.get())
                self.assertIn('model.rvt', app.detail.get())
                app.show_progress(156, 'Revit', '', 0)
                self.assertFalse(app.warning.get())
                self.assertFalse(app.detail.get())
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
                transfer.transfer(self.model, Path(folder), threading.Event(), None, fast=False)
            self.assertFalse(list(Path(folder).glob('LL-*')))

    def test_fast_job_and_confirmation(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(transfer, 'FAST_DLL', Path(__file__)):
            run, stage = Path(folder) / 'run', Path(folder) / 'stage'
            run.mkdir()
            stage.mkdir()
            transfer.fast_job(run, stage, self.model)
            source, target = (run / 'job.txt').read_text('utf8').splitlines()
            self.assertEqual(source, self.model)
            package = Path(target).parent
            self.assertEqual(package.parent, stage)
            self.assertEqual(Path(target).name, 'Модель.rvt')
            self.assertNotIn('eTransmitCommand', (run / 'journal.txt').read_text('mbcs'))
            with self.assertRaises(RuntimeError):
                transfer.fast_report(run, package, Path(target).name)
            progress = transfer.TransferProgress(stage, run)
            labels = {progress.sample(0, b'')[0]}
            for marker in ('copying', 'copied', 'verified.txt'):
                (run / marker).write_text('43 1', encoding='utf8')
                labels.add(progress.sample(1, b'')[0])
            self.assertEqual(len(labels), 4)
            transfer.fast_report(run, package, Path(target).name)
            report = (package / '_TransmittalReport.txt').read_text('utf-8-sig')
            self.assertIn('43', report)
            self.assertNotIn('RSN://', report)
