"""Read-only engine integration and asynchronous GUI-worker smoke tests."""
import json
import os
import sys
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from main import Worker
import backend as b

settings = {'engine': str(Path('../Workspace/nx2arm').resolve())}
app = QApplication([])
worker = Worker(settings, ['profiles', '--all', '--json'])
outcome = []
worker.completed.connect(outcome.append)
worker.finished.connect(app.quit)
QTimer.singleShot(60000, app.quit)
worker.start(); app.exec(); worker.wait(1000)
assert outcome and outcome[0]['code'] == 0, outcome
profiles = b.parse_json(outcome[0]['text'])
digimon = next(p for p in profiles if p['id'] == '010062E01FE0C000')
assert digimon['status'] == 'wip'
print(json.dumps({'worker': 'passed', 'profiles': len(profiles), 'digimon_status': digimon['status']}))
