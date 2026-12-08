#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path.cwd()
OUT = ROOT / 'verification-results'
OUT.mkdir(exist_ok=True)
BASE = 'f82c37e0a7ef36fd05f3e6cbdf31264e6b50f324'
MODULE = 'firebase-inappmessaging-display'
SOURCE = ROOT / MODULE / 'src/main/java/com/google/firebase/inappmessaging/display/internal/FiamImageLoader.java'
TEST = ROOT / MODULE / 'src/test/java/com/google/firebase/inappmessaging/display/internal/FiamImageLoaderTest.java'
TEST_CLASS = 'com.google.firebase.inappmessaging.display.internal.FiamImageLoaderTest'
results = {'base': BASE, 'commands': []}


def run(name, args, timeout=1800):
    process = subprocess.run(args, cwd=ROOT, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, timeout=timeout)
    (OUT / (name + '.log')).write_text(process.stdout)
    results['commands'].append({'name': name, 'args': args, 'exit': process.returncode})
    (OUT / 'results.json').write_text(json.dumps(results, indent=2))
    print(name, 'exit', process.returncode, flush=True)
    if process.returncode:
        print(process.stdout[-15000:], flush=True)
    return process


def gradle(name, tasks):
    return run(name, ['./gradlew', '--no-daemon', '--max-workers=2', '--console=plain'] + tasks)


def preserve_xml(name):
    destination = OUT / name
    destination.mkdir(exist_ok=True)
    for p in (ROOT / MODULE / 'build/test-results').rglob('*.xml'):
        shutil.copy2(p, destination / p.name)


assert run('java', ['java', '-version']).returncode == 0
assert gradle('format-write', [':' + MODULE + ':spotlessApply']).returncode == 0
for path in [SOURCE, TEST, ROOT / MODULE / 'CHANGELOG.md']:
    (OUT / (path.name + '.txt')).write_bytes(path.read_bytes())
patched = SOURCE.read_bytes()
try:
    SOURCE.write_bytes(subprocess.check_output(['git', 'show', BASE + ':' + str(SOURCE.relative_to(ROOT))]))
    p = gradle('baseline-regressions', [':' + MODULE + ':testDebugUnitTest', '--tests', TEST_CLASS])
    preserve_xml('baseline-xml')
    suites = list((OUT / 'baseline-xml').glob('TEST-' + TEST_CLASS + '.xml'))
    assert suites, 'No upstream Robolectric JUnit XML produced'
    suite = ET.parse(suites[0]).getroot()
    failed = [t.attrib['name'] for t in suite.findall('testcase') if t.find('failure') is not None or t.find('error') is not None]
    assert p.returncode != 0 and len(failed) == 3 and all(n.startswith('cancelTag_') for n in failed), failed
    results['baseline_failures'] = failed
finally:
    SOURCE.write_bytes(patched)

failed = []
for name, tasks in [
    ('patched-module-check', [':' + MODULE + ':check', 'withErrorProne']),
    ('format-check', [':' + MODULE + ':spotlessCheck']),
]:
    if gradle(name, tasks).returncode:
        failed.append(name)
preserve_xml('patched-xml')
results['failed_checks'] = failed
results['complete'] = not failed
(OUT / 'results.json').write_text(json.dumps(results, indent=2))
assert not failed, failed
